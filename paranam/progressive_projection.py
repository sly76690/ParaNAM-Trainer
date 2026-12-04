"""Non-destructive projection into enriched parameter spaces."""

from copy import deepcopy
from math import isfinite

from .progressive_compatibility import compare_contexts


def validate_coordinate(name, value):

    if isinstance(value, bool):
        return

    if isinstance(value, (int, float)):

        if not isfinite(value):
            raise ValueError(
                f"Non-finite coordinate: {name}"
            )

        return

    if isinstance(value, str) and value.strip():
        return

    raise ValueError(
        f"Invalid coordinate: {name}"
    )


def project_coordinates(source, target, coordinates):

    compatibility = compare_contexts(source, target)

    if compatibility.blockers:

        raise ValueError(
            "Incompatible contexts: "
            + "; ".join(compatibility.blockers)
        )

    if compatibility.warnings:

        raise ValueError(
            "Context review required: "
            + "; ".join(compatibility.warnings)
        )

    expected = set(source.variable_settings)
    provided = set(coordinates)

    if expected != provided:

        missing = sorted(expected - provided)
        extra = sorted(provided - expected)

        raise ValueError(
            f"Invalid source coordinates: "
            f"missing={missing}, extra={extra}"
        )

    projected = deepcopy(coordinates)

    projected.update(
        deepcopy(compatibility.promoted_settings)
    )

    if set(projected) != set(target.variable_settings):

        raise ValueError(
            "Incomplete target coordinates"
        )

    for name, value in projected.items():

        validate_coordinate(name, value)

    return {
        name: projected[name]
        for name in target.variable_settings
    }
