"""Regression tests for generic, versioned rig contexts."""

import pytest

from paranam.rig_context import RigContext


@pytest.fixture
def rig():
    return RigContext(
        name="TriAxis Awake Lead",
        hardware=[
            {
                "make": "Mesa Boogie",
                "model": "TriAxis",
                "serial": "T1340",
                "firmware": "V1",
                "mode": "Lead 2 Yellow",
            }
        ],
        fixed_settings={
            "Bass": 5.5,
            "Treble": 4.5,
            "Middle": 4.0,
            "Master": 4.0,
        },
        variable_settings=["Gain", "Lead 2 Drive"],
        unknown_settings=["Input level"],
        signal_chain=[
            "Apollo Twin X",
            "Palmer River",
            "TriAxis",
        ],
        calibration={"capture_level_dbfs": -6.0},
        verification="documented",
        evidence=["Historical project notes"],
    ).validate()


def test_serialization(rig):
    restored = RigContext.from_dict(rig.to_dict())
    assert restored.to_dict() == rig.to_dict()


def test_fingerprint_stability(rig):
    restored = RigContext.from_dict(rig.to_dict())
    assert restored.fingerprint() == rig.fingerprint()


def test_fingerprint_changes_with_settings(rig):
    changed = rig.revise(
        fixed_settings={**rig.fixed_settings, "Bass": 6.0}
    )
    assert changed.fingerprint() != rig.fingerprint()


def test_revision_lineage(rig):
    revised = rig.revise(name="New revision")
    assert revised.parent_id == rig.context_id
    assert revised.context_id != rig.context_id
    assert revised.fingerprint() == rig.fingerprint()


def test_revision_requires_new_verification(rig):
    revised = rig.revise(name="New revision")
    assert revised.verification == "unverified"
    assert not revised.evidence


def test_promotion_preserves_original(rig):
    original = rig.to_dict()
    promoted = rig.promote("Bass")

    assert "Bass" not in promoted.fixed_settings
    assert "Bass" in promoted.variable_settings
    assert promoted.parent_id == rig.context_id
    assert promoted.fingerprint() != rig.fingerprint()
    assert rig.to_dict() == original
    assert rig.fixed_settings["Bass"] == 5.5


def test_unknown_control_cannot_be_promoted(rig):
    with pytest.raises(ValueError):
        rig.promote("Input level")


def test_overlapping_controls_rejected(rig):
    with pytest.raises(ValueError):
        rig.revise(
            variable_settings=["Gain", "Bass"]
        )


def test_duplicate_controls_rejected(rig):
    with pytest.raises(ValueError):
        rig.revise(
            variable_settings=["Gain", "Gain"]
        )


def test_unknown_value_rejected(rig):
    with pytest.raises(ValueError):
        rig.revise(fixed_settings={"Bass": None})


def test_invalid_numeric_value_rejected(rig):
    with pytest.raises(ValueError):
        rig.revise(fixed_settings={"Bass": float("nan")})


def test_unsupported_schema_rejected(rig):
    payload = rig.to_dict()
    payload["schema_version"] = 999

    with pytest.raises(ValueError):
        RigContext.from_dict(payload)


def test_verification_requires_evidence():
    with pytest.raises(ValueError):
        RigContext(
            name="Unsubstantiated rig",
            verification="verified",
        ).validate()


def test_revision_identity_cannot_be_overridden(rig):
    with pytest.raises(ValueError):
        rig.revise(context_id="invalid")


def test_serialization_is_independent(rig):
    payload = rig.to_dict()
    payload["fixed_settings"]["Bass"] = 0
    assert rig.fixed_settings["Bass"] == 5.5


def test_generic_hardware():
    pedal = RigContext(
        name="Overdrive",
        hardware=[{"type": "pedal"}],
        fixed_settings={"Tone": 5},
        variable_settings=["Drive", "Level"],
    ).validate()

    assert pedal.promote("Tone").variable_settings == [
        "Drive", "Level", "Tone"
    ]
