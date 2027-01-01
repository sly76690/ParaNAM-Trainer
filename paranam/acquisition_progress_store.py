"""Atomic persistence for acquisition progress snapshots."""

from copy import deepcopy
from pathlib import Path

import json
import os
import tempfile

from . import storage

from .acquisition_session_store import (
    canonical_bytes,
    fingerprint,
)

from .acquisition_progress import (
    initialize_progress,
    validate_session_binding,
    transition,
)


class AcquisitionProgressStore:

    def __init__(self, session_store):

        self.sessions = session_store

    def path(self, identity):

        session_path = self.sessions.path(identity)

        return storage.contained(
            session_path.parent,
            identity + ".progress",
        )

    def _read(self, identity, session):

        path = self.path(identity)

        envelope = json.loads(path.read_bytes())
        payload = envelope["payload"]

        if fingerprint(payload) != envelope["sha256"]:

            raise ValueError(
                "Progress integrity verification failed"
            )

        revision = payload["revision"]

        if (
            isinstance(revision, bool)
            or not isinstance(revision, int)
            or revision < 0
        ):

            raise ValueError("Invalid progress revision")

        validate_session_binding(
            session, payload["progress"]
        )

        return deepcopy(payload)

    def _write(self, identity, payload):

        path = self.path(identity)

        envelope = {
            "payload": payload,
            "sha256": fingerprint(payload),
        }

        temporary = None

        try:

            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=path.parent,
                prefix=".progress-",
                suffix=".tmp",
                delete=False,
            ) as handle:

                temporary = Path(handle.name)

                handle.write(
                    canonical_bytes(envelope)
                )

                handle.flush()
                os.fsync(handle.fileno())

            self.path(identity)

            os.replace(temporary, path)

        finally:

            if temporary is not None:

                temporary.unlink(missing_ok=True)

    def initialize(self, identity):

        path = self.path(identity)
        session = self.sessions.load(identity)

        with storage.locked(
            path.parent / ".sessions.lock"
        ):

            if path.exists():

                return self._read(identity, session)

            payload = {
                "revision": 0,
                "progress": initialize_progress(session),
            }

            self._write(identity, payload)

            return deepcopy(payload)

    def load(self, identity):

        session = self.sessions.load(identity)

        return self._read(identity, session)

    def advance(
        self,
        identity,
        acquisition_id,
        state,
        *,
        expected_revision,
        note=None,
        receipt=None,
    ):

        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 0
        ):

            raise ValueError(
                "Invalid expected revision"
            )

        path = self.path(identity)

        with storage.locked(
            path.parent / ".sessions.lock"
        ):

            session = self.sessions.load(identity)

            current = self._read(
                identity, session
            )

            if current["revision"] != expected_revision:

                raise ValueError(
                    "Progress revision conflict; reload session"
                )

            updated = transition(
                current["progress"],
                acquisition_id,
                state,
                note=note,
                receipt=receipt,
            )

            validate_session_binding(
                session, updated
            )

            payload = {
                "revision": current["revision"] + 1,
                "progress": updated,
            }

            self._write(identity, payload)

            return deepcopy(payload)
