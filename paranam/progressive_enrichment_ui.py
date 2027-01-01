"""Progressive enrichment planning dialog."""

from math import isfinite

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QCheckBox,
    QLineEdit,
    QPushButton,
    QDialogButtonBox,
    QProgressBar,
)

from nam.capture.params import KnobSpec

from .progressive_workflow import preview_enrichment


class ProgressiveEnrichmentDialog(QDialog):

    def __init__(
        self,
        source_project,
        source_context,
        parent=None,
    ):

        super().__init__(parent)

        self.source_project = source_project
        self.source_context = source_context
        self.preview = None
        self.rows = {}

        self.setWindowTitle("Progressive Enrichment")
        self.resize(880, 560)

        layout = QVBoxLayout(self)

        title = QLabel(
            "<h2>Progressive PNAM Enrichment</h2>"
        )

        layout.addWidget(title)

        layout.addWidget(QLabel(
            f"Source project: {source_project.name}"
        ))

        layout.addWidget(QLabel(
            "Select fixed parameters to promote. "
            "Original recordings remain unchanged."
        ))

        self.table = QTableWidget(0, 5)

        self.table.setHorizontalHeaderLabels([
            "Promote",
            "Parameter",
            "Historical value",
            "Target values",
            "Status",
        ])

        header = self.table.horizontalHeader()

        header.setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )

        header.setSectionResizeMode(
            3,
            QHeaderView.ResizeMode.Stretch,
        )

        layout.addWidget(self.table)

        for name, value in (
            source_context.fixed_settings.items()
        ):

            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
            ):
                continue

            row = self.table.rowCount()
            self.table.insertRow(row)

            enabled = QCheckBox()
            self.table.setCellWidget(
                row, 0, enabled
            )

            self.table.setItem(
                row, 1, QTableWidgetItem(name)
            )

            self.table.setItem(
                row, 2, QTableWidgetItem(str(value))
            )

            editor = QLineEdit(str(value))

            editor.setPlaceholderText(
                "Comma-separated values"
            )

            self.table.setCellWidget(
                row, 3, editor
            )

            status = QTableWidgetItem(
                "Fixed parameter"
            )

            self.table.setItem(row, 4, status)

            self.rows[name] = (
                enabled,
                editor,
                status,
                value,
            )

            enabled.toggled.connect(
                self.refresh_preview
            )

            editor.textChanged.connect(
                self.refresh_preview
            )

        self.table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )

        self.summary = QLabel(
            "Select a parameter to begin."
        )

        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)

        self.coverage = QProgressBar()
        self.coverage.setRange(0, 1000)
        self.coverage.setValue(0)

        layout.addWidget(self.coverage)

        self.acquisition_button = QPushButton(
            "Acquisition Intelligence"
        )

        self.acquisition_button.setEnabled(False)

        self.acquisition_button.clicked.connect(
            self.open_acquisition_intelligence
        )

        layout.addWidget(self.acquisition_button)

        self.sessions_button = QPushButton(
            "Acquisition Sessions"
        )

        self.sessions_button.clicked.connect(
            self.open_acquisition_sessions
        )

        layout.addWidget(self.sessions_button)

        self.notice = QLabel(
            "Planning only. Candidates require "
            "integrity, provenance and calibration review."
        )

        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)

        buttons = QHBoxLayout()

        self.refresh_button = QPushButton(
            "Refresh preview"
        )

        self.refresh_button.clicked.connect(
            self.refresh_preview
        )

        buttons.addWidget(self.refresh_button)
        buttons.addStretch()

        self.close_buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Close
        )

        self.close_buttons.rejected.connect(
            self.reject
        )

        buttons.addWidget(self.close_buttons)
        layout.addLayout(buttons)

        self.refresh_preview()

    @staticmethod
    def parse_values(text, historical):

        values = sorted({
            float(item.strip())
            for item in text.split(",")
            if item.strip()
        })

        if not values or not all(
            isfinite(value) for value in values
        ):
            raise ValueError(
                "Enter finite numeric values"
            )

        if len(values) < 2:
            raise ValueError(
                "At least two distinct values are required"
            )

        if historical not in values:
            raise ValueError(
                f"Historical value {historical} "
                "must remain in the target grid"
            )

        return values

    def selected_controls(self):

        controls = []

        for name, row in self.rows.items():

            enabled, editor, status, historical = row

            if not enabled.isChecked():

                status.setText("Fixed parameter")
                continue

            try:

                values = self.parse_values(
                    editor.text(), historical
                )

                step = min(
                    b - a
                    for a, b in zip(
                        values, values[1:]
                    )
                )

                control = KnobSpec(
                    name=name,
                    min=values[0],
                    max=values[-1],
                    default=float(historical),
                    step=step,
                    allowed_values=values,
                )

                controls.append(control)

                status.setText(
                    f"{len(values)} values"
                )

            except (ValueError, TypeError) as exc:

                status.setText("Invalid grid")

                raise ValueError(
                    f"{name}: {exc}"
                ) from exc

        return controls

    def refresh_preview(self, *_):

        self.acquisition_button.setEnabled(False)

        self.preview = None
        self.coverage.setValue(0)

        try:

            controls = self.selected_controls()

            if not controls:

                self.summary.setText(
                    "Select a parameter to begin."
                )

                return

            self.preview = preview_enrichment(
                self.source_project,
                self.source_context,
                controls,
            )

            result = self.preview

            self.acquisition_button.setEnabled(True)

            ratio = (
                result.historical_candidates
                / result.total_combinations
                if result.total_combinations
                else 0
            )

            self.coverage.setValue(
                min(1000, round(ratio * 1000))
            )

            self.coverage.setFormat(
                f"{ratio * 100:.1f}% candidate coverage"
            )

            self.summary.setText(
                f"Target dimensions: {len(result.axes)}\n"
                f"Theoretical combinations: "
                f"{result.total_combinations}\n"
                f"Historical candidates: "
                f"{result.historical_candidates}\n"
                f"Rejected coordinates: "
                f"{result.rejected_candidates}\n"
                f"Uncovered combinations: "
                f"{result.theoretical_remaining}"
            )

        except (ValueError, TypeError, KeyError) as exc:

            self.summary.setText(str(exc))
            self.coverage.setFormat("Invalid plan")


    def open_acquisition_intelligence(self, *_):

        if self.preview is None:
            return

        from .acquisition_intelligence_ui import (
            AcquisitionIntelligenceDialog,
        )

        dialog = AcquisitionIntelligenceDialog(
            self.preview,
            self,
            source_project=self.source_project,
        )

        dialog.exec()


    def open_acquisition_sessions(self, *_):

        from .acquisition_session_manager_ui import (
            AcquisitionSessionManagerDialog,
        )

        dialog = AcquisitionSessionManagerDialog(
            self,
            source_project=self.source_project,
        )

        dialog.exec()
