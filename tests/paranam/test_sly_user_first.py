"""Regression tests for the SLY User First Experience."""

from copy import deepcopy

import pytest

from PySide6.QtWidgets import QApplication

from paranam.sly_welcome import WelcomeExperience
from paranam.sly_recent_projects import (
    RecentProjects,
    RecentProjectCard,
)
from paranam.sly_profile_library import (
    ProfileLibraryDialog,
    ProfileCard,
    list_hardware_profiles,
)
from paranam.hardware_profile_store import HardwareProfileStore
from paranam.hardware_profile_ui import HardwareProfileDialog
from paranam.hardware_registry import triaxis_v1


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def store(tmp_path):
    registry = HardwareProfileStore(
        tmp_path / "HardwareProfiles"
    )
    registry.register(triaxis_v1())
    return registry


def test_welcome_four_intentions(app):

    widget = WelcomeExperience()

    assert len(widget.cards) == 4

    assert {
        item[0] for item in widget.INTENTIONS
    } == {
        "nam", "pnam", "enrich", "combine"
    }

    widget.close()


def test_welcome_intention_signal(app):

    widget = WelcomeExperience()

    received = []
    widget.intention.connect(received.append)

    for card in widget.cards:
        card.activated.emit()

    assert received == [
        "nam", "pnam", "enrich", "combine"
    ]

    widget.close()


def test_welcome_responsive_grid(app):

    widget = WelcomeExperience()

    widget.reflow(1)
    assert widget.columns == 1
    assert widget.grid.count() == 4

    widget.reflow(2)
    assert widget.columns == 2
    assert widget.grid.count() == 4

    widget.close()


def test_recent_projects_limited_to_three(app):

    widget = RecentProjects()

    widget.set_projects([
        (f"/project/{i}", {"name": f"Project {i}"})
        for i in range(10)
    ])

    assert widget.rows.count() == 3

    widget.close()


def test_recent_project_open_signal(app):

    widget = RecentProjects()

    widget.set_projects([
        ("/project/triaxis", {"name": "TriAxis"})
    ])

    received = []
    widget.activated.connect(received.append)

    card = widget.rows.itemAt(0).widget()
    card.activated.emit(card.path)

    assert received == ["/project/triaxis"]

    widget.close()


def test_library_reads_saved_profiles(store):

    profiles, errors = list_hardware_profiles(store)

    assert not errors
    assert len(profiles) == 1
    assert profiles[0]["model"] == "TriAxis"


def test_library_reads_latest_revision(store):

    profile = triaxis_v1()

    profile["revision"] = 2
    store.register(profile)

    profiles, errors = list_hardware_profiles(store)

    assert not errors
    assert len(profiles) == 1
    assert profiles[0]["revision"] == 2


def test_library_search(app, store):

    widget = ProfileLibraryDialog(store=store)

    widget.search.setText("TriAxis")

    assert any(
        isinstance(widget.rows.itemAt(i).widget(), ProfileCard)
        for i in range(widget.rows.count())
    )

    widget.search.setText("Unknown equipment")

    assert not any(
        isinstance(widget.rows.itemAt(i).widget(), ProfileCard)
        for i in range(widget.rows.count())
    )

    widget.close()


def test_profile_editor_nine_parameters(app):

    widget = HardwareProfileDialog(triaxis_v1())

    assert len(widget.parameter_cards) == 9
    assert widget.parameter.isHidden()
    assert widget.advanced_panel.isHidden()

    widget.close()


def test_profile_editor_direct_navigation(app):

    widget = HardwareProfileDialog(triaxis_v1())

    widget.parameter_cards["Bass"].click()

    assert widget.parameter.currentText() == "Bass"
    assert widget.parameter_title.text() == "Bass"
    assert widget.parameter_cards["Bass"].isChecked()

    widget.close()


def test_profile_editor_advanced_settings(app):

    widget = HardwareProfileDialog(triaxis_v1())

    widget.advanced_toggle.setChecked(True)

    assert not widget.advanced_panel.isHidden()

    widget.advanced_toggle.setChecked(False)

    assert widget.advanced_panel.isHidden()

    widget.close()


def test_profile_editor_responsive(app):

    widget = HardwareProfileDialog(triaxis_v1())

    for columns in (1, 2, 3):

        widget.reflow_parameters(columns)

        assert widget.parameter_columns == columns
        assert widget.parameter_grid.count() == 9

    widget.close()


def test_profile_editor_preserves_source(app):

    profile = triaxis_v1()
    original = deepcopy(profile)

    widget = HardwareProfileDialog(profile)

    widget.parameter.setCurrentText("Bass")
    widget.cycle_position(4)

    assert profile == original

    widget.reject()


def test_profile_editor_saves_new_revision(app):

    profile = triaxis_v1()

    widget = HardwareProfileDialog(profile)

    widget.parameter.setCurrentText("Bass")
    widget.cycle_position(4)
    widget.save()

    assert widget.profile["revision"] == profile["revision"] + 1
    assert 4 in widget.profile["parameters"]["Bass"]["confirmed_values"]

    widget.close()


def test_profile_editor_persistence(app, store):

    profile = triaxis_v1()

    widget = HardwareProfileDialog(profile)

    widget.parameter.setCurrentText("Bass")
    widget.cycle_position(4)
    widget.save()

    store.register(widget.profile)

    reopened = store.latest(profile["profile_id"])

    assert reopened == widget.profile
    assert reopened["revision"] == 2

    widget.close()
