"""SLY — workstation-specific default studio selection."""

import json

from .sly_studio_store import studio_digest
from .sly_studio import validate_studio


SETTINGS_KEY = "sly/default_studio"


class DefaultStudioManager:

    def __init__(self, settings, store):

        self.settings = settings
        self.store = store

    def select(self, studio):

        validate_studio(studio)

        persisted = self.store.load(
            studio["studio_id"],
            studio["revision"],
        )

        if persisted != studio:
            raise ValueError("Studio differs from stored revision")

        reference = {
            "studio_id": studio["studio_id"],
            "revision": studio["revision"],
            "sha256": studio_digest(studio),
        }

        self.settings.setValue(
            SETTINGS_KEY,
            json.dumps(reference),
        )

        self.settings.sync()

        if self.settings.status().value != 0:
            raise OSError("Unable to save default studio preference")

        return reference

    def reference(self):

        raw = self.settings.value(SETTINGS_KEY, "")

        if not raw:
            return None

        reference = json.loads(raw)

        if not isinstance(reference, dict):
            raise ValueError("Invalid default studio reference")

        return reference

    def resolve(self):

        reference = self.reference()

        if reference is None:
            return None

        studio = self.store.load(
            reference["studio_id"],
            reference["revision"],
        )

        if studio_digest(studio) != reference["sha256"]:
            raise ValueError("Default studio digest mismatch")

        return studio

    def clear(self):

        self.settings.remove(SETTINGS_KEY)
        self.settings.sync()

        if self.settings.status().value != 0:
            raise OSError("Unable to clear default studio preference")
