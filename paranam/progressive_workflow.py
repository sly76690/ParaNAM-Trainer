"""Non-destructive progressive enrichment planning."""

from dataclasses import dataclass, field
from math import prod

from .capture_manager import (
    validate_native_coordinates,
)

from nam.capture.params import SwitchSpec
from nam.capture.planner import _capture_grid_values
from nam.capture.project import KnobModel


@dataclass
class EnrichmentPreview:

    context: object
    project: object
    axes: dict
    total_combinations: int
    historical_candidates: int
    rejected_candidates: int
    theoretical_remaining: int
    historical_train: list = field(default_factory=list)
    historical_validation: list = field(default_factory=list)


def parameter_axis(control):

    if isinstance(control, SwitchSpec):
        return list(control.enum_names)

    if control.clean_volume:
        return [control.max]

    return list(
        _capture_grid_values(
            control.to_param_spec(),
            control.step,
        )
    )


def preview_enrichment(
    source_project,
    source_context,
    promoted_controls,
):

    source_context.validate()

    if not promoted_controls:
        raise ValueError(
            "Select at least one parameter to promote"
        )

    original_controls = source_project.control_specs()

    original_names = {
        control.name
        for control in original_controls
    }

    if original_names != set(
        source_context.variable_settings
    ):
        raise ValueError(
            "Source context does not match native controls"
        )

    promoted_names = [
        control.name
        for control in promoted_controls
    ]

    if len(set(promoted_names)) != len(promoted_names):
        raise ValueError(
            "Duplicate promoted parameter"
        )

    target_context = source_context

    for control in promoted_controls:

        if control.name not in source_context.fixed_settings:
            raise ValueError(
                f"Unknown fixed setting: {control.name}"
            )

        original_value = source_context.fixed_settings[
            control.name
        ]

        if original_value not in parameter_axis(control):
            raise ValueError(
                f"Historical coordinate absent from grid: "
                f"{control.name}={original_value}"
            )

        target_context = target_context.promote(
            control.name
        )

    target = source_project.model_copy(deep=True)

    target.knobs.extend([
        KnobModel.from_knob_spec(control)
        for control in promoted_controls
    ])

    target.entries = []
    target.unused_recordings = {}

    axes = {
        control.name: parameter_axis(control)
        for control in target.control_specs()
    }

    total = prod(
        len(values) for values in axes.values()
    )

    candidates = set()
    historical_train = []
    historical_validation = []
    rejected = 0

    from .capture_manager import (
        capture_state,
        combination_key,
    )

    for entry in source_project.entries:

        if (
            entry.status != "captured"
            or entry.synthetic_mute
            or capture_state(entry) != "captured"
            or entry.split not in ("train", "validation")
        ):
            continue

        coordinates = dict(entry.params)

        coordinates.update({
            name: source_context.fixed_settings[name]
            for name in promoted_names
        })

        try:

            validated = validate_native_coordinates(
                target, coordinates
            )

            if validated != coordinates:
                raise ValueError(
                    "Coordinate modification refused"
                )

            identity = combination_key(
                target,
                validated,
                entry.split,
            )

            if identity not in candidates:

                destination = (
                    historical_train
                    if entry.split == "train"
                    else historical_validation
                )

                destination.append(dict(validated))
                candidates.add(identity)

        except (ValueError, TypeError, KeyError):

            rejected += 1

    return EnrichmentPreview(
        context=target_context,
        project=target,
        axes=axes,
        total_combinations=total,
        historical_candidates=len(candidates),
        rejected_candidates=rejected,
        historical_train=historical_train,
        historical_validation=historical_validation,
        theoretical_remaining=max(
            0, total - len(candidates)
        ),
    )
