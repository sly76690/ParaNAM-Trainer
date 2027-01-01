"""Regression tests for SLY hardware templates."""

import pytest

from paranam.rig_templates import (
    list_templates,
    get_template,
    create_from_template,
    parameter_rows,
    classify_parameters,
)


def test_builtin_templates():
    assert dict(list_templates()) == {
        "generic": "Generic hardware",
        "mesa_triaxis": "Mesa Boogie TriAxis",
    }


def test_triaxis_controls():
    rig = create_from_template("mesa_triaxis")
    assert len(rig.unknown_settings) == 9
    assert not rig.fixed_settings
    assert not rig.variable_settings


def test_project_variables():
    rig = create_from_template(
        "mesa_triaxis",
        ["Gain", "Lead 2 Drive"],
    )

    assert len(parameter_rows(rig)) == 9
    assert len(rig.variable_settings) == 2
    assert len(rig.unknown_settings) == 7


def test_no_assumed_values():
    rig = create_from_template("mesa_triaxis")
    assert all(
        value is None
        for _, _, value in parameter_rows(rig)
    )


def test_template_independence():
    template = get_template("mesa_triaxis")
    template["hardware"][0]["model"] = "Modified"
    template["controls"].clear()

    original = get_template("mesa_triaxis")

    assert original["hardware"][0]["model"] == "TriAxis"
    assert len(original["controls"]) == 9


def test_generic_template():
    rig = create_from_template(
        "generic", ["Drive", "Level"]
    )

    assert rig.variable_settings == ["Drive", "Level"]
    assert not rig.hardware


def test_custom_project_control_preserved():
    rig = create_from_template(
        "mesa_triaxis", ["Gain", "Power Amp"]
    )

    assert "Power Amp" in rig.variable_settings
    assert len(parameter_rows(rig)) == 10


def test_classification_roundtrip():
    rows = [
        ("Gain", "Variable", None),
        ("Bass", "Fixed", 5.5),
        ("Presence", "Fixed", 0.0),
        ("Treble", "Unknown", None),
    ]

    result = classify_parameters(rows)

    assert result == {
        "fixed_settings": {
            "Bass": 5.5,
            "Presence": 0.0,
        },
        "variable_settings": ["Gain"],
        "unknown_settings": ["Treble"],
    }


@pytest.mark.parametrize("rows", [
    [("Bass", "Fixed", None)],
    [("Bass", "Fixed", "")],
    [("", "Variable", None)],
    [("Bass", "Invalid", 5.5)],
    [
        ("Bass", "Fixed", 5.5),
        ("Bass", "Variable", None),
    ],
])
def test_invalid_classifications(rows):
    with pytest.raises(ValueError):
        classify_parameters(rows)


def test_unknown_template():
    with pytest.raises(ValueError):
        get_template("missing")


def test_independent_contexts():
    first = create_from_template("mesa_triaxis")
    second = create_from_template("mesa_triaxis")

    assert first.context_id != second.context_id
    assert first.fingerprint() == second.fingerprint()
