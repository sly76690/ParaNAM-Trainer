"""SLY — reusable studio environment and physical audio mapping."""

import json

from copy import deepcopy
from uuid import uuid4

from .sly_signal_chain import (
    device_reference,
    create_stage,
    create_chain,
    resolve_chain,
)

from .sly_hardware_inventory import validate_device


def validate_port(device, port_id, direction):

    if port_id is None:
        return

    for port in device.get("ports", []):

        if port["port_id"] == port_id:

            if port["direction"] not in (
                direction, "bidirectional"
            ):
                raise ValueError("Invalid physical port direction")

            return

    raise ValueError("Unknown physical port")


def create_studio(
    name,
    environment,
    device,
    *,
    output_port_id=None,
    input_port_id=None,
    loopback_output_port_id=None,
    loopback_input_port_id=None,
):

    validate_device(device)

    if device["category"] != "audio_interface":
        raise ValueError("Select an audio interface")

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Studio name is required")

    identity = environment.get("audio_identity")

    if not isinstance(identity, str) or not identity:
        raise ValueError("Native audio identity is required")

    decoded = json.loads(identity)

    if (
        not isinstance(decoded, list)
        or len(decoded) != 2
        or not all(
            isinstance(value, str) and value.strip()
            for value in decoded
        )
    ):
        raise ValueError("Invalid native audio identity")

    if environment.get("routing_conflicts"):
        raise ValueError("Resolve native routing conflicts first")

    validate_port(device, output_port_id, "output")
    validate_port(device, input_port_id, "input")

    routing = environment["routing"]

    for field in ("output_channel", "input_channel"):

        value = routing.get(field)

        if value is not None and (
            type(value) is not int or value < 1
        ):
            raise ValueError("Invalid native audio channel")

    if output_port_id and routing.get("output_channel") is None:
        raise ValueError("Native output channel not documented")

    if input_port_id and routing.get("input_channel") is None:
        raise ValueError("Native input channel not documented")

    candidate = {
        "schema_version": 1,
        "studio_id": uuid4().hex,
        "revision": 1,
        "name": name.strip(),
        "audio_identity": identity,
        "device_ref": device_reference(device),
        "routing_snapshot": deepcopy(routing),
        "mapping": {
            "output_port_id": output_port_id,
            "input_port_id": input_port_id,
        },
        "remembered_calibration": deepcopy(
            environment.get("remembered_calibration", {})
        ),
        "physical_mapping_confirmed": bool(
            output_port_id and input_port_id
        ),
        "calibration_verified": False,
        "acquisition_ready": False,
    }


    if (
        loopback_output_port_id is not None
        or loopback_input_port_id is not None
    ):

        candidate = attach_loopback_mapping(
            candidate,
            device,
            output_port_id=loopback_output_port_id,
            input_port_id=loopback_input_port_id,
        )

    validate_studio(candidate)

    return candidate




def validate_loopback_mapping(studio, device=None):

    routing = studio["routing_snapshot"]
    mapping = studio["mapping"]

    output = mapping.get("loopback_output_port_id")
    input_ = mapping.get("loopback_input_port_id")

    enabled = routing.get("loopback_enabled") is True

    if not enabled and (output or input_):
        raise ValueError(
            "Loopback mapping requires enabled native loopback"
        )

    for field in (
        "loopback_output_channel",
        "loopback_input_channel",
    ):

        value = routing.get(field)

        if value is not None and (
            type(value) is not int or value < 1
        ):
            raise ValueError("Invalid loopback channel")

    if output and not routing.get("loopback_output_channel"):
        raise ValueError("Missing native loopback output channel")

    if input_ and not routing.get("loopback_input_channel"):
        raise ValueError("Missing native loopback input channel")

    if enabled:

        for capture, loopback in (
            ("output_channel", "loopback_output_channel"),
            ("input_channel", "loopback_input_channel"),
        ):

            value = routing.get(loopback)

            if value is not None and value == routing.get(capture):

                raise ValueError(
                    "Capture and loopback channels conflict"
                )

    for port_id in (output, input_):

        if port_id is None:
            continue

        if (
            not isinstance(port_id, str)
            or len(port_id) != 32
            or any(c not in "0123456789abcdef" for c in port_id)
        ):
            raise ValueError("Invalid loopback port reference")

        if port_id in (
            mapping.get("output_port_id"),
            mapping.get("input_port_id"),
        ):
            raise ValueError(
                "Capture and loopback physical ports conflict"
            )

    if output is not None and output == input_:

        raise ValueError(
            "Loopback requires distinct physical ports"
        )

    confirmed = bool(enabled and output and input_)

    if studio.get("loopback_mapping_confirmed", False) is not confirmed:

        raise ValueError(
            "Inconsistent loopback mapping confirmation"
        )

    if device is not None:

        validate_port(device, output, "output")
        validate_port(device, input_, "input")

    return confirmed


