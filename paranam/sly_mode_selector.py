"""Visual equipment-driven operating mode selector."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox
from PySide6.QtWidgets import (
    QWidget, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout,
    QButtonGroup,
)

from .sly_hardware_modes import operating_modes


class OperatingModeSelector(QWidget):

    changed = Signal(str)

    def __init__(
        self,
        profile,
        current="",
        parent=None,
    ):

        super().__init__(parent)

        self.modes = operating_modes(profile)
        self.selection = current
        self.buttons = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)

        groups = {}

        for mode in self.modes:

            groups.setdefault(
                mode["group"], []
            ).append(mode)

        for name, modes in groups.items():

            label = QLabel(name)

            label.setStyleSheet(
                "color: #BDC3CC;"
                "font-size: 13px;"
                "font-weight: 500;"
            )

            layout.addWidget(label)

            row = QHBoxLayout()
            row.setSpacing(8)

            for mode in modes:

                identity = mode["id"]

                button = QPushButton(
                    "●  " + mode["label"]
                )

                button.setCheckable(True)
                button.setMinimumHeight(38)

                button.setToolTip(
                    identity
                    + " · "
                    + mode.get(
                        "verification",
                        "unverified",
                    )
                )

                color = mode["color"]

                button.setStyleSheet(
                    "QPushButton {"
                    "background: #30353D;"
                    f"color: {color};"
                    "border: 1px solid #30353D;"
                    "border-radius: 8px;"
                    "font-weight: 500;"
                    "padding: 7px;"
                    "}"
                    "QPushButton:hover {"
                    "border-color: #839C53;"
                    "}"
                    "QPushButton:checked {"
                    "background: #293329;"
                    "border: 1px solid #BBD972;"
                    "}"
                )

                self.group.addButton(button)

                button.clicked.connect(
                    lambda checked=False, v=identity:
                    self.select(v)
                )

                self.buttons[identity] = button
                row.addWidget(button, 1)

            for _ in range(max(0, 3 - len(modes))):
                row.addStretch(1)

            layout.addLayout(row)

        self.status = QLabel()

        self.status.setWordWrap(True)

        self.status.setStyleSheet(
            "color: #BBD972;"
            "font-size: 13px;"
            "font-weight: 400;"
        )

        layout.addWidget(self.status)

        self.refresh()

    def select(self, value):

        if value not in self.buttons:
            raise ValueError("Unknown operating mode")

        self.selection = value
        self.refresh()
        self.changed.emit(value)

    def refresh(self):

        for value, button in self.buttons.items():

            button.setChecked(
                value == self.selection
            )

        if self.selection in self.buttons:

            self.status.setText(
                "Selected: " + self.selection
            )

        elif self.selection:

            self.status.setText(
                "Previous mode requires review: "
                + self.selection
            )

        else:

            self.status.setText(
                "Select the mode currently used "
                "on your equipment."
            )

    def text(self):

        return self.selection



class CompactOperatingModeSelector(QWidget):

    """Compact presentation preserving operating mode identities."""

    changed = Signal(str)

    def __init__(
        self, profile, current="", parent=None
    ):

        super().__init__(parent)

        self.modes = operating_modes(profile)
        self.selection = current

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.selector = QComboBox()
        self.selector.setMinimumHeight(38)
        self.selector.addItem(
            "Select operating mode", ""
        )

        for mode in self.modes:

            identity = mode["id"]

            label = (
                mode["group"] + " " + mode["label"]
            ).strip()

            self.selector.addItem(label, identity)

        index = self.selector.findData(current)

        if current and index < 0:

            self.selector.addItem(
                current + " — requires review",
                current,
            )

            index = self.selector.count() - 1

        self.selector.setCurrentIndex(max(0, index))

        self.selector.setStyleSheet("""
            QComboBox {
                color: #F0F2F5;
                background: #15181E;
                border: 1px solid #30353D;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 13px;
            }

            QComboBox:hover {
                border-color: #839C53;
            }

            QComboBox QAbstractItemView {
                color: #F0F2F5;
                background: #1C2026;
                selection-background-color: #293329;
                selection-color: #F0F2F5;
            }
        """)

        layout.addWidget(self.selector)

        self.selector.currentIndexChanged.connect(
            self.update_selection
        )

    def update_selection(self, *_):

        self.selection = (
            self.selector.currentData() or ""
        )

        self.changed.emit(self.selection)

    def select(self, value):

        if value not in {
            mode["id"] for mode in self.modes
        }:
            raise ValueError("Unknown operating mode")

        self.selector.setCurrentIndex(
            self.selector.findData(value)
        )

    def text(self):

        return self.selection
