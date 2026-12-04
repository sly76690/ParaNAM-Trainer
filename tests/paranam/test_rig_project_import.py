"""Regression tests for read-only native project import."""

from copy import deepcopy

from paranam.rig_project_import import (
    import_project_data,
)


def project_data():

    return {
        "name": "Virtual test project",
        "capture_level_dbfs": -6.0,
        "sample_rate": 48000,
        "input_level_dbu": None,
        "output_level_dbu": None,
        "alignment_lead_samples": 15.0,
        "knobs": [
            {
                "name": "Gain",
                "min": 6.0,
                "max": 10.0,
                "step": 1.0,
                "default": 8.0,
            },
            {
                "name": "Lead 2 Drive",
                "min": 6.0,
                "max": 10.0,
                "step": 1.0,
                "default": 8.0,
            },
        ],
        "user_metadata": {
            "gear_make": "Mesa Boogie",
            "gear_model": "TriAxis + 2:90",
            "notes": "Bass: 5.5",
            "virtual_reamp": {
                "source": "Physical project",
                "source_files": {
                    "capture_project.json": "test-hash",
                },
            },
        },
        "entries": [
            {
                "status": "captured",
                "split": "train",
                "user_metadata": {
                    "virtual_reamp": {},
                },
            },
            {
                "status": "captured",
                "split": "validation",
                "user_metadata": {
                    "virtual_reamp": {},
                },
            },
        ],
    }


def test_native_import_is_read_only():

    data = project_data()
    original = deepcopy(data)

    result = import_project_data(
        data, "mesa_triaxis"
    )

    assert data == original

    assert result["context"].verification == "unverified"


def test_native_control_specs_preserved():

    result = import_project_data(
        project_data(), "mesa_triaxis"
    )

    assert result["controls"][0]["min"] == 6.0
    assert result["controls"][0]["max"] == 10.0
    assert result["controls"][0]["step"] == 1.0

    assert result["context"].variable_settings == [
        "Gain", "Lead 2 Drive"
    ]


def test_virtual_capture_provenance():

    result = import_project_data(
        project_data(), "mesa_triaxis"
    )

    assert result["provenance"]["counts"] == {
        "virtual": 2,
        "train": 1,
        "validation": 1,
    }

    assert result["provenance"]["virtual_reamp"][
        "source_files"
    ]["capture_project.json"] == "test-hash"


def test_unknown_values_not_invented():

    result = import_project_data(
        project_data(), "mesa_triaxis"
    )

    context = result["context"]

    assert context.calibration["input_level_dbu"] is None
    assert context.calibration["output_level_dbu"] is None

    assert not context.fixed_settings
    assert "Bass" in context.unknown_settings
