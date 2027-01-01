"""SLY — structured, versioned physical signal chains."""

import re
from copy import deepcopy
from uuid import uuid4

from .rig_context import canonical_json
from .rig_context_registry import payload_hash
from .sly_hardware_inventory import (
    validate_device,
    resolve_port,
    device_label,
)


STAGE_ROLES = (
    "source",
    "intermediate",
    "target",
    "recording",
)


def valid_identity(value):

    return (
        isinstance(value, str)
        and re.fullmatch(r"[0-9a-f]{32}", value) is not None
    )


def device_reference(device):

    validate_device(device)

    return {
        "device_id": device["device_id"],
        "revision": device["revision"],
        "sha256": payload_hash(device),
    }


def create_stage(
    device,
    role,
    *,
    input_port_id=None,
    output_port_id=None,
):

    stage = {
        "stage_id": uuid4().hex,
        "device_ref": device_reference(device),
        "role": role,
        "input_port_id": input_port_id,
        "output_port_id": output_port_id,
    }

    validate_stage(stage)
    validate_stage_ports(stage, device)

    return stage


def validate_stage(stage):

    if not isinstance(stage, dict):
        raise ValueError("Invalid signal chain stage")

    if not valid_identity(stage.get("stage_id")):
        raise ValueError("Invalid stage identity")

    if stage.get("role") not in STAGE_ROLES:
        raise ValueError("Invalid stage role")

    reference = stage.get("device_ref")

    if not isinstance(reference, dict):
        raise ValueError("Missing physical device reference")

    if not valid_identity(reference.get("device_id")):
        raise ValueError("Invalid physical device identity")

    revision = reference.get("revision")

    if type(revision) is not int or not 1 <= revision <= 999999:
        raise ValueError("Invalid device revision")

    fingerprint = reference.get("sha256")

    if not isinstance(fingerprint, str) or not re.fullmatch(
        r"[0-9a-f]{64}", fingerprint
    ):
        raise ValueError("Invalid device fingerprint")

    for field in ("input_port_id", "output_port_id"):

        value = stage.get(field)

        if value is not None and not valid_identity(value):
            raise ValueError(f"Invalid port reference: {field}")

    if stage["role"] == "source" and stage.get("input_port_id"):
        raise ValueError("Source stage cannot have an input")

    if stage["role"] == "recording" and stage.get("output_port_id"):
        raise ValueError("Recording stage cannot have an output")

    return stage


def validate_stage_ports(stage, device):

    validate_stage(stage)

    if device_reference(device) != stage["device_ref"]:
        raise ValueError("Device reference mismatch")

    for field, direction in (
        ("input_port_id", "input"),
        ("output_port_id", "output"),
    ):

        port_id = stage.get(field)

        if port_id is None:
            continue

        port = resolve_port(device, port_id)

        if port["direction"] not in (
            direction, "bidirectional"
        ):
            raise ValueError(
                f"Invalid {direction} port direction"
            )

    return stage


def create_chain(stages=None):

    chain = {
        "schema_version": 1,
        "chain_id": uuid4().hex,
        "stages": deepcopy(stages or []),
    }

    return validate_chain(chain)


def validate_chain(chain):

    if not isinstance(chain, dict):
        raise ValueError("Invalid signal chain")

    if chain.get("schema_version") != 1:
        raise ValueError("Unsupported signal chain schema")

    if not valid_identity(chain.get("chain_id")):
        raise ValueError("Invalid signal chain identity")

    stages = chain.get("stages")

    if not isinstance(stages, list):
        raise ValueError("Signal stages must be ordered")

    seen = set()
    device_revisions = {}

    for index, stage in enumerate(stages):

        validate_stage(stage)

        identity = stage["stage_id"]

        if identity in seen:
            raise ValueError("Duplicate stage identity")

        seen.add(identity)

        reference = stage["device_ref"]
        device_id = reference["device_id"]

        if device_id in device_revisions:

            if device_revisions[device_id] != reference:
                raise ValueError(
                    "Conflicting revisions of the same physical device"
                )

        device_revisions[device_id] = reference

        if stage["role"] == "source" and index != 0:
            raise ValueError("Source must be the first stage")

        if (
            stage["role"] == "recording"
            and index != len(stages) - 1
        ):
            raise ValueError("Recording must be the final stage")

    targets = sum(
        stage["role"] == "target"
        for stage in stages
    )

    if targets > 1:
        raise ValueError("Only one capture target is supported")

    canonical_json(chain)

    return chain


def resolve_stage(stage, store):

    validate_stage(stage)

    reference = stage["device_ref"]

    device = store.load(
        reference["device_id"],
        reference["revision"],
    )

    validate_stage_ports(stage, device)

    return {
        "stage": deepcopy(stage),
        "device": deepcopy(device),
        "input_port": (
            resolve_port(device, stage["input_port_id"])
            if stage["input_port_id"] else None
        ),
        "output_port": (
            resolve_port(device, stage["output_port_id"])
            if stage["output_port_id"] else None
        ),
    }


def resolve_chain(chain, store):

    validate_chain(chain)

    return [
        resolve_stage(stage, store)
        for stage in chain["stages"]
    ]


def chain_connections(chain):

    validate_chain(chain)

    stages = chain["stages"]

    return [
        {
            "from_stage_id": source["stage_id"],
            "from_port_id": source["output_port_id"],
            "to_stage_id": destination["stage_id"],
            "to_port_id": destination["input_port_id"],
        }
        for source, destination in zip(stages, stages[1:])
    ]


def documentation_gaps(chain):

    validate_chain(chain)

    stages = chain["stages"]
    gaps = []

    for role in ("source", "target", "recording"):

        if not any(stage["role"] == role for stage in stages):
            gaps.append(f"Missing {role} stage")

    for stage in stages:

        identity = stage["stage_id"]

        if (
            stage["role"] != "source"
            and stage["input_port_id"] is None
        ):
            gaps.append(f"Missing input port: {identity}")

        if (
            stage["role"] != "recording"
            and stage["output_port_id"] is None
        ):
            gaps.append(f"Missing output port: {identity}")

    return gaps


def wiring_memo(chain, store):

    resolved = resolve_chain(chain, store)

    return [
        {
            "equipment": device_label(item["device"]),
            "role": item["stage"]["role"],
            "input": (
                item["input_port"]["name"]
                if item["input_port"] else None
            ),
            "output": (
                item["output_port"]["name"]
                if item["output_port"] else None
            ),
        }
        for item in resolved
    ]