def attach_loopback_mapping(
    studio,
    device,
    *,
    output_port_id=None,
    input_port_id=None,
):

    """Prepare a loopback configuration without writing to storage."""

    validate_studio(studio)

    if device_reference(device) != studio["device_ref"]:
        raise ValueError("Studio equipment reference mismatch")

    candidate = deepcopy(studio)

    candidate["mapping"].update({
        "loopback_output_port_id": output_port_id,
        "loopback_input_port_id": input_port_id,
    })

    candidate["loopback_mapping_confirmed"] = bool(
        candidate["routing_snapshot"].get("loopback_enabled") is True
        and output_port_id
        and input_port_id
    )

    validate_loopback_mapping(candidate, device)
    validate_studio(candidate)

    return candidate


def resolve_studio_device(studio, inventory):

    validate_studio(studio)

    reference = studio["device_ref"]

    device = inventory.load(
        reference["device_id"],
        reference["revision"],
    )

    if device_reference(device) != reference:
        raise ValueError("Studio equipment reference mismatch")

    if device["category"] != "audio_interface":
        raise ValueError("Studio equipment is not an audio interface")

    validate_port(
        device,
        studio["mapping"]["output_port_id"],
        "output",
    )

    validate_port(
        device,
        studio["mapping"]["input_port_id"],
        "input",
    )

    validate_loopback_mapping(studio, device)

    return device


def assess_environment(studio, environment):

    reasons = []

    if studio["audio_identity"] != environment.get("audio_identity"):
        reasons.append("Native audio device changed")

    if environment.get("routing_conflicts"):
        reasons.append("Native routing conflicts detected")

    saved = studio["routing_snapshot"]
    current = environment["routing"]

    fields = [
        "output_channel",
        "input_channel",
    ]

    if (
        saved.get("loopback_enabled") is True
        or current.get("loopback_enabled") is True
    ):

        fields.extend([
            "loopback_enabled",
            "loopback_output_channel",
            "loopback_input_channel",
        ])

    for field in fields:

        if saved.get(field) != current.get(field):
            reasons.append(f"Native routing changed: {field}")

    return {
        "reusable": not reasons,
        "reasons": reasons,
        "acquisition_ready": False,
    }


def initialize_rig_chain(
    studio,
    environment,
    target,
    inventory,
):

    assessment = assess_environment(studio, environment)

    if not assessment["reusable"]:
        raise ValueError(
            "; ".join(assessment["reasons"])
        )

    interface = resolve_studio_device(studio, inventory)

    if interface["device_id"] == target["device_id"]:
        raise ValueError(
            "Capture target cannot be the studio audio interface"
        )

    source = create_stage(
        interface,
        "source",
        output_port_id=studio["mapping"]["output_port_id"],
    )

    capture_target = create_stage(
        target,
        "target",
    )

    recording = create_stage(
        interface,
        "recording",
        input_port_id=studio["mapping"]["input_port_id"],
    )

    chain = create_chain([
        source,
        capture_target,
        recording,
    ])

    resolve_chain(chain, inventory)

    return chain


