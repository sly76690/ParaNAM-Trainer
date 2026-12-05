"""Interactive editor for physical hardware parameter profiles."""

from copy import deepcopy

from PySide6.QtCore import Qt, QSize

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
    QFrame,
    QScrollArea,
    QSizePolicy,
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

        self.setWindowTitle("Hardware Profile")
        self.resize(820, 740)

        self.parameter_cards = {}
        self.parameter_columns = 0
        self.position_columns = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()

        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(14)

        from .sly_design import navigation_icon

        emblem = QLabel()
        emblem.setObjectName("hardwareEmblem")

        emblem.setPixmap(
            navigation_icon(1).pixmap(QSize(30, 30))
        )

        emblem.setAlignment(Qt.AlignmentFlag.AlignCenter)
        emblem.setFixedSize(52, 52)

        header.addWidget(emblem)

        heading_layout = QVBoxLayout()
        heading_layout.setSpacing(5)

        self.heading = QLabel(
            profile["manufacturer"] + " "
            + profile["model"]
        )

        self.heading.setObjectName("hardwareTitle")
        self.heading.setWordWrap(True)

        heading_layout.addWidget(self.heading)

        subtitle = QLabel(
            "Firmware " + str(profile["firmware"])
            + " · Hardware profile"
            + " · Revision " + str(profile["revision"])
        )

        subtitle.setObjectName("hardwareMuted")
        subtitle.setWordWrap(True)

        heading_layout.addWidget(subtitle)

        header.addLayout(heading_layout, 1)

        layout.addLayout(header)

        section = QLabel("HARDWARE PARAMETERS")
        section.setObjectName("hardwareSection")

        layout.addWidget(section)

        # Keep the existing selector as the internal state
        # controller, without exposing another dropdown.
        self.parameter = QComboBox(self)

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
        self.parameter.hide()

        self.parameter_grid = QGridLayout()
        self.parameter_grid.setSpacing(8)

        for name in ordered:

            tile = QPushButton()
            tile.setObjectName("parameterTile")
            tile.setCheckable(True)
            tile.setMinimumHeight(57)

            tile.setSizePolicy(
                QSizePolicy.Policy.Expanding,
                QSizePolicy.Policy.Preferred,
            )

            tile.setCursor(
                Qt.CursorShape.PointingHandCursor
            )

            tile.clicked.connect(
                lambda checked=False, n=name:
                self.parameter.setCurrentText(n)
            )

            self.parameter_cards[name] = tile

        layout.addLayout(self.parameter_grid)

        self.reflow_parameters(3)

        panel = QFrame()
        panel.setObjectName("qualificationPanel")

        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(16, 16, 16, 14)
        panel_layout.setSpacing(13)

        title_row = QHBoxLayout()

        self.parameter_title = QLabel()
        self.parameter_title.setObjectName("parameterTitle")
        self.parameter_title.setWordWrap(True)

        title_row.addWidget(self.parameter_title, 1)

        self.confirmed_count = QLabel()
        self.confirmed_count.setObjectName("hardwareMuted")

        title_row.addWidget(self.confirmed_count)

        panel_layout.addLayout(title_row)

        description = QLabel(
            "Click each value to qualify its physical availability."
        )

        description.setObjectName("hardwareMuted")
        description.setWordWrap(True)

        panel_layout.addWidget(description)

        self.grid_widget = QWidget()
        self.grid_widget.setObjectName("positionGrid")

        self.grid = QGridLayout(self.grid_widget)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(8)

        panel_layout.addWidget(self.grid_widget)

        legend = QLabel(
            '<span style="color:#BBD972;">●</span> Available'
            ' &nbsp; '
            '<span style="color:#F09B9B;">●</span> Unavailable'
            ' &nbsp; '
            '<span style="color:#939BA7;">●</span> Not verified'
        )

        legend.setObjectName("hardwareMuted")
        legend.setWordWrap(True)

        panel_layout.addWidget(legend)

        self.add_position_button = QPushButton(
            "+ Add physical position"
        )

        self.add_position_button.setObjectName("subtleAction")

        self.add_position_button.clicked.connect(
            self.add_physical_position
        )

        panel_layout.addWidget(self.add_position_button)

        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet(
            "background: #30353D; border: none;"
        )

        panel_layout.addWidget(divider)

        self.advanced_toggle = QPushButton(
            "Advanced settings    ▾"
        )

        self.advanced_toggle.setObjectName("advancedToggle")
        self.advanced_toggle.setCheckable(True)

        panel_layout.addWidget(self.advanced_toggle)

        self.advanced_panel = QWidget()
        self.advanced_panel.setObjectName("advancedPanel")

        advanced = QVBoxLayout(self.advanced_panel)
        advanced.setContentsMargins(0, 4, 0, 0)
        advanced.setSpacing(12)

        self.priority_enabled = QCheckBox(
            "Enable acquisition preferences"
        )

        self.priority_enabled.setToolTip(
            "Preferences guide recommendations only."
        )

        advanced.addWidget(self.priority_enabled)

        ranges = QGridLayout()
        ranges.setSpacing(8)

        self.minimum = QDoubleSpinBox()
        self.maximum = QDoubleSpinBox()

        for widget in (self.minimum, self.maximum):

            widget.setDecimals(2)
            widget.setRange(-10000, 10000)
            widget.setSingleStep(0.5)

        ranges.addWidget(QLabel("Preferred minimum"), 0, 0)
        ranges.addWidget(QLabel("Preferred maximum"), 0, 1)
        ranges.addWidget(self.minimum, 1, 0)
        ranges.addWidget(self.maximum, 1, 1)

        ranges.setColumnStretch(0, 1)
        ranges.setColumnStretch(1, 1)

        advanced.addLayout(ranges)

        explanation = QLabel(
            "Preferences never restrict physically "
            "available positions."
        )

        explanation.setObjectName("hardwareMuted")
        explanation.setWordWrap(True)

        advanced.addWidget(explanation)

        self.confirm_all = QPushButton(
            "Confirm all documented positions"
        )

        self.reset = QPushButton(
            "Reset this parameter"
        )

        advanced.addWidget(self.confirm_all)
        advanced.addWidget(self.reset)

        self.summary = QLabel()
        self.summary.setObjectName("hardwareMuted")
        self.summary.setWordWrap(True)

        advanced.addWidget(self.summary)

        panel_layout.addWidget(self.advanced_panel)

        self.advanced_panel.hide()

        self.advanced_toggle.toggled.connect(
            self.toggle_advanced
        )

        layout.addWidget(panel)
        layout.addStretch(1)

        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        footer = QHBoxLayout()

        storage_label = QLabel(
            "Versioned hardware profile"
        )

        storage_label.setObjectName("hardwareMuted")
        storage_label.setWordWrap(True)

        footer.addWidget(storage_label, 1)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )

        save_button = self.buttons.button(
            QDialogButtonBox.StandardButton.Save
        )

        save_button.setText("Save profile")
        save_button.setObjectName("profileSave")
        save_button.setMinimumHeight(38)

        footer.addWidget(self.buttons)

        root.addLayout(footer)

        self.setStyleSheet("""
            QDialog {
                background: #101216;
            }

            QScrollArea {
                background: #101216;
                border: none;
            }

            QLabel {
                background: transparent;
            }

            QLabel#hardwareTitle {
                color: #F0F2F5;
                font-size: 26px;
                font-weight: 600;
            }

            QLabel#hardwareEmblem {
                background: #293329;
                border-radius: 12px;
            }

            QLabel#hardwareMuted {
                color: #939BA7;
                font-size: 13px;
            }

            QLabel#hardwareSection {
                color: #939BA7;
                font-size: 11px;
                font-weight: 500;
            }

            QLabel#parameterTitle {
                color: #F0F2F5;
                font-size: 23px;
                font-weight: 600;
            }

            QPushButton#parameterTile {
                background: #1C2026;
                color: #F0F2F5;
                border: 1px solid transparent;
                border-radius: 9px;
                text-align: left;
                padding: 9px 12px;
                font-size: 13px;
                font-weight: 500;
            }

            QPushButton#parameterTile:hover {
                border-color: #839C53;
            }

            QPushButton#parameterTile:checked {
                background: #293329;
                color: #BBD972;
                border: 1px solid #46573C;
            }

            QFrame#qualificationPanel,
            QWidget#positionGrid,
            QWidget#advancedPanel {
                background: #1C2026;
                border: none;
                border-radius: 12px;
            }

            QPushButton#advancedToggle,
            QPushButton#subtleAction {
                background: transparent;
                border: none;
                color: #939BA7;
                text-align: left;
                padding: 7px 0px;
            }

            QPushButton#advancedToggle:hover,
            QPushButton#subtleAction:hover {
                color: #BBD972;
            }

            QPushButton#profileSave {
                color: #101216;
                background: #BBD972;
                border: none;
                border-radius: 8px;
                padding: 9px 18px;
                font-weight: 600;
            }

            QPushButton#profileSave:hover {
                background: #CBE68F;
            }
        """)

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

    def toggle_advanced(self, expanded):

        self.advanced_panel.setVisible(expanded)

        self.advanced_toggle.setText(
            "Advanced settings    ▴"
            if expanded
            else "Advanced settings    ▾"
        )

    def reflow_parameters(self, columns):

        if columns == self.parameter_columns:
            return

        while self.parameter_grid.count():
            self.parameter_grid.takeAt(0)

        self.parameter_columns = columns

        for index, tile in enumerate(
            self.parameter_cards.values()
        ):

            self.parameter_grid.addWidget(
                tile,
                index // columns,
                index % columns,
            )

        for column in range(3):

            self.parameter_grid.setColumnStretch(
                column,
                1 if column < columns else 0,
            )

    def resizeEvent(self, event):

        super().resizeEvent(event)

        if not hasattr(self, "parameter_grid"):
            return

        width = event.size().width()

        columns = (
            1 if width < 430
            else 2 if width < 650
            else 3
        )

        self.reflow_parameters(columns)

        if not hasattr(self, "grid"):
            return

        positions = (
            3 if width < 430
            else 4 if width < 650
            else 6
        )

        if positions != self.position_columns:
            self.position_columns = positions
            self.refresh()

    def update_parameter_cards(self):

        current = self.parameter.currentText()

        for name, tile in self.parameter_cards.items():

            parameter = self.profile["parameters"][name]

            confirmed = len(
                parameter["confirmed_values"]
            )

            total = len(
                parameter["physical_values"]
            )

            excluded = len(
                parameter["excluded_values"]
            )

            tile.setText(
                name + chr(10)
                + f"{confirmed}/{total - excluded} confirmed"
            )

            tile.setChecked(name == current)

        self.parameter_title.setText(current)

        self.confirmed_count.setText(
            str(len(self.current()["confirmed_values"]))
            + " confirmed"
        )

    def current(self):

        return self.profile["parameters"][
            self.parameter.currentText()
        ]

    def refresh(self, *_):

        parameter = self.current()

        self.update_parameter_cards()

        columns = self.position_columns or 6

        while self.grid.count():

            item = self.grid.takeAt(0)

            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()

        for index, value in enumerate(
            sorted(parameter["physical_values"])
        ):

            button = QPushButton(f"{value:g}")
            button.setMinimumHeight(36)
            button.setCursor(
                Qt.CursorShape.PointingHandCursor
            )

            if value in parameter["confirmed_values"]:

                color = "#293C2B"
                foreground = "#BBD972"
                state = "Confirmed"

            elif value in parameter["excluded_values"]:

                color = "#49272D"
                foreground = "#F09B9B"
                state = "Unavailable"

            else:

                color = "#30353D"
                foreground = "#BDC3CC"
                state = "Not verified"

            button.setStyleSheet(
                f"background-color: {color};"
                f"color: {foreground};"
                "border: 1px solid transparent;"
                "border-radius: 8px;"
                "font-size: 14px;"
                "font-weight: 500;"
                "padding: 5px 8px;"
            )

            button.setToolTip(
                state + " — click to change status"
            )

            button.clicked.connect(
                lambda checked=False, v=value:
                self.cycle_position(v)
            )

            self.grid.addWidget(
                button, index // columns, index % columns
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
