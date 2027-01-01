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

    structured = setup.get("structured_signal_chain")

    if structured is not None:

        from .sly_signal_chain import validate_chain

        validate_chain(structured)

        targets = [
            stage for stage in structured["stages"]
            if stage["role"] == "target"
        ]

        if len(targets) != 1:
            raise ValueError(
                "A structured rig requires exactly one capture target"
            )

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

    structured = setup.get("structured_signal_chain")

    if structured is not None:

        from .sly_signal_chain import (
            documentation_gaps as chain_gaps,
        )

        gaps.extend(chain_gaps(structured))

    elif not setup["signal_chain"]:
        gaps.append("Signal chain not documented")

    for field in CALIBRATION_FIELDS:

        if setup["calibration"].get(field) is None:
            gaps.append(f"Unknown calibration: {field}")

    return gaps



def resolve_structured_chain(setup, inventory_store):

    """Resolve immutable physical equipment references."""

    from .sly_signal_chain import (
        resolve_chain,
        wiring_memo,
    )

    validate_setup(setup)

    chain = setup.get("structured_signal_chain")

    if chain is None:
        return None

    resolved = resolve_chain(chain, inventory_store)

    target = next(
        item for item in resolved
        if item["stage"]["role"] == "target"
    )["device"]

    if target.get("profile_ref") != setup["equipment"]:
        raise ValueError(
            "Capture target hardware profile mismatch"
        )

    for field, key in (
        ("make", "manufacturer"),
        ("model", "model"),
        ("firmware", "firmware"),
        ("serial", "serial"),
    ):

        if setup["device"][field] != target[key]:
            raise ValueError(
                f"Physical capture target mismatch: {field}"
            )

    memo = wiring_memo(chain, inventory_store)

    expected = [
        item["equipment"] for item in memo
    ]

    if setup["signal_chain"] != expected:
        raise ValueError(
            "Structured chain and wiring memo mismatch"
        )

    return resolved


def attach_signal_chain(setup, chain, inventory_store):

    """Prepare a structured rig without writing persistent data."""

    from .sly_signal_chain import (
        validate_chain,
        resolve_chain,
        wiring_memo,
    )

    result = deepcopy(validate_setup(setup))
    chain = deepcopy(validate_chain(chain))

    resolved = resolve_chain(chain, inventory_store)

    targets = [
        item["device"] for item in resolved
        if item["stage"]["role"] == "target"
    ]

    if len(targets) != 1:
        raise ValueError(
            "Select exactly one physical capture target"
        )

    target = targets[0]

    if target.get("profile_ref") != result["equipment"]:
        raise ValueError(
            "Capture target hardware profile mismatch"
        )

    result["device"]["serial"] = target["serial"]

    result["structured_signal_chain"] = chain

    result["signal_chain"] = [
        item["equipment"]
        for item in wiring_memo(chain, inventory_store)
    ]

    validate_setup(result)

    resolve_structured_chain(result, inventory_store)

    return result
