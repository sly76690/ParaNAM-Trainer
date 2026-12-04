"""Generic, versioned rig contexts for SLY Trainer."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4
import hashlib
import json
import math
import copy


SCHEMA_VERSION = 1


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def canonical_json(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


@dataclass
class RigContext:

    name: str
    hardware: list = field(default_factory=list)
    fixed_settings: dict = field(default_factory=dict)
    variable_settings: list = field(default_factory=list)
    unknown_settings: list = field(default_factory=list)
    signal_chain: list = field(default_factory=list)
    calibration: dict = field(default_factory=dict)
    evidence: list = field(default_factory=list)

    verification: str = "unverified"
    context_id: str = field(
        default_factory=lambda: uuid4().hex
    )
    parent_id: str | None = None
    created_at: str = field(default_factory=utc_now)

    def validate(self):

        if not self.name.strip():
            raise ValueError("Rig context requires a name")

        fixed = set(self.fixed_settings)
        variable = set(self.variable_settings)
        unknown = set(self.unknown_settings)

        if len(variable) != len(self.variable_settings):
            raise ValueError("Duplicate variable controls")

        if len(unknown) != len(self.unknown_settings):
            raise ValueError("Duplicate unknown controls")

        if (
            fixed & variable
            or fixed & unknown
            or variable & unknown
        ):
            raise ValueError(
                "Control classifications must not overlap"
            )

        for name, value in self.fixed_settings.items():

            if not isinstance(name, str) or not name.strip():
                raise ValueError("Invalid control name")

            if value is None:
                raise ValueError(
                    f"{name}: use unknown_settings instead"
                )

            if not isinstance(value, (str, int, float, bool)):
                raise ValueError(f"{name}: invalid value")

            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError(f"{name}: non-finite value")

        if self.verification not in (
            "unverified", "documented", "verified"
        ):
            raise ValueError("Unknown verification state")

        if self.verification != "unverified" and not self.evidence:
            raise ValueError(
                "Documented or verified contexts require evidence"
            )

        canonical_json(self.to_dict())

        return self

    def to_dict(self):

        return copy.deepcopy({
            "schema_version": SCHEMA_VERSION,
            "context_id": self.context_id,
            "parent_id": self.parent_id,
            "created_at": self.created_at,
            "name": self.name,
            "hardware": self.hardware,
            "fixed_settings": self.fixed_settings,
            "variable_settings": self.variable_settings,
            "unknown_settings": self.unknown_settings,
            "signal_chain": self.signal_chain,
            "calibration": self.calibration,
            "verification": self.verification,
            "evidence": self.evidence,
        })

    @classmethod
    def from_dict(cls, data):

        payload = copy.deepcopy(data)

        if payload.pop("schema_version", None) != SCHEMA_VERSION:
            raise ValueError("Unsupported rig context schema")

        return cls(**payload).validate()

    def fingerprint(self):

        data = self.to_dict()

        for field_name in (
            "context_id",
            "parent_id",
            "created_at",
            "name",
            "evidence",
            "verification",
        ):
            data.pop(field_name)

        return hashlib.sha256(
            canonical_json(data).encode("utf-8")
        ).hexdigest()

    def revise(self, **changes):

        data = self.to_dict()

        forbidden = {
            "schema_version", "context_id",
            "parent_id", "created_at",
        }

        if forbidden & set(changes):
            raise ValueError(
                "Revision identifiers are managed automatically"
            )

        data.update(copy.deepcopy(changes))
        data["parent_id"] = self.context_id
        data["context_id"] = uuid4().hex
        data["created_at"] = utc_now()

        # A new revision must be independently reviewed.
        data["verification"] = "unverified"
        data["evidence"] = []

        return RigContext.from_dict(data)

    def promote(self, parameter):

        if parameter not in self.fixed_settings:
            raise ValueError(
                "Only documented fixed controls can be promoted"
            )

        fixed = copy.deepcopy(self.fixed_settings)
        fixed.pop(parameter)

        return self.revise(
            fixed_settings=fixed,
            variable_settings=[
                *self.variable_settings,
                parameter,
            ],
        )
