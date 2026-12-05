"""Regression tests for geometric acquisition planning."""

from copy import deepcopy

import pytest

from paranam.acquisition_intelligence import (
    plan_acquisitions,
    normalized_distance,
)

from paranam.progressive_workflow import (
    preview_enrichment,
)

from tests.paranam.test_progressive_workflow import (
    environment,
    knob,
)


@pytest.fixture
def grid(environment):

    source, context = environment

    preview = preview_enrichment(
        source,
        context,
        [knob("Bass")],
    )

    covered = [
        dict(entry.params, Bass=5.5)
        for entry in source.entries
    ]

    return preview.project, covered


def test_session_budget(grid):

    project, covered = grid

    result = plan_acquisitions(
        project, covered, 10
    )

    assert result.total_combinations == 300
    assert result.covered_combinations == 25
    assert result.missing_combinations == 275
    assert len(result.proposals) == 10
    assert result.remaining_after_session == 265


def test_no_existing_capture_proposed(grid):

    project, covered = grid

    result = plan_acquisitions(
        project, covered, 25
    )

    assert all(
        point not in covered
        for point in result.proposals
    )


def test_unique_proposals(grid):

    project, covered = grid

    result = plan_acquisitions(
        project, covered, 25
    )

    assert len({
        tuple(point.items())
        for point in result.proposals
    }) == 25


def test_reproducibility(grid):

    project, covered = grid

    first = plan_acquisitions(
        project, covered, 10
    )

    second = plan_acquisitions(
        project, covered, 10
    )

    assert first.proposals == second.proposals


def test_prioritizes_uncovered_extreme(grid):

    project, covered = grid

    result = plan_acquisitions(
        project, covered, 1
    )

    assert result.proposals[0]["Bass"] == 0


def test_resume_session(grid):

    project, covered = grid

    first = plan_acquisitions(
        project, covered, 10
    )

    second = plan_acquisitions(
        project,
        covered + first.proposals,
        10,
    )

    assert all(
        point not in first.proposals
        for point in second.proposals
    )


def test_reserved_points_not_proposed(grid):

    project, covered = grid

    first = plan_acquisitions(
        project, covered, 10
    )

    second = plan_acquisitions(
        project,
        covered,
        10,
        reserved=first.proposals,
    )

    assert all(
        point not in first.proposals
        for point in second.proposals
    )


def test_zero_budget(grid):

    project, covered = grid

    result = plan_acquisitions(
        project, covered, 0
    )

    assert result.proposals == []
    assert result.remaining_after_session == 275


def test_grid_exhausted(grid):

    project, covered = grid

    result = plan_acquisitions(
        project, covered, 500
    )

    assert len(result.proposals) == 275
    assert result.remaining_after_session == 0


@pytest.mark.parametrize("budget", [-1, 1.5, True])
def test_invalid_budget(grid, budget):

    project, covered = grid

    with pytest.raises(ValueError):

        plan_acquisitions(
            project, covered, budget
        )


def test_grid_limit(grid):

    project, covered = grid

    with pytest.raises(ValueError, match="limit"):

        plan_acquisitions(
            project,
            covered,
            10,
            max_grid=100,
        )


def test_source_preserved(grid):

    project, covered = grid

    before_project = project.model_dump(mode="json")
    before_covered = deepcopy(covered)

    plan_acquisitions(project, covered, 10)

    assert project.model_dump(
        mode="json"
    ) == before_project

    assert covered == before_covered


def test_numeric_distance_normalization():

    axes = {
        "Gain": [0, 10],
        "Bass": [0, 5],
    }

    assert normalized_distance(
        {"Gain": 0, "Bass": 0},
        {"Gain": 10, "Bass": 5},
        axes,
    ) == 2.0


def test_switch_distance():

    assert normalized_distance(
        {"Mode": "Yellow"},
        {"Mode": "Red"},
        {"Mode": ["Yellow", "Red"]},
    ) == 1.0
