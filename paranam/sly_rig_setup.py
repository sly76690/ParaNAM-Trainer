"""Reusable capture setups, independent of capture projects."""

from copy import deepcopy
from uuid import uuid4

from .rig_context import canonical_json, utc_now
from .rig_context_registry import payload_hash
from .hardware_registry import validate_profile


CALIBRATION_FIELDS = (
    "sample_rate",
    "capture_level_dbfs",
    "input_level_dbu",
    "output_level_dbu",
    "alignment_lead_samples",
    "alignment_reference",
    "output_gain",
)


def hardware_reference(profile):

    profile = validate_profile(deepcopy(profile))

    return {
        "profile_id": profile["profile_id"],
        "revision": profile["revision"],
        "sha256": payload_hash(profile),
    }


def create_setup(
    name,
    profile,
    *,
    serial="",
    mode="",
    signal_chain=None,
    calibration=None,
):

    reference = hardware_reference(profile)

    setup = {
        "schema_version": 1,
        "setup_id": uuid4().hex,
        "revision": 1,
        "created_at": utc_now(),
        "name": name.strip(),
        "equipment": reference,
        "device": {
            "make": profile["manufacturer"],
            "model": profile["model"],
            "firmware": profile["firmware"],
            "serial": serial.strip(),
            "mode": mode.strip(),
        },
        "signal_chain": deepcopy(signal_chain or []),
        "calibration": {
            **dict.fromkeys(CALIBRATION_FIELDS),
            **deepcopy(calibration or {}),
        },
    }

    return validate_setup(setup)


def validate_setup(setup):

    import re

    if setup.get("schema_version") != 1:
        raise ValueError("Unsupported rig setup schema")

    if not re.fullmatch(
        r"[0-9a-f]{32}", setup.get("setup_id", "")
    ):
        raise ValueError("Invalid rig setup identity")

    revision = setup.get("revision")

    if type(revision) is not int or revision < 1:
        raise ValueError("Invalid rig setup revision")

    if not setup["name"].strip():
        raise ValueError("Rig name is required")

    reference = setup["equipment"]

    if not re.fullmatch(
        r"[a-z0-9][a-z0-9-]{0,100}",
        reference["profile_id"],
    ):
        raise ValueError("Invalid hardware profile reference")

    if (
        type(reference["revision"]) is not int
        or reference["revision"] < 1
    ):
        raise ValueError("Invalid hardware revision")

    if not re.fullmatch(
        r"[0-9a-f]{64}",
        reference["sha256"],
    ):
        raise ValueError("Invalid hardware fingerprint")

    for field in ("make", "model", "firmware", "serial", "mode"):

        if not isinstance(setup["device"][field], str):
            raise ValueError(f"Invalid device field: {field}")

    for field in ("make", "model", "firmware"):

        if not setup["device"][field].strip():
            raise ValueError(f"Missing device field: {field}")

    if not isinstance(setup["signal_chain"], list):
        raise ValueError("Signal chain must be ordered")

    for stage in setup["signal_chain"]:

        if not isinstance(stage, str) or not stage.strip():
            raise ValueError("Empty signal chain stage")

    if not isinstance(setup["calibration"], dict):
        raise ValueError("Invalid calibration")

    canonical_json(setup)

    return setup


def revise_setup(setup, **changes):

    result = deepcopy(validate_setup(setup))

    forbidden = {
        "schema_version",
        "setup_id",
        "revision",
        "created_at",
    }

    if forbidden & changes.keys():
        raise ValueError("Managed revision fields")

    result.update(deepcopy(changes))
    result["revision"] += 1
    result["created_at"] = utc_now()

    return validate_setup(result)


def resolve_equipment(setup, store):

    validate_setup(setup)

    reference = setup["equipment"]

    profile = store.load(
        reference["profile_id"],
        reference["revision"],
    )

    if hardware_reference(profile) != reference:
        raise ValueError("Hardware profile integrity failure")

    device = setup["device"]

    for field, key in (
        ("make", "manufacturer"),
        ("model", "model"),
        ("firmware", "firmware"),
    ):

        if device[field] != profile[key]:
            raise ValueError(
                f"Hardware identity mismatch: {field}"
            )

    return profile


def documentation_gaps(setup):

    validate_setup(setup)

    gaps = []

    for field in ("serial", "mode"):

        if not setup["device"][field].strip():
            gaps.append(f"Missing device {field}")

    if not setup["signal_chain"]:
        gaps.append("Signal chain not documented")

    for field in CALIBRATION_FIELDS:

        if setup["calibration"].get(field) is None:
            gaps.append(f"Unknown calibration: {field}")

    return gaps
