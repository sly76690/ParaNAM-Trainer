"""Interactive editor for physical hardware parameter profiles."""

from copy import deepcopy

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QDoubleSpinBox,
    QCheckBox,
    QInputDialog,
    QMessageBox,
    QDialogButtonBox,
    QWidget,
)

from .hardware_registry import (
    validate_profile,
    register_position,
    physical_axis,
    acquisition_axis,
)


from .hardware_acquisition_policy import (
    available_positions,
    preferred_positions,
)


TRIAXIS_ORDER = (
    "Gain",
    "Treble",
    "Middle",
    "Bass",
    "Lead 1 Drive",
    "Lead 2 Drive",
    "Master",
    "Presence",
    "Dynamic Voice",
)


class HardwareProfileDialog(QDialog):

    def __init__(self, profile, parent=None):

        super().__init__(parent)

        self.original = deepcopy(profile)
        self.profile = deepcopy(profile)

        validate_profile(self.profile)

        self.setWindowTitle("Hardware Profile Editor")
        self.resize(850, 540)

        layout = QVBoxLayout(self)

        self.heading = QLabel(
            profile["manufacturer"] + " "
            + profile["model"] + " | "
            + profile["firmware"]
        )

        layout.addWidget(self.heading)

        description = QLabel(
            "Confirm physical positions directly on your hardware. "
            "No audio recording is required."
        )

        description.setWordWrap(True)
        layout.addWidget(description)

        self.parameter = QComboBox()

        names = self.profile["parameters"]

        ordered = [
            name for name in TRIAXIS_ORDER
            if name in names
        ]

        ordered.extend(
            name for name in names
            if name not in ordered
        )

        self.parameter.addItems(ordered)

        layout.addWidget(QLabel("Hardware parameter"))
        layout.addWidget(self.parameter)

        legend = QLabel(
            "Green: confirmed | Red: unavailable | "
            "Grey: not verified"
        )

        layout.addWidget(legend)

        self.grid_widget = QWidget()
        self.grid = QGridLayout(self.grid_widget)

        layout.addWidget(self.grid_widget)

        actions = QHBoxLayout()

        self.confirm_all = QPushButton(
            "Confirm All Documented"
        )

        self.reset = QPushButton(
            "Reset Parameter"
        )

        actions.addWidget(self.confirm_all)
        actions.addWidget(self.reset)

        self.add_position_button = QPushButton(
            "Add Physical Position"
        )

        actions.addWidget(self.add_position_button)

        self.add_position_button.clicked.connect(
            self.add_physical_position
        )

        layout.addLayout(actions)

        self.priority_enabled = QCheckBox(
            "Enable acquisition preferences"
        )

        self.priority_enabled.setToolTip(
            "Optional guidance only. "
            "No physically available position is restricted."
        )

        layout.addWidget(self.priority_enabled)

        ranges = QHBoxLayout()

        self.minimum = QDoubleSpinBox()
        self.maximum = QDoubleSpinBox()

        for widget in (self.minimum, self.maximum):

            widget.setDecimals(2)
            widget.setRange(-10000, 10000)
            widget.setSingleStep(0.5)

        ranges.addWidget(QLabel("Preferred minimum"))
        ranges.addWidget(self.minimum)
        ranges.addWidget(QLabel("Preferred maximum"))
        ranges.addWidget(self.maximum)

        layout.addLayout(ranges)

        self.summary = QLabel()
        self.summary.setWordWrap(True)

        layout.addWidget(self.summary)
        layout.addStretch()

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )

        layout.addWidget(self.buttons)

        self.parameter.currentTextChanged.connect(
            self.refresh
        )

        self.priority_enabled.toggled.connect(
            self.update_priority
        )

        self.minimum.valueChanged.connect(
            self.update_range
        )

        self.maximum.valueChanged.connect(
            self.update_range
        )

        self.confirm_all.clicked.connect(
            self.confirm_documented
        )

        self.reset.clicked.connect(
            self.reset_parameter
        )

        self.buttons.accepted.connect(self.save)
        self.buttons.rejected.connect(self.reject)

        self.refresh()

    def current(self):

        return self.profile["parameters"][
            self.parameter.currentText()
        ]

    def refresh(self, *_):

        parameter = self.current()

        while self.grid.count():

            item = self.grid.takeAt(0)

            if item.widget():
                item.widget().deleteLater()

        for index, value in enumerate(
            sorted(parameter["physical_values"])
        ):

            button = QPushButton(f"{value:g}")
            button.setMinimumHeight(44)

            if value in parameter["confirmed_values"]:

                color = "#28794c"
                state = "Confirmed"

            elif value in parameter["excluded_values"]:

                color = "#a53636"
                state = "Unavailable"

            else:

                color = "#454545"
                state = "Not verified"

            button.setStyleSheet(
                f"background-color: {color}; color: white;"
            )

            button.setToolTip(
                state + " — click to change status"
            )

            button.clicked.connect(
                lambda checked=False, v=value:
                self.cycle_position(v)
            )

            self.grid.addWidget(
                button, index // 8, index % 8
            )

        enabled = parameter.get("priority_enabled", True)

        self.priority_enabled.blockSignals(True)
        self.priority_enabled.setChecked(enabled)
        self.priority_enabled.blockSignals(False)

        self.minimum.setEnabled(enabled)
        self.maximum.setEnabled(enabled)

        self.minimum.blockSignals(True)
        self.maximum.blockSignals(True)

        self.minimum.setValue(
            parameter["acquisition_min"]
        )

        self.maximum.setValue(
            parameter["acquisition_max"]
        )

        self.minimum.blockSignals(False)
        self.maximum.blockSignals(False)

        self.update_summary()

    def cycle_position(self, value):

        parameter = self.current()

        confirmed = parameter["confirmed_values"]
        excluded = parameter["excluded_values"]

        if value in confirmed:

            confirmed.remove(value)
            excluded.append(value)

        elif value in excluded:

            excluded.remove(value)

        else:

            confirmed.append(value)

        confirmed.sort()
        excluded.sort()

        self.refresh()

    def update_priority(self, enabled):

        self.current()["priority_enabled"] = bool(enabled)

        self.minimum.setEnabled(enabled)
        self.maximum.setEnabled(enabled)

        self.update_summary()

    def update_range(self, *_):

        parameter = self.current()

        parameter["acquisition_min"] = self.minimum.value()
        parameter["acquisition_max"] = self.maximum.value()

        self.update_summary()

    def update_summary(self):

        parameter = self.current()

        try:

            available = available_positions(parameter)
            confirmed = physical_axis(parameter)
            preferred = preferred_positions(parameter)

            values = " · ".join(
                f"{value:g}" for value in available
            )

            enabled = parameter.get("priority_enabled", True)

            self.summary.setText(
                f"Available documented positions: {len(available)}"
                + f" | Physically confirmed: {len(confirmed)}"
                + "\n"
                + values
                + "\n"
                + (
                    f"Preferred positions: {len(preferred)}"
                    if enabled
                    else "Preferences disabled: full physical domain"
                )
                + "\n"
                + "All non-excluded positions remain selectable."
            )

        except ValueError as error:

            self.summary.setText(str(error))

    def confirm_documented(self):

        answer = QMessageBox.question(
            self,
            "Confirm Physical Positions",
            "Have you physically verified every non-excluded "
            "documented position for this parameter?",
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        parameter = self.current()

        parameter["confirmed_values"] = physical_axis(
            parameter,
            confirmed_only=False,
        )

        self.refresh()

    def add_physical_position(self):

        name = self.parameter.currentText()

        value, accepted = QInputDialog.getDouble(
            self,
            "Physical Position",
            f"Position to qualify for {name}:",
            0.0,
            -10000.0,
            10000.0,
            4,
        )

        if not accepted:
            return

        choices = [
            "Confirmed — physically available",
            "Unavailable — physically impossible",
            "Unverified — requires inspection",
        ]

        selection, accepted = QInputDialog.getItem(
            self,
            "Physical Qualification",
            f"Status of {name} = {value:g}:",
            choices,
            2,
            False,
        )

        if not accepted:
            return

        status = {
            choices[0]: "confirmed",
            choices[1]: "unavailable",
            choices[2]: "unverified",
        }[selection]

        try:

            self.profile = register_position(
                self.profile,
                name,
                value,
                status,
            )

            self.refresh()

        except (ValueError, TypeError) as error:

            QMessageBox.warning(
                self,
                "Physical Position",
                str(error),
            )

    def reset_parameter(self):

        name = self.parameter.currentText()

        self.profile["parameters"][name] = deepcopy(
            self.original["parameters"][name]
        )

        self.refresh()

    def save(self):

        try:

            for name, parameter in (
                self.profile["parameters"].items()
            ):

                documented = set(
                    parameter["physical_values"]
                )

                reviewed = set(
                    parameter["confirmed_values"]
                ) | set(
                    parameter["excluded_values"]
                )

                parameter["verification"] = (
                    "verified"
                    if reviewed == documented
                    else "partial"
                )

                acquisition_axis(
                    parameter,
                    confirmed_only=False,
                )

            self.profile["verification"] = (
                "verified"
                if all(
                    parameter["verification"] == "verified"
                    for parameter in
                    self.profile["parameters"].values()
                )
                else "provisional"
            )

            validate_profile(self.profile)

            if self.profile != self.original:

                self.profile["revision"] = (
                    self.original["revision"] + 1
                )

            self.accept()

        except (ValueError, TypeError) as error:

            QMessageBox.warning(
                self,
                "Invalid Hardware Profile",
                str(error),
            )
