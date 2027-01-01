"""Persistent, append-only registry of versioned rig contexts."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile

from pathlib import Path

from . import storage
from .rig_context import RigContext, canonical_json


REGISTRY_VERSION = 1


def payload_hash(payload):
    return hashlib.sha256(
        canonical_json(payload).encode("utf-8")
    ).hexdigest()


class RigContextRegistry:

    def __init__(self, root=None):

        self.profile = (
            storage.active()
            if root is None
            else storage.Profile(
                root=str(Path(root).resolve())
            )
        )

        self.root = (
            self.profile.configured_path("library")
            / "RigContexts"
        )

    def _path(self, identity):

        if not isinstance(identity, str) or not re.fullmatch(
            r"[0-9a-f]{32}", identity
        ):
            raise ValueError("Invalid rig context identity")

        root = storage.guarded(
            self.root, self.profile.mounts
        )

        return storage.contained(
            root, identity + ".json"
        )

    def initialize(self):

        storage.guarded(
            self.root, self.profile.mounts
        ).mkdir(parents=True, exist_ok=True)

    def load(self, identity):

        path = self._path(identity)

        data = json.loads(path.read_text(encoding="utf-8"))

        if data.get("registry_version") != REGISTRY_VERSION:
            raise ValueError("Unsupported registry schema")

        payload = data["context"]

        if payload_hash(payload) != data.get("sha256"):
            raise ValueError("Rig context integrity failure")

        context = RigContext.from_dict(payload)

        if context.context_id != identity:
            raise ValueError("Rig context identity mismatch")

        return context

    def history(self, identity):

        result = []
        visited = set()

        while identity is not None:

            if identity in visited:
                raise ValueError("Circular rig context lineage")

            visited.add(identity)

            context = self.load(identity)
            result.append(context)
            identity = context.parent_id

        return list(reversed(result))

    def register(self, context):

        context = RigContext.from_dict(
            context.to_dict()
        )

        path = self._path(context.context_id)

        self.initialize()

        with storage.locked(self.root / ".registry.lock"):

            if path.exists():

                existing = self.load(context.context_id)

                if existing.to_dict() != context.to_dict():
                    raise ValueError(
                        "Existing rig context cannot be overwritten"
                    )

                self.history(context.context_id)
                return path

            if context.parent_id is not None:

                ancestors = self.history(context.parent_id)

                if context.context_id in {
                    item.context_id for item in ancestors
                }:
                    raise ValueError("Circular rig context lineage")

            payload = context.to_dict()

            envelope = {
                "registry_version": REGISTRY_VERSION,
                "sha256": payload_hash(payload),
                "context": payload,
            }

            fd, filename = tempfile.mkstemp(
                prefix=".rig-",
                suffix=".tmp",
                dir=path.parent,
            )

            try:

                with os.fdopen(fd, "w", encoding="utf-8") as stream:

                    json.dump(
                        envelope,
                        stream,
                        indent=2,
                        ensure_ascii=False,
                        allow_nan=False,
                    )

                    stream.flush()
                    os.fsync(stream.fileno())

                storage.guarded(
                    path, self.profile.mounts
                )

                if path.exists():
                    raise FileExistsError(path)

                os.replace(filename, path)

            finally:

                Path(filename).unlink(missing_ok=True)

        return path

    def list_contexts(self):

        root = storage.guarded(
            self.root, self.profile.mounts
        )

        if not root.exists():
            return []

        contexts = [
            self.load(path.stem)
            for path in sorted(root.glob("*.json"))
        ]

        return sorted(
            contexts,
            key=lambda item: (
                item.created_at,
                item.context_id,
            )
        )

    def find(self, fingerprint):

        return [
            context
            for context in self.list_contexts()
            if context.fingerprint() == fingerprint
        ]
