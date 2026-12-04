"""Regression tests for the persistent Rig Context Registry."""

import json
import pytest

from paranam.rig_context import RigContext
from paranam.rig_context_registry import RigContextRegistry


@pytest.fixture
def registry(tmp_path):
    return RigContextRegistry(tmp_path / "storage")


@pytest.fixture
def rig():
    return RigContext(
        name="TriAxis Awake Lead",
        hardware=[{
            "make": "Mesa Boogie",
            "model": "TriAxis",
            "mode": "Lead 2 Yellow",
        }],
        fixed_settings={"Bass": 5.5},
        variable_settings=["Gain", "Lead 2 Drive"],
    ).validate()


def test_empty_registry(registry):
    assert registry.list_contexts() == []


def test_registration(registry, rig):
    path = registry.register(rig)
    assert path.is_file()
    assert registry.load(rig.context_id).to_dict() == rig.to_dict()


def test_idempotent_registration(registry, rig):
    path = registry.register(rig)
    original = path.read_bytes()
    assert registry.register(rig) == path
    assert path.read_bytes() == original
    assert len(registry.list_contexts()) == 1


def test_overwrite_rejected(registry, rig):
    path = registry.register(rig)
    original = path.read_bytes()

    rig.fixed_settings["Bass"] = 6.0

    with pytest.raises(ValueError, match="overwritten"):
        registry.register(rig)

    assert path.read_bytes() == original


def test_revision_history(registry, rig):
    registry.register(rig)

    second = rig.promote("Bass")
    registry.register(second)

    third = second.revise(name="Third revision")
    registry.register(third)

    history = registry.history(third.context_id)

    assert [item.context_id for item in history] == [
        rig.context_id,
        second.context_id,
        third.context_id,
    ]


def test_missing_parent_rejected(registry, rig):
    revision = rig.promote("Bass")

    with pytest.raises(FileNotFoundError):
        registry.register(revision)

    assert registry.list_contexts() == []


def test_integrity_failure(registry, rig):
    path = registry.register(rig)

    data = json.loads(path.read_text())
    data["context"]["fixed_settings"]["Bass"] = 9.0
    path.write_text(json.dumps(data))

    with pytest.raises(ValueError, match="integrity"):
        registry.load(rig.context_id)


def test_fingerprint_lookup(registry, rig):
    registry.register(rig)

    same_settings = rig.revise(name="Same settings")
    registry.register(same_settings)

    changed = rig.promote("Bass")
    registry.register(changed)

    matches = registry.find(rig.fingerprint())

    assert {item.context_id for item in matches} == {
        rig.context_id,
        same_settings.context_id,
    }


@pytest.mark.parametrize("identity", [
    "../outside",
    "/tmp/invalid",
    "invalid",
    "",
])
def test_invalid_identity_rejected(registry, identity):
    with pytest.raises(ValueError):
        registry.load(identity)


def test_persistence_after_reopening(registry, rig, tmp_path):
    registry.register(rig)

    reopened = RigContextRegistry(tmp_path / "storage")

    assert reopened.load(rig.context_id).to_dict() == rig.to_dict()


def test_promotion_preserves_historical_file(registry, rig):
    path = registry.register(rig)
    original = path.read_bytes()

    registry.register(rig.promote("Bass"))

    assert path.read_bytes() == original
    assert registry.load(rig.context_id).fixed_settings["Bass"] == 5.5
