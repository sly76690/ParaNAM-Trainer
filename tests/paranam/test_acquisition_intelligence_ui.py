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

    planner.strategy.setCurrentIndex(
        planner.strategy.findData("exhaustive")
    )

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


@pytest.fixture
def persistent_planner(dialog, tmp_path, monkeypatch):

    from PySide6.QtWidgets import QMessageBox

    from paranam.acquisition_session_store import (
        AcquisitionSessionStore,
    )

    select_bass(dialog, "0, 1, 2, 3, 4, 5.5")

    store = AcquisitionSessionStore(
        tmp_path / "sessions"
    )

    messages = []

    monkeypatch.setattr(
        QMessageBox,
        "information",
        lambda *args: messages.append(
            ("info", args[-1])
        ),
    )

    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *args: messages.append(
            ("warning", args[-1])
        ),
    )

    widget = AcquisitionIntelligenceDialog(
        dialog.preview,
        source_project=dialog.source_project,
        session_store=store,
    )

    yield widget, store, messages

    widget.close()


def test_save_disabled_without_plan(persistent_planner):

    widget, store, messages = persistent_planner

    assert not widget.save_button.isEnabled()
    assert store.list_sessions() == []


def test_save_enabled_after_generation(persistent_planner):

    widget, store, messages = persistent_planner

    widget.generate_plan()

    assert widget.save_button.isEnabled()


def test_graphical_session_save(persistent_planner):

    widget, store, messages = persistent_planner

    widget.generate_plan()
    widget.save_session()

    sessions = store.list_sessions()

    assert len(sessions) == 1
    assert sessions[0]["plan"] == widget.plan.to_dict()
    assert messages[-1][0] == "info"
    assert not widget.save_button.isEnabled()


def test_graphical_progress_initialization(persistent_planner):

    from paranam.acquisition_progress_store import (
        AcquisitionProgressStore,
    )

    widget, store, messages = persistent_planner

    widget.generate_plan()
    widget.save_session()

    progress = AcquisitionProgressStore(store).load(
        widget.saved_session_id
    )

    assert progress["revision"] == 0

    items = progress["progress"]["items"]

    assert len(items) == 15

    assert all(
        item["state"] == "pending"
        for item in items.values()
    )


def test_repeated_save_does_not_duplicate(persistent_planner):

    widget, store, messages = persistent_planner

    widget.generate_plan()
    widget.save_session()
    widget.save_session()

    assert len(store.list_sessions()) == 1


def test_changed_settings_disable_save(persistent_planner):

    widget, store, messages = persistent_planner

    widget.generate_plan()
    widget.budget.setValue(8)

    assert not widget.save_button.isEnabled()
    assert widget.plan is None


def test_source_change_blocks_save(persistent_planner):

    widget, store, messages = persistent_planner

    widget.generate_plan()

    widget.source_project.name = "Changed source"

    widget.save_session()

    assert messages[-1][0] == "warning"
    assert store.list_sessions() == []


def test_saved_weights_preserved(persistent_planner):

    widget, store, messages = persistent_planner

    widget.weights["Bass"].setValue(2.5)

    widget.generate_plan()
    widget.save_session()

    payload = store.load(
        widget.saved_session_id
    )

    assert payload["weights"]["Bass"] == 2.5


def test_progress_failure_can_be_retried(
    persistent_planner, monkeypatch
):

    from paranam.acquisition_progress_store import (
        AcquisitionProgressStore,
    )

    widget, store, messages = persistent_planner

    original = AcquisitionProgressStore.initialize

    def fail(*args):
        raise OSError("Simulated storage error")

    monkeypatch.setattr(
        AcquisitionProgressStore,
        "initialize",
        fail,
    )

    widget.generate_plan()
    widget.save_session()

    assert messages[-1][0] == "warning"
    assert len(store.list_sessions()) == 1

    monkeypatch.setattr(
        AcquisitionProgressStore,
        "initialize",
        original,
    )

    widget.save_session()

    assert messages[-1][0] == "info"
    assert len(store.list_sessions()) == 1
