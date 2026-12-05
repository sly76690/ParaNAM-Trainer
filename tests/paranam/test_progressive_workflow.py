"""Tests for non-destructive enrichment previews."""

import pytest

from nam.capture.params import KnobSpec

from nam.capture.project import (
    CaptureProject,
    CaptureEntryModel,
    KnobModel,
)

from paranam.rig_context import RigContext

from paranam.progressive_workflow import (
    preview_enrichment,
)


def knob(name, minimum=0, maximum=5.5, step=0.5):

    return KnobSpec(
        name=name,
        min=minimum,
        max=maximum,
        step=step,
        default=maximum,
    )


@pytest.fixture
def environment():

    controls = [
        knob("Gain", 6, 10, 1),
        knob("Lead 2 Drive", 6, 10, 1),
    ]

    project = CaptureProject(
        name="Synthetic TriAxis",
        knobs=[
            KnobModel.from_knob_spec(control)
            for control in controls
        ],
        entries=[
            CaptureEntryModel(
                index=i,
                split="train",
                params={
                    "Gain": float(gain),
                    "Lead 2 Drive": float(lead),
                },
                y_path=f"capture_{i}.wav",
                status="captured",
            )
            for i, (gain, lead) in enumerate(
                (g, l)
                for g in range(6, 11)
                for l in range(6, 11)
            )
        ],
    )

    context = RigContext(
        name="TriAxis test context",
        hardware=[{"model": "TriAxis"}],
        variable_settings=[
            "Gain",
            "Lead 2 Drive",
        ],
        fixed_settings={
            "Bass": 5.5,
            "Treble": 4.5,
        },
        signal_chain=["Preamp"],
    ).validate()

    return project, context


def test_bass_enrichment(environment):

    project, context = environment

    result = preview_enrichment(
        project,
        context,
        [knob("Bass")],
    )

    assert result.total_combinations == 300
    assert result.historical_candidates == 25
    assert result.theoretical_remaining == 275

    assert result.axes["Bass"] == [
        i * 0.5 for i in range(12)
    ]


def test_multiple_promotions(environment):

    project, context = environment

    result = preview_enrichment(
        project,
        context,
        [
            knob("Bass"),
            knob("Treble", 0, 4.5, 0.5),
        ],
    )

    assert result.total_combinations == 3000
    assert result.historical_candidates == 25


def test_original_project_preserved(environment):

    project, context = environment

    before_project = project.model_dump(mode="json")
    before_context = context.to_dict()

    result = preview_enrichment(
        project,
        context,
        [knob("Bass")],
    )

    assert project.model_dump(mode="json") == before_project
    assert context.to_dict() == before_context

    assert result.project is not project
    assert not result.project.entries


def test_unknown_parameter_rejected(environment):

    project, context = environment

    with pytest.raises(ValueError, match="Unknown fixed"):

        preview_enrichment(
            project,
            context,
            [knob("Unknown")],
        )


def test_historical_value_outside_grid(environment):

    project, context = environment

    with pytest.raises(ValueError, match="absent from grid"):

        preview_enrichment(
            project,
            context,
            [knob("Bass", 0, 5, 1)],
        )


def test_duplicate_promotion_rejected(environment):

    project, context = environment

    with pytest.raises(ValueError, match="Duplicate"):

        preview_enrichment(
            project,
            context,
            [knob("Bass"), knob("Bass")],
        )


def test_empty_promotion_rejected(environment):

    project, context = environment

    with pytest.raises(ValueError, match="at least one"):

        preview_enrichment(
            project, context, []
        )


def test_excluded_capture_not_counted(environment):

    project, context = environment

    project.entries[0].user_metadata["sly_manager"] = {
        "state": "excluded",
    }

    result = preview_enrichment(
        project,
        context,
        [knob("Bass")],
    )

    assert result.historical_candidates == 24


def test_off_grid_source_rejected(environment):

    project, context = environment

    project.entries[0].params["Gain"] = 6.25

    result = preview_enrichment(
        project,
        context,
        [knob("Bass")],
    )

    assert result.historical_candidates == 24
    assert result.rejected_candidates == 1


def test_context_mismatch_rejected(environment):

    project, context = environment

    context.variable_settings = ["Gain"]

    with pytest.raises(ValueError, match="native controls"):

        preview_enrichment(
            project,
            context,
            [knob("Bass")],
        )


def test_historical_coordinates_exposed(environment):

    source, context = environment
    source = source.model_copy(deep=True)

    assert len(source.entries) == 25

    for index, entry in enumerate(source.entries):
        entry.split = (
            "train" if index < 20 else "validation"
        )

    preview = preview_enrichment(
        source, context, [knob("Bass")]
    )

    assert len(preview.historical_train) == 20
    assert len(preview.historical_validation) == 5

    assert all(
        point["Bass"] == 5.5
        for point in (
            preview.historical_train
            + preview.historical_validation
        )
    )


def test_historical_splits_remain_independent(environment):

    source, context = environment

    preview = preview_enrichment(
        source, context, [knob("Bass")]
    )

    train = {
        tuple(sorted(point.items()))
        for point in preview.historical_train
    }

    validation = {
        tuple(sorted(point.items()))
        for point in preview.historical_validation
    }

    assert not train & validation


def test_historical_coordinates_are_independent(environment):

    source, context = environment

    before = source.model_dump(mode="json")

    preview = preview_enrichment(
        source, context, [knob("Bass")]
    )

    preview.historical_train[0]["Gain"] = 99
    preview.historical_validation.clear()

    assert source.model_dump(mode="json") == before


def test_native_acquisition_planner_integration(environment):

    from paranam.acquisition_session import plan_session

    source, context = environment
    source = source.model_copy(deep=True)

    assert len(source.entries) == 25

    for index, entry in enumerate(source.entries):
        entry.split = (
            "train" if index < 20 else "validation"
        )

    preview = preview_enrichment(
        source, context, [knob("Bass")]
    )

    plan = plan_session(
        preview.project,
        preview.historical_train,
        preview.historical_validation,
        15,
        validation_count=3,
    )

    assert plan.existing_train == 20
    assert plan.existing_validation == 5

    assert len(plan.train) == 12
    assert len(plan.validation) == 3

    assert plan.planned_count == 15


def test_planner_excludes_historical_candidates(environment):

    from paranam.acquisition_session import plan_session
    from paranam.capture_manager import key

    source, context = environment

    preview = preview_enrichment(
        source, context, [knob("Bass")]
    )

    plan = plan_session(
        preview.project,
        preview.historical_train,
        preview.historical_validation,
        25,
        validation_count=5,
    )

    historical = {
        key(point)
        for point in (
            preview.historical_train
            + preview.historical_validation
        )
    }

    proposed = {
        key(point)
        for point in plan.train + plan.validation
    }

    assert not historical & proposed
