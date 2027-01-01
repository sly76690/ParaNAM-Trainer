"""Compact, metadata-driven recent project cards."""

from pathlib import Path

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtWidgets import (
    QWidget,
    QFrame,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
)

from .sly_design import navigation_icon


def project_summary(metadata):

    metadata = metadata or {}

    entries = metadata.get("entries", [])

    if not isinstance(entries, list):
        entries = []

    recorded = sum(
        1 for entry in entries
        if isinstance(entry, dict)
        and entry.get("status") == "captured"
    )

    extra = metadata.get("metadata") or {}

    if not isinstance(extra, dict):
        extra = {}

    if (
        metadata.get("sly_validation_lab")
        or extra.get("sly_validation_lab")
    ):
        category = "Validation"
        icon = 2

    elif any(
        isinstance(entry, dict)
        and (
            entry.get("virtual_reamp")
            or (
                isinstance(entry.get("metadata"), dict)
                and entry["metadata"].get("virtual_reamp")
            )
        )
        for entry in entries
    ):
        category = "Virtual Reamp"
        icon = 8

    elif metadata.get("capture_type") == "static":
        category = "NAM"
        icon = 2

    elif metadata.get("capture_type") == "parametric":
        category = "PNAM"
        icon = 1

    else:
        category = "Project"
        icon = 0

    description = (
        f"{category} · "
        f"{recorded}/{len(entries)} captures"
        if entries
        else category
    )

    return category, description, icon


class RecentProjectCard(QFrame):

    activated = Signal(str)

    def __init__(self, path, metadata, parent=None):

        super().__init__(parent)

        self.path = str(path)

        self.setObjectName("recentProjectCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(self.path)

        _, description, icon_index = project_summary(
            metadata
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(12)

        icon = QLabel()

        icon.setPixmap(
            navigation_icon(icon_index).pixmap(
                QSize(23, 23)
            )
        )

        icon.setFixedSize(23, 23)

        layout.addWidget(icon)

        details = QVBoxLayout()
        details.setSpacing(4)

        title = QLabel(
            metadata.get("name")
            or Path(path).name
        )

        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        title.setObjectName("recentProjectTitle")

        subtitle = QLabel(description)
        subtitle.setWordWrap(True)
        subtitle.setObjectName("recentProjectSubtitle")

        details.addWidget(title)
        details.addWidget(subtitle)

        layout.addLayout(details, 1)

        action = QPushButton("›")
        action.setObjectName("recentProjectArrow")
        action.setFixedWidth(30)
        action.setAccessibleName(
            "Open " + title.text()
        )

        action.clicked.connect(
            lambda: self.activated.emit(self.path)
        )

        layout.addWidget(action)

        self.setStyleSheet("""
            QFrame#recentProjectCard {
                background: #1C2026;
                border: 1px solid transparent;
                border-radius: 9px;
            }

            QFrame#recentProjectCard:hover {
                border-color: #839C53;
                background: #252D29;
            }

            QLabel {
                background: transparent;
                border: none;
            }

            QLabel#recentProjectTitle {
                color: #F0F2F5;
                font-size: 14px;
                font-weight: 500;
            }

            QLabel#recentProjectSubtitle {
                color: #939BA7;
                font-size: 12px;
                font-weight: 400;
            }

            QPushButton#recentProjectArrow {
                background: transparent;
                border: none;
                color: #939BA7;
                font-size: 24px;
                padding: 0;
            }

            QPushButton#recentProjectArrow:hover {
                color: #BBD972;
            }
        """)

    def mouseReleaseEvent(self, event):

        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit(self.path)
            event.accept()
        else:
            super().mouseReleaseEvent(event)


class RecentProjects(QWidget):

    activated = Signal(str)

    def __init__(self, parent=None):

        super().__init__(parent)

        self.rows = QVBoxLayout(self)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(7)

    def set_projects(self, projects):

        while self.rows.count():

            item = self.rows.takeAt(0)

            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()

        for path, metadata in list(projects)[:3]:

            card = RecentProjectCard(
                path, metadata, self
            )

            card.activated.connect(
                self.activated.emit
            )

            self.rows.addWidget(card)

        if not self.rows.count():

            message = QLabel(
                "Your recent projects will appear here."
            )

            message.setStyleSheet(
                "color: #939BA7; background: transparent;"
            )

            self.rows.addWidget(message)
