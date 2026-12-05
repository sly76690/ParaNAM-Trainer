"""Acquisition Studio graphical interaction tests."""

from PySide6.QtWidgets import QMessageBox

from tests.paranam.test_acquisition_intelligence_ui import (
    planner,
    dialog,
    environment,
)


def test_strategy_identifiers(planner):

    assert {
        planner.strategy.itemData(index)
        for index in range(planner.strategy.count())
    } == {
        "smart", "assisted", "manual", "exhaustive"
    }


def test_manual_mode_starts_empty(planner):

    planner.strategy.setCurrentIndex(
        planner.strategy.findData("manual")
    )

    planner.generate_plan()

    assert planner.plan is not None
    assert planner.plan.planned_count == 0
    assert planner.add_capture.isEnabled()


def test_graphical_remove(planner):

    planner.generate_plan()
    planner.table.selectRow(0)

    planner.remove_manual_capture()

    assert planner.plan.planned_count == 14
    assert planner.plan.remaining_after_session == 111
    assert planner.table.rowCount() == 14
    assert planner.restore_plan.isEnabled()


def test_graphical_change_split(planner):

    planner.generate_plan()
    planner.table.selectRow(0)

    planner.move_manual_capture()

    assert len(planner.plan.train) == 11
    assert len(planner.plan.validation) == 4
    assert planner.table.rowCount() == 15


def test_graphical_restore(planner, monkeypatch):

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args: QMessageBox.StandardButton.Yes,
    )

    planner.generate_plan()

    original = planner.plan.to_dict()

    planner.table.selectRow(0)
    planner.remove_manual_capture()
    planner.restore_recommendations()

    assert planner.plan.to_dict() == original
    assert planner.table.rowCount() == 15
    assert not planner.restore_plan.isEnabled()
