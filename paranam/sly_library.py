"""Opt-in shared capture catalogue. Never rewrites source projects or recordings.

Selections are reusable reference recipes, not native training datasets. Native
Workspace imports remain copy-based until external inputs are supported throughout.
"""

from __future__ import annotations
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4

from . import storage


def sha256(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            result.update(block)
    return result.hexdigest()


def default_data_root():
    return storage.active().path("root")


class CaptureLibrary:
    def __init__(self, root=None):
        self.profile = (
            storage.active()
            if root is None
            else storage.Profile(root=str(Path(root).resolve()))
        )
        self.root = self.profile.configured_path("root")
        self.catalog = self.profile.configured_path("library") / "index.json"
        self.managed = root is None and (
            storage.config_file().exists() or "PARANAM_SLY_DATA_ROOT" in os.environ
        )

    def initialize(self):
        for path in (
            self.catalog.parent / "selections",
            self.profile.path("exports") / "NAM",
            self.profile.path("exports") / "PNAM",
            self.profile.path("archives"),
            self.profile.path("projects"),
        ):
            storage.guarded(path, self.profile.mounts).mkdir(
                parents=True, exist_ok=True
            )

    def initialize_empty(self):
        self.initialize()
        with storage.locked(self.catalog.with_suffix(".lock")):
            if self.catalog.exists():
                raise FileExistsError(f"Catalogue already exists: {self.catalog}")
            self._write(
                self.catalog,
                dict(version=1, projects={}, captures={}, assets={}, exports={}),
            )

    @contextmanager
    def _edit(self):
        if self.managed:
            self.read_existing()
        else:
            self.initialize()
        lock = self.catalog.with_suffix(".lock")
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            os.close(fd)
            data = self.read()
            yield data
            storage.guarded(self.catalog, self.profile.mounts)
            self._write(self.catalog, data)
        finally:
            lock.unlink()

    @staticmethod
    def _write(path, data):
        fd, filename = tempfile.mkstemp(dir=path.parent)
        try:
            with os.fdopen(fd, "w") as stream:
                json.dump(data, stream, indent=2, ensure_ascii=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(filename, path)
        finally:
            Path(filename).unlink(missing_ok=True)

    def read(self):
        try:
            return self.read_existing()
        except FileNotFoundError:
            if self.managed:
                raise

            return {
                "version": 1,
                "assets": {},
                "projects": {},
                "captures": {},
                "exports": {},
            }

    def read_bytes(self):
        return storage.guarded(self.catalog, self.profile.mounts).read_bytes()

    def read_existing(self):
        return self.decode(self.read_bytes())

    @staticmethod
    def decode(raw):
        data = json.loads(raw)
        if data.get("version") != 1:
            raise ValueError("Unsupported library schema")
        return data

    def register_project(self, directory):
        directory = Path(directory).resolve()
        source = directory / "capture_project.json"
        payload = source.read_bytes()
        project = json.loads(payload)
        if project.get("version") != 1:
            raise ValueError("Unsupported project schema")
        metadata_hash = hashlib.sha256(payload).hexdigest()
        captures = []
        for offset, entry in enumerate(project.get("entries", [])):
            if entry.get("status") != "captured":
                continue
            relative = Path(entry["y_path"])
            audio = (directory / relative).resolve()
            if (
                relative.is_absolute()
                or ".." in relative.parts
                or not audio.is_relative_to(directory)
            ):
                raise ValueError("Recording must stay inside its original project")
            fingerprint = sha256(audio)
            captures.append((offset, audio, fingerprint, entry))
        if source.read_bytes() != payload:
            raise ValueError("Source project changed while registering")
        with self._edit() as data:
            matches = [
                pid
                for pid, row in data["projects"].items()
                if row["directory"] == str(directory)
                and row["metadata_sha256"] == metadata_hash
            ]
            if len(matches) > 1:
                raise ValueError("Ambiguous historical project identity")
            project_id = matches[0] if matches else uuid4().hex
            data["projects"][project_id] = {
                "directory": str(directory),
                "metadata": project,
                "metadata_sha256": hashlib.sha256(payload).hexdigest(),
            }
            for offset, audio, fingerprint, entry in captures:
                identity = f"{project_id}:{offset}"
                if sha256(audio) != fingerprint:
                    raise ValueError("Recording changed while registering")
                asset = data["assets"].setdefault(fingerprint, {"locations": []})
                if str(audio) not in asset["locations"]:
                    asset["locations"].append(str(audio))
                if ref := self.profile.portable(audio):
                    asset.setdefault("portable", {})[str(audio)] = ref
                data["captures"][identity] = {
                    "asset": fingerprint,
                    "project": project_id,
                    "original_entry": entry,
                }
        return [f"{project_id}:{item[0]}" for item in captures]

    def candidates(self, asset):
        for value in asset["locations"]:
            ref = asset.get("portable", {}).get(value)
            if ref:
                role, relative = ref
                for root in [None, *self.profile.alternatives.get(role, [])]:
                    try:
                        base = (
                            self.profile.path(role)
                            if root is None
                            else storage.guarded(root, self.profile.mounts)
                        )
                        yield storage.contained(base, relative)
                    except OSError:
                        continue
            try:
                yield storage.guarded(value, self.profile.mounts)
            except OSError:
                continue

    def resolve(self, identity):
        data = self.read()
        capture = data["captures"][identity]
        for path in self.candidates(data["assets"][capture["asset"]]):
            try:
                if path.is_file() and sha256(path) == capture["asset"]:
                    return path
            except OSError:
                continue
        raise ValueError("No original recording passes SHA-256 integrity verification")

    def create_selection(self, name, identities):
        identities = list(dict.fromkeys(identities))
        if not identities or not name.strip():
            raise ValueError("Give the selection a name and captures")
        for identity in identities:
            self.resolve(identity)
        # The catalogue lock protects the snapshot and concurrent catalogue edits.
        with self._edit() as data:
            rows = [
                {"capture": identity, **data["captures"][identity]}
                for identity in identities
            ]
            path = self.catalog.parent / "selections" / (uuid4().hex + ".json")
            storage.guarded(path.parent, self.profile.mounts).mkdir(exist_ok=True)
            self._write(
                path,
                {
                    "version": 1,
                    "name": name,
                    "captures": rows,
                    "purpose": "reference recipe; validate compatibility before native import",
                },
            )
        return path

    def register_export(self, filename):
        source = Path(filename).resolve()
        extension = source.suffix.lower()
        if extension not in (".nam", ".pnam"):
            raise ValueError("Only NAM and PNAM exports can be centralized")
        fingerprint = sha256(source)
        folder = self.profile.path("exports") / extension[1:].upper()
        with self._edit() as data:
            storage.guarded(folder, self.profile.mounts).mkdir(
                parents=True, exist_ok=True
            )
            target = folder / (fingerprint + extension)
            if target.exists() and sha256(target) != fingerprint:
                raise ValueError(
                    "Existing central export failed integrity verification"
                )
            if not target.exists():
                fd, temp = tempfile.mkstemp(dir=folder)
                os.close(fd)
                try:
                    shutil.copy2(source, temp)
                    if sha256(temp) != fingerprint or sha256(source) != fingerprint:
                        raise ValueError("Export changed while copying")
                    os.replace(temp, target)
                finally:
                    Path(temp).unlink(missing_ok=True)
            record = data["exports"].setdefault(
                fingerprint, {"file": str(target), "originals": []}
            )
            if str(source) not in record["originals"]:
                record["originals"].append(str(source))
        return target


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    command = commands.add_parser("register-project")
    command.add_argument("directory", type=Path)
    command = commands.add_parser("resolve")
    command.add_argument("capture")
    command = commands.add_parser("selection")
    command.add_argument("name")
    command.add_argument("captures", nargs="+")
    command = commands.add_parser("register-export")
    command.add_argument("filename", type=Path)
    args = parser.parse_args(argv)
    library = CaptureLibrary(args.root)
    if args.command == "init":
        library.initialize()
        with storage.locked(library.catalog.with_suffix(".lock")):
            if not library.catalog.exists():
                library._write(
                    library.catalog,
                    dict(version=1, projects={}, captures={}, assets={}, exports={}),
                )
    elif args.command == "register-project":
        print(json.dumps(library.register_project(args.directory)))
    elif args.command == "resolve":
        print(library.resolve(args.capture))
    elif args.command == "selection":
        print(library.create_selection(args.name, args.captures))
    else:
        print(library.register_export(args.filename))


if __name__ == "__main__":
    main()
