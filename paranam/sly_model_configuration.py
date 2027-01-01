"""SLY User First — NAM and PNAM configuration."""

from copy import deepcopy
from math import prod

from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (
    QDialog, QWidget, QFrame, QLabel,
    QPushButton, QCheckBox, QComboBox,
    QScrollArea, QVBoxLayout, QHBoxLayout,
)

from .hardware_registry import validate_profile, physical_axis
from .hardware_profile_ui import TRIAXIS_ORDER
from .sly_profile_library import profile_name
from .sly_design import navigation_icon


class ParameterRow(QFrame):

    def __init__(self, name, parameter, intention, parent=None):

        super().__init__(parent)

        self.name = name
        self.parameter = deepcopy(parameter)
        self.setObjectName("modelParameterRow")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 9, 14, 9)
        layout.setSpacing(12)

        self.variable = QCheckBox(name)
        self.variable.setChecked(False)
        self.variable.setVisible(intention == "pnam")

        layout.addWidget(self.variable)

        if intention == "nam":
            layout.addWidget(QLabel(name))

        layout.addStretch(1)

        self.status = QLabel("Fixed")
        self.status.setObjectName("modelParameterStatus")

        layout.addWidget(self.status)

        self.value = QComboBox()

        self.axis = physical_axis(
            parameter,
            confirmed_only=False,
        )

        confirmed = set(parameter["confirmed_values"])

        for value in self.axis:

            suffix = "" if value in confirmed else "  *"

            self.value.addItem(
                f"{value:g}" + suffix,
                value,
            )

        index = self.value.findData(
            parameter["reference_value"]
        )

        if index >= 0:
            self.value.setCurrentIndex(index)

        self.value.setMinimumWidth(90)
        self.value.setToolTip(
            "* Physical position not yet verified"
        )

        layout.addWidget(self.value)

        self.variable.toggled.connect(
            self.update_appearance
        )

        self.update_appearance(False)

    def update_appearance(self, variable):

        self.value.setVisible(not variable)

        self.status.setText(
            "Variable" if variable else "Fixed"
        )

        background = "#293329" if variable else "#1C2026"
        foreground = "#BBD972" if variable else "#F0F2F5"
        muted = "#BBD972" if variable else "#939BA7"

        self.setStyleSheet(
            "QFrame#modelParameterRow {"
            f"background: {background};"
            "border: none;"
            "border-radius: 9px;"
            "}"
            "QCheckBox, QLabel {"
            "background: transparent;"
            f"color: {foreground};"
            "font-size: 14px;"
            "}"
            "QLabel#modelParameterStatus {"
            f"color: {muted};"
            "font-size: 12px;"
            "}"
        )


