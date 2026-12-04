"""Explicit human review of recovered historical settings."""

from copy import deepcopy
import math

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QPushButton,
    QDialogButtonBox,
    QPlainTextEdit,
    QMessageBox,
)


class HistoricalReviewDialog(QDialog):

    def __init__(self, recovery, parent=None):

        super().__init__(parent)

        self.recovery = deepcopy(recovery)

        self.setWindowTitle("Historical Context Recovery")
        self.resize(960, 650)

        layout = QVBoxLayout(self)

        title = QLabel(
            "Review historical hardware settings"
        )

        layout.addWidget(title)

        source = QLabel(
            "Source: " + recovery.get("source", "Unknown")
        )

        source.setWordWrap(True)
        layout.addWidget(source)

        warning = QLabel(
            "Historical notes may predate later captures. "
            "Confirm only settings known to be correct "
            "for the intended configuration."
        )

        warning.setWordWrap(True)
        layout.addWidget(warning)

        self.table = QTableWidget(0, 4)

        self.table.setHorizontalHeaderLabels([
            "Confirm",
            "Parameter",
            "Proposed value",
            "Historical evidence",
        ])

        header = self.table.horizontalHeader()

        header.setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )

        header.setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )

        header.setSectionResizeMode(
            2, QHeaderView.ResizeMode.Interactive
        )

        header.setSectionResizeMode(
            3, QHeaderView.ResizeMode.Stretch
        )

        header.resizeSection(2, 150)

        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)

        for proposal in recovery.get("proposals", []):

            row = self.table.rowCount()
            self.table.insertRow(row)

            check = QTableWidgetItem()

            check.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsUserCheckable
            )

            check.setCheckState(Qt.CheckState.Unchecked)

            self.table.setItem(row, 0, check)

            parameter = QTableWidgetItem(
                proposal["parameter"]
            )

            parameter.setFlags(
                parameter.flags()
                & ~Qt.ItemFlag.ItemIsEditable
            )

            self.table.setItem(row, 1, parameter)

            self.table.setItem(
                row, 2,
                QTableWidgetItem(str(proposal["value"]))
            )

            evidence = QTableWidgetItem(
                proposal["evidence"]
            )

            evidence.setFlags(
                evidence.flags()
                & ~Qt.ItemFlag.ItemIsEditable
            )

            self.table.setItem(row, 3, evidence)

        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()

        select_all = QPushButton("Select All")
        clear = QPushButton("Clear")

        select_all.clicked.connect(
            lambda: self.select_all(True)
        )

        clear.clicked.connect(
            lambda: self.select_all(False)
        )

        actions.addWidget(select_all)
        actions.addWidget(clear)
        actions.addStretch()

        self.counter = QLabel()
        actions.addWidget(self.counter)

        layout.addLayout(actions)

        layout.addWidget(QLabel("Original historical notes"))

        from .rig_historical_recovery import (
            normalize_historical_notes,
        )

        self.notes = QPlainTextEdit(
            normalize_historical_notes(
                recovery.get("notes", "")
            )
        )

        self.notes.setReadOnly(True)
        self.notes.setMaximumHeight(160)

        layout.addWidget(self.notes)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )

        self.apply_button = self.buttons.button(
            QDialogButtonBox.StandardButton.Ok
        )

        self.apply_button.setText(
            "Apply Confirmed Settings"
        )

        self.buttons.accepted.connect(
            self.validate_and_accept
        )

        self.buttons.rejected.connect(self.reject)

        layout.addWidget(self.buttons)

        self.table.itemChanged.connect(
            self.update_counter
        )

        self.update_counter()

    def select_all(self, checked):

        state = (
            Qt.CheckState.Checked
            if checked
            else Qt.CheckState.Unchecked
        )

        for row in range(self.table.rowCount()):
            self.table.item(row, 0).setCheckState(state)

        self.update_counter()

    def update_counter(self, *_):

        total = self.table.rowCount()

        count = sum(
            self.table.item(row, 0).checkState()
            == Qt.CheckState.Checked
            for row in range(total)
        )

        self.counter.setText(
            f"{count}/{total} confirmed"
        )

        self.apply_button.setEnabled(count > 0)

    def confirmed_settings(self):

        result = {}

        for row in range(self.table.rowCount()):

            if (
                self.table.item(row, 0).checkState()
                != Qt.CheckState.Checked
            ):
                continue

            name = self.table.item(row, 1).text()

            raw = self.table.item(row, 2).text()

            value = float(raw.replace(",", "."))

            if not math.isfinite(value):
                raise ValueError(
                    f"Invalid value for {name}"
                )

            if name in result:
                raise ValueError(
                    f"Duplicate parameter: {name}"
                )

            result[name] = value

        return result

    def validate_and_accept(self):

        try:

            if self.confirmed_settings():
                self.accept()

        except ValueError as error:

            QMessageBox.warning(
                self,
                "Invalid historical settings",
                str(error),
            )
