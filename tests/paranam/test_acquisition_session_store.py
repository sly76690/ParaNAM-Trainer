"""Persistence tests for acquisition session plans."""

from copy import deepcopy
import json

import pytest

from paranam.acquisition_session import plan_session

from paranam.acquisition_session_store import (
    AcquisitionSessionStore,
    fingerprint,
)

from paranam.progressive_workflow import (
    preview_enrichment,
)

from tests.paranam.test_progressive_workflow import (
    environment,
    knob,
)


@pytest.fixture
def saved_session(tmp_path, environment):

    project, context = environment

    preview = preview_enrichment(
        project,
        context,
        [knob("Bass")],
    )

    covered = [
        dict(entry.params, Bass=5.5)
        for entry in project.entries
    ]

    plan = plan_session(
        preview.project,
        covered[:20],
        covered[20:],
        10,
        validation_count=2,
    )

    store = AcquisitionSessionStore(
        tmp_path / "sessions"
    )

    identity = store.create(
        source_project=project.name,
        source_fingerprint=fingerprint(
            project.model_dump(mode="json")
        ),
        target_context=preview.context,
        target_project=preview.project,
        plan=plan,
        weights={"Bass": 2.0},
    )

    return store, identity, plan


def test_session_persisted(saved_session):

    store, identity, plan = saved_session

    assert store.path(identity).is_file()

    payload = store.load(identity)

    assert payload["session_id"] == identity
    assert payload["status"] == "planned"
    assert payload["plan"] == plan.to_dict()


def test_session_reopens(saved_session):

    store, identity, plan = saved_session

    reopened = AcquisitionSessionStore(
        store.root
    )

    assert reopened.load(identity)["plan"] == (
        plan.to_dict()
    )


def test_parameter_weights_preserved(saved_session):

    store, identity, plan = saved_session

    assert store.load(identity)["weights"] == {
        "Bass": 2.0
    }


def test_train_validation_preserved(saved_session):

    store, identity, plan = saved_session

    payload = store.load(identity)["plan"]

    assert len(payload["train"]) == 8
    assert len(payload["validation"]) == 2


def test_target_context_preserved(saved_session):

    store, identity, plan = saved_session

    context = store.load(identity)["target_context"]

    assert "Bass" in context["variable_settings"]
    assert "Bass" not in context["fixed_settings"]


def test_corrupt_session_rejected(saved_session):

    store, identity, plan = saved_session

    path = store.path(identity)

    data = json.loads(path.read_text())

    data["payload"]["plan"]["train"][0]["Bass"] = 99

    path.write_text(json.dumps(data))

    with pytest.raises(ValueError, match="integrity"):

        store.load(identity)


def test_wrong_identity_rejected(saved_session):

    store, identity, plan = saved_session

    path = store.path(identity)

    data = json.loads(path.read_text())
    data["payload"]["session_id"] = "0" * 32

    data["sha256"] = fingerprint(data["payload"])

    path.write_text(json.dumps(data))

    with pytest.raises(ValueError, match="identity"):

        store.load(identity)


@pytest.mark.parametrize("identity", [
    "../outside",
    "",
    "unknown",
    "/tmp/session",
])
def test_invalid_identity_rejected(saved_session, identity):

    store, _, _ = saved_session

    with pytest.raises(ValueError):

        store.load(identity)


def test_loaded_payload_is_independent(saved_session):

    store, identity, plan = saved_session

    before = store.load(identity)
    modified = deepcopy(before)

    modified["plan"]["train"].clear()

    assert store.load(identity) == before


def test_list_sessions(saved_session):

    store, identity, plan = saved_session

    sessions = store.list_sessions()

    assert len(sessions) == 1
    assert sessions[0]["session_id"] == identity


def test_empty_store_does_not_create_directory(tmp_path):

    root = tmp_path / "absent"

    store = AcquisitionSessionStore(root)

    assert store.list_sessions() == []
    assert not root.exists()


def test_active_storage_profile(tmp_path, monkeypatch):

    from paranam import storage

    profile = storage.Profile(
        root=str(tmp_path / "workspace"),
    )

    monkeypatch.setattr(
        storage, "active", lambda: profile
    )

    store = AcquisitionSessionStore()

    assert store.root == (
        tmp_path
        / "workspace"
        / "CaptureLibrary"
        / "AcquisitionSessions"
    )

    assert not store.root.exists()


def test_custom_library_override(tmp_path):

    from paranam import storage

    library = tmp_path / "custom_library"

    profile = storage.Profile(
        root=str(tmp_path / "workspace"),
        paths={"library": str(library)},
    )

    store = AcquisitionSessionStore.from_profile(
        profile
    )

    assert store.root == (
        library / "AcquisitionSessions"
    )


def test_storage_mounts_preserved(tmp_path):

    from paranam import storage

    profile = storage.Profile(
        root=str(tmp_path),
        mounts=[str(tmp_path / "network")],
    )

    store = AcquisitionSessionStore.from_profile(
        profile
    )

    assert store.mounts == tuple(profile.mounts)


def test_offline_storage_refused(tmp_path):

    from paranam import storage

    network = tmp_path / "offline"

    profile = storage.Profile(
        root=str(network),
        mounts=[str(network)],
    )

    store = AcquisitionSessionStore.from_profile(
        profile
    )

    with pytest.raises(OSError, match="offline"):

        store.list_sessions()

    assert not network.exists()


def test_relocated_library_resolution(tmp_path):

    from paranam import storage

    first = storage.Profile(
        root=str(tmp_path / "original"),
    )

    second = storage.Profile(
        root=str(tmp_path / "relocated"),
    )

    original = AcquisitionSessionStore.from_profile(
        first
    )

    relocated = AcquisitionSessionStore.from_profile(
        second
    )

    assert original.root != relocated.root
    assert original.root.name == relocated.root.name


def test_explicit_root_remains_independent(tmp_path):

    root = tmp_path / "isolated"

    store = AcquisitionSessionStore(root)

    assert store.root == root
    assert store.mounts == ()
    assert not root.exists()
