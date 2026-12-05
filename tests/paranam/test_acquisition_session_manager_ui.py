"""Headless tests for saved acquisition session inspection."""

import json

import pytest

from PySide6.QtWidgets import QApplication

from paranam.acquisition_session_manager_ui import (
    AcquisitionSessionManagerDialog,
)

from paranam.acquisition_progress_store import (
    AcquisitionProgressStore,
)

from paranam.acquisition_session_store import (
    AcquisitionSessionStore,
)

from tests.paranam.test_acquisition_session_store import (
    saved_session,
)

from tests.paranam.test_progressive_workflow import (
    environment,
)


@pytest.fixture
def browser(saved_session):

    app = (
        QApplication.instance()
        or QApplication([])
    )

    store, identity, plan = saved_session

    progress = AcquisitionProgressStore(store)
    progress.initialize(identity)

    widget = AcquisitionSessionManagerDialog(
        session_store=store
    )

    yield widget, store, identity

    widget.close()


def test_session_list(browser):

    widget, store, identity = browser

    assert widget.session_table.rowCount() == 1
    assert widget.sessions[0]["identity"] == identity


def test_open_saved_session(browser):

    widget, store, identity = browser

    widget.session_table.selectRow(0)
    widget.open_selected()

    assert widget.selected_session["session_id"] == identity
    assert widget.detail_table.rowCount() == 10


def test_original_plan_order_preserved(browser):

    widget, store, identity = browser

    widget.session_table.selectRow(0)
    widget.open_selected()

    plan = store.load(identity)["plan"]

    expected = [
        ("train", point)
        for point in plan["train"]
    ] + [
        ("validation", point)
        for point in plan["validation"]
    ]

    headers = [
        widget.detail_table.horizontalHeaderItem(i).text()
        for i in range(
            widget.detail_table.columnCount()
        )
    ]

    for row, (split, point) in enumerate(expected):

        assert widget.detail_table.item(
            row, 1
        ).text() == split

        for name, value in point.items():

            column = headers.index(name)

            assert widget.detail_table.item(
                row, column
            ).text() == str(value)


def test_progress_reopened(browser):

    widget, store, identity = browser

    progress = AcquisitionProgressStore(store)

    initial = progress.load(identity)

    first = next(
        iter(initial["progress"]["items"])
    )

    progress.advance(
        identity,
        first,
        "recording",
        expected_revision=0,
    )

    widget.refresh()
    widget.session_table.selectRow(0)
    widget.open_selected()

    assert widget.selected_snapshot["revision"] == 1
    assert "Recording: 1" in widget.summary.text()


def test_browser_is_read_only(browser):

    widget, store, identity = browser

    plan_path = store.path(identity)

    progress_path = AcquisitionProgressStore(
        store
    ).path(identity)

    original_plan = plan_path.read_bytes()
    original_progress = progress_path.read_bytes()

    widget.refresh()
    widget.session_table.selectRow(0)
    widget.open_selected()

    assert plan_path.read_bytes() == original_plan
    assert progress_path.read_bytes() == original_progress


def test_corrupt_progress_blocks_open(browser):

    widget, store, identity = browser

    path = AcquisitionProgressStore(
        store
    ).path(identity)

    data = json.loads(path.read_text())
    data["payload"]["revision"] = 99
    path.write_text(json.dumps(data))

    widget.refresh()
    widget.session_table.selectRow(0)
    widget.open_selected()

    assert widget.selected_session is None
    assert "integrity" in widget.summary.text()


def test_missing_progress_is_not_recreated(browser):

    widget, store, identity = browser

    path = AcquisitionProgressStore(
        store
    ).path(identity)

    path.unlink()

    widget.refresh()
    widget.session_table.selectRow(0)
    widget.open_selected()

    assert widget.selected_session is None
    assert not path.exists()


def test_empty_store(tmp_path):

    app = (
        QApplication.instance()
        or QApplication([])
    )

    root = tmp_path / "absent"

    widget = AcquisitionSessionManagerDialog(
        session_store=AcquisitionSessionStore(root)
    )

    assert widget.session_table.rowCount() == 0
    assert not root.exists()

    widget.close()


def test_session_metadata_matches(
    browser, environment
):

    widget, store, identity = browser
    project, context = environment

    widget.source_project = project

    widget.session_table.selectRow(0)
    widget.open_selected()

    assert "Source metadata matches" in (
        widget.summary.text()
    )


def test_source_metadata_change_detected(
    browser, environment
):

    widget, store, identity = browser
    project, context = environment

    project = project.model_copy(deep=True)
    project.name = "Changed source"

    widget.source_project = project

    widget.session_table.selectRow(0)
    widget.open_selected()

    assert "Source metadata differs" in (
        widget.summary.text()
    )
