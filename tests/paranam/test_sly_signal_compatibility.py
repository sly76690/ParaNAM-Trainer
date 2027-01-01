import pytest

from paranam.sly_hardware_inventory import (
    create_device,
    create_port,
)

from paranam.sly_hardware_inventory_store import (
    HardwareInventoryStore,
)

from paranam.sly_signal_chain import (
    create_chain,
    create_stage,
)

from paranam.sly_signal_compatibility import (
    assess_connection,
    assess_chain,
)


def port(signal, direction, connector="Jack 6.35 mm TS"):

    return create_port(
        "Test port",
        direction,
        signal_type=signal,
        connector=connector,
    )


@pytest.mark.parametrize(
    "source,destination,expected",
    [
        ("line", "line", "compatible"),
        ("instrument", "instrument", "compatible"),
        ("microphone", "microphone", "compatible"),
        ("line", "instrument", "requires_review"),
        ("instrument", "line", "requires_review"),
        ("unknown", "line", "requires_review"),
        ("line", "unknown", "requires_review"),
        ("custom", "line", "requires_review"),
        ("speaker", "line", "incompatible"),
        ("speaker", "instrument", "incompatible"),
        ("speaker", "microphone", "incompatible"),
        ("speaker", "speaker", "requires_review"),
        ("line", "speaker", "incompatible"),
        ("midi", "line", "incompatible"),
        ("digital_audio", "instrument", "incompatible"),
        ("midi", "midi", "requires_review"),
        ("digital_audio", "digital_audio", "requires_review"),
    ],
)
def test_signal_types(source, destination, expected):

    result = assess_connection(
        port(source, "output"),
        port(destination, "input"),
    )

    assert result["status"] == expected


def test_missing_output():

    result = assess_connection(
        None, port("line", "input")
    )

    assert result["status"] == "requires_review"


def test_missing_input():

    result = assess_connection(
        port("line", "output"), None
    )

    assert result["status"] == "requires_review"


def test_wrong_source_direction():

    result = assess_connection(
        port("line", "input"),
        port("line", "input"),
    )

    assert result["status"] == "incompatible"


def test_wrong_destination_direction():

    result = assess_connection(
        port("line", "output"),
        port("line", "output"),
    )

    assert result["status"] == "incompatible"


def test_connector_difference():

    result = assess_connection(
        port("line", "output", "XLR"),
        port("line", "input", "Jack 6.35 mm TRS"),
    )

    assert result["status"] == "requires_review"


def test_unknown_connector():

    result = assess_connection(
        port("line", "output", ""),
        port("line", "input"),
    )

    assert result["status"] == "requires_review"


def test_empty_chain(tmp_path):

    store = HardwareInventoryStore(root=tmp_path)

    result = assess_chain(create_chain(), store)

    assert result["status"] == "requires_review"
    assert result["acquisition_ready"] is False


@pytest.mark.parametrize(
    "target_signal,expected",
    [
        ("line", "compatible"),
        ("unknown", "requires_review"),
        ("speaker", "incompatible"),
    ],
)
def test_chain_assessment(tmp_path, target_signal, expected):

    store = HardwareInventoryStore(root=tmp_path)

    interface = create_device(
        "Test", "Interface",
        ports=[
            port("line", "output"),
            port("line", "input"),
        ],
    )

    target = create_device(
        "Test", "Target",
        ports=[
            port(target_signal, "input"),
            port("line", "output"),
        ],
    )

    store.register(interface)
    store.register(target)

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

    result = assess_chain(chain, store)

    assert result["status"] == expected
    assert len(result["connections"]) == 2
    assert result["electrically_verified"] is False
    assert result["acquisition_ready"] is False
