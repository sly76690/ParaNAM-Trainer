"""SLY User First Experience — intention-driven home."""

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtWidgets import (
    QWidget,
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QSizePolicy,
)

from .sly_design import navigation_icon


class IntentCard(QFrame):

    activated = Signal()

    def __init__(
        self,
        title,
        description,
        icon_index,
        parent=None,
    ):
        super().__init__(parent)

        self.setObjectName("intentCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 18)
        layout.setSpacing(12)

        icon = QLabel()
        icon.setPixmap(
            navigation_icon(icon_index).pixmap(
                QSize(32, 32)
            )
        )
        icon.setFixedSize(32, 32)

        layout.addWidget(icon)

        heading = QLabel(title)
        heading.setObjectName("intentTitle")
        heading.setWordWrap(True)

        layout.addWidget(heading)

        detail = QLabel(description)
        detail.setObjectName("intentDescription")
        detail.setWordWrap(True)

        layout.addWidget(detail)
        layout.addStretch(1)

        action = QPushButton("Get started  →")
        action.setObjectName("intentAction")
        action.setCursor(Qt.CursorShape.PointingHandCursor)

        action.clicked.connect(
            lambda: self.activated.emit()
        )

        layout.addWidget(action)

        self.setStyleSheet("""
            QFrame#intentCard {
                background: #1C2026;
                border: 1px solid #30353D;
                border-radius: 12px;
            }

            QFrame#intentCard:hover {
                border-color: #839C53;
            }

            QLabel {
                background: transparent;
                border: none;
            }

            QLabel#intentTitle {
                color: #F0F2F5;
                font-size: 19px;
                font-weight: 500;
            }

            QLabel#intentDescription {
                color: #939BA7;
                font-size: 13px;
            }

            QPushButton#intentAction {
                background: transparent;
                color: #BBD972;
                border: none;
                padding: 5px 0px;
                text-align: left;
                font-size: 13px;
                font-weight: 500;
            }
        """)

    def mouseReleaseEvent(self, event):

        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit()
            event.accept()
        else:
            super().mouseReleaseEvent(event)


class WelcomeExperience(QWidget):

    intention = Signal(str)

    INTENTIONS = (
        (
            "nam",
            "Create a NAM",
            "Capture your sound at a specific setting.",
            2,
        ),
        (
            "pnam",
            "Create a PNAM",
            "Model your equipment across multiple settings.",
            1,
        ),
        (
            "enrich",
            "Enrich a model",
            "Add captures or new parameters to an existing model.",
            9,
        ),
        (
            "combine",
            "Combine models",
            "Create a complete rig from existing neural models.",
            8,
        ),
    )

    def __init__(self, parent=None):

        super().__init__(parent)

        self.columns = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        eyebrow = QLabel("SLY ENGINEERING HUB")

        eyebrow.setStyleSheet(
            "color: #939BA7; font-size: 10px;"
            "font-weight: 500; background: transparent;"
        )

        layout.addWidget(eyebrow)

        title = QLabel(
            "What would you like to do?"
        )

        title.setWordWrap(True)

        title.setStyleSheet(
            "color: #F0F2F5; font-size: 27px;"
            "font-weight: 500; background: transparent;"
        )

        layout.addWidget(title)

        subtitle = QLabel(
            "Create, explore and refine your neural audio models."
        )

        subtitle.setWordWrap(True)

        subtitle.setStyleSheet(
            "color: #939BA7; font-size: 13px;"
            "background: transparent;"
        )

        layout.addWidget(subtitle)

        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        self.grid.setContentsMargins(0, 0, 0, 0)

        self.cards = []

        for identity, title, description, icon in self.INTENTIONS:

            card = IntentCard(
                title, description, icon, self
            )

            card.activated.connect(
                lambda value=identity:
                self.intention.emit(value)
            )

            self.cards.append(card)

        layout.addLayout(self.grid)

        self.reflow(2)

    def reflow(self, columns):

        if columns == self.columns:
            return

        while self.grid.count():
            self.grid.takeAt(0)

        self.columns = columns

        for index, card in enumerate(self.cards):

            self.grid.addWidget(
                card,
                index // columns,
                index % columns,
            )

        for column in range(2):

            self.grid.setColumnStretch(
                column,
                1 if column < columns else 0,
            )

    def resizeEvent(self, event):

        width = event.size().width()

        if width < 600:
            self.reflow(1)
        elif width > 640:
            self.reflow(2)

        super().resizeEvent(event)
