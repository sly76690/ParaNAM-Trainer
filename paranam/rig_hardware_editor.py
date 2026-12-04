"""Structured hardware and signal chain editors."""

from copy import deepcopy

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QPushButton,
    QHeaderView,
    QAbstractItemView,
)


class RigHardwareEditor(QWidget):

    FIELDS = (
        ("make", "Manufacturer"),
        ("model", "Model"),
        ("type", "Type"),
        ("serial", "Serial number"),
        ("firmware", "Firmware"),
        ("mode", "Mode"),
    )

    def __init__(self, parent=None):

        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.table = QTableWidget(0, len(self.FIELDS))

        self.table.setHorizontalHeaderLabels([
            label for _, label in self.FIELDS
        ])

        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(140)

        layout.addWidget(self.table)

        actions = QHBoxLayout()

        self.add_button = QPushButton("Add Hardware")
        self.remove_button = QPushButton("Remove Selected")

        actions.addWidget(self.add_button)
        actions.addWidget(self.remove_button)
        actions.addStretch()

        layout.addLayout(actions)

        self.add_button.clicked.connect(
            lambda: self.add_hardware({})
        )

        self.remove_button.clicked.connect(
            self.remove_selected
        )

    def add_hardware(self, hardware=None):

        hardware = deepcopy(hardware or {})

        row = self.table.rowCount()
        self.table.insertRow(row)

        for column, (key, _) in enumerate(self.FIELDS):

            value = hardware.get(key, "")

            item = QTableWidgetItem(
                "" if value is None else str(value)
            )

            if column == 0:
                from PySide6.QtCore import Qt
                item.setData(
                    Qt.ItemDataRole.UserRole,
                    hardware,
                )

            self.table.setItem(row, column, item)

    def set_hardware(self, hardware):

        self.table.setRowCount(0)

        for device in hardware:

            if not isinstance(device, dict):
                raise ValueError(
                    "Hardware entries must be objects"
                )

            self.add_hardware(device)

    def hardware(self):

        from PySide6.QtCore import Qt

        result = []

        for row in range(self.table.rowCount()):

            device = deepcopy(
                self.table.item(row, 0).data(
                    Qt.ItemDataRole.UserRole
                ) or {}
            )

            for column, (key, _) in enumerate(self.FIELDS):

                value = self.table.item(
                    row, column
                ).text().strip()

                if value:
                    device[key] = value
                else:
                    device.pop(key, None)

            if not device.get("model"):
                raise ValueError(
                    f"Hardware row {row + 1}: model is required"
                )

            result.append(device)

        return result

    def remove_selected(self):

        rows = {
            index.row()
            for index in
            self.table.selectionModel().selectedRows()
        }

        for row in sorted(rows, reverse=True):
            self.table.removeRow(row)


class RigSignalChainEditor(QWidget):

    def __init__(self, parent=None):

        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.table = QTableWidget(0, 1)
        self.table.setHorizontalHeaderLabels(["Signal path"])

        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.table.setMinimumHeight(150)

        layout.addWidget(self.table)

        actions = QHBoxLayout()

        for label, callback in (
            ("Add Stage", self.add_stage),
            ("Remove", self.remove_selected),
            ("Move Up", lambda: self.move(-1)),
            ("Move Down", lambda: self.move(1)),
        ):

            button = QPushButton(label)
            button.clicked.connect(callback)
            actions.addWidget(button)

        actions.addStretch()
        layout.addLayout(actions)

    def add_stage(self, value=""):

        from PySide6.QtCore import Qt

        if isinstance(value, bool):
            value = ""

        row = self.table.rowCount()
        self.table.insertRow(row)

        if isinstance(value, dict):

            label = str(
                value.get("name")
                or value.get("model")
                or value
            )

            item = QTableWidgetItem(label)

            item.setData(
                Qt.ItemDataRole.UserRole,
                deepcopy(value),
            )

            item.setFlags(
                item.flags() & ~Qt.ItemFlag.ItemIsEditable
            )

        else:

            item = QTableWidgetItem(str(value))

        self.table.setItem(row, 0, item)

    def set_chain(self, chain):

        self.table.setRowCount(0)

        for stage in chain:
            self.add_stage(stage)

    def chain(self):

        from PySide6.QtCore import Qt

        result = []

        for row in range(self.table.rowCount()):

            item = self.table.item(row, 0)

            original = item.data(
                Qt.ItemDataRole.UserRole
            )

            if original is not None:

                result.append(deepcopy(original))

            else:

                value = item.text().strip()

                if not value:
                    raise ValueError(
                        f"Signal stage {row + 1} is empty"
                    )

                result.append(value)

        return result

    def remove_selected(self):

        rows = {
            index.row()
            for index in
            self.table.selectionModel().selectedRows()
        }

        for row in sorted(rows, reverse=True):
            self.table.removeRow(row)

    def move(self, offset):

        current = self.table.currentRow()
        destination = current + offset

        if current < 0:
            return

        if not 0 <= destination < self.table.rowCount():
            return

        first = self.table.takeItem(current, 0)
        second = self.table.takeItem(destination, 0)

        self.table.setItem(current, 0, second)
        self.table.setItem(destination, 0, first)

        self.table.selectRow(destination)
