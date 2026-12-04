"""Structured Qt parameter editor for SLY Rig Context."""

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QComboBox,
    QPushButton,
    QHeaderView,
    QAbstractItemView,
)

from .rig_templates import classify_parameters


class RigParameterEditor(QWidget):

    def __init__(self, parent=None):

        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.native_specs = {}

        self.table = QTableWidget(0, 4)

        self.table.setHorizontalHeaderLabels([
            "Parameter",
            "Classification",
            "Value",
            "Value type",
        ])

        header = self.table.horizontalHeader()

        header.setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )

        header.setSectionResizeMode(
            1, QHeaderView.ResizeMode.Interactive
        )

        header.setSectionResizeMode(
            2, QHeaderView.ResizeMode.Stretch
        )

        header.setSectionResizeMode(
            3, QHeaderView.ResizeMode.Interactive
        )

        header.resizeSection(1, 155)
        header.resizeSection(3, 135)

        self.table.verticalHeader().setDefaultSectionSize(42)

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.table.setMinimumHeight(300)
        self.table.verticalHeader().setVisible(False)

        layout.addWidget(self.table)

        actions = QHBoxLayout()

        self.add_button = QPushButton("Add Parameter")
        self.remove_button = QPushButton("Remove Selected")

        actions.addWidget(self.add_button)
        actions.addWidget(self.remove_button)
        actions.addStretch()

        layout.addLayout(actions)

        self.add_button.clicked.connect(
            lambda: self.add_parameter("", "Unknown", None)
        )

        self.remove_button.clicked.connect(
            self.remove_selected
        )

    def add_parameter(
        self,
        name="",
        classification="Unknown",
        value=None,
    ):

        row = self.table.rowCount()
        self.table.insertRow(row)

        self.table.setItem(
            row, 0, QTableWidgetItem(name)
        )

        status = QComboBox()

        status.addItems([
            "Fixed",
            "Variable",
            "Unknown",
        ])

        status.setCurrentText(classification)

        self.table.setCellWidget(row, 1, status)

        if isinstance(value, bool):
            value_type = "Boolean"
            text = str(value).lower()

        elif isinstance(value, (int, float)):
            value_type = "Number"
            text = str(value)

        else:
            value_type = "Text" if value is not None else "Number"
            text = "" if value is None else str(value)

        value_item = QTableWidgetItem(text)

        self.table.setItem(row, 2, value_item)

        kind = QComboBox()
        kind.addItems(["Number", "Text", "Boolean"])
        kind.setCurrentText(value_type)

        self.table.setCellWidget(row, 3, kind)

        def update_state(state):

            editable = state == "Fixed"

            flags = value_item.flags()

            if editable:
                flags |= Qt.ItemFlag.ItemIsEditable
            else:
                flags &= ~Qt.ItemFlag.ItemIsEditable

            value_item.setFlags(flags)
            kind.setEnabled(editable)

        status.currentTextChanged.connect(update_state)
        update_state(classification)

    def set_rows(self, rows):

        self.table.setRowCount(0)

        for name, classification, value in rows:
            self.add_parameter(
                name, classification, value
            )

    def set_native_controls(self, controls):

        from copy import deepcopy

        self.native_specs = {
            control["name"]: deepcopy(control)
            for control in controls
        }

        self.apply_native_protection()

    def apply_native_protection(self):

        for row in range(self.table.rowCount()):

            name_item = self.table.item(row, 0)
            name = name_item.text()

            status = self.table.cellWidget(row, 1)
            value = self.table.item(row, 2)
            kind = self.table.cellWidget(row, 3)

            if name not in self.native_specs:

                name_item.setFlags(
                    name_item.flags()
                    | Qt.ItemFlag.ItemIsEditable
                )

                status.setEnabled(True)
                continue

            spec = self.native_specs[name]

            name_item.setFlags(
                name_item.flags()
                & ~Qt.ItemFlag.ItemIsEditable
            )

            status.setCurrentText("Variable")
            status.setEnabled(False)

            value.setFlags(
                value.flags()
                & ~Qt.ItemFlag.ItemIsEditable
            )

            kind.setEnabled(False)

            description = "Defined by native capture plan"

            if (
                spec.get("min") is not None
                and spec.get("max") is not None
            ):

                description = (
                    f'{spec["min"]:g} - {spec["max"]:g}'
                )

                if spec.get("step") is not None:

                    description += (
                        f' / step {spec["step"]:g}'
                    )

            value.setText(description)

            tooltip = (
                "Native capture parameter. "
                "Modify its definition in the Plan page."
            )

            name_item.setToolTip(tooltip)
            status.setToolTip(tooltip)
            value.setToolTip(tooltip)

    def remove_selected(self):

        rows = {
            index.row()
            for index in
            self.table.selectionModel().selectedRows()
        }

        for row in sorted(rows, reverse=True):

            name = self.table.item(row, 0).text()

            if name in self.native_specs:
                continue

            self.table.removeRow(row)

    def rows(self):

        result = []

        for row in range(self.table.rowCount()):

            name = self.table.item(row, 0).text().strip()

            status = self.table.cellWidget(
                row, 1
            ).currentText()

            raw = self.table.item(row, 2).text().strip()

            kind = self.table.cellWidget(
                row, 3
            ).currentText()

            value = None

            if status == "Fixed" and raw:

                if kind == "Number":

                    value = float(raw.replace(",", "."))

                elif kind == "Boolean":

                    if raw.lower() not in ("true", "false"):
                        raise ValueError(
                            f"{name}: expected true or false"
                        )

                    value = raw.lower() == "true"

                else:

                    value = raw

            result.append((name, status, value))

        return result

    def settings(self):

        settings = classify_parameters(self.rows())

        variables = set(settings["variable_settings"])

        if not set(self.native_specs).issubset(variables):

            raise ValueError(
                "Native project parameters must remain variable"
            )

        return settings
