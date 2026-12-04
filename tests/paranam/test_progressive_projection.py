"""Regression tests for progressive coordinate projection."""

from copy import deepcopy

import pytest

from paranam.rig_context import RigContext

from paranam.progressive_compatibility import (
    CALIBRATION_FIELDS,
)

from paranam.progressive_projection import (
    project_coordinates,
)


@pytest.fixture
def source():

    calibration = {
        name: 0.0
        for name in CALIBRATION_FIELDS
    }

    calibration["sample_rate"] = 48000
    calibration["alignment_reference"] = "test"

    return RigContext(
        name="Synthetic rig",
        hardware=[{
            "model": "Test preamp",
            "firmware": "1.0",
        }],
        signal_chain=["Preamp"],
        variable_settings=["Gain", "Lead2"],
        fixed_settings={
            "Bass": 5.5,
            "Treble": 4.5,
            "Presence": 0.0,
            "Mode": "Yellow",
        },
        calibration=calibration,
        verification="verified",
        evidence=["Synthetic fixture"],
    ).validate()


def verified_promotion(source, *parameters):

    target = source

    for parameter in parameters:

        target = target.promote(parameter)

    target.verification = "verified"
    target.evidence = ["Synthetic fixture"]

    return target


def test_single_parameter_promotion(source):

    target = verified_promotion(source, "Bass")

    result = project_coordinates(
        source, target,
        {"Gain": 8, "Lead2": 7},
    )

    assert result == {
        "Gain": 8,
        "Lead2": 7,
        "Bass": 5.5,
    }


def test_multiple_parameter_promotion(source):

    target = verified_promotion(
        source, "Bass", "Treble", "Presence"
    )

    result = project_coordinates(
        source, target,
        {"Gain": 8, "Lead2": 7},
    )

    assert result == {
        "Gain": 8,
        "Lead2": 7,
        "Bass": 5.5,
        "Treble": 4.5,
        "Presence": 0.0,
    }


def test_switch_promotion(source):

    target = verified_promotion(source, "Mode")

    result = project_coordinates(
        source, target,
        {"Gain": 8, "Lead2": 7},
    )

    assert result["Mode"] == "Yellow"


def test_original_coordinates_preserved(source):

    target = verified_promotion(source, "Bass")

    coordinates = {"Gain": 8, "Lead2": 7}
    original = deepcopy(coordinates)

    project_coordinates(
        source, target, coordinates
    )

    assert coordinates == original


def test_original_contexts_preserved(source):

    target = verified_promotion(source, "Bass")

    original_source = deepcopy(source.to_dict())
    original_target = deepcopy(target.to_dict())

    project_coordinates(
        source, target,
        {"Gain": 8, "Lead2": 7},
    )

    assert source.to_dict() == original_source
    assert target.to_dict() == original_target


def test_missing_coordinate_rejected(source):

    target = verified_promotion(source, "Bass")

    with pytest.raises(ValueError, match="missing"):

        project_coordinates(
            source, target,
            {"Gain": 8},
        )


def test_extra_coordinate_rejected(source):

    target = verified_promotion(source, "Bass")

    with pytest.raises(ValueError, match="extra"):

        project_coordinates(
            source, target,
            {"Gain": 8, "Lead2": 7, "Bass": 4},
        )


@pytest.mark.parametrize("value", [
    float("nan"),
    float("inf"),
    float("-inf"),
    None,
    "",
    [],
    {},
])
def test_invalid_coordinate_rejected(source, value):

    target = verified_promotion(source, "Bass")

    with pytest.raises(ValueError):

        project_coordinates(
            source, target,
            {"Gain": value, "Lead2": 7},
        )


def test_unknown_context_blocks_projection(source):

    target = source.promote("Bass")

    with pytest.raises(ValueError, match="review required"):

        project_coordinates(
            source, target,
            {"Gain": 8, "Lead2": 7},
        )


def test_changed_hardware_blocks_projection(source):

    target = verified_promotion(source, "Bass")
    target.hardware[0]["firmware"] = "2.0"

    with pytest.raises(ValueError, match="Incompatible"):

        project_coordinates(
            source, target,
            {"Gain": 8, "Lead2": 7},
        )


def test_target_parameter_order_preserved(source):

    target = verified_promotion(source, "Bass")

    target.variable_settings = [
        "Bass", "Lead2", "Gain"
    ]

    result = project_coordinates(
        source, target,
        {"Gain": 8, "Lead2": 7},
    )

    assert list(result) == [
        "Bass", "Lead2", "Gain"
    ]


def test_complete_dataset_projection(source):

    target = verified_promotion(source, "Bass")

    original = [
        {"Gain": gain, "Lead2": lead}
        for gain in range(6, 11)
        for lead in range(6, 11)
    ]

    projected = [
        project_coordinates(source, target, values)
        for values in original
    ]

    assert len(projected) == 25

    assert all(
        values["Bass"] == 5.5
        for values in projected
    )

    assert len({
        tuple(values.items())
        for values in projected
    }) == 25

    assert all(
        "Bass" not in values
        for values in original
    )
