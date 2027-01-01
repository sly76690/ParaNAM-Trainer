"""Human-controlled preferences for acquisition sessions."""

from copy import deepcopy

import pytest

from paranam.acquisition_session import plan_session
from paranam.hardware_registry import triaxis_v1

from tests.paranam.test_acquisition_intelligence import (
    grid,
    environment,
)


@pytest.fixture
def profile():

    result = triaxis_v1()

    for parameter in result["parameters"].values():
        parameter["priority_enabled"] = False

    bass = result["parameters"]["Bass"]

    bass["priority_enabled"] = True
    bass["acquisition_min"] = 5
    bass["acquisition_max"] = 10

    return result


def test_neutral_session_preserves_original(grid, profile):

    project, covered = grid

    original = plan_session(
        project, covered, [], 15,
        validation_count=3,
    )

    neutral = plan_session(
        project, covered, [], 15,
        validation_count=3,
        hardware_profile=profile,
        preference_strength=0,
    )

    result = neutral.to_dict()
    assert result.pop("planning_metadata")
    assert original.to_dict() == result


def test_independent_validation_default(grid, profile):

    project, covered = grid

    neutral = plan_session(
        project, covered, [], 15,
        validation_count=3,
    )

    preferred = plan_session(
        project, covered, [], 15,
        validation_count=3,
        hardware_profile=profile,
        preference_strength=1,
    )

    assert preferred.validation == neutral.validation


def test_preferred_session_budget(grid, profile):

    project, covered = grid

    session = plan_session(
        project, covered, [], 15,
        validation_count=3,
        hardware_profile=profile,
        preference_strength=1,
    )

    assert len(session.train) == 12
    assert len(session.validation) == 3
    assert session.planned_count == 15


def test_train_validation_separation(grid, profile):

    project, covered = grid

    session = plan_session(
        project, covered, [], 30,
        validation_count=6,
        hardware_profile=profile,
        preference_strength=1,
        validation_preference_strength=1,
    )

    assert all(
        point not in session.validation
        for point in session.train
    )


def test_validation_preferences_are_optional(grid, profile):

    project, covered = grid

    neutral = plan_session(
        project, [], [], 15,
        validation_count=3,
    )

    preferred = plan_session(
        project, [], [], 15,
        validation_count=3,
        hardware_profile=profile,
        validation_preference_strength=1,
    )

    assert neutral.validation != preferred.validation


def test_session_keeps_full_domain(grid, profile):

    project, covered = grid

    neutral = plan_session(
        project, covered, [], 500,
        validation_count=5,
    )

    preferred = plan_session(
        project, covered, [], 500,
        validation_count=5,
        hardware_profile=profile,
        preference_strength=1,
    )

    def identities(session):

        return {
            tuple(sorted(point.items()))
            for point in session.train + session.validation
        }

    assert identities(neutral) == identities(preferred)
    assert preferred.remaining_after_session == 0


def test_session_preserves_profile(grid, profile):

    project, covered = grid
    original = deepcopy(profile)

    plan_session(
        project, covered, [], 15,
        validation_count=3,
        hardware_profile=profile,
        preference_strength=0.75,
    )

    assert profile == original


@pytest.mark.parametrize(
    "strength",
    [-1, 2, True, float("nan")],
)
def test_invalid_validation_strength(grid, profile, strength):

    project, covered = grid

    with pytest.raises(ValueError, match="strength"):

        plan_session(
            project, covered, [], 15,
            validation_count=3,
            hardware_profile=profile,
            validation_preference_strength=strength,
        )
