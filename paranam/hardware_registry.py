"""Versioned physical hardware parameter constraints."""

import json
import math

from pathlib import Path


PROFILE_DIRECTORY = Path(__file__).parent / "hardware_profiles"


def numeric(value):

    if isinstance(value, bool):
        raise ValueError("Boolean is not a physical position")

    value = float(value)

    if not math.isfinite(value):
        raise ValueError("Non-finite physical position")

    return value


def physical_axis(parameter, *, confirmed_only=True):

    physical = {
        numeric(v) for v in parameter["physical_values"]
    }

    excluded = {
        numeric(v) for v in parameter["excluded_values"]
    }

    confirmed = {
        numeric(v) for v in parameter["confirmed_values"]
    }

    if not excluded <= physical:
        raise ValueError("Unknown excluded position")

    if not confirmed <= physical - excluded:
        raise ValueError("Invalid confirmed position")

    allowed = physical - excluded

    if confirmed_only:
        allowed &= confirmed

    return sorted(allowed)


def acquisition_axis(parameter, *, confirmed_only=True):

    low = numeric(parameter["acquisition_min"])
    high = numeric(parameter["acquisition_max"])

    if low > high:
        raise ValueError("Invalid acquisition range")

    return [
        value
        for value in physical_axis(
            parameter,
            confirmed_only=confirmed_only,
        )
        if low <= value <= high
    ]


def validate_profile(profile):

    if profile.get("schema_version") != 1:
        raise ValueError("Unsupported hardware profile schema")

    if not profile.get("profile_id"):
        raise ValueError("Missing hardware profile identity")

    if not profile.get("parameters"):
        raise ValueError("Missing hardware parameters")

    for name, parameter in profile["parameters"].items():

        if type(parameter.get("priority_enabled", True)) is not bool:
            raise ValueError(f"{name}: invalid priority flag")

        axis = physical_axis(
            parameter, confirmed_only=False
        )

        if not axis:
            raise ValueError(f"{name}: empty physical axis")

        reference = numeric(parameter["reference_value"])

        if reference not in axis:
            raise ValueError(f"{name}: invalid reference")

        acquisition_axis(
            parameter, confirmed_only=False
        )

    return profile


def load_profile(path):

    with Path(path).open(encoding="utf-8") as file:
        profile = json.load(file)

    return validate_profile(profile)


def triaxis_v1():

    return load_profile(
        PROFILE_DIRECTORY / "mesa_triaxis_v1.json"
    )


def validate_position(
    profile,
    name,
    value,
    *,
    confirmed_only=True,
):

    if name not in profile["parameters"]:
        raise ValueError(f"Unknown hardware parameter: {name}")

    value = numeric(value)

    axis = physical_axis(
        profile["parameters"][name],
        confirmed_only=confirmed_only,
    )

    for position in axis:

        if math.isclose(
            value,
            position,
            rel_tol=0,
            abs_tol=1e-6,
        ):
            return position

    raise ValueError(
        f"{name}: {value} is not an allowed "
        "physical hardware position"
    )


def validate_coordinates(
    profile,
    coordinates,
    *,
    confirmed_only=True,
):

    return {
        name: validate_position(
            profile,
            name,
            value,
            confirmed_only=confirmed_only,
        )
        for name, value in coordinates.items()
    }


def register_position(profile, name, value, status="unverified"):
    """Extend a hardware reference without modifying its source."""

    from copy import deepcopy

    if status not in (
        "confirmed",
        "unavailable",
        "unverified",
    ):
        raise ValueError("Invalid physical position status")

    value = numeric(value)

    result = deepcopy(profile)

    if name not in result["parameters"]:
        raise ValueError("Unknown hardware parameter")

    parameter = result["parameters"][name]

    positions = {
        numeric(v) for v in parameter["physical_values"]
    }

    confirmed = {
        numeric(v) for v in parameter["confirmed_values"]
    }

    excluded = {
        numeric(v) for v in parameter["excluded_values"]
    }

    for position in positions:

        if math.isclose(
            value,
            position,
            rel_tol=0,
            abs_tol=1e-6,
        ):
            value = position
            break

    if (
        status == "unavailable"
        and value == numeric(parameter["reference_value"])
    ):
        raise ValueError(
            "The reference position cannot be marked unavailable"
        )

    positions.add(value)
    confirmed.discard(value)
    excluded.discard(value)

    if status == "confirmed":
        confirmed.add(value)

    elif status == "unavailable":
        excluded.add(value)

    parameter["physical_values"] = sorted(positions)
    parameter["confirmed_values"] = sorted(confirmed)
    parameter["excluded_values"] = sorted(excluded)

    parameter["verification"] = (
        "verified"
        if confirmed | excluded == positions
        else "partial"
    )

    result["verification"] = (
        "verified"
        if all(
            item.get("verification") == "verified"
            for item in result["parameters"].values()
        )
        else "provisional"
    )

    return validate_profile(result)
