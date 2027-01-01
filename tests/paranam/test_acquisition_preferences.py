"""Non-restrictive acquisition preferences."""

from copy import deepcopy

import pytest

from paranam.acquisition_intelligence import (
    plan_acquisitions,
    preference_score,
)

from paranam.hardware_registry import triaxis_v1

from tests.paranam.test_acquisition_intelligence import (
    grid,
    environment,
)


@pytest.fixture
def profile():
    return triaxis_v1()


def test_neutral_mode_preserves_original_algorithm(grid, profile):

    project, covered = grid

    original = plan_acquisitions(
        project, covered, 20
    )

    neutral = plan_acquisitions(
        project, covered, 20,
        hardware_profile=profile,
        preference_strength=0,
    )

    assert original.proposals == neutral.proposals


def test_preference_score(profile):

    assert preference_score(
        {"Bass": 4}, profile
    ) == 1.0

    assert preference_score(
        {"Bass": 10}, profile
    ) == 0.0


def test_preferences_disabled(profile):

    profile["parameters"]["Bass"][
        "priority_enabled"
    ] = False

    assert preference_score(
        {"Bass": 4}, profile
    ) == 0.0


def test_unknown_parameter_is_neutral(profile):

    assert preference_score(
        {"Unknown": 8}, profile
    ) == 0.0


def test_preferences_preserve_entire_grid(grid, profile):

    project, covered = grid

    neutral = plan_acquisitions(
        project, covered, 500
    )

    preferred = plan_acquisitions(
        project, covered, 500,
        hardware_profile=profile,
        preference_strength=1,
    )

    def identities(points):
        return {
            tuple(sorted(point.items()))
            for point in points
        }

    assert identities(
        preferred.proposals
    ) == identities(neutral.proposals)

    assert preferred.eligible_combinations == (
        neutral.eligible_combinations
    )

    assert preferred.remaining_after_session == 0


def test_preferences_change_recommendations(grid, profile):

    project, covered = grid

    for parameter in profile["parameters"].values():
        parameter["priority_enabled"] = False

    bass = profile["parameters"]["Bass"]

    bass["priority_enabled"] = True
    bass["acquisition_min"] = 5
    bass["acquisition_max"] = 10

    neutral = plan_acquisitions(
        project, [], 10
    )

    preferred = plan_acquisitions(
        project, [], 10,
        hardware_profile=profile,
        preference_strength=1,
    )

    assert neutral.proposals != preferred.proposals


def test_preferences_preserve_source(grid, profile):

    project, covered = grid

    original = deepcopy(profile)

    plan_acquisitions(
        project, covered, 10,
        hardware_profile=profile,
        preference_strength=0.5,
    )

    assert profile == original


@pytest.mark.parametrize(
    "strength",
    [-1, 1.1, True, float("nan"), float("inf"), "high"],
)
def test_invalid_strength(grid, profile, strength):

    project, covered = grid

    with pytest.raises(ValueError, match="strength"):

        plan_acquisitions(
            project, covered, 10,
            hardware_profile=profile,
            preference_strength=strength,
        )


def test_deterministic_preference_scoring(grid, profile):

    project, covered = grid

    options = {
        "hardware_profile": profile,
        "preference_strength": 0.75,
    }

    first = plan_acquisitions(
        project, covered, 20, **options
    )

    second = plan_acquisitions(
        project, covered, 20, **options
    )

    assert first.proposals == second.proposals
