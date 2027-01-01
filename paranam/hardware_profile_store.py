"""Persistent, append-only hardware parameter profiles."""

import json
import re
from copy import deepcopy
from pathlib import Path

from . import storage
from .hardware_registry import validate_profile
from .rig_context_registry import payload_hash


class HardwareProfileStore:

    def __init__(self, root=None):

        self.storage_profile = (
            storage.active()
            if root is None
            else storage.Profile(
                root=str(Path(root).resolve())
            )
        )

        self.root = (
            self.storage_profile.configured_path("library")
            / "HardwareProfiles"
        )

    def directory(self, identity):

        if not isinstance(identity, str) or not re.fullmatch(
            r"[a-z0-9][a-z0-9-]{0,100}", identity
        ):
            raise ValueError("Invalid hardware profile identity")

        root = storage.guarded(
            self.root, self.storage_profile.mounts
        )

        return storage.contained(root, identity)

    def path(self, identity, revision):

        if (
            type(revision) is not int
            or not 1 <= revision <= 999999
        ):
            raise ValueError("Invalid hardware profile revision")

        return storage.contained(
            self.directory(identity),
            f"{revision:06d}.json",
        )

    def load(self, identity, revision):

        path = self.path(identity, revision)

        envelope = json.loads(
            path.read_text(encoding="utf-8")
        )

        if envelope.get("registry_version") != 1:
            raise ValueError("Unsupported profile registry version")

        profile = envelope["profile"]

        if payload_hash(profile) != envelope.get("sha256"):
            raise ValueError("Hardware profile integrity failure")

        if (
            profile["profile_id"] != identity
            or profile["revision"] != revision
        ):
            raise ValueError("Hardware profile identity mismatch")

        return validate_profile(profile)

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
            raise ValueError("Incomplete hardware profile history")

        for revision in revisions:
            self.load(identity, revision)

        return revisions

    def latest(self, identity):

        revisions = self.revisions(identity)

        if not revisions:
            return None

        return self.load(identity, revisions[-1])

    def register(self, profile):

        profile = validate_profile(deepcopy(profile))

        identity = profile["profile_id"]
        revision = profile["revision"]

        path = self.path(identity, revision)

        directory = self.directory(identity)

        storage.guarded(
            directory,
            self.storage_profile.mounts,
        ).mkdir(parents=True, exist_ok=True)

        with storage.locked(directory / ".registry.lock"):

            revisions = self.revisions(identity)

            if path.exists():

                if self.load(identity, revision) != profile:
                    raise ValueError(
                        "Existing hardware profile cannot be overwritten"
                    )

                return path

            if revision != len(revisions) + 1:
                raise ValueError("Non-sequential profile revision")

            if revisions:

                previous = self.load(identity, revisions[-1])

                for field in ("manufacturer", "model", "firmware"):

                    if previous[field] != profile[field]:
                        raise ValueError(
                            "Hardware identity cannot change within a profile"
                        )

            envelope = {
                "registry_version": 1,
                "profile": profile,
                "sha256": payload_hash(profile),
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
