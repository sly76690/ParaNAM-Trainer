"""Functional tests for the Rig Context Qt manager."""

from unittest.mock import patch

import pytest

from PySide6.QtWidgets import QApplication, QMessageBox

from nam.capture.params import KnobSpec
from paranam.workspace import Workspace
from paranam.rig_context_registry import RigContextRegistry
from paranam.rig_context_ui import RigContextDialog
from paranam.rig_context_binding import active_reference


@pytest.fixture
def dialog(tmp_path):

    app = QApplication.instance() or QApplication([])

    ws = Workspace.create(
        tmp_path / "project",
        "Rig Context UI Test",
    )

    ws.draft_controls = [
        KnobSpec("Gain", 6, 10, step=1).to_dict(),
        KnobSpec("Lead2", 6, 10, step=1).to_dict(),
    ]

    ws.preferences.update(
        input_mode="standard",
        n_train=2,
        n_validation=1,
        corners=False,
        device="cpu",
    )

    ws.generate_plan()

    registry = RigContextRegistry(tmp_path / "registry")

    window = RigContextDialog(
        ws, registry=registry
    )

    yield window

    window.close()


def create_context(dialog):

    dialog.new_context()
    dialog.name.setText("TriAxis Yellow II")
    dialog.hardware.set_hardware([
        {"make": "Mesa Boogie", "model": "TriAxis"}
    ])
    dialog.parameters.add_parameter("Bass", "Fixed", 5.5)

    with patch.object(
        QMessageBox, "question",
        return_value=QMessageBox.StandardButton.Yes
    ), patch.object(
        QMessageBox, "warning",
        side_effect=AssertionError("Unexpected warning")
    ):
        dialog.save_button.click()

    assert dialog.current is not None

    return dialog.current


def test_create_context(dialog):

    context = create_context(dialog)

    assert context.fixed_settings["Bass"] == 5.5
    assert len(dialog.registry.list_contexts()) == 1
    assert dialog.contexts.count() == 1


def test_cancel_creation(dialog):

    dialog.new_context()
    dialog.name.setText("Cancelled context")

    with patch.object(
        QMessageBox, "question",
        return_value=QMessageBox.StandardButton.No
    ):
        dialog.save_button.click()

    assert dialog.registry.list_contexts() == []


def test_create_revision(dialog):

    original = create_context(dialog)

    row = next(
        i for i in range(dialog.parameters.table.rowCount())
        if dialog.parameters.table.item(i, 0).text() == "Bass"
    )

    dialog.parameters.table.item(row, 2).setText("6.0")

    with patch.object(
        QMessageBox, "question",
        return_value=QMessageBox.StandardButton.Yes
    ), patch.object(
        QMessageBox, "warning",
        side_effect=AssertionError("Unexpected warning")
    ):
        dialog.save_button.click()

    revision = dialog.current

    assert revision.parent_id == original.context_id
    assert revision.fixed_settings["Bass"] == 6.0

    assert dialog.registry.load(
        original.context_id
    ).fixed_settings["Bass"] == 5.5

    assert len(dialog.registry.list_contexts()) == 2


def test_activate_context(dialog):

    context = create_context(dialog)

    with patch.object(
        QMessageBox, "question",
        return_value=QMessageBox.StandardButton.Yes
    ), patch.object(
        QMessageBox, "warning",
        side_effect=AssertionError("Unexpected warning")
    ):
        dialog.activate_button.click()

    reference = active_reference(
        dialog.workspace.project,
        dialog.registry,
    )

    assert reference["context_id"] == context.context_id

    reopened = Workspace(dialog.workspace.directory)

    assert active_reference(
        reopened.project,
        dialog.registry,
    ) == reference


def test_invalid_parameter_rejected(dialog):

    dialog.new_context()
    dialog.name.setText("Invalid context")
    dialog.parameters.add_parameter("Bass", "Fixed", None)

    with patch.object(QMessageBox, "warning") as warning:

        dialog.save_button.click()

        warning.assert_called_once()

    assert dialog.registry.list_contexts() == []


def test_project_controls_prepopulated(dialog):

    dialog.new_context()

    assert set(
        dialog.parameters.settings()["variable_settings"]
    ) == {"Gain", "Lead2"}


