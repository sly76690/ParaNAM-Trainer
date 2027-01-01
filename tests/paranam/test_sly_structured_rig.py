"""SLY structured rig persistence and historical integrity."""

from copy import deepcopy
import json

import pytest

from paranam.hardware_registry import triaxis_v1

from paranam.sly_hardware_inventory import (
    create_device,
    create_port,
    revise_device,
)

from paranam.sly_hardware_inventory_store import (
    HardwareInventoryStore,
)

from paranam.sly_rig_setup import (
    create_setup,
    revise_setup,
    hardware_reference,
    attach_signal_chain,
    resolve_structured_chain,
    documentation_gaps,
)

from paranam.sly_rig_setup_store import RigSetupStore

from paranam.sly_signal_chain import (
    create_stage,
    create_chain,
)


@pytest.fixture
def rig(tmp_path):

    registry = RigSetupStore(root=tmp_path)

    inventory = HardwareInventoryStore(
        hardware_store=registry.hardware_store
    )

    profile = triaxis_v1()
    registry.hardware_store.register(profile)

    interface = create_device(
        "Demo", "Interface",
        category="audio_interface",
        ports=[
            create_port(
                "Line Out", "output",
                signal_type="line", connector="TRS",
            ),
            create_port(
                "Line In", "input",
                signal_type="line", connector="TRS",
            ),
        ],
    )

    target = create_device(
        profile["manufacturer"],
        profile["model"],
        firmware=profile["firmware"],
        serial="TEST-001",
        category="preamp",
        profile_ref=hardware_reference(profile),
        ports=[
            create_port(
                "Input", "input",
                signal_type="line", connector="TRS",
            ),
            create_port(
                "Output", "output",
                signal_type="line", connector="TRS",
            ),
        ],
    )

    inventory.register(interface)
    inventory.register(target)

    legacy = create_setup(
        "Demo rig",
        profile,
        serial="TEST-001",
        mode="Test mode",
        signal_chain=["Interface", "Preamp", "Interface"],
    )

    chain = create_chain([
        create_stage(
            interface, "source",
            output_port_id=interface["ports"][0]["port_id"],
        ),
        create_stage(
            target, "target",
            input_port_id=target["ports"][0]["port_id"],
            output_port_id=target["ports"][1]["port_id"],
        ),
        create_stage(
            interface, "recording",
            input_port_id=interface["ports"][1]["port_id"],
        ),
    ])

    setup = attach_signal_chain(
        legacy, chain, inventory
    )

    return registry, inventory, setup, legacy, interface, target


def test_shared_storage_profile(rig):
    registry, inventory, *_ = rig

    assert inventory.hardware_store is registry.hardware_store
    assert inventory.storage_profile is registry.storage_profile
    assert inventory.root.parent == registry.root.parent


def test_structured_chain_attached(rig):
    _, _, setup, *_ = rig

    assert len(setup["structured_signal_chain"]["stages"]) == 3
    assert len(setup["signal_chain"]) == 3


def test_attachment_preserves_legacy_input(rig):
    _, _, setup, legacy, *_ = rig

    assert "structured_signal_chain" not in legacy
    assert setup["setup_id"] == legacy["setup_id"]


def test_save_and_reload(rig):
    registry, _, setup, *_ = rig

    path = registry.register(setup)

    assert path.is_file()
    assert registry.load(setup["setup_id"], 1) == setup


def test_latest_rig(rig):
    registry, _, setup, *_ = rig

    registry.register(setup)

    assert registry.latest(setup["setup_id"]) == setup


def test_list_rigs(rig):
    registry, _, setup, *_ = rig

    registry.register(setup)

    setups, errors = registry.list_setups()

    assert setups == [setup]
    assert errors == []


def test_idempotent_save(rig):
    registry, _, setup, *_ = rig

    first = registry.register(setup)
    second = registry.register(setup)

    assert first == second


