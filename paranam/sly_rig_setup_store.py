"""Persistent append-only registry for reusable rig setups."""

import json
import re

from copy import deepcopy

from . import storage
from .hardware_profile_store import HardwareProfileStore
from .rig_context_registry import payload_hash
from .sly_rig_setup import validate_setup, resolve_equipment


class RigSetupStore:

    def __init__(self, root=None):

        self.hardware_store = HardwareProfileStore(root)

        self.storage_profile = (
            self.hardware_store.storage_profile
        )

        self.root = (
            self.storage_profile.configured_path("library")
            / "RigSetups"
        )

    def directory(self, identity):

        if not isinstance(identity, str) or not re.fullmatch(
            r"[0-9a-f]{32}", identity
        ):
            raise ValueError("Invalid rig setup identity")

        root = storage.guarded(
            self.root,
            self.storage_profile.mounts,
        )

        return storage.contained(root, identity)

    def path(self, identity, revision):

        if (
            type(revision) is not int
            or not 1 <= revision <= 999999
        ):
            raise ValueError("Invalid rig setup revision")

        return storage.contained(
            self.directory(identity),
            f"{revision:06d}.json",
        )

    def load(self, identity, revision):

        envelope = json.loads(
            self.path(identity, revision).read_text(
                encoding="utf-8"
            )
        )

        if envelope.get("registry_version") != 1:
            raise ValueError("Unsupported rig registry schema")

        setup = envelope["setup"]

        if payload_hash(setup) != envelope.get("sha256"):
            raise ValueError("Rig setup integrity failure")

        validate_setup(setup)

        if (
            setup["setup_id"] != identity
            or setup["revision"] != revision
        ):
            raise ValueError("Rig setup identity mismatch")

        resolve_equipment(setup, self.hardware_store)

        if setup.get("structured_signal_chain") is not None:

            from .sly_rig_setup import resolve_structured_chain
            from .sly_hardware_inventory_store import HardwareInventoryStore

            inventory = HardwareInventoryStore(
                hardware_store=self.hardware_store
            )

            resolve_structured_chain(setup, inventory)

        if setup.get("studio_ref") is not None:

            from .sly_studio_store import StudioStore
            from .sly_rig_studio_binding import resolve_rig_studio
            from .sly_hardware_inventory_store import HardwareInventoryStore

            studio_store = StudioStore(
                inventory=HardwareInventoryStore(
                    hardware_store=self.hardware_store
                )
            )

            resolve_rig_studio(setup, studio_store)



        return setup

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
            raise ValueError("Incomplete rig setup history")

        for revision in revisions:
            self.load(identity, revision)

        return revisions

    def latest(self, identity):

        revisions = self.revisions(identity)

        if not revisions:
            return None

        return self.load(identity, revisions[-1])

    def register(self, setup):

        setup = validate_setup(deepcopy(setup))

        resolve_equipment(setup, self.hardware_store)

        if setup.get("structured_signal_chain") is not None:

            from .sly_rig_setup import resolve_structured_chain
            from .sly_hardware_inventory_store import HardwareInventoryStore

            inventory = HardwareInventoryStore(
                hardware_store=self.hardware_store
            )

            resolve_structured_chain(setup, inventory)

        if setup.get("studio_ref") is not None:

            from .sly_studio_store import StudioStore
            from .sly_rig_studio_binding import resolve_rig_studio
            from .sly_hardware_inventory_store import HardwareInventoryStore

            studio_store = StudioStore(
                inventory=HardwareInventoryStore(
                    hardware_store=self.hardware_store
                )
            )

            resolve_rig_studio(setup, studio_store)



        identity = setup["setup_id"]
        revision = setup["revision"]

        directory = self.directory(identity)
        path = self.path(identity, revision)

        storage.guarded(
            directory,
            self.storage_profile.mounts,
        ).mkdir(parents=True, exist_ok=True)

        with storage.locked(directory / ".registry.lock"):

            revisions = self.revisions(identity)

            if path.exists():

                if self.load(identity, revision) != setup:
                    raise ValueError(
                        "Existing rig setup cannot be overwritten"
                    )

                return path

            if revision != len(revisions) + 1:
                raise ValueError("Non-sequential rig revision")

            envelope = {
                "registry_version": 1,
                "setup": setup,
                "sha256": payload_hash(setup),
            }

            content = json.dumps(
                envelope,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            ).encode("utf-8")

            storage.guarded(
                path,
                self.storage_profile.mounts,
            )

            storage.atomic_bytes(path, content)

            return path

    def list_setups(self):

        root = storage.guarded(
            self.root,
            self.storage_profile.mounts,
        )

        setups = []
        errors = []

        if not root.exists():
            return setups, errors

        for directory in sorted(root.iterdir()):

            if not directory.is_dir():
                continue

            try:

                setup = self.latest(directory.name)

                if setup is not None:
                    setups.append(setup)

            except (OSError, ValueError, KeyError, TypeError) as error:

                errors.append(
                    f"{directory.name}: {error}"
                )

        return setups, errors
