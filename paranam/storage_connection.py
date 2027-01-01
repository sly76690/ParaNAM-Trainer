"""Application-level network storage lifecycle."""

import time

from threading import Event

from PySide6.QtCore import (
    QObject,
    QThread,
    QTimer,
    Qt,
    Signal,
)

from . import storage, storage_network


class ConnectionWorker(QThread):

    result = Signal(object)
    state = Signal(str)

    def __init__(self, parent=None):

        super().__init__(parent)
        self.stop = Event()

    def run(self):

        try:

            profile = storage.active()

            if not profile.network_url:

                result = storage_network.ConnectionResult(
                    "not_configured",
                    "Automatic network recovery not configured.",
                )

            else:

                result = storage_network.reconnect(
                    profile,
                    cancel=self.stop.is_set,
                    progress=self.state.emit,
                )

        except Exception as error:

            result = storage_network.ConnectionResult(
                "error", str(error)
            )

        self.result.emit(result)


class StorageConnectionController(QObject):

    status_changed = Signal(object)
    state_changed = Signal(str)
    storage_restored = Signal()

    def __init__(self, app):

        super().__init__(app)

        self.app = app
        self.worker = None
        self.last_result = None
        self.next_attempt = 0.0
        self.stopping = False

        self.timer = QTimer(self)
        self.timer.setInterval(15000)
        self.timer.timeout.connect(self.check)

        app.applicationStateChanged.connect(
            self.application_state_changed
        )

        app.aboutToQuit.connect(self.shutdown)

    def start(self):

        if not self.stopping:

            self.timer.start()
            QTimer.singleShot(0, self.check)

    def application_state_changed(self, state):

        if state == Qt.ApplicationState.ApplicationActive:

            self.check()

    def check(self):

        if self.stopping or self.worker is not None:

            return

        if time.monotonic() < self.next_attempt:

            return

        self.worker = ConnectionWorker(self)

        self.worker.result.connect(self.receive)
        self.worker.state.connect(self.receive_state)
        self.worker.finished.connect(self.finished)

        self.worker.start()

    def receive_state(self, state):

        if not self.stopping:

            self.state_changed.emit(state)

    def receive(self, result):

        if self.stopping:

            return

        previous = self.last_result
        self.last_result = result

        if result.status in (
            "timeout",
            "error",
            "identity_mismatch",
            "unavailable",
            "read_only",
        ):

            self.next_attempt = time.monotonic() + 120

        else:

            self.next_attempt = 0.0

        if previous != result:

            self.status_changed.emit(result)

        if (
            result.connected
            and (
                previous is None
                or not previous.connected
            )
        ):

            self.storage_restored.emit()

    def finished(self):

        worker = self.worker
        self.worker = None

        if worker is not None:

            worker.deleteLater()

    def shutdown(self):

        self.stopping = True
        self.timer.stop()

        if self.worker is not None:

            self.worker.stop.set()


def install_storage_controller(app):

    existing = getattr(
        app, "sly_storage_connection", None
    )

    if existing is not None:

        return existing

    controller = StorageConnectionController(app)

    app.sly_storage_connection = controller
    controller.start()

    return controller