def validate_studio(studio):

    """Validate a persistent studio without modifying it."""

    import re
    from math import isfinite

    if not isinstance(studio, dict):
        raise ValueError("Invalid studio document")

    if type(studio.get("schema_version")) is not int:
        raise ValueError("Invalid studio schema")

    if studio["schema_version"] != 1:
        raise ValueError("Unsupported studio schema")

    identity = studio.get("studio_id")

    if not isinstance(identity, str) or not re.fullmatch(
        r"[0-9a-f]{32}", identity
    ):
        raise ValueError("Invalid studio identifier")

    revision = studio.get("revision")

    if type(revision) is not int or not 1 <= revision <= 999999:
        raise ValueError("Invalid studio revision")

    name = studio.get("name")

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Studio name is required")

    native_identity = studio.get("audio_identity")

    if not isinstance(native_identity, str):
        raise ValueError("Invalid native audio identity")

    try:
        parts = json.loads(native_identity)
    except (ValueError, TypeError) as error:
        raise ValueError("Invalid native audio identity") from error

    if (
        not isinstance(parts, list)
        or len(parts) != 2
        or not all(
            isinstance(value, str) and value.strip()
            for value in parts
        )
    ):
        raise ValueError("Invalid native audio identity")

    reference = studio.get("device_ref")

    if not isinstance(reference, dict):
        raise ValueError("Missing physical equipment reference")

    device_id = reference.get("device_id")

    if not isinstance(device_id, str) or not re.fullmatch(
        r"[0-9a-f]{32}", device_id
    ):
        raise ValueError("Invalid physical equipment identifier")

    device_revision = reference.get("revision")

    if (
        type(device_revision) is not int
        or not 1 <= device_revision <= 999999
    ):
        raise ValueError("Invalid equipment revision")

    digest = reference.get("sha256")

    if not isinstance(digest, str) or not re.fullmatch(
        r"[0-9a-f]{64}", digest
    ):
        raise ValueError("Invalid equipment digest")

    routing = studio.get("routing_snapshot")

    if not isinstance(routing, dict):
        raise ValueError("Invalid routing snapshot")

    mapping = studio.get("mapping")

    if not isinstance(mapping, dict):
        raise ValueError("Invalid physical mapping")

    for channel, port in (
        ("output_channel", "output_port_id"),
        ("input_channel", "input_port_id"),
    ):

        value = routing.get(channel)

        if value is not None and (
            type(value) is not int or value < 1
        ):
            raise ValueError(f"Invalid native channel: {channel}")

        port_id = mapping.get(port)

        if port_id is not None:

            if not isinstance(port_id, str) or not re.fullmatch(
                r"[0-9a-f]{32}", port_id
            ):
                raise ValueError("Invalid physical port identifier")

            if value is None:
                raise ValueError("Missing associated native channel")

    confirmed = bool(
        mapping.get("output_port_id")
        and mapping.get("input_port_id")
    )

    if studio.get("physical_mapping_confirmed") is not confirmed:
        raise ValueError("Inconsistent physical mapping status")

    calibration = studio.get("remembered_calibration")

    if not isinstance(calibration, dict):
        raise ValueError("Invalid calibration snapshot")

    for value in calibration.values():

        if value is not None and (
            type(value) not in (int, float)
            or not isfinite(value)
        ):
            raise ValueError("Invalid calibration value")

    if studio.get("calibration_verified") is not False:
        raise ValueError("Studio calibration is not independently verified")

    if studio.get("acquisition_ready") is not False:
        raise ValueError("Studio cannot certify acquisition readiness")

    json.dumps(studio, allow_nan=False)

    validate_loopback_mapping(studio)

    return studio


_LOOPBACK_UNCHANGED = object()


def revise_studio(
    studio,
    environment,
    device,
    *,
    name=None,
    output_port_id=None,
    input_port_id=None,
    loopback_output_port_id=_LOOPBACK_UNCHANGED,
    loopback_input_port_id=_LOOPBACK_UNCHANGED,
):

    """Create a new revision following explicit mapping confirmation."""

    validate_studio(studio)

    previous_mapping = studio["mapping"]

    routing_changed = any(
        studio["routing_snapshot"].get(field)
        != environment["routing"].get(field)
        for field in (
            "loopback_enabled",
            "loopback_output_channel",
            "loopback_input_channel",
        )
    )

    equipment_changed = (
        device_reference(device) != studio["device_ref"]
    )

    requested = {
        "loopback_output_port_id": loopback_output_port_id,
        "loopback_input_port_id": loopback_input_port_id,
    }

    for field, value in requested.items():

        if value is _LOOPBACK_UNCHANGED:

            previous = previous_mapping.get(field)

            if previous is not None and (
                routing_changed or equipment_changed
            ):
                raise ValueError(
                    "Loopback physical mapping requires "
                    "explicit confirmation after a routing "
                    "or equipment change"
                )

            requested[field] = previous

    candidate = create_studio(
        studio["name"] if name is None else name,
        environment,
        device,
        output_port_id=output_port_id,
        input_port_id=input_port_id,
        **requested,
    )

    candidate["studio_id"] = studio["studio_id"]
    candidate["revision"] = studio["revision"]

    validate_studio(candidate)

    if candidate == studio:
        return deepcopy(studio)

    candidate["revision"] += 1

    validate_studio(candidate)

    return candidate