class ModelConfigurationDialog(QDialog):

    def __init__(self, profile, intention, parent=None):

        super().__init__(parent)

        if intention not in ("nam", "pnam"):
            raise ValueError("Invalid model intention")

        self.profile = deepcopy(
            validate_profile(profile)
        )

        self.intention = intention
        self.configuration = None
        self.parameter_rows = {}

        self.setWindowTitle(
            "Create a " + intention.upper()
        )

        self.resize(820, 740)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        breadcrumb = QLabel(
            "CREATE A " + intention.upper()
            + " / PARAMETERS"
        )

        breadcrumb.setStyleSheet(
            "color: #BBD972;"
            "font-size: 11px;"
            "background: transparent;"
        )

        root.addWidget(breadcrumb)

        header = QHBoxLayout()
        header.setSpacing(14)

        icon = QLabel()

        icon.setPixmap(
            navigation_icon(1).pixmap(QSize(30, 30))
        )

        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(50, 50)

        icon.setStyleSheet(
            "background: #293329;"
            "border-radius: 11px;"
        )

        header.addWidget(icon)

        details = QVBoxLayout()
        details.setSpacing(4)

        title = QLabel(profile_name(self.profile))
        title.setWordWrap(True)

        title.setStyleSheet(
            "font-size: 25px;"
            "font-weight: 600;"
            "color: #F0F2F5;"
            "background: transparent;"
        )

        details.addWidget(title)

        subtitle = QLabel(
            f"Firmware {self.profile.get('firmware', 'Unknown')}"
            + f" · Profile revision {self.profile['revision']}"
        )

        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("color: #939BA7;")

        details.addWidget(subtitle)

        header.addLayout(details, 1)
        root.addLayout(header)

        question = QLabel(
            "Which parameters would you like to control?"
            if intention == "pnam"
            else "How is your equipment configured?"
        )

        question.setWordWrap(True)

        question.setStyleSheet(
            "font-size: 20px;"
            "font-weight: 600;"
            "background: transparent;"
        )

        root.addWidget(question)

        description = QLabel(
            "Select the controls you want to make adjustable."
            if intention == "pnam"
            else "Set the controls to match your current sound."
        )

        description.setWordWrap(True)
        description.setStyleSheet("color: #939BA7;")

        root.addWidget(description)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()

        rows = QVBoxLayout(content)
        rows.setContentsMargins(0, 0, 4, 0)
        rows.setSpacing(8)

        parameters = self.profile["parameters"]

        ordered = [
            name for name in TRIAXIS_ORDER
            if name in parameters
        ]

        ordered.extend(
            name for name in parameters
            if name not in ordered
        )

        for name in ordered:

            row = ParameterRow(
                name,
                parameters[name],
                intention,
            )

            self.parameter_rows[name] = row

            row.variable.toggled.connect(
                self.refresh_summary
            )

            row.value.currentIndexChanged.connect(
                self.refresh_summary
            )

            rows.addWidget(row)

        rows.addStretch(1)

        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        self.notice = QLabel()
        self.notice.setWordWrap(True)

        self.notice.setStyleSheet(
            "color: #939BA7; font-size: 12px;"
        )

        root.addWidget(self.notice)

        footer = QHBoxLayout()

        summary = QVBoxLayout()
        summary.setSpacing(4)

        self.dimension_count = QLabel()

        self.dimension_count.setStyleSheet(
            "color: #BBD972;"
            "font-size: 24px;"
            "font-weight: 600;"
        )

        summary.addWidget(self.dimension_count)

        self.fixed_count = QLabel()
        self.fixed_count.setStyleSheet("color: #939BA7;")

        summary.addWidget(self.fixed_count)

        footer.addLayout(summary, 1)

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)

        footer.addWidget(cancel)

        self.continue_button = QPushButton("Continue  →")
        self.continue_button.setMinimumHeight(40)

        self.continue_button.setStyleSheet(
            "QPushButton {"
            "background: #BBD972;"
            "color: #101216;"
            "border: none;"
            "border-radius: 8px;"
            "padding: 10px 18px;"
            "font-weight: 600;"
            "}"
            "QPushButton:disabled {"
            "background: #293329;"
            "color: #687560;"
            "}"
        )

        self.continue_button.clicked.connect(
            self.accept_configuration
        )

        footer.addWidget(self.continue_button)
        root.addLayout(footer)

        self.refresh_summary()

    def variable_names(self):

        if self.intention == "nam":
            return []

        return [
            name
            for name, row in self.parameter_rows.items()
            if row.variable.isChecked()
        ]

    def refresh_summary(self, *_):

        variable = self.variable_names()
        count = len(variable)
        fixed = len(self.parameter_rows) - count

        self.dimension_count.setText(
            f"{count} dimensions"
            if self.intention == "pnam"
            else "Static capture"
        )

        self.fixed_count.setText(
            f"{fixed} fixed parameters"
        )

        issues = [
            name for name in variable
            if len(self.parameter_rows[name].axis) < 2
        ]

        unverified = [
            name
            for name, row in self.parameter_rows.items()
            if name not in variable
            and row.value.currentData()
            not in row.parameter["confirmed_values"]
        ]

        messages = []

        if issues:
            messages.append(
                "At least two available positions required: "
                + ", ".join(issues)
            )

        if variable:
            combinations = prod(
                len(self.parameter_rows[name].axis)
                for name in variable
            )

            messages.append(
                f"{combinations:,} theoretical combinations."
                " Choose your acquisition budget later."
            )

        elif self.intention == "pnam":
            messages.append(
                "Select at least one adjustable parameter."
            )

        else:
            messages.append("All parameters remain fixed.")

        if unverified:
            messages.append(
                "* Unverified fixed positions: "
                + ", ".join(unverified)
            )

        self.notice.setText("\n".join(messages))

        self.continue_button.setEnabled(
            not issues
            and (
                self.intention == "nam"
                or count > 0
            )
        )

    def accept_configuration(self):

        if not self.continue_button.isEnabled():
            return

        variable = self.variable_names()

        self.configuration = {
            "intention": self.intention,
            "hardware_profile": deepcopy(self.profile),
            "fixed_settings": {
                name: row.value.currentData()
                for name, row in self.parameter_rows.items()
                if name not in variable
            },
            "variable_settings": variable,
            "physical_axes": {
                name: list(self.parameter_rows[name].axis)
                for name in variable
            },
        }

        self.accept()
