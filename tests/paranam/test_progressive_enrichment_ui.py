"""Headless tests for the progressive enrichment dialog."""

import pytest

from PySide6.QtWidgets import QApplication

from paranam.progressive_enrichment_ui import (
    ProgressiveEnrichmentDialog,
)

from tests.paranam.test_progressive_workflow import (
    environment,
)


@pytest.fixture
def dialog(environment):

    app = (
        QApplication.instance()
        or QApplication([])
    )

    project, context = environment

    widget = ProgressiveEnrichmentDialog(
        project, context
    )

    yield widget

    widget.close()


def select_bass(dialog, values):

    enabled, editor, status, historical = (
        dialog.rows["Bass"]
    )

    editor.setText(values)
    enabled.setChecked(True)

    dialog.refresh_preview()


def test_dialog_starts_without_selection(dialog):

    assert dialog.preview is None
    assert "Bass" in dialog.rows
    assert "Treble" in dialog.rows


def test_custom_bass_grid(dialog):

    select_bass(
        dialog, "0, 1, 2, 3, 4, 5.5"
    )

    assert dialog.preview is not None

    assert dialog.preview.axes["Bass"] == [
        0, 1, 2, 3, 4, 5.5
    ]

    assert dialog.preview.total_combinations == 150
    assert dialog.preview.historical_candidates == 25
    assert dialog.preview.theoretical_remaining == 125


def test_missing_historical_value_rejected(dialog):

    select_bass(dialog, "0, 1, 2, 3")

    assert dialog.preview is None
    assert "Historical value" in dialog.summary.text()


def test_single_value_rejected(dialog):

    select_bass(dialog, "5.5")

    assert dialog.preview is None


def test_non_finite_value_rejected(dialog):

    select_bass(dialog, "0, nan, 5.5")

    assert dialog.preview is None


def test_multiple_promotions(dialog):

    select_bass(dialog, "0, 2, 4, 5.5")

    enabled, editor, _, _ = dialog.rows["Treble"]

    editor.setText("0, 2, 4.5")
    enabled.setChecked(True)

    assert dialog.preview is not None
    assert len(dialog.preview.axes) == 4

    assert dialog.preview.total_combinations == 300


def test_preview_preserves_source(dialog):

    before_project = (
        dialog.source_project.model_dump(mode="json")
    )

    before_context = (
        dialog.source_context.to_dict()
    )

    select_bass(dialog, "0, 2, 4, 5.5")

    assert (
        dialog.source_project.model_dump(mode="json")
        == before_project
    )

    assert (
        dialog.source_context.to_dict()
        == before_context
    )


def test_deselect_clears_preview(dialog):

    select_bass(dialog, "0, 2, 5.5")

    dialog.rows["Bass"][0].setChecked(False)

    assert dialog.preview is None
    assert dialog.coverage.value() == 0