def test_history_dialog(dialog):

    context = create_context(dialog)

    with patch.object(
        QMessageBox, "information"
    ) as information:

        dialog.history_button.click()

        information.assert_called_once()

        assert context.context_id in information.call_args.args[2]


def test_load_triaxis_template(dialog):

    index = dialog.template_selector.findData(
        "mesa_triaxis"
    )

    dialog.template_selector.setCurrentIndex(index)

    with patch.object(
        QMessageBox, "question",
        return_value=QMessageBox.StandardButton.Yes
    ):
        dialog.template_button.click()

    assert dialog.name.text() == "Mesa Boogie TriAxis"

    settings = dialog.parameters.settings()

    assert set(settings["variable_settings"]) == {
        "Gain", "Lead2"
    }

    assert "Bass" in settings["unknown_settings"]
    assert not settings["fixed_settings"]

    assert dialog.current is None
    assert dialog.registry.list_contexts() == []


def test_cancel_template_loading(dialog):

    dialog.name.setText("Preserve current draft")

    before = dialog.parameters.settings()

    dialog.template_selector.setCurrentIndex(
        dialog.template_selector.findData("mesa_triaxis")
    )

    with patch.object(
        QMessageBox, "question",
        return_value=QMessageBox.StandardButton.No
    ):
        dialog.template_button.click()

    assert dialog.name.text() == "Preserve current draft"
    assert dialog.parameters.settings() == before


def test_parameter_types(dialog):

    dialog.parameters.set_rows([
        ("Gain", "Variable", None),
        ("Lead2", "Variable", None),
        ("Bass", "Fixed", 5.5),
        ("Mode", "Fixed", "Yellow"),
        ("Deep", "Fixed", False),
        ("Presence", "Unknown", None),
    ])

    settings = dialog.parameters.settings()

    assert settings["fixed_settings"] == {
        "Bass": 5.5,
        "Mode": "Yellow",
        "Deep": False,
    }

    assert settings["variable_settings"] == [
        "Gain", "Lead2"
    ]
    assert settings["unknown_settings"] == ["Presence"]


def test_duplicate_parameters_rejected(dialog):

    dialog.parameters.set_rows([
        ("Bass", "Fixed", 5.5),
        ("Bass", "Unknown", None),
    ])

    with pytest.raises(ValueError, match="Duplicate"):
        dialog.parameters.settings()


def test_multiple_hardware_roundtrip(dialog):

    dialog.new_context()
    dialog.name.setText("TriAxis and 290")

    devices = [
        {
            "make": "Mesa Boogie",
            "model": "TriAxis",
            "serial": "T1340",
            "firmware": "V1",
            "mode": "Lead 2 Yellow",
            "type": "preamp",
        },
        {
            "make": "Mesa Boogie",
            "model": "2:90",
            "type": "poweramp",
            "mode": "Deep",
            "custom_metadata": {"virtual": True},
        },
    ]

    dialog.hardware.set_hardware(devices)

    chain = [
        "Apollo Twin X",
        "Palmer River",
        "TriAxis",
        {
            "name": "Virtual 2:90",
            "sha256": "test-fingerprint",
        },
    ]

    dialog.chain.set_chain(chain)

    with patch.object(
        QMessageBox, "question",
        return_value=QMessageBox.StandardButton.Yes
    ), patch.object(
        QMessageBox, "warning",
        side_effect=AssertionError("Unexpected warning")
    ):
        dialog.save_button.click()

    restored = dialog.registry.load(
        dialog.current.context_id
    )

    assert restored.hardware == devices
    assert restored.signal_chain == chain
    assert dialog.hardware.hardware() == devices
    assert dialog.chain.chain() == chain


def test_signal_chain_reordering(dialog):

    dialog.chain.set_chain(["A", "B", "C"])

    dialog.chain.table.selectRow(2)
    dialog.chain.move(-1)

    assert dialog.chain.chain() == ["A", "C", "B"]

    dialog.chain.move(1)

    assert dialog.chain.chain() == ["A", "B", "C"]


