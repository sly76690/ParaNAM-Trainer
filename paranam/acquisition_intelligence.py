"""Deterministic, budget-aware geometric acquisition planning."""

from dataclasses import dataclass
from itertools import product
from math import prod, isfinite
from numbers import Real

from .capture_manager import (
    validate_native_coordinates,
    key,
)
from .progressive_workflow import parameter_axis


@dataclass
class AcquisitionPlan:
    proposals: list
    total_combinations: int
    eligible_combinations: int
    covered_combinations: int
    missing_combinations: int
    remaining_after_session: int


def normalized_distance(a, b, axes, weights=None):

    weights = weights or {}
    distance = 0.0

    for name, values in axes.items():

        weight = weights.get(name, 1.0)

        numeric = all(
            isinstance(v, Real)
            and not isinstance(v, bool)
            for v in values
        )

        if numeric:

            span = max(values) - min(values)

            if span:
                distance += weight * (
                    (a[name] - b[name]) / span
                ) ** 2

        else:

            distance += weight * float(
                a[name] != b[name]
            )

    return distance


def plan_acquisitions(
    project,
    covered,
    budget,
    *,
    reserved=(),
    weights=None,
    max_grid=50000,
):

    if (
        isinstance(budget, bool)
        or not isinstance(budget, int)
        or budget < 0
    ):
        raise ValueError(
            "Budget must be a non-negative integer"
        )

    axes = {
        control.name: parameter_axis(control)
        for control in project.control_specs()
    }

    if not axes or any(
        not values for values in axes.values()
    ):
        raise ValueError("Empty acquisition grid")

    weights = dict(weights or {})

    if set(weights) - set(axes):
        raise ValueError("Unknown weighted parameter")

    for name, value in weights.items():
        if (
            isinstance(value, bool)
            or not isinstance(value, Real)
            or not isfinite(value)
            or value <= 0
        ):
            raise ValueError(
                f"Invalid parameter weight: {name}"
            )

    total = prod(
        len(values) for values in axes.values()
    )

    if total > max_grid:
        raise ValueError(
            "Grid exceeds exhaustive planning limit"
        )

    def validated_points(points):

        unique = {}

        for point in points:

            if any(
                isinstance(v, bool)
                or (
                    isinstance(v, Real)
                    and not isfinite(v)
                )
                for v in point.values()
            ):
                raise ValueError("Invalid coordinate")

            valid = validate_native_coordinates(
                project, point
            )

            if valid != point:
                raise ValueError(
                    "Coordinate modification refused"
                )

            unique[key(valid)] = valid

        return unique

    known = validated_points(covered)
    reserved_points = validated_points(reserved)

    eligible = {}

    for values in product(*axes.values()):

        point = dict(zip(axes, values))

        try:

            valid = validate_native_coordinates(
                project, point
            )

        except ValueError:
            continue

        eligible[key(valid)] = valid

    occupied = {
        **known,
        **reserved_points,
    }

    missing = {
        identity: point
        for identity, point in eligible.items()
        if identity not in occupied
    }

    initial_missing = len(missing)

    proposals = []

    distances = {
        identity: min(
            (
                normalized_distance(
                    point, other, axes, weights
                )
                for other in occupied.values()
            ),
            default=float("inf"),
        )
        for identity, point in missing.items()
    }

    for _ in range(min(budget, initial_missing)):

        selected = max(
            missing,
            key=lambda identity: distances[identity],
        )

        point = missing.pop(selected)
        distances.pop(selected)

        proposals.append(dict(point))

        for identity, candidate in missing.items():

            distances[identity] = min(
                distances[identity],
                normalized_distance(
                    candidate, point, axes, weights
                ),
            )

    return AcquisitionPlan(
        proposals=proposals,
        total_combinations=total,
        eligible_combinations=len(eligible),
        covered_combinations=len(known),
        missing_combinations=initial_missing,
        remaining_after_session=len(missing),
    )
