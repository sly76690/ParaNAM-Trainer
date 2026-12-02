"""Preview, apply and undo catalogue relocation. A single index replacement commits the plan."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from . import storage
from .sly_library import sha256


def check(cancel):
    if cancel and cancel():
        raise InterruptedError("Cancelled")


class Scan:
    def __init__(self, cancel=None):
        self.cache = {}
        self.cancel = cancel

    def digest(self, path):
        check(self.cancel)
        st = path.stat()
        physical = (st.st_dev, st.st_ino) if st.st_ino else path.resolve()
        key = (physical, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        if key not in self.cache:
            result = hashlib.sha256()
            with path.open("rb") as stream:
                while block := stream.read(1024 * 1024):
                    check(self.cancel)
                    result.update(block)
            after = path.stat()
            if (st.st_size, st.st_mtime_ns, st.st_ctime_ns) != (
                after.st_size,
                after.st_mtime_ns,
                after.st_ctime_ns,
            ):
                raise ValueError(f"File changed during verification: {path}")
            self.cache[key] = result.hexdigest()
        return self.cache[key]


def inspect(library, cancel=None, progress=None):
    data = library.read_existing()
    scan = Scan(cancel)
    rows, available = [], set()
    count = sum(len(a["locations"]) for a in data["assets"].values())
    for digest, asset in data["assets"].items():
        for location in asset["locations"]:
            check(cancel)
            try:
                path = storage.guarded(location, library.profile.mounts)
                status = "valid" if scan.digest(path) == digest else "wrong hash"
            except FileNotFoundError:
                status = "missing"
            except InterruptedError:
                raise
            except OSError as error:
                status = f"unavailable: {error}"
            if status == "valid":
                available.add(digest)
            rows.append(dict(asset=digest, path=location, status=status))
            if progress:
                progress(len(rows), count)
        if digest not in available:
            for path in library.candidates(asset):
                try:
                    if scan.digest(path) == digest:
                        available.add(digest)
                        break
                except InterruptedError:
                    raise
                except OSError:
                    continue
    for row in rows:
        row["alternative"] = row["status"] != "valid" and row["asset"] in available
    affected = {
        c["project"] for c in data["captures"].values() if c["asset"] not in available
    }
    return dict(
        projects=len(data["projects"]),
        captures=len(data["captures"]),
        assets=len(data["assets"]),
        references=count,
        valid=sum(r["status"] == "valid" for r in rows),
        affected_projects=sorted(affected),
        rows=rows,
    )


@dataclass(frozen=True)
class Plan:
    catalogue: str
    before: str
    mappings: tuple
    mode: str
    changes: tuple
    files: tuple
    after: bytes
    errors: tuple
    profile: str


def mappings(pairs):
    result = {}
    for old, new in pairs:
        old, new = Path(old).expanduser(), Path(new).expanduser()
        if (
            not old.is_absolute()
            or not new.is_absolute()
            or ".." in old.parts + new.parts
        ):
            raise ValueError("Choose absolute storage roots")
        new = storage.guarded(new)
        if not new.is_dir():
            raise ValueError(f"Destination unavailable: {new}")
        old, new = old.resolve(), new.resolve()
        if old in result or old.is_relative_to(new) or new.is_relative_to(old):
            raise ValueError("Mappings require separate, unambiguous roots")
        result[old] = new
    if not result:
        raise ValueError("Add at least one path mapping")
    if any(
        n.is_relative_to(o) or o.is_relative_to(n)
        for n in result.values()
        for o in result
    ):
        raise ValueError("Source and destination roots overlap")
    return sorted(result.items(), key=lambda p: len(p[0].parts), reverse=True)


def build(library, pairs, mode="Relocation Only", cancel=None, progress=None):
    if mode not in ("Relocation Only", "Copy & Relocate"):
        raise ValueError("Unknown relocation mode")
    pairs = mappings(pairs)
    raw = library.read_bytes()
    data = library.decode(raw)
    changes, files, errors = [], {}, []
    scan = Scan(cancel)

    def target(value):
        p = Path(value)
        for old, new in pairs:
            if p.is_relative_to(old):
                return storage.contained(
                    storage.guarded(new, library.profile.mounts), p.relative_to(old)
                )
        return None

    def verify(src, dst, digest):
        check(cancel)
        if dst in files and files[dst][1] != digest:
            raise ValueError(f"Conflicting destination: {dst}")
        if dst.exists():
            if scan.digest(dst) != digest:
                raise ValueError(f"Incorrect SHA-256: {dst}")
        elif mode == "Copy & Relocate":
            parent = next((p for p in dst.parents if p.exists()), None)
            if not parent or not os.access(parent, os.W_OK | os.X_OK):
                raise PermissionError(f"Destination is not writable: {dst}")
            old = next(o for o, n in pairs if src.is_relative_to(o))
            if (
                storage.contained(old, src.relative_to(old)) != src
                or scan.digest(src) != digest
            ):
                raise ValueError(f"Invalid source: {src}")
        else:
            raise FileNotFoundError(f"Missing destination: {dst}")
        files[dst] = (src, digest)

    def remap(value, digest):
        dst = target(value)
        if dst is None:
            return value
        verify(Path(value), dst, digest)
        changes.append((value, str(dst), digest))
        return str(dst)

    total = sum(len(a["locations"]) for a in data["assets"].values())
    done = 0
    for digest, asset in data["assets"].items():
        updated = []
        for value in asset["locations"]:
            check(cancel)
            try:
                result = remap(value, digest)
                updated.append(result)
                if result != value:
                    refs = asset.setdefault("portable", {})
                    refs.pop(value, None)
                    if ref := library.profile.portable(Path(result)):
                        refs[result] = ref
            except InterruptedError:
                raise
            except (OSError, ValueError) as error:
                errors.append(str(error))
            done += 1
            if progress:
                progress(done, total)
        asset["locations"] = list(dict.fromkeys(updated))

    destinations = {}
    for project in data["projects"].values():
        src = Path(project["directory"])
        dst = target(src)
        if dst is None:
            continue
        try:
            if dst in destinations and destinations[dst] != src:
                raise ValueError(f"Different projects map to the same directory: {dst}")
            destinations[dst] = src
            verify(
                src / "capture_project.json",
                dst / "capture_project.json",
                project["metadata_sha256"],
            )
            if mode == "Copy & Relocate":
                if not src.is_dir():
                    raise ValueError(f"Project source is offline: {src}")
                if (src / "training").exists():
                    raise ValueError(
                        "Training instances require their native relocation workflow"
                    )
                for file in src.rglob("*"):
                    check(cancel)
                    if file.is_symlink() or not file.resolve().is_relative_to(src):
                        raise ValueError(f"Review symbolic link: {file}")
                    if file.is_file():
                        verify(
                            file,
                            storage.contained(dst, file.relative_to(src)),
                            scan.digest(file),
                        )
            metadata = project["metadata"]
            active = [metadata.get(k) for k in ("train_input", "validation_input")]
            active += [
                entry.get("capture_input") for entry in metadata.get("entries", [])
            ]
            for value in filter(None, active):
                if Path(value).is_absolute():
                    raise ValueError(
                        f"Project has an absolute input. Rebase with its native workflow: {value}"
                    )
                path = storage.contained(dst, value)
                if path not in files and not path.is_file():
                    raise ValueError(f"Project input missing: {path}")
            project["directory"] = str(dst)
            changes.append((str(src), str(dst), project["metadata_sha256"]))
        except InterruptedError:
            raise
        except (ValueError, OSError) as error:
            errors.append(str(error))
    for digest, record in data.get("exports", {}).items():
        try:
            record["file"] = remap(record["file"], digest)
            record["originals"] = list(
                dict.fromkeys(remap(v, digest) for v in record["originals"])
            )
        except InterruptedError:
            raise
        except (OSError, ValueError) as error:
            errors.append(str(error))
    return Plan(
        str(library.catalog),
        hashlib.sha256(raw).hexdigest(),
        tuple(pairs),
        mode,
        tuple(changes),
        tuple((s, d, h) for d, (s, h) in files.items()),
        json.dumps(data, ensure_ascii=False, indent=2).encode(),
        tuple(errors),
        library.profile.name,
    )


def journal(library):
    return (
        storage.config_file().parent
        / "migrations"
        / hashlib.sha256(os.fsencode(library.catalog)).hexdigest()
    )


def apply(library, plan, *, confirmed=False, cancel=None, progress=None):
    if (
        not confirmed
        or plan.errors
        or not plan.changes
        or plan.catalogue != str(library.catalog)
    ):
        raise ValueError("A verified, explicitly confirmed plan is required")
    with storage.locked(library.catalog.with_suffix(".lock")):
        raw = library.read_bytes()
        if hashlib.sha256(raw).hexdigest() != plan.before:
            raise ValueError("Catalogue changed since preview")
        verified = build(library, plan.mappings, plan.mode, cancel, progress)
        if verified != plan:
            raise ValueError("Storage changed since preview")
        folder = journal(library) / uuid4().hex
        folder.mkdir(parents=True)
        storage.atomic_bytes(folder / "before.json", raw)
        report = dict(
            date=datetime.now(timezone.utc).isoformat(),
            profile=plan.profile,
            mode=plan.mode,
            mappings=[[str(o), str(n)] for o, n in plan.mappings],
            changes=plan.changes,
            before=plan.before,
            after=hashlib.sha256(plan.after).hexdigest(),
            status="prepared",
        )

        def log():
            storage.atomic_bytes(
                folder / "report.json", json.dumps(report, indent=2).encode()
            )

        log()
        try:
            scan = Scan(cancel)
            for i, (src, dst, digest) in enumerate(plan.files, 1):
                check(cancel)
                validate_destination(dst, plan.mappings, library)
                if not dst.exists() and plan.mode == "Copy & Relocate":
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    with tempfile.NamedTemporaryFile(
                        dir=dst.parent, prefix=".relocate-"
                    ) as staged:
                        with src.open("rb") as incoming:
                            while block := incoming.read(1024 * 1024):
                                check(cancel)
                                staged.write(block)
                        staged.flush()
                        os.fsync(staged.fileno())
                        if scan.digest(Path(staged.name)) != digest:
                            raise ValueError(f"Copy failed SHA-256: {src}")
                        validate_destination(dst, plan.mappings, library)
                        # Atomic publication with no overwrite, even if a competing
                        # writer created the destination after preview.
                        os.link(staged.name, dst)
                if scan.digest(dst) != digest:
                    raise ValueError(f"Destination failed verification: {dst}")
                if progress:
                    progress(i, len(plan.files))
            for _, dst, _ in plan.files:
                validate_destination(dst, plan.mappings, library)
            candidate = library.decode(plan.after)
            moved = {dst for _, dst, _ in plan.changes}
            for project in candidate["projects"].values():
                dst = Path(project["directory"])
                if str(dst) in moved and (dst / "virtual-reamp-job.json").is_file():
                    from .virtual_project_migration import validate_project

                    validate_project(dst, allow_metadata_edits=True)
            check(cancel)
            if library.read_bytes() != raw:
                raise ValueError("Catalogue changed before publication")
            report["status"] = "publishing"
            log()
            storage.atomic_bytes(library.catalog, plan.after)
        except Exception as error:
            report["status"] = (
                "verify publication" if report["status"] == "publishing" else "aborted"
            )
            report["error"] = str(error)
            log()
            raise
        report["status"] = "committed"
        log()
        return folder


def validate_destination(dst, pairs, library):
    for _, root in pairs:
        if dst.is_relative_to(root):
            if (
                storage.contained(
                    storage.guarded(root, library.profile.mounts), dst.relative_to(root)
                )
                == dst
            ):
                return
    raise ValueError(f"Destination escaped its mapping: {dst}")


def restore(library, folder, *, confirmed=False):
    folder = Path(folder)
    if not confirmed or folder.resolve().parent != journal(library).resolve():
        raise ValueError("Confirm a backup from this catalogue")
    with storage.locked(library.catalog.with_suffix(".lock")):
        report = json.loads((folder / "report.json").read_bytes())
        raw = (folder / "before.json").read_bytes()
        if (
            hashlib.sha256(raw).hexdigest() != report["before"]
            or hashlib.sha256(library.read_bytes()).hexdigest() != report["after"]
        ):
            raise ValueError("Backup or current catalogue changed. Restore refused.")
        library.decode(raw)
        storage.atomic_bytes(library.catalog, raw)
        report["status"] = "restored"
        storage.atomic_bytes(
            folder / "report.json", json.dumps(report, indent=2).encode()
        )
