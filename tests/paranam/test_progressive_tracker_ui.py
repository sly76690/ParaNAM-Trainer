"""Integration tests for the progressive enrichment entry point."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from paranam.capture_tracker_ui import CaptureTrackerPage
from paranam import progressive_enrichment_ui
from paranam import rig_context_binding
from paranam import rig_context_registry


@pytest.fixture
def page():

    app = QApplication.instance() or QApplication([])

    wizard = QWidget()
    wizard.workspace = None
    wizard.busy = lambda: False
    wizard.navigate = Mock()
    wizard.refresh_captures = Mock()

    widget = CaptureTrackerPage(wizard)

    yield widget

    widget.close()
    wizard.close()


def test_enrichment_button_available(page):

    assert page.enrichment_button.text() == (
        "Progressive Enrichment"
    )

    assert page.enrichment_button.isEnabled()


def test_no_project_warning(page, monkeypatch):

    warning = Mock()

    monkeypatch.setattr(
        QMessageBox, "warning", warning
    )

    page.enrichment_button.click()

    warning.assert_called_once()

    assert "Open a project" in warning.call_args.args[2]


def test_busy_operation_blocks_dialog(page, monkeypatch):

    page.wizard.workspace = SimpleNamespace()
    page.wizard.busy = lambda: True

    warning = Mock()

    monkeypatch.setattr(
        QMessageBox, "warning", warning
    )

    page.open_progressive_enrichment()

    assert "Stop the current operation" in (
        warning.call_args.args[2]
    )


def test_static_project_rejected(page, monkeypatch):

    page.wizard.workspace = SimpleNamespace(
        project=SimpleNamespace(
            capture_type="static"
        )
    )

    warning = Mock()

    monkeypatch.setattr(
        QMessageBox, "warning", warning
    )

    page.open_progressive_enrichment()

    assert "parametric source project" in (
        warning.call_args.args[2]
    )


def configure_context(page, monkeypatch, reference):

    project = SimpleNamespace(
        capture_type="parametric"
    )

    page.wizard.workspace = SimpleNamespace(
        project=project
    )

    registry = object()

    monkeypatch.setattr(
        rig_context_registry,
        "RigContextRegistry",
        lambda: registry,
    )

    monkeypatch.setattr(
        rig_context_binding,
        "active_reference",
        lambda *args: reference,
    )

    return project, registry


def test_active_context_opens_dialog(page, monkeypatch):

    reference = {"context_id": "test"}

    project, registry = configure_context(
        page, monkeypatch, reference
    )

    context = object()

    resolve = Mock(return_value=context)

    monkeypatch.setattr(
        rig_context_binding,
        "resolve_reference",
        resolve,
    )

    dialog = Mock()

    monkeypatch.setattr(
        progressive_enrichment_ui,
        "ProgressiveEnrichmentDialog",
        dialog,
    )

    page.enrichment_button.click()

    resolve.assert_called_once_with(
        reference, registry
    )

    dialog.assert_called_once_with(
        project, context, page
    )

    dialog.return_value.exec.assert_called_once()


def test_missing_context_cancelled(page, monkeypatch):

    configure_context(page, monkeypatch, None)

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args: QMessageBox.StandardButton.No,
    )

    qualify = Mock()

    monkeypatch.setattr(
        page, "open_rig_context", qualify
    )

    page.open_progressive_enrichment()

    qualify.assert_not_called()


def test_missing_context_opens_qualification(
    page, monkeypatch
):

    configure_context(page, monkeypatch, None)

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args: QMessageBox.StandardButton.Yes,
    )

    qualify = Mock()

    monkeypatch.setattr(
        page, "open_rig_context", qualify
    )

    dialog = Mock()

    monkeypatch.setattr(
        progressive_enrichment_ui,
        "ProgressiveEnrichmentDialog",
        dialog,
    )

    page.open_progressive_enrichment()

    qualify.assert_called_once()
    dialog.assert_not_called()


def test_invalid_context_reports_error(page, monkeypatch):

    configure_context(
        page, monkeypatch, {"context_id": "invalid"}
    )

    monkeypatch.setattr(
        rig_context_binding,
        "resolve_reference",
        Mock(side_effect=ValueError(
            "Rig context integrity failure"
        )),
    )

    warning = Mock()

    monkeypatch.setattr(
        QMessageBox, "warning", warning
    )

    page.open_progressive_enrichment()

    assert "integrity failure" in (
        warning.call_args.args[2]
    )
