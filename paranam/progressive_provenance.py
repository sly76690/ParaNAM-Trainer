"""Conservative capture provenance classification."""

from dataclasses import dataclass
from copy import deepcopy

from .capture_manager import capture_state
from .rig_context_binding import capture_reference


@dataclass
class CaptureProvenance:

    origin: str
    status: str
    reason: str
    binding: dict | None = None
    virtual_reamp: dict | None = None


def classify_capture(entry):

    state = capture_state(entry)

    if state not in ("captured", "mute"):

        return CaptureProvenance(
            origin="unavailable",
            status="incompatible",
            reason=f"Capture state: {state}",
        )

    if entry.synthetic_mute or state == "mute":

        return CaptureProvenance(
            origin="synthetic",
            status="review_required",
            reason="Synthetic mute requires native plan validation",
        )

    if entry.status != "captured":

        return CaptureProvenance(
            origin="unavailable",
            status="incompatible",
            reason="Native capture is not recorded",
        )

    metadata = entry.user_metadata
    binding = capture_reference(entry)

    # Virtual provenance takes priority over inherited
    # physical context bindings.
    if "virtual_reamp" in metadata:

        return CaptureProvenance(
            origin="virtual",
            status="review_required",
            reason=(
                "Virtual signal chain must be verified "
                "independently of the physical source"
            ),
            binding=deepcopy(binding),
            virtual_reamp=deepcopy(
                metadata["virtual_reamp"]
            ),
        )

    if binding is None:

        return CaptureProvenance(
            origin="historical",
            status="review_required",
            reason="No individual rig context binding",
        )

    if (
        not isinstance(binding, dict)
        or binding.get("origin") != "physical"
        or not binding.get("context")
    ):

        return CaptureProvenance(
            origin="unknown",
            status="review_required",
            reason="Incomplete or unknown context binding",
            binding=deepcopy(binding),
        )

    return CaptureProvenance(
        origin="physical",
        status="candidate",
        reason="Individual physical context binding available",
        binding=deepcopy(binding),
    )
