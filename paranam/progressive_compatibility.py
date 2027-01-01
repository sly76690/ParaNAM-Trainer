"""Rig compatibility for progressive parametric enrichment."""

from dataclasses import dataclass, field
from copy import deepcopy


@dataclass
class CompatibilityResult:

    blockers: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    promoted_settings: dict = field(default_factory=dict)

    @property
    def status(self):

        if self.blockers:
            return "incompatible"

        if self.warnings:
            return "review_required"

        return "compatible"

    def to_dict(self):

        return {
            "status": self.status,
            "blockers": list(self.blockers),
            "warnings": list(self.warnings),
            "promoted_settings": deepcopy(
                self.promoted_settings
            ),
        }


CALIBRATION_FIELDS = (
    "sample_rate",
    "input_level_dbu",
    "output_level_dbu",
    "capture_level_dbfs",
    "alignment_reference",
    "alignment_lead_samples",
    "output_gain",
    "virtual_input_gain_db",
    "virtual_output_gain_db",
)


def compare_contexts(source, target):

    source.validate()
    target.validate()

    result = CompatibilityResult()

    source_variables = set(source.variable_settings)
    target_variables = set(target.variable_settings)

    # Existing variable dimensions must be preserved.
    for name in sorted(
        source_variables - target_variables
    ):

        result.blockers.append(
            f"Existing variable removed: {name}"
        )

    # Newly introduced dimensions must have known
    # coordinates in the original context.
    for name in sorted(
        target_variables - source_variables
    ):

        if name in source.fixed_settings:

            result.promoted_settings[name] = (
                deepcopy(source.fixed_settings[name])
            )

        else:

            result.warnings.append(
                f"Unknown original coordinate: {name}"
            )

    # Remaining fixed settings must match.
    for name in sorted(
        set(source.fixed_settings)
        | set(target.fixed_settings)
    ):

        if name in target_variables:
            continue

        if (
            name not in source.fixed_settings
            or name not in target.fixed_settings
        ):

            result.warnings.append(
                f"Incomplete fixed setting: {name}"
            )

        elif (
            source.fixed_settings[name]
            != target.fixed_settings[name]
        ):

            result.blockers.append(
                f"Fixed setting changed: {name}"
            )

    # Hardware identity and signal path.
    for name in ("hardware", "signal_chain"):

        original = getattr(source, name)
        proposed = getattr(target, name)

        if not original or not proposed:

            result.warnings.append(
                f"Unknown {name}"
            )

        elif original != proposed:

            result.blockers.append(
                f"Changed {name}"
            )

    # Compare relevant calibration facts only.
    # Documentary provenance is not calibration.
    for name in CALIBRATION_FIELDS:

        original = source.calibration.get(name)
        proposed = target.calibration.get(name)

        if original is None or proposed is None:

            result.warnings.append(
                f"Unknown calibration: {name}"
            )

        elif original != proposed:

            result.blockers.append(
                f"Changed calibration: {name}"
            )

    for name in sorted(
        set(source.unknown_settings)
        | set(target.unknown_settings)
    ):

        result.warnings.append(
            f"Unresolved rig setting: {name}"
        )

    if source.verification != "verified":

        result.warnings.append(
            "Source context is not verified"
        )

    if target.verification != "verified":

        result.warnings.append(
            "Target context is not verified"
        )

    return result
