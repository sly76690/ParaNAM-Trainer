import json
from copy import deepcopy

import pytest

from paranam.hardware_registry import triaxis_v1
from paranam.hardware_profile_store import HardwareProfileStore


@pytest.fixture
def store(tmp_path):
    return HardwareProfileStore(root=tmp_path)


@pytest.fixture
def profile():
    return triaxis_v1()


def test_register_and_reload(store, profile):

    path = store.register(profile)

    assert path.is_file()

    assert store.load(
        profile["profile_id"], 1
    ) == profile


def test_idempotent_registration(store, profile):

    first = store.register(profile)
    second = store.register(profile)

    assert first == second


def test_latest_empty(store, profile):

    assert store.latest(profile["profile_id"]) is None


def test_revision_history(store, profile):

    store.register(profile)

    updated = deepcopy(profile)
    updated["revision"] = 2

    updated["parameters"]["Bass"][
        "confirmed_values"
    ].append(4)

    store.register(updated)

    identity = profile["profile_id"]

    assert store.revisions(identity) == [1, 2]
    assert store.latest(identity) == updated
    assert store.load(identity, 1) == profile


def test_no_overwrite(store, profile):

    store.register(profile)

    changed = deepcopy(profile)

    changed["parameters"]["Bass"][
        "confirmed_values"
    ].append(4)

    with pytest.raises(ValueError, match="overwritten"):
        store.register(changed)


def test_no_skipped_revision(store, profile):

    store.register(profile)

    profile["revision"] = 3

    with pytest.raises(ValueError, match="Non-sequential"):
        store.register(profile)


def test_integrity_failure(store, profile):

    path = store.register(profile)

    envelope = json.loads(path.read_text())

    envelope["profile"]["parameters"]["Bass"][
        "acquisition_max"
    ] = 10

    path.write_text(json.dumps(envelope))

    with pytest.raises(ValueError, match="integrity"):
        store.load(profile["profile_id"], 1)


def test_invalid_identity(store):

    with pytest.raises(ValueError):
        store.directory("../outside")


@pytest.mark.parametrize("revision", [0, -1, True, 1.5])
def test_invalid_revision(store, profile, revision):

    with pytest.raises(ValueError):
        store.path(profile["profile_id"], revision)


def test_input_not_modified(store, profile):

    original = deepcopy(profile)

    store.register(profile)

    assert original == profile


def test_independent_instances(tmp_path, profile):

    first = HardwareProfileStore(root=tmp_path)
    first.register(profile)

    second = HardwareProfileStore(root=tmp_path)

    assert second.latest(profile["profile_id"]) == profile


def test_hardware_identity_immutable(store, profile):

    store.register(profile)

    profile["revision"] = 2
    profile["firmware"] = "V2"

    with pytest.raises(ValueError, match="identity"):
        store.register(profile)


def test_history_gap_detected(store, profile):

    first = store.register(profile)

    profile["revision"] = 2
    store.register(profile)

    first.unlink()

    with pytest.raises(ValueError, match="Incomplete"):
        store.latest(profile["profile_id"])
