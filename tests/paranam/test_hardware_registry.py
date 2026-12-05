from copy import deepcopy

import pytest

from paranam.hardware_registry import (
    triaxis_v1,
    physical_axis,
    acquisition_axis,
    validate_position,
    validate_coordinates,
    validate_profile,
)


def test_all_nine_parameters():

    assert len(triaxis_v1()["parameters"]) == 9


@pytest.mark.parametrize("name,value", [
    ("Bass", 1.5),
    ("Lead 2 Drive", 8.5),
    ("Gain", 6.5),
    ("Gain", 7.5),
])
def test_invalid_physical_positions(name, value):

    with pytest.raises(ValueError):

        validate_position(
            triaxis_v1(),
            name,
            value,
            confirmed_only=False,
        )


def test_presence_zero():

    assert validate_position(
        triaxis_v1(), "Presence", 0
    ) == 0


def test_bass_acquisition_range():

    axis = acquisition_axis(
        triaxis_v1()["parameters"]["Bass"],
        confirmed_only=False,
    )

    assert min(axis) == 0
    assert max(axis) == 5.5


def test_physical_and_useful_ranges_are_independent():

    axis = physical_axis(
        triaxis_v1()["parameters"]["Bass"],
        confirmed_only=False,
    )

    assert max(axis) == 10


def test_confirmed_positions_only():

    axis = physical_axis(
        triaxis_v1()["parameters"]["Bass"]
    )

    assert axis == [0, 1, 2, 3, 5.5]


def test_unconfirmed_position_rejected():

    with pytest.raises(ValueError):

        validate_position(
            triaxis_v1(), "Bass", 4
        )


def test_valid_coordinates():

    values = {
        "Gain": 8,
        "Lead 2 Drive": 8,
        "Bass": 2,
    }

    assert validate_coordinates(
        triaxis_v1(), values
    ) == values


def test_unknown_parameter():

    with pytest.raises(ValueError):

        validate_position(
            triaxis_v1(), "Unknown", 2
        )


@pytest.mark.parametrize("value", [
    float("nan"),
    float("inf"),
    True,
])
def test_invalid_numeric_values(value):

    with pytest.raises(ValueError):

        validate_position(
            triaxis_v1(), "Bass", value
        )


def test_profile_revision_can_add_confirmation():

    profile = deepcopy(triaxis_v1())

    profile["parameters"]["Bass"][
        "confirmed_values"
    ].append(4)

    validate_profile(profile)

    assert validate_position(
        profile, "Bass", 4
    ) == 4


def test_invalid_confirmation():

    profile = deepcopy(triaxis_v1())

    profile["parameters"]["Bass"][
        "confirmed_values"
    ].append(1.5)

    with pytest.raises(ValueError):

        validate_profile(profile)