def test_revision_history(rig):
    registry, _, setup, *_ = rig

    registry.register(setup)

    updated = revise_setup(setup, name="Updated rig")

    registry.register(updated)

    assert registry.revisions(setup["setup_id"]) == [1, 2]
    assert registry.load(setup["setup_id"], 1) == setup
    assert registry.latest(setup["setup_id"]) == updated


def test_no_overwrite(rig):
    registry, _, setup, *_ = rig

    registry.register(setup)

    altered = deepcopy(setup)
    altered["name"] = "Unauthorized modification"

    with pytest.raises(ValueError, match="overwritten"):
        registry.register(altered)


def test_historical_equipment_revision(rig):
    registry, inventory, setup, _, interface, _ = rig

    registry.register(setup)

    updated = revise_device(
        interface,
        name="Updated interface",
        ports=[],
    )

    inventory.register(updated)

    loaded = registry.load(setup["setup_id"], 1)

    resolved = resolve_structured_chain(
        loaded, inventory
    )

    assert resolved[0]["device"]["revision"] == 1
    assert resolved[0]["output_port"]["name"] == "Line Out"
    assert inventory.latest(interface["device_id"]) == updated


def test_legacy_rig_roundtrip(rig):
    registry, _, _, legacy, *_ = rig

    registry.register(legacy)

    loaded = registry.load(legacy["setup_id"], 1)

    assert loaded == legacy
    assert "structured_signal_chain" not in loaded


def test_wrong_target_serial(rig):
    registry, _, setup, *_ = rig

    invalid = deepcopy(setup)
    invalid["device"]["serial"] = "WRONG"

    with pytest.raises(ValueError, match="target mismatch"):
        registry.register(invalid)


def test_wrong_device_fingerprint(rig):
    registry, _, setup, *_ = rig

    invalid = deepcopy(setup)

    for stage in invalid["structured_signal_chain"]["stages"]:
        if stage["role"] == "target":
            stage["device_ref"]["sha256"] = "0" * 64

    with pytest.raises(ValueError, match="reference mismatch"):
        registry.register(invalid)


def test_wiring_memo_integrity(rig):
    registry, _, setup, *_ = rig

    invalid = deepcopy(setup)
    invalid["signal_chain"] = ["Incorrect wiring memo"]

    with pytest.raises(ValueError, match="wiring memo mismatch"):
        registry.register(invalid)


def test_envelope_integrity(rig):
    registry, _, setup, *_ = rig

    path = registry.register(setup)

    envelope = json.loads(path.read_text())
    envelope["setup"]["name"] = "Tampered"

    path.write_text(json.dumps(envelope))

    with pytest.raises(ValueError, match="integrity"):
        registry.load(setup["setup_id"], 1)


def test_incomplete_rig_can_be_saved(rig):
    registry, inventory, setup, legacy, _, target = rig

    chain = create_chain([
        create_stage(target, "target")
    ])

    draft = attach_signal_chain(
        legacy, chain, inventory
    )

    registry.register(draft)

    loaded = registry.load(draft["setup_id"], 1)
    gaps = documentation_gaps(loaded)

    assert "Missing source stage" in gaps
    assert "Missing recording stage" in gaps


def test_target_is_required(rig):
    _, inventory, _, legacy, interface, _ = rig

    chain = create_chain([
        create_stage(interface, "source")
    ])

    with pytest.raises(ValueError, match="exactly one"):
        attach_signal_chain(legacy, chain, inventory)


def test_unlinked_target_is_rejected(rig):
    _, inventory, _, legacy, _, _ = rig

    target = create_device(
        "Demo", "Unlinked preamp",
        category="preamp",
    )

    inventory.register(target)

    chain = create_chain([
        create_stage(target, "target")
    ])

    with pytest.raises(ValueError, match="profile mismatch"):
        attach_signal_chain(legacy, chain, inventory)


def test_unknown_calibration_preserved(rig):
    registry, _, setup, *_ = rig

    registry.register(setup)
    loaded = registry.load(setup["setup_id"], 1)

    assert loaded["calibration"] == setup["calibration"]
    assert all(
        value is None
        for value in loaded["calibration"].values()
    )
