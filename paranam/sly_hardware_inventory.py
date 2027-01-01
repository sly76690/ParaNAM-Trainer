"""SLY Hardware Inventory — physical equipment identities."""

import re
from copy import deepcopy
from uuid import uuid4

from .rig_context import canonical_json, utc_now


CATEGORIES = (
    "audio_interface",
    "reamp",
    "preamp",
    "power_amplifier",
    "amplifier",
    "pedal",
    "load_box",
    "cabinet",
    "microphone",
    "processor",
    "mixer",
    "other",
)

PORT_DIRECTIONS = ("input", "output", "bidirectional")


def create_port(
    name,
    direction,
    *,
    signal_type="unknown",
    connector="",
):
    return {
        "port_id": uuid4().hex,
        "name": name.strip(),
        "direction": direction,
        "signal_type": signal_type.strip(),
        "connector": connector.strip(),
    }


def create_device(
    manufacturer,
    model,
    *,
    name="",
    serial="",
    firmware="",
    category="other",
    ports=None,
    profile_ref=None,
    notes="",
):
    now = utc_now()

    device = {
        "schema_version": 1,
        "device_id": uuid4().hex,
        "revision": 1,
        "created_at": now,
        "updated_at": now,
        "manufacturer": manufacturer.strip(),
        "model": model.strip(),
        "name": name.strip(),
        "serial": serial.strip(),
        "firmware": firmware.strip(),
        "category": category,
        "ports": deepcopy(ports or []),
        "profile_ref": deepcopy(profile_ref),
        "notes": notes.strip(),
    }

    return validate_device(device)


def validate_device(device):

    if not isinstance(device, dict):
        raise ValueError("Invalid equipment record")

    if device.get("schema_version") != 1:
        raise ValueError("Unsupported inventory schema")

    identity = device.get("device_id")

    if not isinstance(identity, str) or not re.fullmatch(
        r"[0-9a-f]{32}", identity
    ):
        raise ValueError("Invalid device identity")

    revision = device.get("revision")

    if type(revision) is not int or not 1 <= revision <= 999999:
        raise ValueError("Invalid device revision")

    for field in (
        "manufacturer", "model", "name", "serial",
        "firmware", "notes", "created_at", "updated_at",
        "category",
    ):
        if not isinstance(device.get(field), str):
            raise ValueError(f"Invalid device field: {field}")

    for field in ("manufacturer", "model", "category"):
        if not device[field].strip():
            raise ValueError(f"Missing device field: {field}")

    ports = device.get("ports")

    if not isinstance(ports, list):
        raise ValueError("Ports must be a list")

    seen = set()

    for port in ports:

        if not isinstance(port, dict):
            raise ValueError("Invalid port")

        port_id = port.get("port_id")

        if not isinstance(port_id, str) or not re.fullmatch(
            r"[0-9a-f]{32}", port_id
        ):
            raise ValueError("Invalid port identity")

        if port_id in seen:
            raise ValueError("Duplicate port identity")

        seen.add(port_id)

        if port.get("direction") not in PORT_DIRECTIONS:
            raise ValueError("Invalid port direction")

        for field in ("name", "signal_type", "connector"):
            if not isinstance(port.get(field), str):
                raise ValueError(f"Invalid port field: {field}")

        if not port["name"].strip():
            raise ValueError("Port name is required")

        if not port["signal_type"].strip():
            raise ValueError("Signal type is required")

    reference = device.get("profile_ref")

    if reference is not None:

        if not isinstance(reference, dict):
            raise ValueError("Invalid hardware profile reference")

        profile_id = reference.get("profile_id")

        if not isinstance(profile_id, str) or not re.fullmatch(
            r"[a-z0-9][a-z0-9-]{0,100}", profile_id
        ):
            raise ValueError("Invalid profile identity")

        revision = reference.get("revision")

        if type(revision) is not int or revision < 1:
            raise ValueError("Invalid profile revision")

        fingerprint = reference.get("sha256")

        if not isinstance(fingerprint, str) or not re.fullmatch(
            r"[0-9a-f]{64}", fingerprint
        ):
            raise ValueError("Invalid profile fingerprint")

    canonical_json(device)

    return device


def revise_device(device, **changes):

    result = deepcopy(validate_device(device))

    editable = {
        "name", "serial", "firmware", "category",
        "ports", "profile_ref", "notes",
    }

    if changes.keys() - editable:
        raise ValueError("Managed or immutable device fields")

    if all(result.get(key) == value for key, value in changes.items()):
        return result

    result.update(deepcopy(changes))
    result["revision"] += 1
    result["updated_at"] = utc_now()

    return validate_device(result)


def device_label(device):

    validate_device(device)

    return device["name"] or (
        f"{device['manufacturer']} {device['model']}"
    )


def resolve_port(device, port_id):

    validate_device(device)

    for port in device["ports"]:
        if port["port_id"] == port_id:
            return deepcopy(port)

    raise ValueError("Unknown equipment port")


def correct_device_identity(
    device,
    *,
    manufacturer,
    model,
    firmware,
    reason,
    profile_ref=None,
):

    original = deepcopy(validate_device(device))

    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("Identity correction reason is required")

    values = {
        "manufacturer": manufacturer.strip(),
        "model": model.strip(),
        "firmware": firmware.strip(),
        "profile_ref": deepcopy(profile_ref),
    }

    if all(
        original.get(key) == value
        for key, value in values.items()
    ):
        return original

    result = deepcopy(original)

    result.update(values)
    result["revision"] += 1
    result["updated_at"] = utc_now()

    history = deepcopy(
        original.get("identity_corrections", [])
    )

    history.append({
        "revision": result["revision"],
        "timestamp": result["updated_at"],
        "reason": reason.strip(),
        "previous": {
            key: original[key]
            for key in values
        },
        "corrected": deepcopy(values),
    })

    result["identity_corrections"] = history

    return validate_device(result)
