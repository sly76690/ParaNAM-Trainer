"""Structured calibration metadata editor."""

from copy import deepcopy

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QPushButton,
)

from .rig_parameter_editor import RigParameterEditor


CALIBRATION_FIELDS = {
    "input_level_dbu": "Input level (dBu)",
    "output_level_dbu": "Output level (dBu)",
    "capture_level_dbfs": "Capture level (dBFS)",
    "sample_rate": "Sample rate (Hz)",
    "alignment_lead_samples": "Alignment lead (samples)",
    "virtual_input_gain_db": "Virtual input gain (dB)",
    "virtual_output_gain_db": "Virtual output gain (dB)",
}


class RigCalibrationEditor(QWidget):

    def __init__(self, parent=None):

        super().__init__(parent)

        self.original = {}
        self.structured = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        description = QLabel(
            "Calibration metadata only. "
            "These values do not change audio engine settings."
        )

        description.setWordWrap(True)
        description.setObjectName("muted")

        layout.addWidget(description)

        self.parameters = RigParameterEditor()
        self.parameters.table.setMinimumHeight(220)

        self.parameters.table.setHorizontalHeaderLabels([
            "Calibration parameter",
            "Status",
            "Value",
            "Value type",
        ])

        layout.addWidget(self.parameters)

        self.defaults_button = QPushButton(
            "Add Standard Calibration Fields"
        )

        self.defaults_button.clicked.connect(
            self.add_standard_fields
        )

        layout.addWidget(self.defaults_button)

        self.set_calibration({})

    def set_calibration(self, calibration):

        self.original = deepcopy(calibration)
        self.structured = {}

        rows = []

        for name, value in calibration.items():

            if isinstance(value, (dict, list)):

                self.structured[name] = deepcopy(value)
                continue

            rows.append((
                name,
                "Unknown" if value is None else "Fixed",
                value,
            ))

        self.parameters.set_rows(rows)

    def add_standard_fields(self):

        existing = {
            self.parameters.table.item(row, 0).text()
            for row in range(
                self.parameters.table.rowCount()
            )
        }

        for name, description in CALIBRATION_FIELDS.items():

            if name in existing or name in self.structured:
                continue

            self.parameters.add_parameter(
                name, "Unknown", None
            )

            row = self.parameters.table.rowCount() - 1

            self.parameters.table.item(
                row, 0
            ).setToolTip(description)

    def calibration(self):

        result = deepcopy(self.structured)

        settings = self.parameters.settings()

        if settings["variable_settings"]:
            raise ValueError(
                "Calibration values must be fixed or unknown"
            )

        keys = (
            set(settings["fixed_settings"])
            | set(settings["unknown_settings"])
        )

        if keys & set(self.structured):
            raise ValueError(
                "Duplicate structured calibration field"
            )

        result.update(settings["fixed_settings"])

        for name in settings["unknown_settings"]:
            result[name] = None

        return result
