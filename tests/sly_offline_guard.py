"""Opt-in regression guard: no real device, subprocess worker or training step."""


def forbidden(*args, **kwargs):
    raise AssertionError(
        "SLY offline validation forbids hardware, worker starts and training"
    )


def pytest_sessionstart(session):
    import sounddevice

    for name in (
        "query_devices",
        "query_hostapis",
        "Stream",
        "InputStream",
        "OutputStream",
        "RawStream",
        "play",
        "rec",
        "playrec",
    ):
        setattr(sounddevice, name, forbidden)
    import pytorch_lightning

    pytorch_lightning.Trainer.fit = forbidden
    import torch

    for optimizer in (torch.optim.Adam, torch.optim.AdamW, torch.optim.SGD):
        optimizer.step = forbidden
    from PySide6.QtCore import QProcess
    from paranam import queue_controller

    class GuardedProcess(QProcess):
        start = forbidden

    queue_controller.QProcess = GuardedProcess
    from paranam import training

    training.run_job = forbidden


import pytest


@pytest.hookimpl(hookwrapper=True, trylast=True)
def pytest_runtest_teardown(item, nextitem):
    yield
    # The upstream fixture closes windows but leaves their global wheel filters
    # installed until interpreter shutdown. Dispose function-scoped widgets while
    # Qt is still alive, avoiding Shiboken shutdown recursion in long test runs.
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QCoreApplication, QEvent
    import shiboken6

    app = QApplication.instance()
    if app is not None:
        widgets = list(app.topLevelWidgets())
        for widget in widgets:
            if shiboken6.isValid(widget):
                feedback = getattr(widget, "_calculation_feedback", None)
                if feedback is not None and shiboken6.isValid(feedback):
                    app.removeEventFilter(feedback.guard)
                    feedback.reveal.stop()
                    feedback.dismiss.stop()
                    if shiboken6.isValid(feedback.overlay):
                        feedback.overlay.timer.stop()
        for widget in widgets:
            if shiboken6.isValid(widget):
                from paranam.widgets import ValueWheelGuard

                for guard in widget.findChildren(ValueWheelGuard):
                    app.removeEventFilter(guard)
                shiboken6.delete(widget)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture(autouse=True)
def isolated_queue_for_each_case(tmp_path, monkeypatch):
    monkeypatch.setenv("PARANAM_QUEUE_ROOT", str(tmp_path / "isolated-sly-queue"))
