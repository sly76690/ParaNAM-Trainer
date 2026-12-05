"""Human-controlled hardware acquisition policy."""

from dataclasses import dataclass
from math import isclose

from .hardware_registry import (
    numeric,
    physical_axis,
    acquisition_axis,
)


@dataclass(frozen=True)
class PositionAssessment:

    parameter: str
    value: float
    status: str
    allowed: bool
    preferred: bool
    message: str


def contains(axis, value):

    return any(
        isclose(
            numeric(position),
            value,
            rel_tol=0,
            abs_tol=1e-6,
        )
        for position in axis
    )


def available_positions(parameter):
    """All documented positions except known impossible ones."""

    return physical_axis(
        parameter,
        confirmed_only=False,
    )


def preferred_positions(parameter):
    """Advisory acquisition priorities, never a restriction."""

    if not parameter.get("priority_enabled", True):
        return available_positions(parameter)

    return acquisition_axis(
        parameter,
        confirmed_only=False,
    )


def assess_position(profile, name, value):

    value = numeric(value)

    if name not in profile["parameters"]:

        return PositionAssessment(
            name, value,
            "unknown_parameter",
            True, False,
            "Parameter not documented. Physical verification advised.",
        )

    parameter = profile["parameters"][name]

    preferred = contains(
        preferred_positions(parameter),
        value,
    )

    if contains(
        parameter["excluded_values"],
        value,
    ):

        return PositionAssessment(
            name, value,
            "impossible",
            False, False,
            "Position explicitly identified as physically unavailable.",
        )

    if contains(
        parameter["confirmed_values"],
        value,
    ):

        return PositionAssessment(
            name, value,
            "confirmed",
            True, preferred,
            "Physically confirmed position.",
        )

    if contains(
        parameter["physical_values"],
        value,
    ):

        return PositionAssessment(
            name, value,
            "unverified",
            True, preferred,
            "Documented position. Physical confirmation advised.",
        )

    return PositionAssessment(
        name, value,
        "undocumented",
        True, False,
        "Undocumented position. Verify directly on the hardware.",
    )


def assess_coordinates(profile, coordinates):

    return {
        name: assess_position(profile, name, value)
        for name, value in coordinates.items()
    }


def require_physical_compatibility(profile, coordinates):

    assessments = assess_coordinates(
        profile,
        coordinates,
    )

    blocked = [
        result
        for result in assessments.values()
        if not result.allowed
    ]

    if blocked:

        raise ValueError(
            "; ".join(
                f"{item.parameter}={item.value:g}: "
                + item.message
                for item in blocked
            )
        )

    return assessments
