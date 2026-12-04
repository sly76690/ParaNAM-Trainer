"""Integration tests with the native rig registry."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from paranam.rig_context import RigContext

from paranam.rig_context_registry import (
    RigContextRegistry,
)

from paranam.rig_context_binding import (
    bind_physical_capture,
    context_reference,
    CAPTURE_KEY,
)

from paranam.progressive_compatibility import (
    CALIBRATION_FIELDS,
)

from paranam.progressive_evaluator import (
    evaluate_capture,
)

from nam.capture.params import KnobSpec


@pytest.fixture
def environment(tmp_path):

    registry = RigContextRegistry(
        root=tmp_path / "registry"
    )

    registry.initialize()

    calibration = {
        name: 0.0
        for name in CALIBRATION_FIELDS
    }

    calibration["sample_rate"] = 48000
    calibration["alignment_reference"] = "test"

    source = RigContext(
        name="Synthetic physical rig",
        hardware=[{
            "model": "Test preamp",
            "firmware": "1.0",
        }],
        signal_chain=["Preamp"],
        variable_settings=["Gain", "Lead2"],
        fixed_settings={
            "Bass": 5.5,
            "Treble": 4.5,
        },
        calibration=calibration,
        verification="verified",
        evidence=["Synthetic integration fixture"],
    ).validate()

    registry.register(source)

    target = source.promote("Bass")
    target.verification = "verified"
    target.evidence = ["Synthetic integration fixture"]

    registry.register(target)

    controls = [
        KnobSpec(
            name=name,
            min=0.0,
            max=10.0,
            default=5.0,
            step=0.5,
        )
        for name in ("Gain", "Lead2", "Bass")
    ]

    project = SimpleNamespace(
        control_specs=lambda: controls,
        plan_rules=[],
    )

    entry = SimpleNamespace(
        status="captured",
        synthetic_mute=False,
        qa=None,
        split="train",
        params={"Gain": 8.0, "Lead2": 7.0},
        user_metadata={},
    )

    bind_physical_capture(
        entry,
        context_reference(source),
    )

    return registry, source, target, project, entry


def evaluate(environment):

    registry, source, target, project, entry = environment

    return evaluate_capture(
        entry, target, project, registry
    )


def test_native_registry_integration(environment):

    result = evaluate(environment)

    assert result.status == "integrity_required"
    assert result.origin == "physical"

    assert result.coordinates == {
        "Gain": 8.0,
        "Lead2": 7.0,
        "Bass": 5.5,
    }

    assert not result.blockers
    assert not result.warnings


def test_historical_capture_requires_review(environment):

    environment[-1].user_metadata.clear()

    result = evaluate(environment)

    assert result.origin == "historical"
    assert result.status == "review_required"
    assert not result.coordinates


def test_virtual_capture_requires_review(environment):

    environment[-1].user_metadata["virtual_reamp"] = {
        "source": "Physical project",
    }

    result = evaluate(environment)

    assert result.origin == "virtual"
    assert result.status == "review_required"


def test_invalid_context_fingerprint_rejected(environment):

    entry = environment[-1]

    entry.user_metadata[CAPTURE_KEY]["context"][
        "fingerprint"
    ] = "modified"

    result = evaluate(environment)

    assert result.status == "incompatible"
    assert result.blockers


def test_missing_context_rejected(environment):

    entry = environment[-1]

    entry.user_metadata[CAPTURE_KEY]["context"][
        "context_id"
    ] = "0" * 32

    result = evaluate(environment)

    assert result.status == "incompatible"


def test_changed_fixed_setting_rejected(environment):

    environment[2].fixed_settings["Treble"] = 6.0

    result = evaluate(environment)

    assert result.status == "incompatible"


def test_off_grid_coordinate_rejected(environment):

    environment[-1].params["Gain"] = 8.25

    result = evaluate(environment)

    assert result.status == "incompatible"
    assert not result.coordinates


def test_unknown_calibration_requires_review(environment):

    environment[2].calibration["input_level_dbu"] = None

    result = evaluate(environment)

    assert result.status == "review_required"


def test_excluded_capture_rejected(environment):

    environment[-1].user_metadata["sly_manager"] = {
        "state": "excluded",
    }

    assert evaluate(environment).status == "incompatible"


def test_original_entry_preserved(environment):

    entry = environment[-1]
    before = deepcopy(vars(entry))

    evaluate(environment)

    assert vars(entry) == before


def test_validation_split_supported(environment):

    environment[-1].split = "validation"

    assert evaluate(environment).status == (
        "integrity_required"
    )


def test_unknown_split_rejected(environment):

    environment[-1].split = "unknown"

    assert evaluate(environment).status == "incompatible"
