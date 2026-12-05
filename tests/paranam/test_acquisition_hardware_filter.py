"""Physical compatibility without musical restrictions."""

from copy import deepcopy

import pytest

from paranam.acquisition_intelligence import plan_acquisitions
from paranam.acquisition_session import plan_session
from paranam.hardware_registry import triaxis_v1

from tests.paranam.test_acquisition_intelligence import (
    grid,
    environment,
)


def profile_excluding_bass_zero():

    profile = triaxis_v1()

    bass = profile["parameters"]["Bass"]

    bass["confirmed_values"].remove(0)
    bass["excluded_values"].append(0)

    return profile


def test_known_impossible_positions_are_not_proposed(grid):

    project, covered = grid

    result = plan_acquisitions(
        project,
        covered,
        500,
        hardware_profile=profile_excluding_bass_zero(),
    )

    assert result.proposals

    assert all(
        point["Bass"] != 0
        for point in result.proposals
    )


def test_physical_filter_reduces_eligible_grid(grid):

    project, covered = grid

    original = plan_acquisitions(
        project, covered, 10
    )

    filtered = plan_acquisitions(
        project, covered, 10,
        hardware_profile=profile_excluding_bass_zero(),
    )

    assert filtered.total_combinations == (
        original.total_combinations
    )

    assert filtered.eligible_combinations < (
        original.eligible_combinations
    )


def test_unverified_positions_remain_available(grid):

    project, covered = grid

    profile = triaxis_v1()

    result = plan_acquisitions(
        project, covered, 500,
        hardware_profile=profile,
    )

    assert any(
        point["Bass"] == 4
        for point in result.proposals
    )


def test_preferences_do_not_remove_positions(grid):

    project, covered = grid

    profile = triaxis_v1()

    profile["parameters"]["Bass"]["acquisition_max"] = 1

    result = plan_acquisitions(
        project, covered, 500,
        hardware_profile=profile,
        preference_strength=1,
    )

    assert any(
        point["Bass"] > 1
        for point in result.proposals
    )


def test_validation_respects_physical_constraints(grid):

    project, covered = grid

    session = plan_session(
        project, covered, [], 30,
        validation_count=6,
        hardware_profile=profile_excluding_bass_zero(),
    )

    assert all(
        point["Bass"] != 0
        for point in session.train + session.validation
    )


def test_hardware_profile_remains_unchanged(grid):

    project, covered = grid

    profile = profile_excluding_bass_zero()
    original = deepcopy(profile)

    plan_acquisitions(
        project, covered, 20,
        hardware_profile=profile,
    )

    assert profile == original
