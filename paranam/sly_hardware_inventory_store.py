"""SLY — persistent physical equipment inventory."""

import json
import re
from copy import deepcopy

from . import storage
from .hardware_profile_store import HardwareProfileStore
from .rig_context_registry import payload_hash
from .sly_hardware_inventory import validate_device


def validate_device_transition(previous, current):

    if current["device_id"] != previous["device_id"]:
        raise ValueError("Immutable device identity")

    if current["created_at"] != previous["created_at"]:
        raise ValueError("Immutable device creation date")

    if current["revision"] != previous["revision"] + 1:
        raise ValueError("Non-sequential device revision")

    old_history = previous.get("identity_corrections", [])
    new_history = current.get("identity_corrections", [])

    if not isinstance(old_history, list) or not isinstance(
        new_history, list
    ):
        raise ValueError("Invalid identity correction history")

    changed = any(
        current[field] != previous[field]
        for field in ("manufacturer", "model")
    )

    if new_history == old_history:

        if changed:
            raise ValueError(
                "Immutable device identity: correction required"
            )

        return

    if (
        len(new_history) != len(old_history) + 1
        or new_history[:-1] != old_history
    ):
        raise ValueError("Invalid identity correction history")

    correction = new_history[-1]

    if not isinstance(correction, dict):
        raise ValueError("Invalid identity correction")

    fields = (
        "manufacturer", "model", "firmware", "profile_ref"
    )

    expected_previous = {
        key: previous[key] for key in fields
    }

    expected_corrected = {
        key: current[key] for key in fields
    }

    reason = correction.get("reason")

    if (
        correction.get("revision") != current["revision"]
        or correction.get("timestamp") != current["updated_at"]
        or not isinstance(reason, str)
        or not reason.strip()
        or correction.get("previous") != expected_previous
        or correction.get("corrected") != expected_corrected
        or expected_previous == expected_corrected
    ):
        raise ValueError("Invalid identity correction evidence")

    managed = {
        "revision", "updated_at", "identity_corrections",
        *fields,
    }

    for key in previous.keys() | current.keys():

        if key not in managed:
            if previous.get(key) != current.get(key):
                raise ValueError(
                    f"Unexpected change during identity correction: {key}"
                )


class HardwareInventoryStore:

    def __init__(self, root=None, *, hardware_store=None):

        if root is not None and hardware_store is not None:
            raise ValueError(
                "Specify root or hardware store, not both"
            )

        self.hardware_store = (
            hardware_store
            if hardware_store is not None
            else HardwareProfileStore(root)
        )
        self.storage_profile = self.hardware_store.storage_profile

        self.root = (
            self.storage_profile.configured_path("library")
            / "HardwareInventory"
        )

    def directory(self, identity):

        if not isinstance(identity, str) or not re.fullmatch(
            r"[0-9a-f]{32}", identity
        ):
            raise ValueError("Invalid device identity")

        root = storage.guarded(
            self.root, self.storage_profile.mounts
        )

        return storage.contained(root, identity)

    def path(self, identity, revision):

        if type(revision) is not int or not 1 <= revision <= 999999:
            raise ValueError("Invalid device revision")

        return storage.contained(
            self.directory(identity),
            f"{revision:06d}.json",
        )

    def resolve_profile(self, device):

        reference = device["profile_ref"]

        if reference is None:
            return None

        profile = self.hardware_store.load(
            reference["profile_id"],
            reference["revision"],
        )

        if payload_hash(profile) != reference["sha256"]:
            raise ValueError("Hardware profile integrity failure")

        for field in ("manufacturer", "model", "firmware"):
            if device[field] != profile[field]:
                raise ValueError(
                    f"Hardware profile mismatch: {field}"
                )

        return profile

    def load(self, identity, revision):

        envelope = json.loads(
            self.path(identity, revision).read_text(
                encoding="utf-8"
            )
        )

        if envelope.get("registry_version") != 1:
            raise ValueError("Unsupported inventory registry")

        device = envelope["device"]

        if payload_hash(device) != envelope.get("sha256"):
            raise ValueError("Device integrity failure")

        validate_device(device)

        if (
            device["device_id"] != identity
            or device["revision"] != revision
        ):
            raise ValueError("Device identity mismatch")

        self.resolve_profile(device)

        return device

    def revisions(self, identity):

        directory = self.directory(identity)

        if not directory.exists():
            return []

        revisions = sorted(
            int(path.stem)
            for path in directory.glob("*.json")
            if re.fullmatch(r"[0-9]{6}", path.stem)
        )

        if revisions != list(range(1, len(revisions) + 1)):
            raise ValueError("Incomplete device history")

        previous = None

        for revision in revisions:

            device = self.load(identity, revision)

            if previous is not None:
                validate_device_transition(previous, device)

            elif device.get("identity_corrections"):
                raise ValueError(
                    "Invalid initial identity correction history"
                )

            previous = device

        return revisions

    def latest(self, identity):

        revisions = self.revisions(identity)

        if not revisions:
            return None

        return self.load(identity, revisions[-1])

    def register(self, device):

        device = validate_device(deepcopy(device))
        self.resolve_profile(device)

        identity = device["device_id"]
        revision = device["revision"]

        directory = self.directory(identity)
        path = self.path(identity, revision)

        storage.guarded(
            directory, self.storage_profile.mounts
        ).mkdir(parents=True, exist_ok=True)

        with storage.locked(directory / ".registry.lock"):

            revisions = self.revisions(identity)

            if path.exists():

                if self.load(identity, revision) != device:
                    raise ValueError(
                        "Existing device cannot be overwritten"
                    )

                return path

            if revision != len(revisions) + 1:
                raise ValueError("Non-sequential device revision")

            if revisions:

                previous = self.load(identity, revisions[-1])

                validate_device_transition(previous, device)

            elif device.get("identity_corrections"):
                raise ValueError(
                    "Invalid initial identity correction history"
                )

            envelope = {
                "registry_version": 1,
                "device": device,
                "sha256": payload_hash(device),
            }

            content = json.dumps(
                envelope,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            ).encode("utf-8")

            storage.guarded(
                path, self.storage_profile.mounts
            )

            storage.atomic_bytes(path, content)

            return path

    def list_devices(self):

        root = storage.guarded(
            self.root, self.storage_profile.mounts
        )

        devices = []
        errors = []

        if not root.exists():
            return devices, errors

        for directory in sorted(root.iterdir()):

            if not directory.is_dir():
                continue

            try:

                device = self.latest(directory.name)

                if device is not None:
                    devices.append(device)

            except (OSError, ValueError, KeyError, TypeError) as error:

                errors.append(f"{directory.name}: {error}")

        return devices, errors
