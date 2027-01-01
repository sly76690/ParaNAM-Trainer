from copy import deepcopy

import pytest

from paranam.sly_hardware_inventory import (
    create_device,
    create_port,
    revise_device,
    correct_device_identity,
)

from paranam.sly_hardware_inventory_store import (
    HardwareInventoryStore,
)


@pytest.fixture
def store(tmp_path):
    return HardwareInventoryStore(root=tmp_path)


@pytest.fixture
def device(store):

    device = create_device(
        "Test Manufacturer",
        "Test Model V1",
        serial="TEST-001",
        ports=[create_port("Input", "input")],
    )

    store.register(device)

    return device


def corrected(device):

    return correct_device_identity(
        device,
        manufacturer="Test Manufacturer",
        model="Test Model",
        firmware="V1",
        reason="Correct descriptive identity",
    )


def test_valid_correction(store, device):

    updated = corrected(device)
    store.register(updated)

    assert store.latest(device["device_id"]) == updated


def test_history_preserved(store, device):

    updated = corrected(device)
    store.register(updated)

    assert store.load(device["device_id"], 1) == device
    assert store.revisions(device["device_id"]) == [1, 2]


def test_normal_revision_after_correction(store, device):

    updated = corrected(device)
    store.register(updated)

    final = revise_device(updated, notes="Documented")
    store.register(final)

    assert store.latest(device["device_id"]) == final


def test_undocumented_change_rejected(store, device):

    updated = revise_device(device, notes="Changed")
    updated["model"] = "Unrelated model"

    with pytest.raises(ValueError):
        store.register(updated)


@pytest.mark.parametrize(
    "field,value",
    [
        ("reason", ""),
        ("revision", 999),
        ("timestamp", "Invalid"),
        ("previous", {}),
        ("corrected", {}),
    ],
)
def test_invalid_correction_rejected(
    store, device, field, value
):

    updated = corrected(device)

    updated["identity_corrections"][-1][field] = value

    with pytest.raises(ValueError):
        store.register(updated)


def test_port_change_rejected(store, device):

    updated = corrected(device)
    updated["ports"] = []

    with pytest.raises(ValueError):
        store.register(updated)


def test_serial_change_rejected(store, device):

    updated = corrected(device)
    updated["serial"] = "OTHER"

    with pytest.raises(ValueError):
        store.register(updated)


def test_correction_history_preserved(store, device):

    updated = corrected(device)
    store.register(updated)

    final = revise_device(updated, notes="Changed")
    final["identity_corrections"] = []

    with pytest.raises(ValueError):
        store.register(final)


def test_multiple_corrections(store, device):

    updated = corrected(device)
    store.register(updated)

    final = correct_device_identity(
        updated,
        manufacturer="Test Manufacturer",
        model="Test Model Corrected",
        firmware="V1",
        reason="Second descriptive correction",
    )

    store.register(final)

    assert store.revisions(device["device_id"]) == [1, 2, 3]
    assert len(final["identity_corrections"]) == 2


def test_invalid_initial_history(store, device):

    other = deepcopy(device)
    other["device_id"] = "a" * 32
    other["identity_corrections"] = [{"reason": "Invalid"}]

    with pytest.raises(ValueError):
        store.register(other)
