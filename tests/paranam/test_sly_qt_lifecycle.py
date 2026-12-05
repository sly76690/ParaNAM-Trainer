"""Regression tests for application event filter cleanup."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from paranam import wizard
from paranam.wizard import WizardWindow


@pytest.fixture
def lifecycle(monkeypatch):

    app = Mock()

    monkeypatch.setattr(
        wizard,
        "QApplication",
        SimpleNamespace(instance=lambda: app),
    )

    feedback = SimpleNamespace(
        reveal=Mock(),
        dismiss=Mock(),
        overlay=Mock(),
        guard=Mock(),
    )

    window = SimpleNamespace(
        _value_wheel_guard=Mock(),
        _calculation_feedback=feedback,
    )

    return app, window, feedback


def test_global_wheel_filter_removed(lifecycle):

    app, window, feedback = lifecycle

    WizardWindow.release_application_filters(window)

    app.removeEventFilter.assert_any_call(
        window._value_wheel_guard
    )


def test_busy_overlay_filter_removed(lifecycle):

    app, window, feedback = lifecycle

    WizardWindow.release_application_filters(window)

    app.removeEventFilter.assert_any_call(
        feedback.guard
    )


def test_overlay_timers_stopped(lifecycle):

    app, window, feedback = lifecycle

    WizardWindow.release_application_filters(window)

    feedback.reveal.stop.assert_called_once()
    feedback.dismiss.stop.assert_called_once()
    feedback.overlay.timer.stop.assert_called_once()
    feedback.overlay.hide.assert_called_once()


def test_cleanup_without_overlay(lifecycle):

    app, window, feedback = lifecycle

    del window._calculation_feedback

    WizardWindow.release_application_filters(window)

    app.removeEventFilter.assert_called_once_with(
        window._value_wheel_guard
    )


def test_cleanup_without_filters(lifecycle):

    app, window, feedback = lifecycle

    WizardWindow.release_application_filters(
        SimpleNamespace()
    )

    app.removeEventFilter.assert_not_called()


def test_cleanup_without_application(monkeypatch):

    monkeypatch.setattr(
        wizard,
        "QApplication",
        SimpleNamespace(instance=lambda: None),
    )

    WizardWindow.release_application_filters(
        SimpleNamespace()
    )


def test_repeated_cleanup(lifecycle):

    app, window, feedback = lifecycle

    WizardWindow.release_application_filters(window)
    WizardWindow.release_application_filters(window)

    assert app.removeEventFilter.call_count == 4


def test_active_virtual_reamp_prevents_shutdown():

    window = SimpleNamespace(
        virtual_page=Mock(),
        release_application_filters=Mock(),
    )

    window.virtual_page.running.return_value = True

    event = Mock()

    WizardWindow.closeEvent(window, event)

    window.virtual_page.cancel.assert_called_once()
    event.ignore.assert_called_once()
    window.release_application_filters.assert_not_called()
