"""SLY — persistent, revisioned studio registry."""

import hashlib
import json
import re

from . import storage

from .sly_hardware_inventory_store import HardwareInventoryStore

from .sly_studio import (
    validate_studio,
    resolve_studio_device,
)


def canonical_bytes(value):

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def studio_digest(studio):

    validate_studio(studio)

    return hashlib.sha256(
        canonical_bytes(studio)
    ).hexdigest()


class StudioStore:

    def __init__(self, root=None, *, inventory=None):

        if root is not None and inventory is not None:
            raise ValueError("Select root or inventory, not both")

        self.inventory = (
            inventory
            if inventory is not None
            else HardwareInventoryStore(root=root)
        )

        self.storage_profile = self.inventory.storage_profile

        self.root = self.inventory.root.parent / "Studios"

    def guarded_root(self):

        return storage.guarded(
            self.root,
            self.storage_profile.mounts,
        )

    def directory(self, identity):

        if not isinstance(identity, str) or not re.fullmatch(
            r"[0-9a-f]{32}", identity
        ):
            raise ValueError("Invalid studio identifier")

        return storage.contained(
            self.guarded_root(),
            identity,
        )

    def path(self, identity, revision):

        if type(revision) is not int or not 1 <= revision <= 999999:
            raise ValueError("Invalid studio revision")

        return storage.contained(
            self.directory(identity),
            f"{revision:06d}.json",
        )

    def load(self, identity, revision):

        path = storage.guarded(
            self.path(identity, revision),
            self.storage_profile.mounts,
        )

        document = json.loads(
            path.read_text(encoding="utf-8")
        )

        if not isinstance(document, dict):
            raise ValueError("Invalid studio envelope")

        if type(document.get("registry_version")) is not int:
            raise ValueError("Invalid studio registry version")

        if document["registry_version"] != 1:
            raise ValueError("Unsupported studio registry version")

        studio = document.get("studio")

        validate_studio(studio)

        if (
            studio["studio_id"] != identity
            or studio["revision"] != revision
        ):
            raise ValueError("Studio identity mismatch")

        if document.get("sha256") != studio_digest(studio):
            raise ValueError("Studio digest mismatch")

        resolve_studio_device(
            studio,
            self.inventory,
        )

        return studio

    def revisions(self, identity):

        directory = self.directory(identity)

        if not directory.exists():
            return []

        revisions = sorted(
            int(path.stem)
            for path in directory.iterdir()
            if path.is_file()
            and re.fullmatch(
                r"[0-9]{6}\.json",
                path.name,
            )
        )

        if revisions != list(range(1, len(revisions) + 1)):
            raise ValueError("Incomplete studio revision history")

        for revision in revisions:
            self.load(identity, revision)

        return revisions

    def latest(self, identity):

        revisions = self.revisions(identity)

        if not revisions:
            return None

        return self.load(identity, revisions[-1])

    def register(self, studio):

        validate_studio(studio)

        resolve_studio_device(
            studio,
            self.inventory,
        )

        identity = studio["studio_id"]
        revision = studio["revision"]

        directory = self.directory(identity)
        path = self.path(identity, revision)

        storage.guarded(
            directory,
            self.storage_profile.mounts,
        )

        directory.mkdir(parents=True, exist_ok=True)

        lock = storage.contained(
            directory,
            ".studio.lock",
        )

        with storage.locked(lock):

            revisions = self.revisions(identity)

            if revision in revisions:

                existing = self.load(identity, revision)

                if existing == studio:
                    return existing

                raise ValueError("Studio revision already exists")

            expected = revisions[-1] + 1 if revisions else 1

            if revision != expected:
                raise ValueError("Non-sequential studio revision")

            envelope = {
                "registry_version": 1,
                "studio": studio,
                "sha256": studio_digest(studio),
            }

            storage.guarded(
                path,
                self.storage_profile.mounts,
            )

            storage.atomic_bytes(
                path,
                canonical_bytes(envelope),
            )

            return self.load(identity, revision)

    def list_studios(self):

        root = self.guarded_root()

        studios = []
        errors = []

        if not root.exists():
            return studios, errors

        for directory in sorted(root.iterdir()):

            if not directory.is_dir():
                continue

            try:

                studio = self.latest(directory.name)

                if studio is not None:
                    studios.append(studio)

            except (
                OSError, ValueError, KeyError, TypeError
            ) as error:

                errors.append(
                    f"{directory.name}: {error}"
                )

        return studios, errors
