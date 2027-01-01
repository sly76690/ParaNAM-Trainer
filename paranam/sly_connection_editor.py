"""SLY User First — physical connection editor."""

from copy import deepcopy

from PySide6.QtWidgets import (
    QDialog, QLabel, QLineEdit, QComboBox,
    QPushButton, QVBoxLayout, QHBoxLayout,
    QFrame,
)

from .sly_hardware_inventory import create_port
from .sly_dialogs import warning


SIGNAL_TYPES = {
    "unknown": "Unknown",
    "instrument": "Instrument",
    "line": "Line",
    "microphone": "Microphone",
    "speaker": "Speaker",
    "digital_audio": "Digital audio",
    "midi": "MIDI",
    "control": "Control",
    "other": "Other",
}

CONNECTORS = (
    "Unknown",
    "Jack 6.35 mm TS",
    "Jack 6.35 mm TRS",
    "Jack 3.5 mm",
    "XLR",
    "RCA",
    "USB",
    "MIDI DIN",
    "Speakon",
    "Optical",
    "BNC",
    "Other",
)


class ConnectionEditorDialog(QDialog):

    def __init__(self, parent=None, *, port=None, equipment_name="", direction=None):

        super().__init__(parent)

        self.original = deepcopy(port)
        self.port = None

        title_text = (
            "Edit port" if port
            else "Add port"
        )

        self.setWindowTitle("SLY — " + title_text)
        self.resize(560, 540)
        self.setMinimumWidth(440)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        breadcrumb = QLabel("MY EQUIPMENT / PHYSICAL PORTS")
        breadcrumb.setObjectName("connectionAccent")
        root.addWidget(breadcrumb)

        title = QLabel(title_text)
        title.setObjectName("connectionTitle")
        root.addWidget(title)

        equipment = QLabel(equipment_name)
        equipment.setObjectName("connectionEquipment")
        equipment.setWordWrap(True)
        root.addWidget(equipment)

        subtitle = QLabel(
            "Describe a physical socket on this device. "
            "Connections between devices are defined in My Rigs."
        )
        subtitle.setWordWrap(True)
        subtitle.setObjectName("connectionMuted")
        root.addWidget(subtitle)

        panel = QFrame()
        panel.setObjectName("connectionPanel")

        fields = QVBoxLayout(panel)
        fields.setContentsMargins(18, 18, 18, 18)
        fields.setSpacing(10)

        self.name = QLineEdit()
        self.name.setPlaceholderText(
            "e.g. Guitar Input, Output A, Line Out 3"
        )

        self.direction = QComboBox()

        for label, value in (
            ("Input", "input"),
            ("Output", "output"),
            ("Bidirectional", "bidirectional"),
        ):
            self.direction.addItem(label, value)

        self.signal = QComboBox()

        for value, label in SIGNAL_TYPES.items():
            self.signal.addItem(label, value)

        self.connector = QComboBox()
        self.connector.setEditable(True)
        self.connector.addItems(CONNECTORS)

        for label, field in (
            ("Port name", self.name),
            ("Direction", self.direction),
            ("Signal type", self.signal),
            ("Connector", self.connector),
        ):
            fields.addWidget(QLabel(label))
            fields.addWidget(field)

        root.addWidget(panel)

        notice = QLabel(
            "Document the actual connection. "
            "Leave unknown characteristics unspecified."
        )

        notice.setWordWrap(True)
        notice.setObjectName("connectionMuted")
        root.addWidget(notice)

        root.addStretch(1)

        footer = QHBoxLayout()
        footer.addStretch(1)

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)

        self.save_button = QPushButton(
            "Save port" if port
            else "Add port"
        )

        self.save_button.setObjectName("connectionPrimary")
        self.save_button.clicked.connect(self.save_port)
        footer.addWidget(self.save_button)

        root.addLayout(footer)

        self.name.textChanged.connect(
            self.update_validation
        )

        if port:

            self.name.setText(port["name"])

            self.direction.setCurrentIndex(
                self.direction.findData(port["direction"])
            )

            index = self.signal.findData(
                port["signal_type"]
            )

            if index < 0:
                self.signal.addItem(
                    port["signal_type"],
                    port["signal_type"],
                )
                index = self.signal.count() - 1

            self.signal.setCurrentIndex(index)

            self.connector.setCurrentText(
                port["connector"] or "Unknown"
            )

        self.setStyleSheet("""
            QDialog {
                background: #101216;
            }

            QWidget {
                color: #F0F2F5;
                font-size: 13px;
            }

            QLabel {
                background: transparent;
                font-weight: 400;
            }

            QLabel#connectionTitle {
                font-size: 28px;
                font-weight: 500;
            }

            QLabel#connectionEquipment {
                color: #BBD972;
                font-size: 17px;
                font-weight: 500;
            }

            QLabel#connectionAccent {
                color: #BBD972;
                font-size: 11px;
                font-weight: 500;
            }

            QLabel#connectionMuted {
                color: #939BA7;
                font-size: 12px;
            }

            QFrame#connectionPanel {
                background: #1C2026;
                border-radius: 12px;
            }

            QLineEdit, QComboBox {
                background: #252B33;
                border: 1px solid #30353D;
                border-radius: 7px;
                padding: 8px 10px;
            }

            QComboBox QAbstractItemView {
                background: #1C2026;
                color: #F0F2F5;
                selection-background-color: #293329;
                selection-color: #BBD972;
            }

            QPushButton {
                background: #252B33;
                border: 1px solid #30353D;
                border-radius: 8px;
                padding: 10px 16px;
            }

            QPushButton#connectionPrimary {
                background: #BBD972;
                color: #101216;
                border: none;
                font-weight: 500;
            }

            QPushButton#connectionPrimary:disabled {
                background: #293329;
                color: #687560;
            }
        """)

        if direction is not None:

            if direction not in ("input", "output"):
                raise ValueError("Invalid port context.")

            if port is not None:
                raise ValueError(
                    "A fixed direction is only supported for new ports."
                )

            index = self.direction.findData(direction)

            if index < 0:
                raise ValueError("Port direction unavailable.")

            self.direction.setCurrentIndex(index)
            self.direction.setEnabled(False)

            self.direction.setToolTip(
                "Direction defined by My Studio."
            )

            context_title = f"Add {direction} port"

            self.setWindowTitle(
                "SLY — " + context_title
            )

            for label in self.findChildren(QLabel):

                if label.text() == "Add port":
                    label.setText(context_title)

                elif label.text() == "Direction":
                    label.setText(
                        "Direction (defined by My Studio)"
                    )

                elif label.text() == "MY EQUIPMENT / PHYSICAL PORTS":
                    label.setText(
                        "MY STUDIO / PHYSICAL "
                        + direction.upper()
                    )

            self.name.setPlaceholderText(
                "e.g. Line Out 3"
                if direction == "output"
                else "e.g. Line In 2"
            )

            self.save_button.setText(
                f"Add {direction}"
            )

        self.update_validation()
        self.name.setFocus()

    def update_validation(self, *_):

        self.save_button.setEnabled(
            bool(self.name.text().strip())
        )

    def save_port(self):

        name = self.name.text().strip()

        if not name:
            warning(
                self,
                "Review connection",
                "A port name is required.",
            )
            return

        connector = self.connector.currentText().strip()

        if connector == "Unknown":
            connector = ""

        values = {
            "name": name,
            "direction": self.direction.currentData(),
            "signal_type": self.signal.currentData(),
            "connector": connector,
        }

        if self.original is not None:

            self.port = deepcopy(self.original)
            self.port.update(values)

        else:

            self.port = create_port(**values)

        self.accept()
