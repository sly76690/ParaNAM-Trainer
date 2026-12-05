"""Persistent acquisition decision provenance."""

from copy import deepcopy

import pytest

from paranam.acquisition_session import (
    SessionPlan,
    plan_session,
)

from paranam.acquisition_session_store import (
    AcquisitionSessionStore,
    fingerprint,
)

from paranam.rig_context_registry import payload_hash
from paranam.hardware_registry import triaxis_v1
from paranam.progressive_workflow import preview_enrichment

from tests.paranam.test_progressive_workflow import (
    environment,
    knob,
)


@pytest.fixture
def prepared(environment):

    source, context = environment

    preview = preview_enrichment(
        source, context, [knob("Bass")]
    )

    profile = triaxis_v1()

    plan = plan_session(
        preview.project,
        [],
        [],
        15,
        validation_count=3,
        hardware_profile=profile,
        preference_strength=0.75,
        validation_preference_strength=0.25,
        weights={"Bass": 2.0},
    )

    return source, preview, profile, plan


def test_legacy_serialization():

    plan = SessionPlan()

    assert "planning_metadata" not in plan.to_dict()


def test_algorithm_identified(prepared):

    _, _, _, plan = prepared

    assert plan.planning_metadata["algorithm"] == (
        "geometric-maximin-advisory-v1"
    )


def test_human_control_policy(prepared):

    _, _, _, plan = prepared

    metadata = plan.planning_metadata

    assert metadata["policy"] == "human-in-control"
    assert metadata["preferences_are_restrictive"] is False


def test_hardware_revision_and_hash(prepared):

    _, _, profile, plan = prepared

    reference = plan.planning_metadata["hardware_profile"]

    assert reference["profile_id"] == profile["profile_id"]
    assert reference["revision"] == profile["revision"]
    assert reference["sha256"] == payload_hash(profile)


def test_hardware_snapshot_preserved(prepared):

    _, _, profile, plan = prepared

    original = deepcopy(profile)

    profile["parameters"]["Bass"]["acquisition_max"] = 10

    assert plan.planning_metadata[
        "hardware_profile"
    ]["snapshot"] == original


def test_preference_strengths_preserved(prepared):

    _, _, _, plan = prepared

    metadata = plan.planning_metadata

    assert metadata["preference_strength"] == 0.75
    assert metadata["validation_preference_strength"] == 0.25


def test_weights_preserved(prepared):

    _, _, _, plan = prepared

    assert plan.planning_metadata["weights"] == {
        "Bass": 2.0
    }


def test_serialized_metadata_independent(prepared):

    _, _, _, plan = prepared

    result = plan.to_dict()

    result["planning_metadata"].clear()

    assert plan.planning_metadata


def test_session_metadata_roundtrip(tmp_path, prepared):

    source, preview, profile, plan = prepared

    store = AcquisitionSessionStore(
        tmp_path / "sessions"
    )

    identity = store.create(
        source_project=source.name,
        source_fingerprint=fingerprint(
            source.model_dump(mode="json")
        ),
        target_context=preview.context,
        target_project=preview.project,
        plan=plan,
        weights={"Bass": 2.0},
    )

    reopened = AcquisitionSessionStore(store.root)

    payload = reopened.load(identity)

    assert payload["plan"]["planning_metadata"] == (
        plan.planning_metadata
    )


def test_plan_reconstruction(prepared):

    _, _, _, plan = prepared

    reopened = SessionPlan(**plan.to_dict())

    assert reopened.to_dict() == plan.to_dict()


def test_neutral_profile_still_recorded(prepared):

    _, preview, profile, _ = prepared

    plan = plan_session(
        preview.project,
        [],
        [],
        5,
        hardware_profile=profile,
    )

    metadata = plan.planning_metadata

    assert metadata["preference_strength"] == 0
    assert metadata["hardware_profile"]["snapshot"] == profile
