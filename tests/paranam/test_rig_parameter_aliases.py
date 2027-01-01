"""Hardware parameter alias regression tests."""

import pytest

from paranam.rig_parameter_aliases import (
    canonical_name,
    resolve_template_controls,
)


@pytest.mark.parametrize("name, expected", [
    ("Lead2", "Lead 2 Drive"),
    ("Lead 2", "Lead 2 Drive"),
    ("Lead 2 Drive", "Lead 2 Drive"),
    ("Lead1", "Lead 1 Drive"),
    ("DynamicVoice", "Dynamic Voice"),
    ("Mid", "Middle"),
    ("Gain", "Gain"),
    ("Drive", "Drive"),
    ("Custom Control", "Custom Control"),
])
def test_triaxis_aliases(name, expected):

    assert canonical_name(
        "mesa_triaxis", name
    ) == expected


def test_generic_template_no_alias():

    assert canonical_name(
        "generic", "Lead2"
    ) == "Lead2"


def test_original_project_names_preserved():

    result = resolve_template_controls(
        "mesa_triaxis",
        ["Gain", "Lead 2 Drive", "Bass"],
        ["Gain", "Lead2"],
    )

    assert result["variables"] == [
        "Gain", "Lead2"
    ]

    assert result["unknown"] == ["Bass"]

    assert result["mapping"]["Lead 2 Drive"] == (
        "Lead2"
    )


def test_ambiguous_aliases_rejected():

    with pytest.raises(ValueError, match="Ambiguous"):

        resolve_template_controls(
            "mesa_triaxis",
            ["Lead 2 Drive"],
            ["Lead2", "Lead 2 Drive"],
        )


def test_custom_control_preserved():

    result = resolve_template_controls(
        "mesa_triaxis",
        ["Gain", "Bass"],
        ["Gain", "Power Amp"],
    )

    assert result["variables"] == [
        "Gain", "Power Amp"
    ]

    assert result["unknown"] == ["Bass"]


def test_triaxis_template_with_native_alias():

    from paranam.rig_templates import (
        create_from_template,
        parameter_rows,
    )

    rig = create_from_template(
        "mesa_triaxis",
        ["Gain", "Lead2"],
    )

    assert rig.variable_settings == [
        "Gain", "Lead2"
    ]

    assert "Lead 2 Drive" not in rig.unknown_settings

    assert len(parameter_rows(rig)) == 9
    assert len(rig.unknown_settings) == 7


def test_template_rejects_ambiguous_controls():

    from paranam.rig_templates import (
        create_from_template,
    )

    with pytest.raises(ValueError, match="Ambiguous"):

        create_from_template(
            "mesa_triaxis",
            ["Lead2", "Lead 2 Drive"],
        )


def test_import_preserves_native_alias():

    from paranam.rig_project_import import (
        import_project_data,
    )

    data = {
        "name": "Alias import test",
        "knobs": [
            {
                "name": "Gain",
                "min": 6,
                "max": 10,
                "step": 1,
            },
            {
                "name": "Lead2",
                "min": 6,
                "max": 10,
                "step": 1,
            },
        ],
    }

    result = import_project_data(
        data, "mesa_triaxis"
    )

    context = result["context"]

    assert context.variable_settings == [
        "Gain", "Lead2"
    ]

    assert "Lead 2 Drive" not in (
        context.unknown_settings
    )

    assert len(context.unknown_settings) == 7
    assert result["controls"][1]["name"] == "Lead2"
