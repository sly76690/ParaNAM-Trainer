"""Headless tests for acquisition intelligence integration."""

import pytest

from paranam.acquisition_intelligence_ui import (
    AcquisitionIntelligenceDialog,
)

from tests.paranam.test_progressive_enrichment_ui import (
    dialog,
    select_bass,
)

from tests.paranam.test_progressive_workflow import (
    environment,
)


@pytest.fixture
def planner(dialog):

    select_bass(dialog, "0, 1, 2, 3, 4, 5.5")

    widget = AcquisitionIntelligenceDialog(
        dialog.preview
    )

    yield widget

    widget.close()


def test_acquisition_button_initially_disabled(dialog):

    assert not dialog.acquisition_button.isEnabled()


def test_acquisition_button_enabled(dialog):

    select_bass(dialog, "0, 1, 2, 3, 4, 5.5")

    assert dialog.acquisition_button.isEnabled()


def test_invalid_grid_disables_button(dialog):

    select_bass(dialog, "0, 1, 2")

    assert not dialog.acquisition_button.isEnabled()


def test_default_session_plan(planner):

    planner.generate_plan()

    assert planner.plan is not None
    assert planner.plan.planned_count == 15
    assert len(planner.plan.train) == 12
    assert len(planner.plan.validation) == 3
    assert planner.table.rowCount() == 15
    assert planner.plan.remaining_after_session == 110


def test_custom_budget(planner):

    planner.budget.setValue(10)
    planner.validation.setValue(2)
    planner.generate_plan()

    assert len(planner.plan.train) == 8
    assert len(planner.plan.validation) == 2


def test_validation_budget_clamped(planner):

    planner.budget.setValue(2)

    assert planner.validation.value() <= 2


def test_dynamic_weights(planner):

    assert set(planner.weights) == {
        "Gain",
        "Lead 2 Drive",
        "Bass",
    }


def test_changed_settings_invalidate_plan(planner):

    planner.generate_plan()
    assert planner.plan is not None

    planner.weights["Bass"].setValue(3)

    assert planner.plan is None
    assert planner.table.rowCount() == 0


def test_reset_weights(planner):

    planner.weights["Bass"].setValue(3)
    planner.reset_weights()

    assert all(
        editor.value() == 1.0
        for editor in planner.weights.values()
    )


def test_exhaustive_strategy(planner):

    planner.strategy.setCurrentIndex(1)

    assert not planner.budget.isEnabled()

    planner.generate_plan()

    assert planner.plan.planned_count == 125
    assert planner.plan.remaining_after_session == 0
    assert planner.coverage.value() == 1000


def test_source_preserved(dialog):

    select_bass(dialog, "0, 1, 2, 3, 4, 5.5")

    before = dialog.source_project.model_dump(
        mode="json"
    )

    planner = AcquisitionIntelligenceDialog(
        dialog.preview
    )

    planner.generate_plan()

    assert dialog.source_project.model_dump(
        mode="json"
    ) == before

    planner.close()


def test_deselect_disables_acquisition_button(dialog):

    select_bass(dialog, "0, 1, 2, 3, 4, 5.5")

    dialog.rows["Bass"][0].setChecked(False)

    assert not dialog.acquisition_button.isEnabled()


def test_compact_settings_groups(planner):

    from PySide6.QtWidgets import QGroupBox

    groups = {
        group.title()
        for group in planner.findChildren(QGroupBox)
    }

    assert "Session Settings" in groups
    assert "Parameter Weights" in groups


def test_proposal_table_prioritized(planner):

    assert planner.table.minimumHeight() >= 260
    assert planner.table.verticalHeader().isHidden()


def test_compact_summary_preserves_information(planner):

    planner.generate_plan()

    text = planner.summary.text()

    assert "Historical candidates" in text
    assert "New captures" in text
    assert "Train: 12" in text
    assert "Validation: 3" in text
    assert "Remaining: 110" in text
