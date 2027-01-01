"""Read-only browser for persistent acquisition sessions."""

from PySide6.QtCore import Qt

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QDialogButtonBox,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
)

from . import storage

from .acquisition_session_store import (
    AcquisitionSessionStore,
    fingerprint,
)

from .acquisition_progress_store import (
    AcquisitionProgressStore,
)

from .acquisition_progress import (
    summarize_progress,
)


class AcquisitionSessionManagerDialog(QDialog):

    def __init__(
        self,
        parent=None,
        *,
        session_store=None,
        source_project=None,
    ):

        super().__init__(parent)

        self.store = session_store
        self.source_project = source_project
        self.sessions = []
        self.selected_session = None
        self.selected_snapshot = None

        self.setWindowTitle(
            "Acquisition Session Manager"
        )

        self.resize(1100, 750)

        layout = QVBoxLayout(self)

        layout.addWidget(QLabel(
            "<h2>SLY Acquisition Session Manager</h2>"
        ))

        self.location = QLabel()
        self.location.setWordWrap(True)
        layout.addWidget(self.location)

        controls = QHBoxLayout()
        layout.addLayout(controls)

        self.refresh_button = QPushButton("Refresh")
        controls.addWidget(self.refresh_button)

        self.open_button = QPushButton("Open Session")
        self.open_button.setEnabled(False)
        controls.addWidget(self.open_button)

        controls.addStretch()

        self.session_table = QTableWidget(0, 6)

        self.session_table.setHorizontalHeaderLabels([
            "Source project",
            "Created",
            "Train",
            "Validation",
            "Verified",
            "Integrity",
        ])

        self.configure_table(self.session_table)
        layout.addWidget(self.session_table, 1)

        self.summary = QLabel(
            "Select a saved acquisition session."
        )

        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)

        self.detail_table = QTableWidget(0, 0)
        self.configure_table(self.detail_table)

        layout.addWidget(self.detail_table, 2)

        notice = QLabel(
            "Read-only session inspection. "
            "Historical audio qualification and "
            "physical capture integration are pending."
        )

        notice.setWordWrap(True)
        layout.addWidget(notice)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Close
        )

        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.refresh_button.clicked.connect(
            self.refresh
        )

        self.open_button.clicked.connect(
            self.open_selected
        )

        self.session_table.itemSelectionChanged.connect(
            self.selection_changed
        )

        self.session_table.cellDoubleClicked.connect(
            self.open_selected
        )

        self.refresh()

    @staticmethod
    def configure_table(table):

        table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )

        table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )

        table.setSelectionMode(
            QTableWidget.SelectionMode.SingleSelection
        )

        table.verticalHeader().setVisible(False)

        table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

    @staticmethod
    def fill_row(table, row, values):

        for column, value in enumerate(values):

            table.setItem(
                row,
                column,
                QTableWidgetItem(str(value)),
            )

    def clear_details(self):

        self.selected_session = None
        self.selected_snapshot = None

        self.detail_table.setRowCount(0)
        self.detail_table.setColumnCount(0)

    def refresh(self, *_):

        self.clear_details()

        self.sessions = []
        self.session_table.setRowCount(0)
        self.open_button.setEnabled(False)

        try:

            if self.store is None:
                self.store = AcquisitionSessionStore()

            root = storage.guarded(
                self.store.root,
                self.store.mounts,
            )

            self.location.setText(str(root))

            paths = (
                sorted(root.glob("*.json"))
                if root.exists()
                else []
            )

            progress_store = AcquisitionProgressStore(
                self.store
            )

            for path in paths:

                identity = path.stem

                record = {
                    "identity": identity,
                    "session": None,
                    "snapshot": None,
                    "error": None,
                }

                try:

                    session = self.store.load(identity)
                    record["session"] = session

                    snapshot = progress_store.load(
                        identity
                    )

                    record["snapshot"] = snapshot

                except FileNotFoundError as exc:

                    record["error"] = (
                        f"Missing session data: {exc}"
                    )

                except (
                    OSError,
                    ValueError,
                    TypeError,
                    KeyError,
                ) as exc:

                    record["error"] = str(exc)

                self.sessions.append(record)

            self.sessions.sort(
                key=lambda record: (
                    (record["session"] or {}).get(
                        "created_at", ""
                    )
                ),
                reverse=True,
            )

            self.session_table.setRowCount(
                len(self.sessions)
            )

            for row, record in enumerate(self.sessions):

                session = record["session"] or {}
                plan = session.get("plan", {})

                snapshot = record["snapshot"]

                verified = (
                    summarize_progress(
                        snapshot["progress"]
                    )["verified"]
                    if snapshot is not None
                    else "?"
                )

                self.fill_row(
                    self.session_table,
                    row,
                    [
                        session.get(
                            "source_project",
                            record["identity"],
                        ),
                        session.get(
                            "created_at", ""
                        )[:19],
                        len(plan.get("train", [])),
                        len(plan.get("validation", [])),
                        verified,
                        "OK" if record["error"] is None
                        else "Review required",
                    ],
                )

            self.summary.setText(
                f"{len(self.sessions)} saved session(s)."
            )

        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
        ) as exc:

            self.summary.setText(
                f"Session storage unavailable: {exc}"
            )

    def selection_changed(self):

        row = self.session_table.currentRow()

        self.open_button.setEnabled(
            0 <= row < len(self.sessions)
        )

        self.clear_details()

    def open_selected(self, *_):

        row = self.session_table.currentRow()

        if not 0 <= row < len(self.sessions):
            return

        self.clear_details()

        identity = self.sessions[row]["identity"]

        try:

            session = self.store.load(identity)

            snapshot = AcquisitionProgressStore(
                self.store
            ).load(identity)

            self.selected_session = session
            self.selected_snapshot = snapshot

            progress = snapshot["progress"]
            summary = summarize_progress(progress)

            items = list(progress["items"].values())

            names = list(dict.fromkeys(
                name
                for item in items
                for name in item["coordinates"]
            ))

            columns = (
                ["#", "Split"]
                + names
                + ["State", "Attempts"]
            )

            self.detail_table.setColumnCount(
                len(columns)
            )

            self.detail_table.setHorizontalHeaderLabels(
                columns
            )

            # Preserve the saved plan's original order.
            ordered = []

            for split in ("train", "validation"):

                for point in session["plan"][split]:

                    item_id = fingerprint({
                        "session_id": identity,
                        "split": split,
                        "coordinates": point,
                    })

                    ordered.append(
                        progress["items"][item_id]
                    )

            self.detail_table.setRowCount(
                min(len(ordered), 2000)
            )

            for index, item in enumerate(
                ordered[:2000]
            ):

                self.fill_row(
                    self.detail_table,
                    index,
                    [
                        index + 1,
                        item["split"],
                    ] + [
                        item["coordinates"][name]
                        for name in names
                    ] + [
                        item["state"],
                        item["attempts"],
                    ],
                )

            source_status = (
                "Source not loaded"
            )

            if self.source_project is not None:

                current = fingerprint(
                    self.source_project.model_dump(
                        mode="json"
                    )
                )

                source_status = (
                    "Source metadata matches"
                    if current == session[
                        "source_fingerprint"
                    ]
                    else "Source metadata differs"
                )

            self.summary.setText(
                f"Session: {identity}\n"
                f"Revision: {snapshot['revision']} | "
                f"Pending: {summary['pending']} | "
                f"Recording: {summary['recording']} | "
                f"Captured: {summary['captured']} | "
                f"Verified: {summary['verified']} | "
                f"Failed: {summary['failed']} | "
                f"Skipped: {summary['skipped']}\n"
                f"{source_status} | "
                f"Displayed: "
                f"{min(len(ordered), 2000)} / "
                f"{len(ordered)}"
            )

        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
        ) as exc:

            self.clear_details()

            self.summary.setText(
                f"Session cannot be opened: {exc}"
            )
