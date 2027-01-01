import json
from copy import deepcopy

import pytest

from paranam.sly_hardware_inventory import (
    create_device,
    create_port,
    revise_device,
)
from paranam.sly_hardware_inventory_store import HardwareInventoryStore
from paranam.hardware_registry import triaxis_v1
from paranam.sly_rig_setup import hardware_reference


@pytest.fixture
def store(tmp_path):
    return HardwareInventoryStore(root=tmp_path)


@pytest.fixture
def device():
    return create_device(
        "Test Manufacturer",
        "Test Interface",
        category="audio_interface",
        ports=[
            create_port("Output 1", "output"),
            create_port("Input 1", "input"),
        ],
    )


def test_register_and_reload(store, device):
    path = store.register(device)
    assert path.is_file()
    assert store.load(device["device_id"], 1) == device


def test_idempotent_registration(store, device):
    assert store.register(device) == store.register(device)


def test_empty_inventory(store):
    assert store.list_devices() == ([], [])


def test_revision_history(store, device):
    store.register(device)
    updated = revise_device(device, notes="Updated")
    store.register(updated)
    identity = device["device_id"]
    assert store.revisions(identity) == [1, 2]
    assert store.latest(identity) == updated
    assert store.load(identity, 1) == device


def test_no_overwrite(store, device):
    store.register(device)
    changed = deepcopy(device)
    changed["notes"] = "Changed"
    with pytest.raises(ValueError, match="overwritten"):
        store.register(changed)


def test_no_skipped_revision(store, device):
    device["revision"] = 3
    with pytest.raises(ValueError, match="Non-sequential"):
        store.register(device)


def test_integrity_failure(store, device):
    path = store.register(device)
    envelope = json.loads(path.read_text())
    envelope["device"]["notes"] = "Corrupted"
    path.write_text(json.dumps(envelope))
    with pytest.raises(ValueError, match="integrity"):
        store.load(device["device_id"], 1)


def test_invalid_identity(store):
    with pytest.raises(ValueError):
        store.directory("../outside")


@pytest.mark.parametrize("revision", [0, -1, True, 1.5])
def test_invalid_revision(store, device, revision):
    with pytest.raises(ValueError):
        store.path(device["device_id"], revision)


def test_input_not_modified(store, device):
    original = deepcopy(device)
    store.register(device)
    assert device == original


def test_independent_instances(tmp_path, device):
    first = HardwareInventoryStore(root=tmp_path)
    first.register(device)
    second = HardwareInventoryStore(root=tmp_path)
    assert second.latest(device["device_id"]) == device


def test_identity_immutable(store, device):
    store.register(device)
    updated = revise_device(device, notes="Updated")
    updated["model"] = "Other model"
    with pytest.raises(ValueError, match="identity"):
        store.register(updated)


def test_history_gap(store, device):
    first = store.register(device)
    store.register(revise_device(device, notes="Updated"))
    first.unlink()
    with pytest.raises(ValueError, match="Incomplete"):
        store.latest(device["device_id"])


def test_list_devices(store, device):
    store.register(device)
    devices, errors = store.list_devices()
    assert devices == [device]
    assert errors == []


def test_profile_reference(store):
    profile = triaxis_v1()
    store.hardware_store.register(profile)

    device = create_device(
        profile["manufacturer"],
        profile["model"],
        firmware=profile["firmware"],
        profile_ref=hardware_reference(profile),
    )

    store.register(device)

    assert store.resolve_profile(device) == profile


def test_profile_fingerprint_failure(store):
    profile = triaxis_v1()
    store.hardware_store.register(profile)

    reference = hardware_reference(profile)
    reference["sha256"] = "0" * 64

    device = create_device(
        profile["manufacturer"],
        profile["model"],
        firmware=profile["firmware"],
        profile_ref=reference,
    )

    with pytest.raises(ValueError, match="integrity"):
        store.register(device)


def test_profile_identity_mismatch(store):
    profile = triaxis_v1()
    store.hardware_store.register(profile)

    device = create_device(
        "Other manufacturer",
        profile["model"],
        firmware=profile["firmware"],
        profile_ref=hardware_reference(profile),
    )

    with pytest.raises(ValueError, match="mismatch"):
        store.register(device)


def test_corrupt_inventory_listing(store, device):
    path = store.register(device)
    path.write_text("{}")

    devices, errors = store.list_devices()

    assert devices == []
    assert len(errors) == 1