def test_hardware_metadata_preserved(dialog):

    devices = [{
        "model": "TriAxis",
        "custom": {"original": True},
    }]

    dialog.hardware.set_hardware(devices)

    dialog.hardware.table.item(0, 4).setText("V2")

    result = dialog.hardware.hardware()

    assert result[0]["firmware"] == "V2"
    assert result[0]["custom"] == {"original": True}
    assert "firmware" not in devices[0]


def test_empty_hardware_model_rejected(dialog):

    dialog.hardware.set_hardware([
        {"make": "Mesa Boogie"}
    ])

    with pytest.raises(ValueError, match="model"):
        dialog.hardware.hardware()


def test_empty_signal_stage_rejected(dialog):

    dialog.chain.set_chain([""])

    with pytest.raises(ValueError, match="empty"):
        dialog.chain.chain()


def test_template_hardware_loaded(dialog):

    dialog.template_selector.setCurrentIndex(
        dialog.template_selector.findData("mesa_triaxis")
    )

    with patch.object(
        QMessageBox, "question",
        return_value=QMessageBox.StandardButton.Yes
    ):
        dialog.template_button.click()

    hardware = dialog.hardware.hardware()

    assert hardware[0]["make"] == "Mesa Boogie"
    assert hardware[0]["model"] == "TriAxis"
    assert hardware[0]["type"] == "preamp"
    assert not hardware[0].get("mode")


def test_calibration_roundtrip(dialog):

    dialog.new_context()
    dialog.name.setText("Calibration test")

    calibration = {
        "input_level_dbu": None,
        "capture_level_dbfs": -6.0,
        "sample_rate": 48000,
        "alignment_lead_samples": 15.0,
        "custom_alignment": {
            "verified": False,
            "source": "historical",
        },
    }

    dialog.calibration.set_calibration(calibration)

    with patch.object(
        QMessageBox, "question",
        return_value=QMessageBox.StandardButton.Yes
    ), patch.object(
        QMessageBox, "warning",
        side_effect=AssertionError("Unexpected warning")
    ):
        dialog.save_button.click()

    restored = dialog.registry.load(
        dialog.current.context_id
    )

    assert restored.calibration == calibration
    assert dialog.calibration.calibration() == calibration


def test_standard_calibration_fields(dialog):

    dialog.calibration.set_calibration({})
    dialog.calibration.add_standard_fields()

    result = dialog.calibration.calibration()

    assert len(result) == 7
    assert all(value is None for value in result.values())


def test_calibration_no_duplicates(dialog):

    dialog.calibration.set_calibration({
        "capture_level_dbfs": -6.0,
    })

    dialog.calibration.add_standard_fields()
    dialog.calibration.add_standard_fields()

    result = dialog.calibration.calibration()

    assert len(result) == 7
    assert result["capture_level_dbfs"] == -6.0


def test_variable_calibration_rejected(dialog):

    dialog.calibration.parameters.set_rows([
        ("input_level_dbu", "Variable", None),
    ])

    with pytest.raises(ValueError, match="fixed or unknown"):
        dialog.calibration.calibration()


def test_calibration_nested_metadata_preserved(dialog):

    calibration = {
        "alignment": {
            "reference": "original",
            "samples": [10, 15, 20],
            "verified": False,
        }
    }

    dialog.calibration.set_calibration(calibration)

    assert dialog.calibration.calibration() == calibration


def test_new_context_resets_calibration(dialog):

    dialog.calibration.set_calibration({
        "capture_level_dbfs": -6.0,
    })

    dialog.new_context()

    assert dialog.calibration.calibration() == {}


def test_native_parameter_protection(dialog):

    from PySide6.QtCore import Qt

    dialog.parameters.set_rows([
        ("Gain", "Variable", None),
        ("Lead2", "Variable", None),
        ("Bass", "Fixed", 5.5),
    ])

    dialog.parameters.set_native_controls([
        {
            "name": "Gain",
            "min": 6,
            "max": 10,
            "step": 1,
        },
        {
            "name": "Lead2",
            "min": 6,
            "max": 10,
            "step": 1,
        },
    ])

    table = dialog.parameters.table

    assert not table.cellWidget(0, 1).isEnabled()

    assert not (
        table.item(0, 0).flags()
        & Qt.ItemFlag.ItemIsEditable
    )

    table.selectRow(0)
    dialog.parameters.remove_selected()

    assert table.rowCount() == 3

    assert table.item(0, 2).text() == (
        "6 - 10 / step 1"
    )


