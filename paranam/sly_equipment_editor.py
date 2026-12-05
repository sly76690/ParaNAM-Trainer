"""SLY User First — physical equipment editor."""

from PySide6.QtWidgets import (
    QDialog, QFrame, QLabel, QPushButton,
    QLineEdit, QComboBox, QTextEdit,
    QVBoxLayout, QHBoxLayout,
)

from .sly_hardware_inventory import (
    create_device,
    revise_device,
    CATEGORIES,
)
from .sly_dialogs import warning


class EquipmentEditorDialog(QDialog):

    def __init__(self, parent=None, *, device=None):

        super().__init__(parent)

        from .sly_hardware_inventory_ui import category_label

        from copy import deepcopy

        self.original = deepcopy(device)
        self.device = None

        self.setWindowTitle(
            "SLY — Edit equipment" if device
            else "SLY — Add equipment"
        )
        self.resize(600, 540)
        self.setMinimumWidth(480)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        breadcrumb = QLabel(
            "MY EQUIPMENT / EDIT DEVICE" if device
            else "MY EQUIPMENT / NEW DEVICE"
        )
        breadcrumb.setObjectName("editorAccent")
        root.addWidget(breadcrumb)

        title = QLabel(
            "Edit equipment" if device
            else "Add equipment"
        )
        title.setObjectName("editorTitle")
        root.addWidget(title)

        subtitle = QLabel(
            "Register a physical device in your "
            "personal collection."
        )
        subtitle.setObjectName("editorMuted")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        panel = QFrame()
        panel.setObjectName("editorPanel")

        fields = QVBoxLayout(panel)
        fields.setContentsMargins(18, 18, 18, 18)
        fields.setSpacing(10)

        heading = QLabel("Equipment identity")
        heading.setObjectName("editorSection")
        fields.addWidget(heading)

        self.manufacturer = QLineEdit()
        self.manufacturer.setPlaceholderText("e.g. Mesa Boogie")

        self.model = QLineEdit()
        self.model.setPlaceholderText("e.g. TriAxis")

        self.category = QComboBox()
        self.category.addItem("Select equipment type", None)

        for category in CATEGORIES:
            self.category.addItem(
                category_label(category), category
            )

        for label, field in (
            ("Manufacturer", self.manufacturer),
            ("Model", self.model),
            ("Equipment type", self.category),
        ):
            fields.addWidget(QLabel(label))
            fields.addWidget(field)

        root.addWidget(panel)

        self.advanced_button = QPushButton(
            "Additional information   ·   Optional   ▾"
        )
        self.advanced_button.setObjectName("editorSubtle")
        self.advanced_button.setCheckable(True)
        root.addWidget(self.advanced_button)

        self.advanced_panel = QFrame()
        self.advanced_panel.setObjectName("editorPanel")

        advanced = QVBoxLayout(self.advanced_panel)
        advanced.setContentsMargins(18, 16, 18, 16)
        advanced.setSpacing(9)

        self.serial = QLineEdit()
        self.serial.setPlaceholderText("Not documented")

        self.firmware = QLineEdit()
        self.firmware.setPlaceholderText("Not documented")

        self.name = QLineEdit()
        self.name.setPlaceholderText("Optional nickname")

        self.notes = QTextEdit()
        self.notes.setPlaceholderText(
            "Additional equipment information"
        )
        self.notes.setFixedHeight(72)

        for label, field in (
            ("Serial number", self.serial),
            ("Firmware", self.firmware),
            ("Personal name", self.name),
            ("Notes", self.notes),
        ):
            advanced.addWidget(QLabel(label))
            advanced.addWidget(field)

        root.addWidget(self.advanced_panel)
        self.advanced_panel.hide()

        self.advanced_button.toggled.connect(
            self.toggle_advanced
        )

        root.addStretch(1)

        footer = QHBoxLayout()

        guidance = QLabel(
            "Connections can be configured later."
        )
        guidance.setObjectName("editorMuted")
        guidance.setWordWrap(True)

        footer.addWidget(guidance, 1)

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)

        self.save_button = QPushButton(
            "Save changes" if device
            else "Add equipment"
        )
        self.save_button.setObjectName("editorPrimary")
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.save_device)

        footer.addWidget(self.save_button)
        root.addLayout(footer)

        self.manufacturer.textChanged.connect(
            self.update_validation
        )
        self.model.textChanged.connect(
            self.update_validation
        )
        self.category.currentIndexChanged.connect(
            self.update_validation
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

            QLabel#editorTitle {
                font-size: 28px;
                font-weight: 500;
            }

            QLabel#editorSection {
                font-size: 17px;
                font-weight: 500;
            }

            QLabel#editorAccent {
                color: #BBD972;
                font-size: 11px;
                font-weight: 500;
            }

            QLabel#editorMuted {
                color: #939BA7;
                font-size: 12px;
            }

            QFrame#editorPanel {
                background: #1C2026;
                border-radius: 12px;
            }

            QLineEdit, QComboBox, QTextEdit {
                background: #252B33;
                border: 1px solid #30353D;
                border-radius: 7px;
                padding: 9px 10px;
            }

            QLineEdit:focus, QTextEdit:focus {
                border-color: #839C53;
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

            QPushButton#editorSubtle {
                color: #939BA7;
                background: transparent;
                border: none;
                text-align: left;
            }

            QPushButton#editorSubtle:hover {
                color: #BBD972;
            }

            QPushButton#editorPrimary {
                background: #BBD972;
                color: #101216;
                border: none;
                font-weight: 500;
            }

            QPushButton#editorPrimary:disabled {
                background: #293329;
                color: #687560;
            }
        """)

        if device:

            self.manufacturer.setText(device["manufacturer"])
            self.model.setText(device["model"])

            index = self.category.findData(device["category"])

            if index < 0:
                self.category.addItem(
                    category_label(device["category"]),
                    device["category"],
                )
                index = self.category.count() - 1

            self.category.setCurrentIndex(index)

            self.serial.setText(device["serial"])
            self.firmware.setText(device["firmware"])
            self.name.setText(device["name"])
            self.notes.setPlainText(device["notes"])

            self.manufacturer.setReadOnly(True)
            self.model.setReadOnly(True)

            self.manufacturer.setToolTip(
                "Physical identity is preserved across revisions."
            )
            self.model.setToolTip(
                "Physical identity is preserved across revisions."
            )

            self.category.setFocus()

        else:

            self.manufacturer.setFocus()

        self.update_validation()

    def toggle_advanced(self, expanded):

        self.advanced_panel.setVisible(expanded)

        self.advanced_button.setText(
            "Additional information   ·   Optional   "
            + ("▴" if expanded else "▾")
        )

        self.resize(
            self.width(), 860 if expanded else 540
        )

    def update_validation(self, *_):

        self.save_button.setEnabled(
            bool(
                self.manufacturer.text().strip()
                and self.model.text().strip()
                and self.category.currentData()
            )
        )

    def save_device(self):

        try:

            values = {
                "category": self.category.currentData(),
                "serial": self.serial.text().strip(),
                "firmware": self.firmware.text().strip(),
                "name": self.name.text().strip(),
                "notes": self.notes.toPlainText().strip(),
            }

            if self.original is not None:

                if (
                    self.original["profile_ref"] is not None
                    and values["firmware"]
                    != self.original["firmware"]
                ):
                    raise ValueError(
                        "This equipment has a linked hardware profile. "
                        "Review its profile association before changing "
                        "the firmware."
                    )

                self.device = revise_device(
                    self.original, **values
                )

            else:

                self.device = create_device(
                    self.manufacturer.text(),
                    self.model.text(),
                    **values,
                )

        except (ValueError, TypeError) as error:

            warning(
                self,
                "Review your equipment",
                str(error),
            )
            return

        self.accept()
