"""Visual equipment-driven operating mode selector."""

from PySide6.QtCore import Signal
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
