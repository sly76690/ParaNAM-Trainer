"""Extensible physical hardware references."""

from copy import deepcopy

import pytest

from paranam.hardware_registry import (
    triaxis_v1,
    register_position,
    validate_profile,
)

from paranam.hardware_acquisition_policy import (
    assess_position,
    available_positions,
)


def test_add_unavailable_position():

    profile = register_position(
        triaxis_v1(),
        "Lead 2 Drive",
        8.5,
        "unavailable",
    )

    result = assess_position(
        profile, "Lead 2 Drive", 8.5
    )

    assert result.status == "impossible"
    assert not result.allowed


def test_add_confirmed_position():

    profile = register_position(
        triaxis_v1(),
        "Bass",
        2.5,
        "confirmed",
    )

    result = assess_position(
        profile, "Bass", 2.5
    )

    assert result.status == "confirmed"
    assert result.allowed


def test_add_unverified_position():

    profile = register_position(
        triaxis_v1(),
        "Bass",
        1.5,
    )

    result = assess_position(
        profile, "Bass", 1.5
    )

    assert result.status == "unverified"
    assert result.allowed


def test_correct_previous_qualification():

    profile = register_position(
        triaxis_v1(),
        "Bass",
        1.5,
        "unavailable",
    )

    updated = register_position(
        profile,
        "Bass",
        1.5,
        "confirmed",
    )

    assert assess_position(
        updated, "Bass", 1.5
    ).allowed

    assert not assess_position(
        profile, "Bass", 1.5
    ).allowed


def test_source_profile_preserved():

    original = triaxis_v1()
    before = deepcopy(original)

    register_position(
        original, "Bass", 1.5, "unavailable"
    )

    assert original == before


def test_no_duplicate_positions():

    profile = register_position(
        triaxis_v1(),
        "Bass",
        4,
        "confirmed",
    )

    values = profile["parameters"]["Bass"][
        "physical_values"
    ]

    assert values.count(4) == 1


def test_unavailable_not_in_physical_axis():

    profile = register_position(
        triaxis_v1(),
        "Bass",
        1.5,
        "unavailable",
    )

    assert 1.5 not in available_positions(
        profile["parameters"]["Bass"]
    )


def test_reference_position_protected():

    profile = triaxis_v1()

    value = profile["parameters"]["Bass"][
        "reference_value"
    ]

    with pytest.raises(ValueError, match="reference"):

        register_position(
            profile, "Bass", value, "unavailable"
        )


def test_revision_unchanged_until_save():

    original = triaxis_v1()

    updated = register_position(
        original, "Bass", 1.5, "unavailable"
    )

    assert updated["revision"] == original["revision"]


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), True],
)
def test_invalid_position(value):

    with pytest.raises(ValueError):

        register_position(
            triaxis_v1(), "Bass", value
        )


def test_unknown_parameter():

    with pytest.raises(ValueError):

        register_position(
            triaxis_v1(), "Unknown", 5
        )


def test_invalid_status():

    with pytest.raises(ValueError):

        register_position(
            triaxis_v1(), "Bass", 5, "invalid"
        )


def test_extended_profile_valid():

    profile = register_position(
        triaxis_v1(),
        "Lead 2 Drive",
        8.5,
        "unavailable",
    )

    assert validate_profile(profile) == profile
