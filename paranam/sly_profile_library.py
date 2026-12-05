"""Central hardware profile library — SLY User First Experience."""

from copy import deepcopy

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QFrame,
    QLabel,
    QPushButton,
    QLineEdit,
    QVBoxLayout,
    QHBoxLayout,
    QScrollArea,
    QMessageBox,
)

from .hardware_profile_store import HardwareProfileStore
from .hardware_profile_ui import HardwareProfileDialog
from .sly_design import navigation_icon


def list_hardware_profiles(store):

    from . import storage

    root = storage.guarded(
        store.root,
        store.storage_profile.mounts,
    )

    profiles = []
    errors = []

    if not root.exists():
        return profiles, errors

    for directory in sorted(root.iterdir()):

        if not directory.is_dir():
            continue

        try:

            profile = store.latest(directory.name)

            if profile is not None:
                profiles.append(profile)

        except (OSError, ValueError, KeyError, TypeError) as error:

            errors.append(
                f"{directory.name}: {error}"
            )

    return profiles, errors


def profile_name(profile):

    return (
        str(profile.get("manufacturer", ""))
        + " "
        + str(profile.get("model", ""))
    ).strip() or profile["profile_id"]


def profile_category(profile):

    category = profile.get("category")

    if category:
        return str(category)

    return "Hardware"


class ProfileCard(QFrame):

    activated = Signal()

    def __init__(self, profile, parent=None):

        super().__init__(parent)

        self.setObjectName("profileCard")

        self.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(16)

        icon = QLabel()

        icon.setPixmap(
            navigation_icon(1).pixmap(QSize(30, 30))
        )

        icon.setFixedSize(30, 30)
        layout.addWidget(icon)

        details = QVBoxLayout()
        details.setSpacing(5)

        title = QLabel(profile_name(profile))

        title.setObjectName("profileTitle")
        title.setWordWrap(True)
        title.setTextFormat(Qt.TextFormat.PlainText)

        details.addWidget(title)

        description = QLabel(
            f"Firmware {profile.get('firmware', 'Unknown')}"
            + f" · {len(profile['parameters'])} parameters"
        )

        description.setObjectName("profileDescription")
        description.setWordWrap(True)

        details.addWidget(description)

        status = QLabel(
            f"Revision {profile['revision']}"
            + " · "
            + str(
                profile.get("verification", "Unverified")
            ).capitalize()
        )

        status.setObjectName("profileStatus")
        status.setWordWrap(True)

        details.addWidget(status)

        layout.addLayout(details, 1)

        action = QPushButton("›")
        action.setObjectName("profileArrow")
        action.setFixedWidth(30)

        action.setAccessibleName(
            "Open " + profile_name(profile)
        )

        action.clicked.connect(
            lambda: self.activated.emit()
        )

        layout.addWidget(action)

        self.setStyleSheet("""
            QFrame#profileCard {
                background: #1B2026;
                border: 1px solid transparent;
                border-radius: 12px;
            }

            QFrame#profileCard:hover {
                background: #293329;
                border-color: #839C53;
            }

            QLabel {
                background: transparent;
                border: none;
            }

            QLabel#profileTitle {
                color: #F0F2F5;
                font-size: 19px;
                font-weight: 500;
            }

            QLabel#profileDescription {
                color: #939BA7;
                font-size: 14px;
            }

            QLabel#profileStatus {
                color: #BBD972;
                font-size: 13px;
            }

            QPushButton#profileArrow {
                color: #BBD972;
                background: transparent;
                border: none;
                font-size: 27px;
                padding: 0;
            }
        """)

    def mouseReleaseEvent(self, event):

        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit()
            event.accept()
        else:
            super().mouseReleaseEvent(event)


class ProfileLibraryDialog(QDialog):

    def __init__(self, parent=None, *, store=None):

        super().__init__(parent)

        self.store = (
            store if store is not None
            else HardwareProfileStore()
        )

        self.profiles = []

        self.setWindowTitle("SLY Profile Library")
        self.resize(820, 620)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 24)
        layout.setSpacing(16)

        heading = QHBoxLayout()

        title = QLabel("Profile Library")

        title.setStyleSheet(
            "font-size: 28px;"
            "font-weight: 500;"
            "background: transparent;"
        )

        heading.addWidget(title, 1)

        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.reload)

        heading.addWidget(refresh)

        layout.addLayout(heading)

        self.search = QLineEdit()

        self.search.setPlaceholderText(
            "Search hardware profiles..."
        )

        self.search.setMinimumHeight(38)

        self.search.setClearButtonEnabled(True)

        self.search.textChanged.connect(
            self.render_profiles
        )

        layout.addWidget(self.search)

        scroll = QScrollArea()

        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()

        self.rows = QVBoxLayout(content)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(10)

        scroll.setWidget(content)

        layout.addWidget(scroll, 1)

        footer = QHBoxLayout()

        self.status = QLabel()

        self.status.setWordWrap(True)
        self.status.setStyleSheet(
            "color: #939BA7;"
            "background: transparent;"
        )

        footer.addWidget(self.status, 1)

        close = QPushButton("Close")
        close.clicked.connect(self.reject)

        footer.addWidget(close)

        layout.addLayout(footer)

        self.reload()

    def reload(self):

        try:

            self.profiles, errors = (
                list_hardware_profiles(self.store)
            )

            status = (
                f"Centralized Profile Library"
                f" · {len(self.profiles)} profiles"
            )

            if errors:
                status += (
                    f" · {len(errors)} unreadable profiles"
                )

            self.status.setText(status)

            self.status.setToolTip(
                str(self.store.root)
                + "\n"
                + "\n".join(errors)
            )

        except (OSError, ValueError) as error:

            self.profiles = []

            self.status.setText(
                "Profile storage unavailable"
            )

            self.status.setToolTip(str(error))

        self.render_profiles()

    def render_profiles(self, *_):

        while self.rows.count():

            item = self.rows.takeAt(0)

            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()

        query = self.search.text().strip().casefold()

        groups = {}

        for profile in self.profiles:

            category = profile_category(profile)

            searchable = " ".join((
                profile_name(profile),
                str(profile.get("firmware", "")),
                category,
            )).casefold()

            if query not in searchable:
                continue

            groups.setdefault(category, []).append(
                profile
            )

        for category, profiles in sorted(groups.items()):

            heading = QLabel(category.upper())

            heading.setStyleSheet(
                "color: #939BA7;"
                "font-size: 12px;"
                "background: transparent;"
            )

            self.rows.addWidget(heading)

            for profile in profiles:

                card = ProfileCard(profile)

                card.activated.connect(
                    lambda p=profile: self.edit_profile(p)
                )

                self.rows.addWidget(card)

        if not groups:

            message = QLabel(
                "No matching hardware profiles."
            )

            message.setWordWrap(True)

            self.rows.addWidget(message)

        self.rows.addStretch(1)

    def edit_profile(self, profile):

        try:

            current = self.store.latest(
                profile["profile_id"]
            )

            if current is None:

                raise ValueError(
                    "The saved profile is unavailable."
                )

            dialog = HardwareProfileDialog(
                deepcopy(current),
                self,
            )

            if dialog.exec() != QDialog.DialogCode.Accepted:
                return

            self.store.register(dialog.profile)

            self.store.load(
                dialog.profile["profile_id"],
                dialog.profile["revision"],
            )

            self.reload()

        except (OSError, ValueError, KeyError, TypeError) as error:

            QMessageBox.warning(
                self,
                "Profile Library",
                str(error),
            )
