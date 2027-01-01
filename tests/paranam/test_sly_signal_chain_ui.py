"""SLY Visual Rig Builder — interaction validation."""

from copy import deepcopy

import pytest

from PySide6.QtWidgets import QApplication, QComboBox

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
)

from paranam.sly_signal_chain_ui import SignalChainWidget


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def rig(app, tmp_path):

    store = HardwareInventoryStore(root=tmp_path)

    def port(name, direction, signal):
        return create_port(
            name,
            direction,
            signal_type=signal,
            connector="TS",
        )

    interface = create_device(
        "Demo", "Interface",
        category="audio_interface",
        ports=[
            port("Out 1", "output", "line"),
            port("Out 2", "output", "line"),
            port("In 1", "input", "line"),
            port("In 2", "input", "line"),
        ],
    )

    reamp = create_device(
        "Demo", "Reamp",
        category="reamp",
        ports=[
            port("Input", "input", "line"),
            port("Output", "output", "instrument"),
        ],
    )

    target = create_device(
        "Demo", "Preamp",
        category="preamp",
        ports=[
            port("Input", "input", "instrument"),
            port("Output", "output", "line"),
        ],
    )

    for device in (interface, reamp, target):
        store.register(device)

    chain = create_chain([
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
            input_port_id=interface["ports"][2]["port_id"],
        ),
    ])

    widget = SignalChainWidget(
        store, target, chain=chain
    )

    yield widget, store, interface, reamp, target

    widget.close()
    widget.deleteLater()
    app.processEvents()


def test_initial_chain(rig):
    widget = rig[0]
    assert len(widget.configuration()["stages"]) == 4


def test_initial_assessment(rig):
    widget = rig[0]
    assert widget.assessment()["status"] == "compatible"
    assert widget.assessment()["acquisition_ready"] is False


def test_configuration_is_independent_copy(rig):
    widget = rig[0]
    configuration = widget.configuration()
    configuration["stages"].clear()
    assert len(widget.configuration()["stages"]) == 4


def test_change_output_port(rig):
    widget, _, interface, _, _ = rig
    stage = widget.configuration()["stages"][0]

    widget.update_port(
        stage["stage_id"],
        "output_port_id",
        interface["ports"][1]["port_id"],
    )

    assert widget.memo()[0]["output"] == "Out 2"


def test_change_recording_port(rig):
    widget, _, interface, _, _ = rig
    stage = widget.configuration()["stages"][-1]

    widget.update_port(
        stage["stage_id"],
        "input_port_id",
        interface["ports"][3]["port_id"],
    )

    assert widget.memo()[-1]["input"] == "In 2"


def test_unselected_port_requires_review(rig):
    widget = rig[0]
    stage = widget.configuration()["stages"][0]

    widget.update_port(
        stage["stage_id"], "output_port_id", None
    )

    assert widget.assessment()["status"] == "requires_review"


def test_remove_intermediate(rig):
    widget = rig[0]
    stage = widget.configuration()["stages"][1]

    widget.remove_stage(stage["stage_id"])

    assert len(widget.configuration()["stages"]) == 3
    assert widget.assessment()["status"] == "requires_review"


def test_target_is_protected(rig):
    widget = rig[0]
    before = widget.configuration()

    widget.remove_stage(before["stages"][2]["stage_id"])

    assert widget.configuration() == before


def test_insert_equipment(rig, monkeypatch):
    widget, _, _, reamp, _ = rig

    monkeypatch.setattr(
        widget, "choose_equipment", lambda: reamp
    )

    widget.insert_equipment(2)

    stages = widget.configuration()["stages"]
    assert len(stages) == 5
    assert stages[2]["role"] == "intermediate"
    assert stages[2]["device_ref"]["device_id"] == reamp["device_id"]
    assert stages[3]["role"] == "target"


def test_cancel_insert_preserves_chain(rig, monkeypatch):
    widget = rig[0]
    before = widget.configuration()

    monkeypatch.setattr(
        widget, "choose_equipment", lambda: None
    )

    widget.insert_equipment(2)

    assert widget.configuration() == before


def test_move_intermediate(rig):
    widget = rig[0]
    stage = widget.configuration()["stages"][1]

    widget.move_stage(stage["stage_id"], 1)

    stages = widget.configuration()["stages"]
    assert stages[1]["role"] == "target"
    assert stages[2]["stage_id"] == stage["stage_id"]


def test_cannot_move_before_source(rig):
    widget = rig[0]
    before = widget.configuration()

    widget.move_stage(before["stages"][1]["stage_id"], -1)

    assert widget.configuration() == before


def test_cannot_move_target(rig):
    widget = rig[0]
    before = widget.configuration()

    widget.move_stage(before["stages"][2]["stage_id"], -1)

    assert widget.configuration() == before


def test_remove_source(rig):
    widget = rig[0]

    widget.remove_stage(
        widget.configuration()["stages"][0]["stage_id"]
    )

    assert widget.assessment()["status"] == "requires_review"
    assert not widget.source_button.isHidden()


def test_remove_recording(rig):
    widget = rig[0]

    widget.remove_stage(
        widget.configuration()["stages"][-1]["stage_id"]
    )

    assert widget.assessment()["status"] == "requires_review"
    assert not widget.recording_button.isHidden()


def test_restore_source(rig, monkeypatch):
    widget, _, interface, _, _ = rig

    widget.remove_stage(
        widget.configuration()["stages"][0]["stage_id"]
    )

    monkeypatch.setattr(
        widget, "choose_equipment", lambda: interface
    )

    widget.select_source()

    assert widget.configuration()["stages"][0]["role"] == "source"
    assert widget.source_button.isHidden()


def test_restore_recording(rig, monkeypatch):
    widget, _, interface, _, _ = rig

    widget.remove_stage(
        widget.configuration()["stages"][-1]["stage_id"]
    )

    monkeypatch.setattr(
        widget, "choose_equipment", lambda: interface
    )

    widget.select_recording()

    assert widget.configuration()["stages"][-1]["role"] == "recording"
    assert widget.recording_button.isHidden()


def test_pinned_device_revision(rig):
    widget, store, interface, _, _ = rig

    updated = revise_device(
        interface, name="New interface description"
    )

    store.register(updated)

    pinned = widget.pinned_device(updated)

    assert pinned["revision"] == 1
    assert store.latest(interface["device_id"])["revision"] == 2


def test_invalid_modification_preserves_chain(rig, monkeypatch):
    widget = rig[0]
    before = widget.configuration()

    monkeypatch.setattr(
        "paranam.sly_signal_chain_ui.warning",
        lambda *args, **kwargs: None,
    )

    stages = deepcopy(before["stages"])
    stages.append(deepcopy(stages[0]))

    assert widget.apply_stages(stages) is False
    assert widget.configuration() == before


def test_change_signal_emitted(rig):
    widget, _, interface, _, _ = rig

    received = []
    widget.changed.connect(received.append)

    stage = widget.configuration()["stages"][0]

    widget.update_port(
        stage["stage_id"],
        "output_port_id",
        interface["ports"][1]["port_id"],
    )

    assert len(received) == 1
    assert received[0] == widget.configuration()


def test_port_combobox_interaction(rig, app):

    widget = rig[0]

    selectors = [
        combo
        for combo in widget.findChildren(QComboBox)
        if combo.itemText(1).startswith("Out 1")
    ]

    assert len(selectors) == 1

    selectors[0].setCurrentIndex(2)
    app.processEvents()

    assert widget.memo()[0]["output"] == "Out 2"
