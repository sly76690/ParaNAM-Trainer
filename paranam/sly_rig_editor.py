"""SLY User First — reusable rig setup editor."""

from copy import deepcopy
from math import isfinite

from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (
    QDialog, QWidget, QFrame, QLabel,
    QPushButton, QLineEdit, QScrollArea,
    QVBoxLayout, QHBoxLayout, QGridLayout,
)

from .sly_design import navigation_icon
from .sly_profile_library import profile_name
from .sly_dialogs import warning
from .sly_hardware_modes import operating_modes
from .sly_mode_selector import OperatingModeSelector
from .sly_rig_setup import (
    create_setup,
    revise_setup,
    hardware_reference,
)


CALIBRATION_LABELS = {
    "sample_rate": "Sample rate (Hz)",
    "capture_level_dbfs": "Capture level (dBFS)",
    "input_level_dbu": "Input level (dBu)",
    "output_level_dbu": "Output level (dBu)",
    "alignment_lead_samples": "Alignment lead (samples)",
    "alignment_reference": "Alignment reference",
    "output_gain": "Output gain",
}


class RigEditorDialog(QDialog):

    def __init__(
        self,
        profile,
        setup=None,
        parent=None,
    ):

        super().__init__(parent)

        self.profile = deepcopy(profile)
        self.original = deepcopy(setup)
        self.setup = None
        self.chain_fields = []
        self.calibration_fields = {}

        if setup is not None:

            if setup["equipment"] != hardware_reference(profile):

                raise ValueError(
                    "Rig equipment revision mismatch"
                )

        self.setWindowTitle("My Rigs")
        self.resize(820, 780)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        breadcrumb = QLabel(
            "PROFILE LIBRARY / MY RIGS"
        )

        breadcrumb.setObjectName("rigBreadcrumb")
        root.addWidget(breadcrumb)

        title = QLabel(
            "Edit your rig" if setup
            else "Create your rig"
        )

        title.setObjectName("rigTitle")
        root.addWidget(title)

        subtitle = QLabel(
            "Define a reusable capture setup."
        )

        subtitle.setObjectName("rigMuted")
        root.addWidget(subtitle)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()

        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 5, 0)
        layout.setSpacing(16)

        layout.addWidget(QLabel("Rig name"))

        guidance = QLabel(
            "Give this reusable setup a recognizable name."
        )

        guidance.setObjectName("rigMuted")
        guidance.setWordWrap(True)

        layout.addWidget(guidance)

        self.name = QLineEdit(
            setup["name"] if setup else ""
        )

        self.name.setPlaceholderText(
            "e.g. Studio preamp setup"
        )

        layout.addWidget(self.name)

        equipment_title = QLabel(
            "01. What are you capturing?"
        )

        equipment_title.setObjectName("rigPanelTitle")
        layout.addWidget(equipment_title)

        equipment, equipment_layout = self.panel()

        header = QHBoxLayout()

        emblem = QLabel()

        emblem.setPixmap(
            navigation_icon(1).pixmap(QSize(30, 30))
        )

        emblem.setFixedSize(44, 44)

        emblem.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        emblem.setStyleSheet(
            "background: #293329;"
            "border-radius: 9px;"
        )

        header.addWidget(emblem)

        description = QVBoxLayout()
        description.setSpacing(4)

        model = QLabel(profile_name(profile))
        model.setObjectName("rigPanelTitle")
        model.setWordWrap(True)

        description.addWidget(model)

        firmware = QLabel(
            f"Firmware {profile['firmware']}"
            + f" · Profile revision {profile['revision']}"
        )

        firmware.setObjectName("rigMuted")
        firmware.setWordWrap(True)

        description.addWidget(firmware)
        header.addLayout(description, 1)

        equipment_layout.addLayout(header)

        fields = QGridLayout()
        fields.setSpacing(9)

        device = setup["device"] if setup else {}

        self.serial = QLineEdit(
            device.get("serial", "")
        )

        self.serial.setPlaceholderText(
            "Serial number"
        )

        fields.addWidget(
            QLabel("Serial number"), 0, 0
        )

        fields.addWidget(self.serial, 1, 0)

        fields.setColumnStretch(0, 1)

        equipment_layout.addLayout(fields)

        modes = operating_modes(profile)

        if modes:

            mode_title = QLabel(
                "Which sound are you capturing?"
            )

            mode_title.setObjectName("rigPanelTitle")
            mode_title.setWordWrap(True)

            equipment_layout.addWidget(mode_title)

            explanation = QLabel(
                "Select the preamp mode currently active "
                "on your equipment. This is not a MIDI channel."
            )

            explanation.setObjectName("rigMuted")
            explanation.setWordWrap(True)

            equipment_layout.addWidget(explanation)

            self.mode = OperatingModeSelector(
                profile,
                device.get("mode", ""),
            )

            equipment_layout.addWidget(self.mode)

        else:

            self.mode = QLineEdit(
                device.get("mode", "")
            )

            self.mode.setPlaceholderText(
                "Operating mode, if applicable"
            )

            if profile.get("operating_modes") == []:

                self.mode.hide()

            else:

                equipment_layout.addWidget(
                    QLabel("Sound / operating mode")
                )

                equipment_layout.addWidget(self.mode)

        layout.addWidget(equipment)

        section = QLabel("02. How is it connected?")
        section.setObjectName("rigPanelTitle")

        layout.addWidget(section)

        chain_help = QLabel(
            "Describe the signal path in order, from your "
            "audio interface output to its recording input. "
            "Include the equipment being captured."
        )

        chain_help.setObjectName("rigMuted")
        chain_help.setWordWrap(True)

        layout.addWidget(chain_help)

        chain_panel, chain_layout = self.panel()

        self.chain_rows = QVBoxLayout()
        self.chain_rows.setSpacing(8)

        chain_layout.addLayout(self.chain_rows)

        self.add_button = QPushButton(
            "+ Add device"
        )

        self.add_button.setObjectName("rigSubtle")
        self.add_button.clicked.connect(
            lambda: self.add_stage("")
        )

        chain_layout.addWidget(self.add_button)

        layout.addWidget(chain_panel)

        initial_chain = (
            setup["signal_chain"]
            if setup else [profile_name(profile)]
        )

        for stage in initial_chain:
            self.add_stage(stage)

        conditions = QLabel(
            "03. Capture conditions"
        )

        conditions.setObjectName("rigPanelTitle")
        layout.addWidget(conditions)

        conditions_help = QLabel(
            "Enter your actual recording settings. "
            "Leave unknown values empty."
        )

        conditions_help.setObjectName("rigMuted")
        conditions_help.setWordWrap(True)

        layout.addWidget(conditions_help)

        self.advanced_toggle = QPushButton(
            "Calibration & advanced settings    ▾"
        )

        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.setObjectName("rigSubtle")

        basic_panel, basic_layout = self.panel()

        layout.addWidget(basic_panel)
        layout.addWidget(self.advanced_toggle)

        self.advanced_panel, advanced = self.panel()

        calibration = (
            setup["calibration"] if setup else {}
        )

        for key, label in CALIBRATION_LABELS.items():

            target_layout = (
                basic_layout
                if key in (
                    "sample_rate",
                    "capture_level_dbfs",
                )
                else advanced
            )

            target_layout.addWidget(QLabel(label))

            value = calibration.get(key)

            field = QLineEdit(
                "" if value is None else str(value)
            )

            field.setPlaceholderText("Not documented")

            target_layout.addWidget(field)

            self.calibration_fields[key] = field

        notice = QLabel(
            "Leave unknown values empty. "
            "Never estimate calibration data."
        )

        notice.setWordWrap(True)
        notice.setObjectName("rigMuted")

        advanced.addWidget(notice)

        layout.addWidget(self.advanced_panel)
        self.advanced_panel.hide()

        self.advanced_toggle.toggled.connect(
            self.toggle_advanced
        )

        layout.addStretch(1)

        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        footer = QHBoxLayout()

        status = QLabel("Reusable capture setup")
        status.setObjectName("rigMuted")
        status.setWordWrap(True)

        footer.addWidget(status, 1)

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)

        footer.addWidget(cancel)

        self.save_button = QPushButton("Save rig")
        self.save_button.setObjectName("rigPrimary")

        self.save_button.clicked.connect(
            self.save_setup
        )

        footer.addWidget(self.save_button)
        root.addLayout(footer)

        self.setStyleSheet("""
            QDialog {
                background: #101216;
            }

            QLabel {
                color: #F0F2F5;
                background: transparent;
                font-size: 13px;
                font-weight: 400;
            }

            QLabel#rigTitle {
                font-size: 26px;
                font-weight: 600;
            }

            QLabel#rigBreadcrumb {
                color: #BBD972;
                font-size: 11px;
                font-weight: 500;
            }

            QLabel#rigMuted {
                color: #939BA7;
                font-size: 12px;
            }

            QLabel#rigPanelTitle {
                font-size: 17px;
                font-weight: 500;
            }

            QFrame#rigPanel {
                background: #1C2026;
                border: none;
                border-radius: 12px;
            }

            QLineEdit {
                background: #252B33;
                border: 1px solid #30353D;
                border-radius: 7px;
                padding: 8px 10px;
                color: #F0F2F5;
                font-weight: 400;
                font-size: 13px;
            }

            QLineEdit:focus {
                border-color: #839C53;
            }

            QPushButton#rigSubtle {
                color: #939BA7;
                background: transparent;
                border: none;
                text-align: left;
                padding: 7px 0;
                font-weight: 400;
            }

            QPushButton#rigSubtle:hover {
                color: #BBD972;
            }

            QPushButton#rigStageAction {
                background: #30353D;
                border: none;
                border-radius: 6px;
                color: #939BA7;
                padding: 6px;
            }

            QPushButton#rigPrimary {
                background: #BBD972;
                color: #101216;
                border: none;
                border-radius: 8px;
                padding: 11px 20px;
                font-weight: 500;
            }

            QPushButton#rigPrimary:hover {
                background: #CBE68F;
            }
        """)

    def panel(self):

        panel = QFrame()
        panel.setObjectName("rigPanel")

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)

        return panel, layout

    def toggle_advanced(self, expanded):

        self.advanced_panel.setVisible(expanded)

        self.advanced_toggle.setText(
            "Calibration & advanced settings    "
            + ("▴" if expanded else "▾")
        )

    def add_stage(self, value=""):

        row = QWidget()
        layout = QHBoxLayout(row)

        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        field = QLineEdit(value)
        field.setPlaceholderText(
            "Device or signal chain stage"
        )

        layout.addWidget(field, 1)

        for text, action in (
            ("↑", lambda: self.move_stage(row, -1)),
            ("↓", lambda: self.move_stage(row, 1)),
            ("×", lambda: self.remove_stage(row)),
        ):

            button = QPushButton(text)
            button.setObjectName("rigStageAction")
            button.setFixedWidth(30)

            button.clicked.connect(
                lambda checked=False, a=action: a()
            )

            layout.addWidget(button)

        self.chain_fields.append((row, field))
        self.chain_rows.addWidget(row)

    def move_stage(self, row, direction):

        index = next(
            i for i, item in enumerate(self.chain_fields)
            if item[0] is row
        )

        target = index + direction

        if not 0 <= target < len(self.chain_fields):
            return

        self.chain_fields[index], self.chain_fields[target] = (
            self.chain_fields[target],
            self.chain_fields[index],
        )

        self.chain_rows.removeWidget(row)
        self.chain_rows.insertWidget(target, row)

    def remove_stage(self, row):

        self.chain_fields = [
            item for item in self.chain_fields
            if item[0] is not row
        ]

        self.chain_rows.removeWidget(row)
        row.hide()
        row.deleteLater()

    def calibration(self):

        result = deepcopy(
            self.original["calibration"]
            if self.original else {}
        )

        for key, field in self.calibration_fields.items():

            text = field.text().strip()

            if not text:
                result[key] = None
                continue

            if key == "alignment_reference":
                result[key] = text
                continue

            try:
                value = float(text.replace(",", "."))
            except ValueError:
                raise ValueError(
                    f"Invalid value: {CALIBRATION_LABELS[key]}"
                )

            if not isfinite(value):
                raise ValueError(
                    f"Non-finite calibration: {key}"
                )

            if key == "sample_rate" and value <= 0:
                raise ValueError("Sample rate must be positive")

            if key == "capture_level_dbfs" and value > 0:
                raise ValueError(
                    "Capture level cannot exceed 0 dBFS"
                )

            if key == "alignment_lead_samples" and (
                value < 0 or not value.is_integer()
            ):
                raise ValueError(
                    "Alignment lead must be a non-negative integer"
                )

            result[key] = value

        return result

    def save_setup(self):

        try:

            if isinstance(
                self.mode,
                OperatingModeSelector,
            ) and self.mode.text() not in self.mode.buttons:

                raise ValueError(
                    "Select the active sound mode "
                    "on your equipment."
                )

            chain = [
                field.text().strip()
                for _, field in self.chain_fields
            ]

            if any(not stage for stage in chain):
                raise ValueError(
                    "Complete or remove empty signal chain stages."
                )

            calibration = self.calibration()

            if self.original:

                device = deepcopy(self.original["device"])

                device.update({
                    "serial": self.serial.text().strip(),
                    "mode": self.mode.text().strip(),
                })

                changes = {
                    "name": self.name.text().strip(),
                    "device": device,
                    "signal_chain": chain,
                    "calibration": calibration,
                }

                if all(
                    self.original.get(key) == value
                    for key, value in changes.items()
                ):

                    self.setup = deepcopy(self.original)

                else:

                    self.setup = revise_setup(
                        self.original,
                        **changes,
                    )

            else:

                self.setup = create_setup(
                    self.name.text(),
                    self.profile,
                    serial=self.serial.text(),
                    mode=self.mode.text(),
                    signal_chain=chain,
                    calibration=calibration,
                )

            self.accept()

        except (ValueError, TypeError) as error:

            warning(
                self,
                "Review your rig",
                str(error),
            )
