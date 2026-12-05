"""Persistent, integrity-checked acquisition session plans."""

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import json
import os
import re
import tempfile

from . import storage


SCHEMA_VERSION = 1


def canonical_bytes(payload):

    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def fingerprint(payload):

    return sha256(
        canonical_bytes(payload)
    ).hexdigest()


class AcquisitionSessionStore:

    def __init__(self, root=None, mounts=()):

        if root is None:

            profile = storage.active()

            root = (
                profile.configured_path("library")
                / "AcquisitionSessions"
            )

            mounts = profile.mounts

        self.root = Path(root).expanduser().absolute()
        self.mounts = tuple(mounts)

    @classmethod
    def from_profile(cls, profile):

        return cls(
            profile.configured_path("library")
            / "AcquisitionSessions",
            mounts=profile.mounts,
        )

    def path(self, identity):

        if not isinstance(identity, str) or not re.fullmatch(
            r"[0-9a-f]{32}", identity
        ):
            raise ValueError("Invalid session identity")

        root = storage.guarded(
            self.root, self.mounts
        )

        return storage.contained(
            root, identity + ".json"
        )

    def create(
        self,
        *,
        source_project,
        source_fingerprint,
        target_context,
        target_project,
        plan,
        weights=None,
    ):

        if not re.fullmatch(
            r"[0-9a-f]{64}",
            source_fingerprint,
        ):
            raise ValueError(
                "Invalid source project fingerprint"
            )

        target_context.validate()

        identity = uuid4().hex

        payload = {
            "schema_version": SCHEMA_VERSION,
            "session_id": identity,
            "created_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "source_project": str(source_project),
            "source_fingerprint": source_fingerprint,
            "target_context": target_context.to_dict(),
            "target_project": target_project.model_dump(
                mode="json"
            ),
            "plan": plan.to_dict(),
            "weights": deepcopy(weights or {}),
            "status": "planned",
        }

        path = self.path(identity)

        path.parent.mkdir(
            parents=True, exist_ok=True
        )

        envelope = {
            "payload": payload,
            "sha256": fingerprint(payload),
        }

        temporary = None

        try:

            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=path.parent,
                prefix=".session-",
                suffix=".tmp",
                delete=False,
            ) as handle:

                temporary = Path(handle.name)

                handle.write(
                    canonical_bytes(envelope)
                )

                handle.flush()
                os.fsync(handle.fileno())

            with storage.locked(
                path.parent / ".sessions.lock"
            ):

                self.path(identity)

                if path.exists():
                    raise ValueError(
                        "Session already exists"
                    )

                os.replace(temporary, path)

        finally:

            if temporary is not None:
                temporary.unlink(missing_ok=True)

        return identity

    def load(self, identity):

        path = self.path(identity)

        envelope = json.loads(
            path.read_bytes()
        )

        payload = envelope["payload"]

        if fingerprint(payload) != envelope["sha256"]:

            raise ValueError(
                "Session integrity verification failed"
            )

        if payload["schema_version"] != SCHEMA_VERSION:

            raise ValueError(
                "Unsupported session schema"
            )

        if payload["session_id"] != identity:

            raise ValueError(
                "Session identity mismatch"
            )

        return deepcopy(payload)

    def list_sessions(self):

        root = storage.guarded(
            self.root, self.mounts
        )

        if not root.exists():
            return []

        sessions = [
            self.load(path.stem)
            for path in root.glob("*.json")
        ]

        return sorted(
            sessions,
            key=lambda row: (
                row["created_at"],
                row["session_id"],
            ),
        )
