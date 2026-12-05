"""Tests for resumable acquisition progress."""

from copy import deepcopy

import pytest

from paranam.acquisition_progress import (
    initialize_progress,
    transition,
    recover_interrupted,
    summarize_progress,
    validate_session_binding,
)

from tests.paranam.test_acquisition_session_store import (
    saved_session,
)

from tests.paranam.test_progressive_workflow import (
    environment,
)


@pytest.fixture
def prepared(saved_session):

    store, identity, plan = saved_session

    session = store.load(identity)
    progress = initialize_progress(session)

    first = next(iter(progress["items"]))

    return session, progress, first


def test_initial_progress(prepared):

    session, progress, first = prepared

    result = summarize_progress(progress)

    assert result["total"] == 10
    assert result["pending"] == 10
    assert result["verified"] == 0
    assert result["percent"] == 0


def test_stable_acquisition_identities(prepared):

    session, progress, first = prepared

    assert progress == initialize_progress(session)


def test_train_validation_preserved(prepared):

    session, progress, first = prepared

    splits = [
        item["split"]
        for item in progress["items"].values()
    ]

    assert splits.count("train") == 8
    assert splits.count("validation") == 2


def test_recording_attempt(prepared):

    _, progress, first = prepared

    result = transition(
        progress, first, "recording"
    )

    assert result["items"][first]["attempts"] == 1
    assert result["items"][first]["state"] == "recording"


def test_capture_requires_receipt(prepared):

    _, progress, first = prepared

    progress = transition(
        progress, first, "recording"
    )

    with pytest.raises(ValueError, match="receipt"):

        transition(progress, first, "captured")


def test_complete_capture_lifecycle(prepared):

    _, progress, first = prepared

    progress = transition(
        progress, first, "recording"
    )

    progress = transition(
        progress,
        first,
        "captured",
        receipt={"test_recording": "synthetic.wav"},
    )

    assert summarize_progress(progress)["captured"] == 1
    assert summarize_progress(progress)["verified"] == 0

    progress = transition(
        progress,
        first,
        "verified",
        receipt={"test_verification": True},
    )

    assert summarize_progress(progress)["verified"] == 1
    assert summarize_progress(progress)["percent"] == 10


def test_direct_verification_rejected(prepared):

    _, progress, first = prepared

    with pytest.raises(ValueError, match="transition"):

        transition(
            progress,
            first,
            "verified",
            receipt={"test": True},
        )


def test_failed_capture_can_be_retried(prepared):

    _, progress, first = prepared

    progress = transition(
        progress, first, "recording"
    )

    progress = transition(
        progress,
        first,
        "failed",
        note="Test timing failure",
    )

    progress = transition(
        progress, first, "recording"
    )

    assert progress["items"][first]["attempts"] == 2


def test_interrupted_recording_recovery(prepared):

    _, progress, first = prepared

    progress = transition(
        progress, first, "recording"
    )

    recovered = recover_interrupted(progress)

    assert recovered["items"][first]["state"] == "pending"
    assert recovered["items"][first]["attempts"] == 1


def test_skipped_capture_can_resume(prepared):

    _, progress, first = prepared

    progress = transition(
        progress,
        first,
        "skipped",
        note="Deferred",
    )

    progress = transition(
        progress, first, "pending"
    )

    assert summarize_progress(progress)["pending"] == 10


def test_transition_preserves_previous_snapshot(prepared):

    _, progress, first = prepared

    before = deepcopy(progress)

    transition(progress, first, "recording")

    assert progress == before


def test_valid_session_binding(prepared):

    session, progress, first = prepared

    assert validate_session_binding(session, progress)


def test_changed_session_rejected(prepared):

    session, progress, first = prepared

    session["plan"]["train"].clear()

    with pytest.raises(ValueError, match="fingerprint"):

        validate_session_binding(session, progress)


def test_changed_coordinates_rejected(prepared):

    session, progress, first = prepared

    progress["items"][first]["coordinates"]["Bass"] = 99

    with pytest.raises(ValueError, match="coordinates"):

        validate_session_binding(session, progress)


def test_missing_acquisition_rejected(prepared):

    session, progress, first = prepared

    del progress["items"][first]

    with pytest.raises(ValueError, match="identities"):

        validate_session_binding(session, progress)


def test_failure_reason_required(prepared):

    _, progress, first = prepared

    progress = transition(
        progress, first, "recording"
    )

    with pytest.raises(ValueError, match="reason"):

        transition(progress, first, "failed")
