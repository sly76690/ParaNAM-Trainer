"""Native read-only Capture Tracker page."""

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QProgressBar,
    QMessageBox,
)

from .capture_tracker_matrix import CaptureTrackerMatrix
from .rig_context_ui import RigContextDialog

from .capture_tracker import (
    capture_rows,
    summarize,
    parameter_coverage,
)


class CaptureTrackerPage(QWidget):

    def __init__(self, wizard):
        super().__init__(wizard)

        self.wizard = wizard

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        eyebrow = QLabel("SLY CAPTURE INTELLIGENCE")
        eyebrow.setObjectName("eyebrow")
        layout.addWidget(eyebrow)

        title = QLabel("Capture Tracker")
        title.setObjectName("title")
        layout.addWidget(title)

        self.description = QLabel(
            "Track recordings and parameter coverage."
        )
        self.description.setObjectName("muted")
        self.description.setWordWrap(True)
        layout.addWidget(self.description)

        stats = QHBoxLayout()
        self.metrics = {}

        for name, caption in (
            ("total", "Planned"),
            ("completed", "Completed"),
            ("pending", "Pending"),
            ("issues", "File issues"),
        ):
            column = QVBoxLayout()
            value = QLabel("—")
            value.setObjectName("title")
            self.metrics[name] = value

            column.addWidget(QLabel(caption))
            column.addWidget(value)
            stats.addLayout(column)

        layout.addLayout(stats)

        layout.addWidget(QLabel("Capture plan progress"))

        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        layout.addWidget(self.progress)

        self.coverage = QLabel("Parameter coverage: —")
        self.coverage.setWordWrap(True)
        layout.addWidget(self.coverage)

        self.axes = QLabel("")
        self.axes.setObjectName("muted")
        self.axes.setWordWrap(True)
        layout.addWidget(self.axes)

        refresh = QPushButton("Refresh Tracker")
        refresh.clicked.connect(self.refresh)
        actions = QHBoxLayout()
        actions.addWidget(refresh)

        self.rig_button = QPushButton("Rig Context")
        self.rig_button.clicked.connect(self.open_rig_context)
        actions.addWidget(self.rig_button)

        layout.addLayout(actions)

        self.coverage_matrix = CaptureTrackerMatrix(self)
        layout.addWidget(self.coverage_matrix)

        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels([
            "Split",
            "Parameters",
            "Status",
            "Audio file",
            "Path",
        ])

        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )

        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(260)

        layout.addWidget(self.table, 1)


        self.enrichment_button = QPushButton(
            "Progressive Enrichment"
        )

        self.enrichment_button.setToolTip(
            "Extend an existing PNAM with new parameter dimensions"
        )

        self.enrichment_button.clicked.connect(
            self.open_progressive_enrichment
        )

        layout.insertWidget(1, self.enrichment_button)


    def open_progressive_enrichment(self):

        from .rig_context_binding import (
            active_reference,
            resolve_reference,
        )

        from .rig_context_registry import RigContextRegistry

        from .progressive_enrichment_ui import (
            ProgressiveEnrichmentDialog,
        )

        workspace = self.wizard.workspace

        if workspace is None:

            QMessageBox.warning(
                self,
                "Progressive Enrichment",
                "Open a project first.",
            )

            return

        if self.wizard.busy():

            QMessageBox.warning(
                self,
                "Progressive Enrichment",
                "Stop the current operation first.",
            )

            return

        if workspace.project.capture_type != "parametric":

            QMessageBox.warning(
                self,
                "Progressive Enrichment",
                "A parametric source project is required.",
            )

            return

        try:

            registry = RigContextRegistry()

            reference = active_reference(
                workspace.project, registry
            )

            if reference is None:

                answer = QMessageBox.question(
                    self,
                    "Progressive Enrichment",
                    "This project has no active Rig Context. "
                    "Open Rig Context to qualify its settings?",
                )

                if answer != QMessageBox.StandardButton.Yes:
                    return

                self.open_rig_context()

                reference = active_reference(
                    workspace.project, registry
                )

                if reference is None:
                    return

            context = resolve_reference(
                reference, registry
            )

            dialog = ProgressiveEnrichmentDialog(
                workspace.project,
                context,
                self,
            )

            dialog.exec()

        except (OSError, ValueError, KeyError, TypeError) as error:

            QMessageBox.warning(
                self,
                "Progressive Enrichment",
                str(error),
            )

    def open_rig_context(self):

        workspace = self.wizard.workspace

        if workspace is None:
            QMessageBox.warning(
                self,
                "Rig Context",
                "Open a project first.",
            )
            return

        if self.wizard.busy():
            QMessageBox.warning(
                self,
                "Rig Context",
                "Stop the current operation first.",
            )
            return

        dialog = RigContextDialog(workspace, self)
        dialog.exec()

        self.refresh()

    def refresh(self):
        workspace = self.wizard.workspace
        self.coverage_matrix.set_workspace(workspace)

        if workspace is None:
            self.description.setText("Open a project first.")
            self.table.setRowCount(0)
            self.coverage.setText("Parameter coverage: —")
            self.axes.clear()
            self.progress.setValue(0)

            for value in self.metrics.values():
                value.setText("—")

            return

        try:
            stats = summarize(workspace)
            rows = capture_rows(workspace)

            self.description.setText(str(workspace.directory))

            for name in ("total", "completed", "pending"):
                self.metrics[name].setText(str(stats[name]))

            issues = (
                stats["missing_files"]
                + stats["unavailable"]
            )

            self.metrics["issues"].setText(str(issues))

            percent = stats["progress_percent"]

            self.progress.setValue(
                round((percent or 0) * 10)
            )

            self.progress.setFormat(
                f"{percent:.1f}%" if percent is not None
                else "Not applicable"
            )

            if workspace.project.capture_type == "parametric":
                result = parameter_coverage(workspace)
                coverage = result["coverage_percent"]

                percent_text = (
                    f"{coverage:.2f}%"
                    if coverage is not None else "N/A"
                )

                self.coverage.setText(
                    f"Parameter coverage: {percent_text}"
                    f" | Covered: {result['covered']:,}"
                    f" / {result['allowed']:,}"
                    f" | Missing: {result['missing']:,}"
                    f" | Recorded: {result['captured']:,}"
                    f" | Synthetic: {result['synthetic']:,}"
                )

                self.axes.setText(
                    " | ".join(
                        f"{name}: {len(values)} values"
                        for name, values in result["axes"].items()
                    )
                )
            else:
                self.coverage.setText(
                    "Parameter coverage: static project"
                )
                self.axes.clear()

            self.table.setColumnWidth(0, 100)
            self.table.setColumnWidth(1, 280)
            self.table.setColumnWidth(2, 120)
            self.table.setColumnWidth(3, 110)

            self.table.setSortingEnabled(False)

            try:
                self.table.setRowCount(len(rows))

                for index, row in enumerate(rows):
                    params = ", ".join(
                        f"{name}={value}"
                        for name, value in row["params"].items()
                    )

                    exists = row["file_exists"]
                    audio = (
                        "Available" if exists is True
                        else "Missing" if exists is False
                        else "—"
                    )

                    columns = (
                        row["split"].title(),
                        params,
                        (
                            "Virtual"
                            if row.get("virtual")
                            and row["state"] == "captured"
                            else row["state"].replace("_", " ").title()
                        ),
                        audio,
                        row["path"],
                    )

                    for column, value in enumerate(columns):
                        self.table.setItem(
                            index,
                            column,
                            QTableWidgetItem(str(value))
                        )
            finally:
                self.table.setSortingEnabled(True)

        except (OSError, ValueError) as error:
            self.description.setText(
                f"Tracker unavailable: {error}"
            )
            self.table.setRowCount(0)
            self.coverage.setText("Parameter coverage: —")
            self.axes.clear()
            self.progress.setValue(0)

            for value in self.metrics.values():
                value.setText("—")
