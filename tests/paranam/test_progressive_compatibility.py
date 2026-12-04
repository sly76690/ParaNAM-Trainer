"""Progressive rig compatibility regression tests."""

from copy import deepcopy

import pytest

from paranam.rig_context import RigContext

from paranam.progressive_compatibility import (
    compare_contexts,
    CALIBRATION_FIELDS,
)


@pytest.fixture
def contexts():

    calibration = {
        name: 0.0
        for name in CALIBRATION_FIELDS
    }

    calibration["sample_rate"] = 48000
    calibration["alignment_reference"] = "test-reference"

    source = RigContext(
        name="Synthetic physical rig",
        hardware=[{
            "make": "Mesa Boogie",
            "model": "TriAxis",
            "firmware": "V1",
            "mode": "Lead 2 Yellow",
        }],
        signal_chain=["Preamp"],
        variable_settings=["Gain", "Lead2"],
        fixed_settings={
            "Bass": 5.5,
            "Treble": 4.5,
        },
        calibration=calibration,
        verification="verified",
        evidence=["Synthetic test fixture"],
    ).validate()

    target = source.promote("Bass")

    target.verification = "verified"
    target.evidence = ["Synthetic test fixture"]

    return source, target


def test_promote_fixed_parameter(contexts):

    source, target = contexts

    result = compare_contexts(source, target)

    assert result.status == "compatible"
    assert result.promoted_settings == {
        "Bass": 5.5,
    }


def test_source_context_unchanged(contexts):

    source, target = contexts

    before = deepcopy(source.to_dict())

    compare_contexts(source, target)

    assert source.to_dict() == before


def test_target_context_unchanged(contexts):

    source, target = contexts

    before = deepcopy(target.to_dict())

    compare_contexts(source, target)

    assert target.to_dict() == before


def test_changed_fixed_setting_rejected(contexts):

    source, target = contexts

    target.fixed_settings["Treble"] = 6.0

    result = compare_contexts(source, target)

    assert result.status == "incompatible"
    assert "Fixed setting changed: Treble" in result.blockers


def test_removed_variable_rejected(contexts):

    source, target = contexts

    target.variable_settings.remove("Gain")

    result = compare_contexts(source, target)

    assert result.status == "incompatible"


def test_unknown_new_coordinate(contexts):

    source, target = contexts

    target.variable_settings.append("Presence")

    result = compare_contexts(source, target)

    assert result.status == "review_required"

    assert (
        "Unknown original coordinate: Presence"
        in result.warnings
    )


def test_different_hardware_rejected(contexts):

    source, target = contexts

    target.hardware[0]["firmware"] = "V2"

    assert compare_contexts(
        source, target
    ).status == "incompatible"


def test_different_signal_chain_rejected(contexts):

    source, target = contexts

    target.signal_chain.append("Power amplifier")

    assert compare_contexts(
        source, target
    ).status == "incompatible"


def test_changed_calibration_rejected(contexts):

    source, target = contexts

    target.calibration["sample_rate"] = 44100

    assert compare_contexts(
        source, target
    ).status == "incompatible"


def test_unknown_calibration_requires_review(contexts):

    source, target = contexts

    source.calibration["input_level_dbu"] = None

    assert compare_contexts(
        source, target
    ).status == "review_required"


def test_unverified_context_requires_review(contexts):

    source, target = contexts

    source.verification = "unverified"

    assert compare_contexts(
        source, target
    ).status == "review_required"


def test_unknown_hardware_requires_review(contexts):

    source, target = contexts

    source.hardware = []

    assert compare_contexts(
        source, target
    ).status == "review_required"


def test_documentary_metadata_not_calibration(contexts):

    source, target = contexts

    target.calibration["historical_recovery"] = {
        "reviews": [],
    }

    target.calibration["capture_provenance"] = {
        "total_entries": 25,
    }

    assert compare_contexts(
        source, target
    ).status == "compatible"


def test_blockers_have_priority(contexts):

    source, target = contexts

    source.verification = "unverified"

    target.fixed_settings["Treble"] = 8.0

    result = compare_contexts(source, target)

    assert result.blockers
    assert result.warnings
    assert result.status == "incompatible"


def test_result_serialization(contexts):

    source, target = contexts

    result = compare_contexts(source, target)

    assert result.to_dict() == {
        "status": "compatible",
        "blockers": [],
        "warnings": [],
        "promoted_settings": {"Bass": 5.5},
    }
