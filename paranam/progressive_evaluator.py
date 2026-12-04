"""Read-only individual capture compatibility evaluation."""

from dataclasses import dataclass, field, asdict

from .progressive_provenance import classify_capture
from .progressive_compatibility import compare_contexts
from .progressive_projection import project_native_coordinates
from .rig_context_binding import resolve_reference


@dataclass
class CaptureEvaluation:

    origin: str
    status: str
    blockers: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    coordinates: dict = field(default_factory=dict)
    source_context_id: str | None = None
    target_context_id: str | None = None

    def to_dict(self):
        return asdict(self)


def evaluate_capture(
    entry,
    target_context,
    target_project,
    registry,
):

    target_context.validate()

    provenance = classify_capture(entry)

    result = CaptureEvaluation(
        origin=provenance.origin,
        status=provenance.status,
        target_context_id=target_context.context_id,
    )

    if provenance.status == "incompatible":

        result.blockers.append(provenance.reason)
        return result

    if provenance.status == "review_required":

        result.warnings.append(provenance.reason)
        return result

    if entry.split not in ("train", "validation"):

        result.status = "incompatible"
        result.blockers.append(
            "Unsupported capture split"
        )
        return result

    try:

        source = resolve_reference(
            provenance.binding["context"],
            registry,
        )

    except (OSError, ValueError, KeyError, TypeError) as exc:

        result.status = "incompatible"

        result.blockers.append(
            f"Rig context reference unavailable or invalid: {exc}"
        )

        return result

    result.source_context_id = source.context_id

    compatibility = compare_contexts(
        source, target_context
    )

    result.blockers.extend(compatibility.blockers)
    result.warnings.extend(compatibility.warnings)

    if result.blockers:

        result.status = "incompatible"
        return result

    if result.warnings:

        result.status = "review_required"
        return result

    try:

        result.coordinates = project_native_coordinates(
            source,
            target_context,
            entry.params,
            target_project,
        )

    except (ValueError, TypeError, KeyError) as exc:

        result.status = "incompatible"
        result.blockers.append(str(exc))
        return result

    # Context and grid compatibility do not establish
    # recording integrity. Library verification is required.

    result.status = "integrity_required"

    return result
