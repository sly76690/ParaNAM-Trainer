"""Manual control of acquisition recommendations."""

from copy import deepcopy

import pytest

from paranam.acquisition_session import plan_session
from paranam.acquisition_manual_editor import (
    ManualAcquisitionEditor,
)

from tests.paranam.test_acquisition_intelligence import (
    grid,
    environment,
)


@pytest.fixture
def editor(grid):

    project, covered = grid

    plan = plan_session(
        project,
        covered,
        [],
        15,
        validation_count=3,
    )

    return ManualAcquisitionEditor(
        project,
        plan,
        existing_train=covered,
    )


def test_remove_recommendation(editor):

    editor.remove("train", 0)

    assert editor.plan.planned_count == 14

    assert editor.history[-1]["action"] == "remove"


def test_add_manual_capture(editor):

    point = deepcopy(editor.plan.train[0])

    editor.remove("train", 0)
    editor.add("train", point)

    assert editor.plan.planned_count == 15
    assert point in editor.plan.train


def test_move_to_validation(editor):

    point = deepcopy(editor.plan.train[0])

    editor.move("train", 0, "validation")

    assert point in editor.plan.validation
    assert point not in editor.plan.train
    assert len(editor.plan.train) == 11
    assert len(editor.plan.validation) == 4


def test_move_to_training(editor):

    point = deepcopy(editor.plan.validation[0])

    editor.move("validation", 0, "train")

    assert point in editor.plan.train
    assert point not in editor.plan.validation


def test_duplicate_refused(editor):

    point = editor.plan.train[0]

    with pytest.raises(ValueError, match="Duplicate"):

        editor.add("validation", point)


def test_replace_with_manual_coordinate(editor):

    point = deepcopy(editor.plan.train[1])

    editor.remove("train", 1)
    editor.replace("train", 0, point)

    assert editor.plan.train[0] == point

    assert editor.history[-1]["action"] == "replace"


def test_replace_duplicate_refused(editor):

    point = editor.plan.train[1]

    with pytest.raises(ValueError, match="Duplicate"):

        editor.replace("train", 0, point)


def test_original_plan_preserved(editor):

    original = editor.original.to_dict()

    editor.remove("train", 0)

    assert editor.original.to_dict() == original


def test_reset_recommendations(editor):

    editor.remove("train", 0)
    editor.move("validation", 0, "train")

    editor.reset()

    assert editor.plan.to_dict() == (
        editor.original.to_dict()
    )

    assert editor.history == []


def test_manual_history_persisted(editor):

    editor.move("train", 0, "validation")

    result = editor.finalize()

    metadata = result.planning_metadata[
        "manual_selection"
    ]

    assert metadata["policy"] == "human-in-control"
    assert metadata["operations"][0]["action"] == "move"


def test_budget_remains_user_controlled(editor):

    editor.remove("train", 0)

    result = editor.finalize()

    assert result.requested_budget == 15
    assert result.planned_count == 14

    assert result.planning_metadata[
        "manual_selection"
    ]["final_capture_count"] == 14


def test_existing_capture_refused(editor, grid):

    _, covered = grid

    with pytest.raises(ValueError, match="captured"):

        editor.add("train", covered[0])


def test_invalid_split_refused(editor):

    with pytest.raises(ValueError, match="split"):

        editor.remove("unknown", 0)


@pytest.mark.parametrize("index", [-1, 999, True])
def test_invalid_index_refused(editor, index):

    with pytest.raises(IndexError):

        editor.remove("train", index)


def test_invalid_coordinate_refused(editor):

    point = deepcopy(editor.plan.train[0])

    point["Bass"] = float("nan")

    with pytest.raises(ValueError):

        editor.replace("train", 0, point)


def test_finalized_plan_is_independent(editor):

    result = editor.finalize()

    result.train.clear()

    assert len(editor.plan.train) == 12


def test_remaining_count_updated(editor):

    previous = editor.plan.remaining_after_session

    editor.remove("train", 0)

    assert editor.plan.remaining_after_session == (
        previous + 1
    )