def test_provenance_and_native_ranges_roundtrip(dialog):

    dialog.new_context()
    dialog.name.setText("Native provenance test")

    specs = [
        {
            "name": name,
            "min": 6.0,
            "max": 10.0,
            "step": 1.0,
        }
        for name in ("Gain", "Lead2")
    ]

    metadata = {
        "native_control_specs": specs,
        "capture_provenance": {
            "total_entries": 25,
            "counts": {
                "virtual": 25,
                "train": 20,
                "validation": 5,
            },
        },
        "historical_recovery": {
            "schema_version": 1,
            "reviews": [{
                "confirmed_settings": {
                    "Bass": 5.5,
                },
                "scope": "context_draft_only",
                "capture_bindings_modified": False,
            }],
        },
    }

    dialog.parameters.add_parameter(
        "Bass", "Fixed", 5.5
    )

    dialog.calibration.set_calibration(metadata)
    dialog.restore_native_controls()

    with patch.object(
        QMessageBox, "question",
        return_value=QMessageBox.StandardButton.Yes
    ), patch.object(
        QMessageBox, "warning",
        side_effect=AssertionError("Unexpected warning")
    ):
        dialog.save_button.click()

    identity = dialog.current.context_id

    restored = dialog.registry.load(identity)

    assert restored.calibration == metadata
    assert restored.fixed_settings["Bass"] == 5.5

    dialog.new_context()

    dialog.refresh(identity)

    assert dialog.current.context_id == identity

    assert dialog.parameters.native_specs == {
        control["name"]: control
        for control in specs
    }

    dialog.tabs.setCurrentWidget(dialog.provenance)
    dialog.refresh_provenance()

    assert "Virtual: 25" in (
        dialog.provenance.summary.text()
    )

    assert dialog.calibration.calibration() == metadata


def test_new_context_clears_native_provenance(dialog):

    dialog.calibration.set_calibration({
        "native_control_specs": [{
            "name": "Gain",
            "min": 6,
            "max": 10,
            "step": 1,
        }],
        "capture_provenance": {
            "total_entries": 25,
        },
    })

    dialog.restore_native_controls()

    dialog.new_context()

    assert set(dialog.parameters.native_specs) == {
        control.name
        for control in
        dialog.workspace.project.control_specs()
    }

    assert dialog.calibration.calibration() == {}

    dialog.tabs.setCurrentWidget(dialog.provenance)
    dialog.refresh_provenance()

    assert dialog.provenance.tree.topLevelItemCount() == 0


def test_new_context_protects_project_controls(dialog):

    from PySide6.QtCore import Qt

    dialog.new_context()

    expected = {
        control.name
        for control in
        dialog.workspace.project.control_specs()
    }

    assert set(dialog.parameters.native_specs) == expected

    table = dialog.parameters.table

    for row in range(table.rowCount()):

        name = table.item(row, 0).text()

        if name not in expected:
            continue

        assert not table.cellWidget(row, 1).isEnabled()

        assert not (
            table.item(row, 0).flags()
            & Qt.ItemFlag.ItemIsEditable
        )


def test_template_protects_project_controls(dialog):

    dialog.template_selector.setCurrentIndex(
        dialog.template_selector.findData("mesa_triaxis")
    )

    with patch.object(
        QMessageBox, "question",
        return_value=QMessageBox.StandardButton.Yes
    ):
        dialog.template_button.click()

    expected = {
        control.name
        for control in
        dialog.workspace.project.control_specs()
    }

    assert set(dialog.parameters.native_specs) == expected

    table = dialog.parameters.table

    assert table.rowCount() == 9

    for row in range(table.rowCount()):

        name = table.item(row, 0).text()

        status = table.cellWidget(row, 1)

        if name in expected:

            assert status.currentText() == "Variable"
            assert not status.isEnabled()

        else:

            assert status.currentText() == "Unknown"
            assert status.isEnabled()
