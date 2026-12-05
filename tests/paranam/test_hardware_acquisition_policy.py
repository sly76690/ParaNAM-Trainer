import pytest

from paranam.hardware_registry import triaxis_v1

from paranam.hardware_acquisition_policy import (
    available_positions,
    preferred_positions,
    assess_position,
    assess_coordinates,
    require_physical_compatibility,
)


@pytest.fixture
def profile():
    return triaxis_v1()


def test_priority_does_not_limit_domain(profile):

    bass = profile["parameters"]["Bass"]

    assert 10 in available_positions(bass)
    assert 10 not in preferred_positions(bass)


def test_confirmed_outside_priority(profile):

    profile["parameters"]["Bass"][
        "confirmed_values"
    ].append(10)

    result = assess_position(profile, "Bass", 10)

    assert result.allowed
    assert not result.preferred
    assert result.status == "confirmed"


def test_unverified_position_allowed(profile):

    result = assess_position(profile, "Bass", 10)

    assert result.allowed
    assert result.status == "unverified"


def test_confirmed_priority_position(profile):

    result = assess_position(profile, "Bass", 5.5)

    assert result.allowed
    assert result.preferred
    assert result.status == "confirmed"


def test_explicitly_impossible_position_blocked(profile):

    result = assess_position(profile, "Gain", 6.5)

    assert not result.allowed
    assert result.status == "impossible"


def test_undocumented_position_advisory(profile):

    result = assess_position(profile, "Bass", 1.5)

    assert result.allowed
    assert result.status == "undocumented"


def test_unknown_parameter_advisory(profile):

    result = assess_position(profile, "Custom", 1)

    assert result.allowed
    assert result.status == "unknown_parameter"


def test_coordinate_assessment(profile):

    result = assess_coordinates(
        profile,
        {"Gain": 8, "Bass": 10},
    )

    assert result["Gain"].allowed
    assert result["Bass"].allowed


def test_manual_selection_outside_priority(profile):

    result = require_physical_compatibility(
        profile,
        {"Gain": 8, "Bass": 10},
    )

    assert result["Bass"].allowed


def test_only_known_incompatibility_blocks(profile):

    with pytest.raises(ValueError, match="Gain=6.5"):

        require_physical_compatibility(
            profile,
            {"Gain": 6.5, "Bass": 10},
        )


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), True],
)
def test_invalid_numeric_values(profile, value):

    with pytest.raises(ValueError):

        assess_position(profile, "Bass", value)


def test_preferences_do_not_modify_profile(profile):

    from copy import deepcopy

    original = deepcopy(profile)

    assess_position(profile, "Bass", 10)

    assert profile == original


def test_disabled_preferences_cover_full_domain(profile):

    bass = profile["parameters"]["Bass"]
    bass["priority_enabled"] = False

    assert preferred_positions(bass) == available_positions(bass)


def test_disabled_preferences_do_not_allow_impossible(profile):

    profile["parameters"]["Gain"]["priority_enabled"] = False

    assert not assess_position(profile, "Gain", 6.5).allowed


def test_legacy_profile_keeps_existing_preferences(profile):

    bass = profile["parameters"]["Bass"]

    assert 10 in available_positions(bass)
    assert 10 not in preferred_positions(bass)


def test_invalid_priority_flag(profile):

    from paranam.hardware_registry import validate_profile

    profile["parameters"]["Bass"]["priority_enabled"] = "false"

    with pytest.raises(ValueError, match="priority flag"):
        validate_profile(profile)
