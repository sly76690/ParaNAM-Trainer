"""Local storage profiles and portable catalogue locations (no Qt dependency)."""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from contextlib import contextmanager
from dataclasses import dataclass, field

FOLDERS = dict(
    projects="Projects",
    library="CaptureLibrary",
    originals="Captures",
    models="Models",
    datasets="Datasets",
    exports="Exports",
    archives="Archives",
    previews="VirtualPreviews",
    temporary="Temp",
)


def config_file():
    if override := os.environ.get("PARANAM_STORAGE_CONFIG"):
        return Path(override)
    if sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(
            os.environ.get("APPDATA")
            or os.environ.get("XDG_CONFIG_HOME")
            or Path.home() / ".config"
        )
    return base / "ParaNAM Trainer SLY" / "storage.json"


def default_root():
    return (
        Path(
            os.environ.get("PARANAM_SLY_DATA_ROOT")
            or Path.home() / "Documents/ParaNAM Trainer SLY"
        )
        .expanduser()
        .absolute()
    )


def guarded(path, mounts=()):
    path = Path(path).expanduser().absolute()
    anchors = [Path(m) for m in mounts]
    if (
        sys.platform == "darwin"
        and path.parts[:2] == ("/", "Volumes")
        and len(path.parts) >= 3
    ):
        anchors.append(Path(*path.parts[:3]))
    for anchor in anchors:
        if path.is_relative_to(anchor) and not anchor.is_mount():
            raise OSError(f"Storage is offline: {anchor}")
    return path


def contained(root, relative):
    root, rel = Path(root).resolve(), Path(relative)
    path = (root / rel).resolve()
    if rel.is_absolute() or ".." in rel.parts or not path.is_relative_to(root):
        raise ValueError(f"Path outside storage root: {relative}")
    return path


def atomic_bytes(path, content):
    fd, temp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        if os.name != "nt":
            from nam.capture.project import _sync_directory

            _sync_directory(path.parent)
    finally:
        Path(temp).unlink(missing_ok=True)


@contextmanager
def locked(path):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        yield
    finally:
        path.unlink()


@dataclass
class Profile:
    name: str = "Local Workstation"
    kind: str = "Local"
    root: str = ""
    paths: dict = field(default_factory=dict)
    mounts: list = field(default_factory=list)
    alternatives: dict = field(default_factory=dict)
    network_url: str = ""
    auto_reconnect: bool = False
    reconnect_timeout: int = 60

    def configured_path(self, role):
        base = Path(self.root) if self.root else default_root()
        return (
            base
            if role == "root"
            else Path(self.paths.get(role) or base / FOLDERS[role])
        )

    def path(self, role):
        return guarded(self.configured_path(role), self.mounts)

    def portable(self, path):
        for role in ("projects", "originals", "library", "root"):
            try:
                base = self.path(role)
            except OSError:
                continue
            if path.is_relative_to(base):
                return [role, str(path.relative_to(base))]
        return None

    def status(self, role):
        try:
            path = self.path(role)
            if not path.is_dir():
                return "Directory missing"
            return f"{'readable' if os.access(path, os.R_OK) else 'unreadable'}, {'writable' if os.access(path, os.W_OK) else 'read-only'}, {shutil.disk_usage(path).free // (1024**3)} GiB free"
        except OSError as error:
            return str(error)


def profiles():
    try:
        data = json.loads(config_file().read_bytes())
    except FileNotFoundError:
        default = Profile()
        return default.name, {default.name: default}
    if data["version"] != 1:
        raise ValueError("Unsupported storage configuration")
    items = {name: Profile(**item) for name, item in data["profiles"].items()}
    if data["active"] not in items:
        raise ValueError("Missing active storage profile")
    return data["active"], items


def active():
    name, items = profiles()
    return items[name]


def save(profile):
    if not profile.name.strip():
        raise ValueError("Enter a profile name")
    roots = [
        profile.root,
        *profile.paths.values(),
        *(v for values in profile.alternatives.values() for v in values),
    ]
    for value in filter(None, roots):
        path = Path(value)
        if (
            not path.is_absolute()
            or ".." in path.parts
            or not guarded(path, profile.mounts).is_dir()
        ):
            raise ValueError(f"Choose an existing absolute directory: {path}")
        anchor = next((p for p in (path, *path.parents) if p.is_mount()), None)
        if anchor and anchor != Path(path.anchor) and str(anchor) not in profile.mounts:
            profile.mounts.append(str(anchor))
    file = config_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    with locked(file.with_suffix(".lock")):
        _, items = profiles()
        items[profile.name] = profile
        atomic_bytes(
            file,
            json.dumps(
                dict(
                    version=1,
                    active=profile.name,
                    profiles={k: vars(v) for k, v in items.items()},
                ),
                indent=2,
            ).encode(),
        )
