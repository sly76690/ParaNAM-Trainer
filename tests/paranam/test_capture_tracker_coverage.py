"""Parametric coverage regression tests."""

import pytest

from nam.capture.params import KnobSpec, SwitchSpec
from nam.capture.plan_rules import PlanRule
from nam.capture.project import CaptureEntryModel, KnobModel
from paranam.capture_tracker import parameter_axes, parameter_coverage


def configure(workspace, controls):
    workspace.project.knobs = [
        KnobModel.from_knob_spec(c) for c in controls
    ]
    workspace.project.entries = []
    workspace.project.plan_rules = []
    return workspace


def record(workspace, params, split="train", available=True):
    index = len(workspace.project.entries)

    entry = CaptureEntryModel(
        index=index,
        split=split,
        params=params,
        y_path=f"captures/tracker_test_{index}.wav",
        status="captured",
    )

    workspace.project.entries.append(entry)

    if available:
        path = workspace.directory / entry.y_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"synthetic test recording")

    return entry


def test_custom_values(workspace):
    ws = configure(workspace, [
        KnobSpec(
            "Gain", 6, 10,
            allowed_values=(6, 6.5, 7, 8, 9, 10)
        )
    ])

    assert parameter_axes(ws)["Gain"] == (
        6, 6.5, 7, 8, 9, 10
    )

    assert parameter_coverage(ws)["total"] == 6


def test_three_dimensions(workspace):
    ws = configure(workspace, [
        KnobSpec("Gain", 6, 10, step=1),
        KnobSpec("Lead2", 6, 10, step=1),
        KnobSpec("Bass", 3, 5, step=1),
    ])

    result = parameter_coverage(ws)

    assert result["total"] == 75
    assert result["missing"] == 75


def test_recorded_coverage(workspace):
    ws = configure(workspace, [
        KnobSpec("Gain", 6, 10, step=1),
        KnobSpec("Bass", 3, 5, step=1),
    ])

    record(ws, {"Gain": 6, "Bass": 3})
    record(ws, {"Gain": 7, "Bass": 4}, "validation")

    result = parameter_coverage(ws)

    assert result["total"] == 15
    assert result["covered"] == 2
    assert result["train"] == 1
    assert result["validation"] == 1
    assert result["missing"] == 13


def test_duplicate_settings(workspace):
    ws = configure(workspace, [
        KnobSpec("Gain", 6, 10, step=1)
    ])

    record(ws, {"Gain": 6})
    record(ws, {"Gain": 6}, "validation")

    assert parameter_coverage(ws)["covered"] == 1


def test_fixed_dimension(workspace):
    ws = configure(workspace, [
        KnobSpec("Gain", 6, 10, step=1),
        KnobSpec("Bass", 3, 5, step=1),
    ])

    record(ws, {"Gain": 6, "Bass": 3})
    record(ws, {"Gain": 7, "Bass": 4})

    result = parameter_coverage(ws, fixed={"Bass": 3})

    assert result["total"] == 5
    assert result["covered"] == 1
    assert result["missing"] == 4


def test_switch_dimension(workspace):
    ws = configure(workspace, [
        KnobSpec("Gain", 6, 10, step=1),
        SwitchSpec("Deep", ("Off", "On")),
    ])

    record(ws, {"Gain": 8, "Deep": "On"})

    result = parameter_coverage(ws)

    assert result["total"] == 10
    assert result["covered"] == 1


def test_avoid_rule(workspace):
    ws = configure(workspace, [
        KnobSpec("Gain", 6, 10, step=1)
    ])

    ws.project.plan_rules = [
        PlanRule(
            controls=("Gain",),
            operator=">",
            value=8,
            kind="avoid",
        )
    ]

    result = parameter_coverage(ws)

    assert result["total"] == 5
    assert result["allowed"] == 3
    assert result["forbidden"] == 2


def test_missing_audio(workspace):
    ws = configure(workspace, [
        KnobSpec("Gain", 6, 10, step=1)
    ])

    record(ws, {"Gain": 6}, available=False)

    assert parameter_coverage(ws)["covered"] == 0


def test_off_grid(workspace):
    ws = configure(workspace, [
        KnobSpec("Gain", 6, 10, step=1)
    ])

    record(ws, {"Gain": 6.5})

    result = parameter_coverage(ws)

    assert result["off_grid"] == 1
    assert result["covered"] == 0


def test_large_grid(workspace):
    ws = configure(workspace, [
        KnobSpec(f"Control{i}", 0, 10, step=1)
        for i in range(9)
    ])

    result = parameter_coverage(ws)

    assert result["total"] == 11 ** 9
    assert result["missing"] == 11 ** 9


def test_invalid_filter(workspace):
    ws = configure(workspace, [
        KnobSpec("Gain", 6, 10, step=1)
    ])

    with pytest.raises(ValueError):
        parameter_coverage(ws, fixed={"Gain": 99})
