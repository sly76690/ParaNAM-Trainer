"""Structured hardware and signal chain editors."""

from copy import deepcopy

from .hardware_profile_ui import HardwareProfileDialog
from .hardware_profile_store import HardwareProfileStore

from .hardware_registry import (
    triaxis_v1,
    validate_profile,
    physical_axis,
    acquisition_axis,
)

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QPushButton,
    QHeaderView,
    QAbstractItemView,
    QDialog,
    QLabel,
    QMessageBox,
    QInputDialog,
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
        self.profile_button = QPushButton("Hardware Profile")
        self.parameters_button = QPushButton("View Parameters")
        self.edit_profile_button = QPushButton("Edit Parameters")

        actions.addWidget(self.add_button)
        actions.addWidget(self.remove_button)
        actions.addWidget(self.profile_button)
        actions.addWidget(self.parameters_button)
        actions.addWidget(self.edit_profile_button)

        self.edit_profile_button.clicked.connect(
            self.edit_hardware_profile
        )
        actions.addStretch()

        self.profile_button.clicked.connect(
            self.select_hardware_profile
        )

        self.parameters_button.clicked.connect(
            self.view_hardware_parameters
        )

        layout.addLayout(actions)

        self.add_button.clicked.connect(
            lambda: self.add_hardware({})
        )

        self.remove_button.clicked.connect(
            self.remove_selected
        )


    def edit_hardware_profile(self):

        from PySide6.QtCore import Qt

        try:

            row = self.selected_hardware_row()

            item = self.table.item(row, 0)

            device = deepcopy(
                item.data(Qt.ItemDataRole.UserRole) or {}
            )

            profile = device.get("parameter_profile")

            if not profile:

                raise ValueError(
                    "Associate a hardware profile first."
                )

            store = HardwareProfileStore()

            latest = store.latest(profile["profile_id"])

            if latest is not None:

                if latest != profile:

                    answer = QMessageBox.question(
                        self,
                        "Newer Hardware Profile",
                        "The central registry contains a different "
                        "profile revision. Open the latest saved "
                        "revision instead?",
                    )

                    if answer != QMessageBox.StandardButton.Yes:
                        return

                    profile = latest

            elif profile != triaxis_v1():

                raise ValueError(
                    "Unregistered profile history. "
                    "Associate the original profile first."
                )

            dialog = HardwareProfileDialog(profile, self)

            if dialog.exec() == QDialog.DialogCode.Accepted:

                if latest is None:
                    store.register(profile)

                saved_path = store.register(dialog.profile)

                saved = store.load(
                    dialog.profile["profile_id"],
                    dialog.profile["revision"],
                )

                if saved != dialog.profile:
                    raise ValueError(
                        "Saved profile verification failed."
                    )

                device["parameter_profile"] = deepcopy(saved)

                QMessageBox.information(
                    self,
                    "Hardware Profile Saved",
                    "Profile saved permanently."
                    + chr(10)
                    + "Revision: "
                    + str(saved["revision"])
                    + chr(10)
                    + str(saved_path),
                )

                item.setData(
                    Qt.ItemDataRole.UserRole,
                    device,
                )

                self.update_profile_display(row, device)

        except Exception as error:

            QMessageBox.warning(
                self, "Hardware Profile Editor", str(error)
            )

    def selected_hardware_row(self):

        rows = self.table.selectionModel().selectedRows()

        if len(rows) != 1:

            raise ValueError(
                "Select exactly one hardware device."
            )

        return rows[0].row()


    def select_hardware_profile(self):

        from PySide6.QtCore import Qt

        try:

            row = self.selected_hardware_row()

            item = self.table.item(row, 0)

            device = deepcopy(
                item.data(Qt.ItemDataRole.UserRole) or {}
            )

            choices = [
                "Mesa Boogie TriAxis V1",
                "Remove profile association",
            ]

            selection, accepted = QInputDialog.getItem(
                self,
                "Hardware Profile",
                "Select the physical hardware reference:",
                choices,
                0,
                False,
            )

            if not accepted:
                return

            if selection == choices[1]:

                device.pop("parameter_profile", None)

            else:

                model = self.table.item(row, 1).text()
                firmware = self.table.item(row, 4).text()

                if "triaxis" not in model.lower():

                    raise ValueError(
                        "This profile requires a TriAxis device."
                    )

                normalized = firmware.strip().lower()

                if normalized not in (
                    "", "v1", "1", "1.0", "v1.0"
                ):

                    raise ValueError(
                        "The selected firmware is not V1."
                    )

                answer = QMessageBox.question(
                    self,
                    "Associate Hardware Profile",
                    "Associate the latest available TriAxis V1 profile?"
                    "\\nUnconfirmed positions require physical review."
                    "\\nExisting captures will not be modified.",
                )

                if answer != QMessageBox.StandardButton.Yes:
                    return

                default = triaxis_v1()

                store = HardwareProfileStore()

                latest = store.latest(
                    default["profile_id"]
                )

                device["parameter_profile"] = (
                    latest if latest is not None
                    else default
                )

            item.setData(
                Qt.ItemDataRole.UserRole,
                device,
            )

            self.update_profile_display(row, device)

        except Exception as error:

            QMessageBox.warning(
                self, "Hardware Profile", str(error)
            )


    def update_profile_display(self, row, device):

        item = self.table.item(row, 0)

        profile = device.get("parameter_profile")

        if profile:

            item.setToolTip(
                profile["profile_id"]
                + " | Revision "
                + str(profile["revision"])
                + " | "
                + profile["verification"]
            )

        else:

            item.setToolTip("No hardware profile associated")


    def view_hardware_parameters(self):

        from PySide6.QtCore import Qt

        try:

            row = self.selected_hardware_row()

            device = self.table.item(row, 0).data(
                Qt.ItemDataRole.UserRole
            ) or {}

            profile = device.get("parameter_profile")

            if not profile:

                raise ValueError(
                    "Associate a hardware profile first."
                )

            validate_profile(profile)

            dialog = QDialog(self)

            dialog.setWindowTitle(
                "Hardware Parameter Reference"
            )

            dialog.resize(1050, 480)

            layout = QVBoxLayout(dialog)

            heading = QLabel(
                profile["manufacturer"] + " "
                + profile["model"] + " | "
                + profile["firmware"] + " | Revision "
                + str(profile["revision"])
            )

            layout.addWidget(heading)

            description = QLabel(
                "Documented positions are provisional. "
                "Confirmed positions are safe candidates "
                "for physical acquisition planning."
            )

            description.setWordWrap(True)

            layout.addWidget(description)

            columns = [
                "Parameter",
                "Documented values",
                "Confirmed values",
                "Excluded",
                "Preferred range",
                "Reference",
            ]

            table = QTableWidget(
                len(profile["parameters"]),
                len(columns),
            )

            table.setHorizontalHeaderLabels(columns)

            table.setEditTriggers(
                QAbstractItemView.EditTrigger.NoEditTriggers
            )

            def format_values(values):

                return " · ".join(
                    f"{float(v):g}" for v in values
                )

            for index, (name, parameter) in enumerate(
                profile["parameters"].items()
            ):

                values = [
                    name,
                    format_values(
                        physical_axis(
                            parameter,
                            confirmed_only=False,
                        )
                    ),
                    format_values(physical_axis(parameter)),
                    format_values(
                        parameter["excluded_values"]
                    ),
                    (
                        (
                            f'{parameter["acquisition_min"]:g}'
                            " - "
                            f'{parameter["acquisition_max"]:g}'
                        )
                        if parameter.get("priority_enabled", True)
                        else "No preference"
                    ),
                    f'{parameter["reference_value"]:g}',
                ]

                for column, value in enumerate(values):

                    table.setItem(
                        index,
                        column,
                        QTableWidgetItem(value),
                    )

            table.horizontalHeader().setSectionResizeMode(
                QHeaderView.ResizeMode.ResizeToContents
            )

            layout.addWidget(table)

            close = QPushButton("Close")

            close.clicked.connect(dialog.accept)

            layout.addWidget(close)

            dialog.exec()

        except Exception as error:

            QMessageBox.warning(
                self,
                "Hardware Parameters",
                str(error),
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

        self.update_profile_display(row, hardware)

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
