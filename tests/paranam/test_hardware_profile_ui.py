from copy import deepcopy

import pytest

from PySide6.QtWidgets import QApplication

from paranam.hardware_registry import triaxis_v1
from paranam.hardware_profile_ui import HardwareProfileDialog


@pytest.fixture(scope="module")
def app():

    return QApplication.instance() or QApplication([])


@pytest.fixture
def editor(app):

    dialog = HardwareProfileDialog(triaxis_v1())

    yield dialog

    dialog.close()
    dialog.deleteLater()


def test_physical_parameter_order(editor):

    assert editor.parameter.itemText(0) == "Gain"
    assert editor.parameter.count() == 9


def test_confirm_unknown_position(editor):

    editor.parameter.setCurrentText("Bass")
    editor.cycle_position(4)

    assert 4 in editor.current()["confirmed_values"]


def test_exclude_confirmed_position(editor):

    editor.parameter.setCurrentText("Bass")
    editor.cycle_position(1)

    assert 1 in editor.current()["excluded_values"]
    assert 1 not in editor.current()["confirmed_values"]


def test_clear_exclusion(editor):

    editor.parameter.setCurrentText("Gain")
    editor.cycle_position(6.5)

    assert 6.5 not in editor.current()["excluded_values"]
    assert 6.5 not in editor.current()["confirmed_values"]


def test_reset_parameter(editor):

    editor.parameter.setCurrentText("Bass")

    before = deepcopy(editor.current())

    editor.cycle_position(4)
    editor.reset_parameter()

    assert editor.current() == before


def test_zero_is_valid(editor):

    editor.parameter.setCurrentText("Presence")

    assert 0 in editor.current()["confirmed_values"]


def test_edit_does_not_modify_source(app):

    profile = triaxis_v1()
    before = deepcopy(profile)

    dialog = HardwareProfileDialog(profile)

    dialog.parameter.setCurrentText("Bass")
    dialog.cycle_position(4)

    assert profile == before

    dialog.close()
    dialog.deleteLater()


def test_revision_increment(editor):

    editor.parameter.setCurrentText("Bass")
    editor.cycle_position(4)
    editor.save()

    assert editor.profile["revision"] == 2


def test_parameter_isolation(editor):

    before = deepcopy(
        editor.profile["parameters"]["Presence"]
    )

    editor.parameter.setCurrentText("Bass")
    editor.cycle_position(4)

    assert editor.profile["parameters"]["Presence"] == before
