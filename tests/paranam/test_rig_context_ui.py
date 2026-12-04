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
    dialog.hardware.setPlainText(
        '[{"make":"Mesa Boogie","model":"TriAxis"}]'
    )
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

    assert settings["variable_settings"] == ["Gain"]
    assert settings["unknown_settings"] == ["Presence"]


def test_duplicate_parameters_rejected(dialog):

    dialog.parameters.set_rows([
        ("Bass", "Fixed", 5.5),
        ("Bass", "Unknown", None),
    ])

    with pytest.raises(ValueError, match="Duplicate"):
        dialog.parameters.settings()
