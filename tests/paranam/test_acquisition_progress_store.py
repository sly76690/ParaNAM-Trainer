"""Regression tests for durable acquisition progress."""

import json

import pytest

from paranam.acquisition_progress_store import (
    AcquisitionProgressStore,
)

from paranam.acquisition_progress import (
    summarize_progress,
)

from paranam.acquisition_session_store import (
    AcquisitionSessionStore,
)

from tests.paranam.test_acquisition_session_store import (
    saved_session,
)

from tests.paranam.test_progressive_workflow import (
    environment,
)


@pytest.fixture
def persistent(saved_session):

    sessions, identity, plan = saved_session

    store = AcquisitionProgressStore(sessions)

    initial = store.initialize(identity)

    first = next(
        iter(initial["progress"]["items"])
    )

    return store, identity, first


def test_initial_snapshot_persisted(persistent):

    store, identity, first = persistent

    payload = store.load(identity)

    assert payload["revision"] == 0

    assert summarize_progress(
        payload["progress"]
    )["pending"] == 10


def test_reopen_preserves_progress(persistent):

    store, identity, first = persistent

    store.advance(
        identity, first, "recording",
        expected_revision=0,
    )

    reopened = AcquisitionProgressStore(
        AcquisitionSessionStore(
            store.sessions.root
        )
    )

    payload = reopened.load(identity)

    assert payload["revision"] == 1

    assert payload["progress"]["items"][first][
        "state"
    ] == "recording"


def test_reinitialization_does_not_reset(persistent):

    store, identity, first = persistent

    updated = store.advance(
        identity, first, "recording",
        expected_revision=0,
    )

    assert store.initialize(identity) == updated


def test_stale_revision_rejected(persistent):

    store, identity, first = persistent

    store.advance(
        identity, first, "recording",
        expected_revision=0,
    )

    with pytest.raises(ValueError, match="conflict"):

        store.advance(
            identity, first, "pending",
            expected_revision=0,
        )

    assert store.load(identity)["revision"] == 1


def test_failed_transition_preserves_disk(persistent):

    store, identity, first = persistent

    path = store.path(identity)
    before = path.read_bytes()

    with pytest.raises(ValueError, match="transition"):

        store.advance(
            identity, first, "verified",
            expected_revision=0,
            receipt={"synthetic": True},
        )

    assert path.read_bytes() == before


def test_progress_corruption_detected(persistent):

    store, identity, first = persistent

    path = store.path(identity)

    envelope = json.loads(path.read_text())

    envelope["payload"]["revision"] = 99

    path.write_text(json.dumps(envelope))

    with pytest.raises(ValueError, match="integrity"):

        store.load(identity)


def test_original_session_is_preserved(persistent):

    store, identity, first = persistent

    path = store.sessions.path(identity)
    before = path.read_bytes()

    store.advance(
        identity, first, "recording",
        expected_revision=0,
    )

    assert path.read_bytes() == before


def test_capture_and_verification_persisted(persistent):

    store, identity, first = persistent

    store.advance(
        identity, first, "recording",
        expected_revision=0,
    )

    store.advance(
        identity, first, "captured",
        expected_revision=1,
        receipt={"test_recording": "synthetic.wav"},
    )

    store.advance(
        identity, first, "verified",
        expected_revision=2,
        receipt={"test_verification": True},
    )

    payload = store.load(identity)

    assert payload["revision"] == 3

    assert summarize_progress(
        payload["progress"]
    )["verified"] == 1

    assert len(
        payload["progress"]["items"][first]["history"]
    ) == 3


def test_interrupted_recording_preserved(persistent):

    store, identity, first = persistent

    store.advance(
        identity, first, "recording",
        expected_revision=0,
    )

    payload = store.load(identity)

    assert payload["progress"]["items"][first][
        "state"
    ] == "recording"

    store.advance(
        identity, first, "pending",
        expected_revision=1,
        note="Interrupted recording reviewed",
    )

    assert summarize_progress(
        store.load(identity)["progress"]
    )["pending"] == 10


def test_atomic_write_failure_preserves_previous_snapshot(
    persistent, monkeypatch
):

    store, identity, first = persistent

    path = store.path(identity)
    before = path.read_bytes()

    def fail_replace(*args):
        raise OSError("Simulated storage failure")

    monkeypatch.setattr(
        "paranam.acquisition_progress_store.os.replace",
        fail_replace,
    )

    with pytest.raises(OSError, match="storage failure"):

        store.advance(
            identity, first, "recording",
            expected_revision=0,
        )

    assert path.read_bytes() == before

    assert not list(
        path.parent.glob(".progress-*.tmp")
    )


def test_returned_snapshot_is_independent(persistent):

    store, identity, first = persistent

    payload = store.load(identity)

    payload["progress"]["items"].clear()

    assert len(
        store.load(identity)["progress"]["items"]
    ) == 10


@pytest.mark.parametrize("revision", [-1, True, 0.5])
def test_invalid_expected_revision(persistent, revision):

    store, identity, first = persistent

    with pytest.raises(ValueError, match="revision"):

        store.advance(
            identity, first, "recording",
            expected_revision=revision,
        )
