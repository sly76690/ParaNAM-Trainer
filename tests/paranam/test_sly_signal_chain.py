"""SLY structured signal chain validation."""

from copy import deepcopy

import pytest

from paranam.sly_hardware_inventory import (
    create_device,
    create_port,
    revise_device,
)

from paranam.sly_hardware_inventory_store import (
    HardwareInventoryStore,
)

from paranam.sly_signal_chain import (
    create_stage,
    create_chain,
    validate_chain,
    resolve_chain,
    chain_connections,
    documentation_gaps,
    wiring_memo,
)


@pytest.fixture
def store(tmp_path):
    return HardwareInventoryStore(root=tmp_path)


@pytest.fixture
def equipment(store):

    interface = create_device(
        "Test", "Audio Interface",
        category="audio_interface",
        ports=[
            create_port(
                "Line Out", "output",
                signal_type="line",
            ),
            create_port(
                "Line In", "input",
                signal_type="line",
            ),
        ],
    )

    reamp = create_device(
        "Test", "Reamp",
        category="reamp",
        ports=[
            create_port(
                "Input", "input",
                signal_type="line",
            ),
            create_port(
                "Output", "output",
                signal_type="instrument",
            ),
        ],
    )

    target = create_device(
        "Test", "Preamp",
        category="preamp",
        ports=[
            create_port(
                "Guitar Input", "input",
                signal_type="instrument",
            ),
            create_port(
                "Line Output", "output",
                signal_type="line",
            ),
        ],
    )

    for device in (interface, reamp, target):
        store.register(device)

    return interface, reamp, target


@pytest.fixture
def chain(equipment):

    interface, reamp, target = equipment

    return create_chain([
        create_stage(
            interface, "source",
            output_port_id=interface["ports"][0]["port_id"],
        ),
        create_stage(
            reamp, "intermediate",
            input_port_id=reamp["ports"][0]["port_id"],
            output_port_id=reamp["ports"][1]["port_id"],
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


def test_complete_chain(chain):
    assert validate_chain(chain) == chain
    assert len(chain["stages"]) == 4


def test_same_physical_interface(chain):
    first = chain["stages"][0]
    last = chain["stages"][-1]
    assert first["device_ref"] == last["device_ref"]


def test_distinct_stage_identities(chain):
    ids = [stage["stage_id"] for stage in chain["stages"]]
    assert len(set(ids)) == 4


def test_three_physical_devices(chain):
    ids = {
        stage["device_ref"]["device_id"]
        for stage in chain["stages"]
    }
    assert len(ids) == 3


def test_resolve_chain(store, chain):
    resolved = resolve_chain(chain, store)
    assert len(resolved) == 4
    assert resolved[0]["output_port"]["name"] == "Line Out"
    assert resolved[-1]["input_port"]["name"] == "Line In"


def test_connection_count(chain):
    assert len(chain_connections(chain)) == 3


def test_connection_port_references(chain):
    connection = chain_connections(chain)[0]
    assert connection["from_port_id"] == (
        chain["stages"][0]["output_port_id"]
    )
    assert connection["to_port_id"] == (
        chain["stages"][1]["input_port_id"]
    )


def test_documented_chain(chain):
    assert documentation_gaps(chain) == []


def test_empty_draft():
    chain = create_chain()
    assert len(documentation_gaps(chain)) == 3


def test_missing_ports_detected(equipment):
    target = equipment[2]
    chain = create_chain([
        create_stage(target, "target")
    ])
    gaps = documentation_gaps(chain)
    assert len(gaps) == 4


def test_wrong_port_direction(equipment):
    interface = equipment[0]
    with pytest.raises(ValueError, match="direction"):
        create_stage(
            interface, "source",
            output_port_id=interface["ports"][1]["port_id"],
        )


def test_unknown_port_rejected(equipment):
    interface = equipment[0]
    with pytest.raises(ValueError, match="Unknown"):
        create_stage(
            interface, "source",
            output_port_id="a" * 32,
        )


def test_duplicate_stage_rejected(chain):
    invalid = deepcopy(chain)
    invalid["stages"].insert(
        2, deepcopy(invalid["stages"][1])
    )
    with pytest.raises(ValueError, match="Duplicate"):
        validate_chain(invalid)


def test_multiple_targets_rejected(chain, equipment):
    invalid = deepcopy(chain)
    invalid["stages"].insert(
        2, create_stage(equipment[2], "target")
    )
    with pytest.raises(ValueError, match="one capture target"):
        validate_chain(invalid)


def test_source_position_rejected(chain):
    invalid = deepcopy(chain)
    stages = invalid["stages"]
    stages[0], stages[1] = stages[1], stages[0]
    with pytest.raises(ValueError, match="Source"):
        validate_chain(invalid)


def test_recording_position_rejected(chain):
    invalid = deepcopy(chain)
    stages = invalid["stages"]
    stages[-1], stages[-2] = stages[-2], stages[-1]
    with pytest.raises(ValueError, match="Recording"):
        validate_chain(invalid)


def test_conflicting_device_revisions(chain):
    invalid = deepcopy(chain)
    invalid["stages"][-1]["device_ref"]["revision"] = 2
    with pytest.raises(ValueError, match="Conflicting"):
        validate_chain(invalid)


def test_fingerprint_mismatch(store, chain):
    invalid = deepcopy(chain)
    invalid["stages"][1]["device_ref"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="reference mismatch"):
        resolve_chain(invalid, store)


def test_historical_revision_preserved(store, chain, equipment):

    interface = equipment[0]

    updated = revise_device(
        interface,
        name="Updated interface",
        ports=[],
    )

    store.register(updated)

    resolved = resolve_chain(chain, store)

    assert resolved[0]["device"]["revision"] == 1
    assert resolved[0]["output_port"]["name"] == "Line Out"
    assert resolved[-1]["input_port"]["name"] == "Line In"

    assert store.latest(interface["device_id"]) == updated


def test_wiring_memo(store, chain):

    memo = wiring_memo(chain, store)

    assert len(memo) == 4
    assert memo[0]["equipment"] == "Test Audio Interface"
    assert memo[0]["output"] == "Line Out"
    assert memo[2]["role"] == "target"
    assert memo[2]["input"] == "Guitar Input"
    assert memo[-1]["input"] == "Line In"
