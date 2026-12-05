"""Tests for budgeted acquisition session planning."""

from copy import deepcopy

import pytest

from paranam.acquisition_session import plan_session
from paranam.capture_manager import key

from tests.paranam.test_acquisition_intelligence import grid
from tests.paranam.test_progressive_workflow import environment


@pytest.fixture
def session_grid(grid):

    project, covered = grid

    return project, covered[:20], covered[20:]


def test_session_budget(session_grid):

    project, train, validation = session_grid

    result = plan_session(
        project, train, validation, 15,
        validation_count=3,
    )

    assert result.planned_count == 15
    assert len(result.train) == 12
    assert len(result.validation) == 3
    assert result.existing_train == 20
    assert result.existing_validation == 5
    assert result.remaining_after_session == 260


def test_independent_validation(session_grid):

    project, train, validation = session_grid

    result = plan_session(
        project, train, validation, 20,
        validation_count=5,
    )

    training_keys = {
        key(point)
        for point in train + result.train
    }

    validation_keys = {
        key(point)
        for point in validation + result.validation
    }

    assert not training_keys & validation_keys


def test_existing_coordinates_preserved(session_grid):

    project, train, validation = session_grid

    before_train = deepcopy(train)
    before_validation = deepcopy(validation)

    plan_session(
        project, train, validation, 15,
        validation_count=3,
    )

    assert train == before_train
    assert validation == before_validation


def test_reserved_coordinates_not_repeated(session_grid):

    project, train, validation = session_grid

    first = plan_session(
        project, train, validation, 10,
        validation_count=2,
    )

    reserved = first.train + first.validation

    second = plan_session(
        project, train, validation, 10,
        validation_count=2,
        reserved=reserved,
    )

    assert not {
        key(point) for point in reserved
    } & {
        key(point)
        for point in second.train + second.validation
    }


def test_resume_after_completed_session(session_grid):

    project, train, validation = session_grid

    first = plan_session(
        project, train, validation, 10,
        validation_count=2,
    )

    second = plan_session(
        project,
        train + first.train,
        validation + first.validation,
        10,
        validation_count=2,
    )

    assert second.existing_train == 28
    assert second.existing_validation == 7

    assert not {
        key(point)
        for point in first.train + first.validation
    } & {
        key(point)
        for point in second.train + second.validation
    }


def test_zero_budget(session_grid):

    project, train, validation = session_grid

    result = plan_session(
        project, train, validation, 0
    )

    assert result.planned_count == 0
    assert result.remaining_after_session == 275


def test_validation_budget_exceeded(session_grid):

    project, train, validation = session_grid

    with pytest.raises(ValueError, match="exceeds"):

        plan_session(
            project, train, validation, 5,
            validation_count=6,
        )


def test_existing_overlap_rejected(session_grid):

    project, train, validation = session_grid

    with pytest.raises(ValueError, match="overlap"):

        plan_session(
            project,
            train,
            validation + [train[0]],
            10,
        )


def test_exhausted_grid_respects_budget(session_grid):

    project, train, validation = session_grid

    result = plan_session(
        project, train, validation, 500,
        validation_count=10,
    )

    assert result.planned_count == 275
    assert result.remaining_after_session == 0


def test_weighted_session(session_grid):

    project, train, validation = session_grid

    first = plan_session(
        project, train, validation, 15,
        validation_count=3,
        weights={"Bass": 0.1},
    )

    second = plan_session(
        project, train, validation, 15,
        validation_count=3,
        weights={"Bass": 10.0},
    )

    assert first.to_dict() != second.to_dict()


def test_session_serialization(session_grid):

    project, train, validation = session_grid

    result = plan_session(
        project, train, validation, 10,
        validation_count=2,
    )

    payload = result.to_dict()

    assert len(payload["train"]) == 8
    assert len(payload["validation"]) == 2

    payload["train"].clear()

    assert len(result.train) == 8


@pytest.mark.parametrize("value", [-1, True, 1.5])
def test_invalid_validation_count(session_grid, value):

    project, train, validation = session_grid

    with pytest.raises(ValueError):

        plan_session(
            project, train, validation, 10,
            validation_count=value,
        )
