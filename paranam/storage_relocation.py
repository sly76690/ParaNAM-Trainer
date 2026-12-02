"""Preview, apply and undo catalogue relocation. A single index replacement commits the plan."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import errno
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from . import storage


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
    offline_projects = []
    for identity, project in data["projects"].items():
        check(cancel)
        try:
            root = storage.guarded(project["directory"], library.profile.mounts)
            if not (root / "capture_project.json").is_file():
                offline_projects.append(identity)
        except OSError:
            offline_projects.append(identity)
    selections = {}
    folder = library.catalog.parent / "selections"
    for recipe in sorted(folder.glob("*.json")):
        check(cancel)
        try:
            saved = json.loads(storage.contained(folder, recipe.name).read_bytes())
            for row in saved["captures"]:
                capture = data["captures"][row["capture"]]
                if (row["asset"], row["project"]) != (
                    capture["asset"],
                    capture["project"],
                ):
                    raise ValueError("Selection does not match registered capture")
                if capture["asset"] not in available:
                    raise ValueError("Selection audio unavailable")
            selections[recipe.name] = "valid"
        except (ValueError, KeyError, TypeError, OSError) as error:
            selections[recipe.name] = str(error)
    return dict(
        projects=len(data["projects"]),
        captures=len(data["captures"]),
        assets=len(data["assets"]),
        references=count,
        valid=sum(r["status"] == "valid" for r in rows),
        missing=sum(r["status"] == "missing" for r in rows),
        incorrect=sum(r["status"] == "wrong hash" for r in rows),
        unavailable=sum(r["status"].startswith("unavailable") for r in rows),
        alternatives=sum(r["alternative"] for r in rows),
        affected_projects=sorted(affected),
        offline_project_directories=offline_projects,
        selections=selections,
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
    warnings: tuple
    reconciliations: tuple = ()


DESCRIPTIVE_FIELDS = frozenset({"gear_model", "gear_type", "name", "notes"})


def descriptive_diff(previous, current):
    """Allow only explicit string-valued edits to top-level user_metadata."""
    def canonical(value):
        return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)

    if not isinstance(previous, dict) or not isinstance(current, dict):
        raise ValueError("Invalid project metadata")
    old = previous.get("user_metadata", {})
    new = current.get("user_metadata", {})
    if not isinstance(old, dict) or not isinstance(new, dict):
        raise ValueError("Invalid user_metadata")
    def technical(document):
        result = dict(document)
        if "user_metadata" in result:
            result["user_metadata"] = {
                k: v for k, v in result["user_metadata"].items()
                if k not in DESCRIPTIVE_FIELDS
            }
        return canonical(result)
    if technical(previous) != technical(current):
        raise ValueError("Technical project metadata changed; native review required")
    changes = []
    for key in sorted(DESCRIPTIVE_FIELDS):
        if canonical(old.get(key)) != canonical(new.get(key)) or (key in old) != (key in new):
            if (
                key not in new
                or not isinstance(new[key], str)
                or (key in old and not isinstance(old[key], str))
            ):
                raise ValueError(f"Unsupported descriptive edit: {key}")
            changes.append((key, old.get(key), new[key]))
    if not changes:
        raise ValueError("No eligible descriptive edits; strict hash required")
    return tuple(changes)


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


def build(
    library, pairs, mode="Relocation Only", cancel=None, progress=None, *, _scan=None
):
    if mode not in ("Relocation Only", "Copy & Relocate"):
        raise ValueError("Unknown relocation mode")
    pairs = mappings(pairs)
    raw = library.read_bytes()
    data = library.decode(raw)
    changes, files, errors = [], {}, []
    reconciliations = []
    scan = _scan or Scan(cancel)
    if not os.access(library.catalog.parent, os.W_OK | os.X_OK):
        errors.append(f"Catalogue directory is not writable: {library.catalog.parent}")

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
        validate_destination(dst, pairs, library)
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

    warnings = []
    destinations = {
        Path(p["directory"]): Path(p["directory"])
        for p in data["projects"].values()
        if target(p["directory"]) is None
    }
    for identity, project in data["projects"].items():
        src = Path(project["directory"])
        dst = target(src)
        if dst is None:
            continue
        try:
            if src.is_symlink():
                raise ValueError(f"Review symbolic project directory: {src}")
            if dst in destinations and destinations[dst] != src:
                raise ValueError(f"Different projects map to the same directory: {dst}")
            destinations[dst] = src
            source_json = storage.contained(src, "capture_project.json")
            target_json = storage.contained(dst, "capture_project.json")
            expected = project["metadata_sha256"]
            reconciliation = None
            if mode == "Relocation Only" and target_json.is_file() and scan.digest(target_json) != expected:
                # Never infer a new historical identity from a destination alone.
                storage.guarded(source_json, library.profile.mounts)
                actual = scan.digest(target_json)
                if not source_json.is_file() or scan.digest(source_json) != actual:
                    raise ValueError(f"Incorrect SHA-256: {target_json}; independent source must match")
                payload = target_json.read_bytes()
                if hashlib.sha256(payload).hexdigest() != actual:
                    raise ValueError(f"Metadata changed during analysis: {target_json}")
                current = json.loads(payload)
                try:
                    differences = descriptive_diff(project["metadata"], current)
                except ValueError as error:
                    raise ValueError(f"Incorrect SHA-256: {target_json}; {error}") from error
                reconciliation = (identity, str(dst), expected, actual, differences)
                project["metadata"] = current
                project["metadata_sha256"] = actual
            verify(source_json, target_json, project["metadata_sha256"])
            if mode == "Copy & Relocate":
                if not src.is_dir():
                    raise ValueError(f"Project source is offline: {src}")
                if (src / "training").exists():
                    raise ValueError(
                        "Training instances require their native relocation workflow"
                    )
                for file in sorted(src.rglob("*")):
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
            # data.json is consumed directly by native training. Only inspect
            # active WAV fields, leaving receipts and other metadata untouched.
            source_dataset = storage.contained(src, "data.json")
            target_dataset = storage.contained(dst, "data.json")
            dataset = source_dataset if mode == "Copy & Relocate" else target_dataset
            if source_dataset.is_file():
                verify(source_dataset, target_dataset, scan.digest(source_dataset))
            elif target_dataset.is_file():
                verify(source_dataset, target_dataset, scan.digest(target_dataset))
                warnings.append(
                    f"Dataset has no independent source hash: {target_dataset}"
                )
            if dataset.is_file():
                document = json.loads(dataset.read_bytes())
                for split in ("train", "validation"):
                    for row in document.get(split) or []:
                        active.extend(row.get(k) for k in ("x_path", "y_path"))
            for value in dict.fromkeys(filter(None, active)):
                relative = Path(value)
                if relative.is_absolute():
                    if not relative.is_relative_to(dst):
                        raise ValueError(
                            f"Project has an external active path. Review its native migration: {value}"
                        )
                    relative = relative.relative_to(dst)
                path = storage.contained(dst, relative)
                if path in files:
                    continue
                if not path.is_file():
                    raise ValueError(f"Project input missing: {path}")
                source_input = storage.contained(src, relative)
                if source_input.is_file():
                    verify(source_input, path, scan.digest(source_input))
                else:
                    verify(source_input, path, scan.digest(path))
                    warnings.append(
                        f"Input available without an independent source hash: {path}"
                    )
            if mode == "Relocation Only":
                if (dst / "training").is_dir():
                    warnings.append(
                        f"Existing frozen jobs keep their own paths: {dst / 'training'}"
                    )
                checkpoint = dst / "virtual-reamp-job.json"
                if (
                    checkpoint.exists()
                    or (src / checkpoint.name).exists()
                    or metadata.get("user_metadata", {}).get("virtual_reamp")
                ):
                    from .virtual_project_migration import validate_project

                    validation = validate_project(dst, allow_metadata_edits=True)
                    if reconciliation:
                        if set(validation["metadata_edits"]) - {"capture_project.json"}:
                            raise ValueError("Other Virtual Reamp checkpoint files changed")
                        # Bind the checkpoint and archived model bytes to the plan.
                        job = json.loads(checkpoint.read_bytes())
                        dependencies = [checkpoint.name, *job["project_files"]]
                        dependencies += [
                            str(Path("virtual_models") / (stage["sha256"] + Path(stage["model"]).suffix))
                            for stage in job["config"]["stages"]
                        ]
                        for name in dict.fromkeys(dependencies):
                            if name == "capture_project.json":
                                continue
                            dep = storage.contained(dst, name)
                            original = storage.contained(src, name)
                            verify(original, dep, scan.digest(original))
            if reconciliation:
                reconciliations.append(reconciliation)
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
        tuple(warnings),
        tuple(reconciliations),
    )


def journal(library):
    return (
        storage.config_file().parent
        / "migrations"
        / hashlib.sha256(os.fsencode(library.catalog)).hexdigest()
    )


def apply(library, plan, *, confirmed=False, reconcile_confirmed=False, cancel=None, progress=None):
    if (
        not confirmed
        or (plan.reconciliations and not reconcile_confirmed)
        or plan.errors
        or not plan.changes
        or plan.catalogue != str(library.catalog)
    ):
        raise ValueError("A verified, explicitly confirmed plan is required")
    storage.guarded(library.catalog, library.profile.mounts)
    with storage.locked(library.catalog.with_suffix(".lock")):
        raw = library.read_bytes()
        if hashlib.sha256(raw).hexdigest() != plan.before:
            raise ValueError("Catalogue changed since preview")
        scan = Scan(cancel)
        verified = build(
            library, plan.mappings, plan.mode, cancel, progress, _scan=scan
        )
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
            warnings=plan.warnings,
            reconciliations=plan.reconciliations,
            verified_files=[dict(path=str(d), sha256=h) for _, d, h in plan.files],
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
            for i, (src, dst, digest) in enumerate(plan.files, 1):
                check(cancel)
                validate_destination(dst, plan.mappings, library)
                if not dst.exists() and plan.mode == "Copy & Relocate":
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    copy_verified(
                        src, dst, digest, scan, cancel, plan.mappings, library
                    )
                if scan.digest(dst) != digest:
                    raise ValueError(f"Destination failed verification: {dst}")
                if progress:
                    progress(i, len(plan.files))
            for _, dst, digest in plan.files:
                validate_destination(dst, plan.mappings, library)
                if scan.digest(dst) != digest:
                    raise ValueError(f"Destination changed: {dst}")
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


def publish_new(staged, destination):
    if os.name == "nt":
        os.rename(staged, destination)  # Windows refuses an existing target.
        return
    if sys.platform == "darwin":
        import ctypes

        libc = ctypes.CDLL(None, use_errno=True)
        rename = libc.renamex_np
        rename.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        if (
            rename(os.fsencode(staged), os.fsencode(destination), 0x4) == 0
        ):  # RENAME_EXCL
            return
        error = ctypes.get_errno()
        if error not in (errno.ENOTSUP, errno.EINVAL, errno.ENOSYS):
            raise OSError(error, os.strerror(error), destination)
    os.link(staged, destination)


def copy_verified(src, dst, digest, scan, cancel, pairs, library):
    fd, filename = tempfile.mkstemp(dir=dst.parent, prefix=".relocate-")
    staged = Path(filename)
    try:
        with os.fdopen(fd, "wb") as stream, src.open("rb") as incoming:
            while block := incoming.read(1024 * 1024):
                check(cancel)
                stream.write(block)
            stream.flush()
            os.fsync(stream.fileno())
        if scan.digest(staged) != digest:
            raise ValueError(f"Copy failed SHA-256: {src}")
        validate_destination(dst, pairs, library)
        publish_new(staged, dst)
    finally:
        staged.unlink(missing_ok=True)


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
    storage.guarded(library.catalog, library.profile.mounts)
    with storage.locked(library.catalog.with_suffix(".lock")):
        report = json.loads((folder / "report.json").read_bytes())
        raw = (folder / "before.json").read_bytes()
        current = library.read_bytes()
        if (
            hashlib.sha256(raw).hexdigest() != report["before"]
            or hashlib.sha256(current).hexdigest() != report["after"]
        ):
            raise ValueError("Backup or current catalogue changed. Restore refused.")
        library.decode(raw)
        storage.atomic_bytes(folder / "before-restore.json", current)
        storage.atomic_bytes(library.catalog, raw)
        report["restored_at"] = datetime.now(timezone.utc).isoformat()
        report["status"] = "restored"
        storage.atomic_bytes(
            folder / "report.json", json.dumps(report, indent=2).encode()
        )
