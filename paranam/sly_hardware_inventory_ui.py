"""SLY User First — personal equipment library."""

from copy import deepcopy

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QWidget, QFrame, QLabel,
    QPushButton, QLineEdit, QScrollArea,
    QVBoxLayout, QHBoxLayout, QTabWidget,
    QFormLayout,
)

from .sly_hardware_inventory import (
    device_label, revise_device,
    correct_device_identity,
)
from .sly_dialogs import error as show_error
from .sly_hardware_inventory_store import HardwareInventoryStore


CATEGORY_LABELS = {
    "audio_interface": "Audio interface",
    "reamp": "Reamp box",
    "preamp": "Preamplifier",
    "power_amplifier": "Power amplifier",
    "amplifier": "Amplifier",
    "pedal": "Pedal",
    "load_box": "Load box",
    "cabinet": "Cabinet",
    "microphone": "Microphone",
    "processor": "Processor",
    "mixer": "Mixer",
    "other": "Other",
}


def category_label(category):
    return CATEGORY_LABELS.get(
        category, category.replace("_", " ").capitalize()
    )


class EquipmentCard(QFrame):

    selected = Signal(object)

    def __init__(self, device, active=False, parent=None):

        super().__init__(parent)

        self.device = deepcopy(device)
        self.setObjectName("equipmentCard")
        self.setProperty("active", active)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(15, 13, 15, 13)
        layout.setSpacing(12)

        marker = QLabel(
            category_label(device["category"])[:2].upper()
        )
        marker.setObjectName("equipmentMarker")
        marker.setFixedSize(44, 44)
        marker.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(marker)

        description = QVBoxLayout()
        description.setSpacing(4)

        title = QLabel(device_label(device))
        title.setObjectName("equipmentName")
        title.setWordWrap(True)
        description.addWidget(title)

        subtitle = category_label(device["category"])

        if device["firmware"]:
            subtitle += " · " + device["firmware"]

        info = QLabel(subtitle)
        info.setObjectName("equipmentMuted")
        description.addWidget(info)

        layout.addLayout(description, 1)

        if device["profile_ref"]:
            linked = QLabel("Linked profile")
            linked.setObjectName("equipmentAccent")
            layout.addWidget(linked)

        arrow = QLabel("›")
        arrow.setObjectName("equipmentArrow")
        layout.addWidget(arrow)

    def mouseReleaseEvent(self, event):

        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(deepcopy(self.device))

        super().mouseReleaseEvent(event)


class HardwareInventoryDialog(QDialog):

    def __init__(self, parent=None, *, store=None):

        super().__init__(parent)

        self.store = (
            store if store is not None
            else HardwareInventoryStore()
        )

        self.devices = []
        self.storage_error = None
        self.selected_device = None

        self.setWindowTitle("SLY — My Equipment")
        self.resize(840, 780)
        self.setMinimumSize(560, 560)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        breadcrumb = QLabel("SLY TRAINER / LIBRARY")
        breadcrumb.setObjectName("equipmentAccent")
        root.addWidget(breadcrumb)

        heading = QHBoxLayout()

        title = QLabel("My Equipment")
        title.setObjectName("equipmentTitle")
        heading.addWidget(title, 1)

        self.add_button = QPushButton("+ Add equipment")
        self.add_button.setObjectName("equipmentPrimary")
        self.add_button.setEnabled(False)
        self.add_button.clicked.connect(self.add_equipment)
        heading.addWidget(self.add_button)

        root.addLayout(heading)

        subtitle = QLabel("Your personal hardware collection.")
        subtitle.setObjectName("equipmentMuted")
        root.addWidget(subtitle)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search your equipment...")
        self.search.setMinimumHeight(38)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.render_devices)
        root.addWidget(self.search)

        self.count = QLabel()
        self.count.setObjectName("equipmentMuted")
        root.addWidget(self.count)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumHeight(190)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content.setObjectName("equipmentListContent")
        content.setStyleSheet(
            "QWidget#equipmentListContent "
            "{ background: #101216; }"
        )

        self.rows = QVBoxLayout(content)
        self.rows.setContentsMargins(0, 6, 8, 8)
        self.rows.setSpacing(12)

        scroll.setWidget(content)
        root.addWidget(scroll, 2)

        self.details = QFrame()
        self.details.setObjectName("equipmentDetails")

        details_layout = QVBoxLayout(self.details)
        details_layout.setContentsMargins(16, 16, 16, 16)
        details_layout.setSpacing(12)

        self.detail_title = QLabel("Equipment details")
        self.detail_title.setObjectName("equipmentSection")
        detail_heading = QHBoxLayout()
        detail_heading.addWidget(self.detail_title, 1)

        self.edit_button = QPushButton("Edit equipment")
        self.edit_button.clicked.connect(self.edit_equipment)
        detail_heading.addWidget(self.edit_button)

        details_layout.addLayout(detail_heading)

        self.tabs = QTabWidget()

        self.overview = QWidget()
        self.overview_layout = QFormLayout(self.overview)
        self.overview_layout.setSpacing(10)

        self.overview_layout.setFormAlignment(
            Qt.AlignmentFlag.AlignLeft
            | Qt.AlignmentFlag.AlignTop
        )

        self.overview_layout.setLabelAlignment(
            Qt.AlignmentFlag.AlignLeft
        )

        self.connections = QWidget()

        ports_page = QVBoxLayout(self.connections)
        ports_page.setContentsMargins(0, 0, 0, 0)
        ports_page.setSpacing(0)

        self.ports_scroll = QScrollArea()
        self.ports_scroll.setWidgetResizable(True)
        self.ports_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.ports_scroll.setMinimumHeight(120)
        self.ports_scroll.setMaximumHeight(380)

        ports_content = QWidget()
        ports_content.setObjectName("equipmentPortsContent")

        self.connections_layout = QVBoxLayout(ports_content)
        self.connections_layout.setContentsMargins(12, 12, 12, 12)
        self.connections_layout.setSpacing(8)

        self.ports_scroll.setWidget(ports_content)
        ports_page.addWidget(self.ports_scroll)

        self.add_port_button = QPushButton("+ Add port")
        self.add_port_button.clicked.connect(
            lambda: self.edit_connection()
        )

        ports_page.addWidget(self.add_port_button)

        self.profile = QWidget()
        self.profile_layout = QVBoxLayout(self.profile)

        self.tabs.addTab(self.overview, "Overview")
        self.tabs.addTab(self.connections, "Physical ports")
        self.tabs.addTab(self.profile, "Profile")

        details_layout.addWidget(self.tabs)
        root.addWidget(self.details, 3)

        footer = QHBoxLayout()

        self.status = QLabel()
        self.status.setObjectName("equipmentMuted")
        self.status.setWordWrap(True)
        footer.addWidget(self.status, 1)

        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.reload)
        footer.addWidget(refresh)

        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        footer.addWidget(close)

        root.addLayout(footer)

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

            QLabel#equipmentTitle {
                font-size: 28px;
                font-weight: 500;
            }

            QLabel#equipmentSection {
                font-size: 18px;
                font-weight: 500;
            }

            QLabel#equipmentName {
                font-size: 15px;
                font-weight: 500;
            }

            QLabel#equipmentMuted {
                color: #939BA7;
                font-size: 12px;
            }

            QLabel#equipmentAccent {
                color: #BBD972;
                font-size: 11px;
                font-weight: 500;
            }

            QLabel#equipmentArrow {
                color: #939BA7;
                font-size: 24px;
            }

            QLabel#equipmentMarker {
                background: #15181E;
                color: #BBD972;
                border-radius: 9px;
                font-size: 15px;
                font-weight: 500;
            }

            QFrame#equipmentCard {
                background: #1C2026;
                border: 1px solid #30353D;
                border-radius: 10px;
            }

            QFrame#equipmentCard[active="true"] {
                background: #293329;
                border: 1px solid #BBD972;
            }

            QFrame#equipmentCard:hover {
                border-color: #839C53;
            }

            QWidget#equipmentPortsContent {
                background: #1C2026;
            }

            QLabel#equipmentPortMarker {
                background: #15181E;
                color: #BBD972;
                border-radius: 7px;
                font-size: 11px;
                font-weight: 500;
            }

            QFrame#equipmentLinkedProfile {
                background: #293329;
                border: 1px solid #839C53;
                border-radius: 10px;
            }

            QFrame#equipmentPort {
                background: #252B33;
                border: 1px solid #30353D;
                border-radius: 8px;
            }

            QFrame#equipmentDetails {
                background: #1C2026;
                border-radius: 12px;
            }

            QLineEdit {
                background: #1C2026;
                border: 1px solid #30353D;
                border-radius: 8px;
                padding: 8px 12px;
            }

            QLineEdit:focus {
                border-color: #839C53;
            }

            QScrollArea {
                background: transparent;
                border: none;
            }

            QTabWidget::pane {
                border: none;
                background: #1C2026;
            }

            QTabBar::tab {
                background: #252B33;
                color: #939BA7;
                padding: 8px 16px;
                border-radius: 6px;
                margin-right: 4px;
            }

            QTabBar::tab:selected {
                background: #293329;
                color: #BBD972;
            }

            QPushButton {
                background: #252B33;
                border: 1px solid #30353D;
                border-radius: 8px;
                padding: 9px 16px;
            }

            QPushButton:hover {
                border-color: #839C53;
            }

            QPushButton#equipmentPrimary {
                background: #BBD972;
                color: #101216;
                border: none;
                font-weight: 500;
            }

            QPushButton#equipmentPrimary:disabled {
                background: #293329;
                color: #687560;
            }
        """)

        self.reload()

    @staticmethod
    def clear_layout(layout):

        while layout.count():

            item = layout.takeAt(0)
            widget = item.widget()

            if widget is not None:
                widget.hide()
                widget.deleteLater()

    def reload(self):

        identity = (
            self.selected_device["device_id"]
            if self.selected_device else None
        )

        try:

            self.devices, errors = self.store.list_devices()
            self.storage_error = None

            self.devices.sort(
                key=lambda device: device_label(device).casefold()
            )

            if errors:
                self.status.setText(
                    f"{len(errors)} equipment record(s) require review."
                )
            else:
                self.status.setText("Personal equipment inventory")

        except (OSError, ValueError, KeyError, TypeError) as error:

            self.devices = []
            self.storage_error = str(error)
            self.status.setText(str(error))

        self.selected_device = next(
            (
                device for device in self.devices
                if device["device_id"] == identity
            ),
            self.devices[0] if self.devices else None,
        )

        self.add_button.setEnabled(
            self.storage_error is None
        )
        self.render_devices()
        self.render_details()

    def render_devices(self, *_):

        self.clear_layout(self.rows)

        query = self.search.text().strip().casefold()

        visible = []

        for device in self.devices:

            searchable = " ".join((
                device_label(device),
                device["manufacturer"],
                device["model"],
                device["serial"],
                category_label(device["category"]),
            )).casefold()

            if query not in searchable:
                continue

            visible.append(device)

            active = (
                self.selected_device is not None
                and self.selected_device["device_id"]
                == device["device_id"]
            )

            card = EquipmentCard(device, active)
            card.selected.connect(self.select_device)
            self.rows.addWidget(card)

        self.count.setText(
            f"{len(visible)} of {len(self.devices)} devices"
        )

        if not visible:

            empty = QLabel(
                "Equipment storage is unavailable.\n"
                "Reconnect your storage and click Refresh."
                if self.storage_error else
                "No matching equipment."
                if query else
                "Your equipment collection is empty."
            )
            empty.setObjectName("equipmentMuted")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setWordWrap(True)
            empty.setMinimumHeight(140)
            self.rows.addStretch(1)
            self.rows.addWidget(empty)

        self.rows.addStretch(1)

    def select_device(self, device):

        self.selected_device = deepcopy(device)
        self.tabs.setCurrentIndex(0)
        self.render_devices()
        self.render_details()

    def render_details(self):

        self.clear_layout(self.overview_layout)
        self.clear_layout(self.connections_layout)
        self.clear_layout(self.profile_layout)

        device = self.selected_device

        self.details.setVisible(device is not None)

        if device is None:
            return

        self.detail_title.setText(device_label(device))

        for label, value in (
            ("Equipment type", category_label(device["category"])),
            ("Serial number", device["serial"] or "Not documented"),
            ("Firmware", device["firmware"] or "Not documented"),
            ("Revision", str(device["revision"])),
        ):

            field = QLabel(label)
            field.setObjectName("equipmentMuted")

            self.overview_layout.addRow(field, QLabel(value))

        self.render_connections(device)

        self.render_profile(device)

    def add_equipment(self):

        from .sly_equipment_editor import EquipmentEditorDialog

        dialog = EquipmentEditorDialog(self)

        if not dialog.exec():
            return

        device = dialog.device

        try:

            self.store.register(device)

        except (OSError, ValueError, KeyError, TypeError) as error:

            show_error(
                self,
                "Equipment could not be saved",
                str(error),
            )
            return

        self.selected_device = device
        self.reload()
        self.search.clear()
        self.tabs.setCurrentIndex(0)

    def edit_equipment(self):

        from .sly_equipment_editor import EquipmentEditorDialog

        if self.selected_device is None:
            return

        original = deepcopy(self.selected_device)

        dialog = EquipmentEditorDialog(
            self, device=original
        )

        if not dialog.exec():
            return

        device = dialog.device

        if device == original:
            return

        try:

            self.store.register(device)

        except (OSError, ValueError, KeyError, TypeError) as error:

            show_error(
                self,
                "Equipment could not be updated",
                str(error),
            )
            return

        self.selected_device = device
        self.reload()
        self.tabs.setCurrentIndex(0)

    def render_connections(self, device):

        ports = device["ports"]

        inputs = sum(
            port["direction"] in ("input", "bidirectional")
            for port in ports
        )

        outputs = sum(
            port["direction"] in ("output", "bidirectional")
            for port in ports
        )

        guidance = QLabel(
            "Physical sockets on " + device_label(device) + ". "
            "Connect equipment together in My Rigs."
        )
        guidance.setObjectName("equipmentMuted")
        guidance.setWordWrap(True)
        self.connections_layout.addWidget(guidance)

        input_label = "input" if inputs == 1 else "inputs"
        output_label = "output" if outputs == 1 else "outputs"

        summary = QLabel(
            f"{inputs} {input_label}  ·  "
            f"{outputs} {output_label}"
        )

        summary.setObjectName("equipmentAccent")
        self.connections_layout.addWidget(summary)

        for direction, title in (
            ("input", "INPUTS"),
            ("output", "OUTPUTS"),
            ("bidirectional", "BIDIRECTIONAL"),
        ):

            group = [
                port for port in ports
                if port["direction"] == direction
            ]

            if not group:
                continue

            marker = {
                "input": "→  ",
                "output": "←  ",
                "bidirectional": "↔  ",
            }

            heading = QLabel(marker[direction] + title)
            heading.setObjectName("equipmentMuted")
            self.connections_layout.addWidget(heading)

            for port in group:

                card = QFrame()
                card.setObjectName("equipmentPort")

                layout = QHBoxLayout(card)
                layout.setContentsMargins(12, 9, 12, 9)

                symbol = QLabel({
                    "input": "IN",
                    "output": "OUT",
                    "bidirectional": "I/O",
                }[direction])

                symbol.setObjectName("equipmentPortMarker")
                symbol.setFixedSize(40, 36)
                symbol.setAlignment(
                    Qt.AlignmentFlag.AlignCenter
                )
                layout.addWidget(symbol)

                description = QVBoxLayout()
                description.setSpacing(3)

                name = QLabel(port["name"])
                name.setObjectName("equipmentName")
                description.addWidget(name)

                signal = port["signal_type"].replace(
                    "_", " "
                ).capitalize()

                connector = (
                    port["connector"] or "Connector unknown"
                )

                subtitle = QLabel(
                    signal + " · " + connector
                )
                subtitle.setObjectName("equipmentMuted")
                description.addWidget(subtitle)

                layout.addLayout(description, 1)

                edit = QPushButton("Edit")
                edit.clicked.connect(
                    lambda checked=False, p=port:
                    self.edit_connection(p)
                )
                layout.addWidget(edit)

                remove = QPushButton("Remove")
                remove.clicked.connect(
                    lambda checked=False, p=port:
                    self.remove_connection(p)
                )
                layout.addWidget(remove)

                self.connections_layout.addWidget(card)

        if not ports:

            empty = QLabel(
                "No physical ports documented."
            )
            empty.setObjectName("equipmentMuted")
            self.connections_layout.addWidget(empty)

        self.connections_layout.addStretch(1)

    def edit_connection(self, port=None):

        from .sly_connection_editor import ConnectionEditorDialog

        if self.selected_device is None:
            return

        dialog = ConnectionEditorDialog(
            self,
            port=port,
            equipment_name=device_label(
                self.selected_device
            ),
        )

        if not dialog.exec():
            return

        ports = deepcopy(
            self.selected_device["ports"]
        )

        result = dialog.port

        if port is None:

            ports.append(result)

        else:

            ports = [
                result if item["port_id"] == port["port_id"]
                else item
                for item in ports
            ]

        self.save_connections(ports)

    def remove_connection(self, port):

        from .sly_dialogs import confirm

        if not confirm(
            self,
            "Remove physical port?",
            f'Remove {port["name"]} from the current revision? '
            "Previous revisions will remain available.",
        ):
            return

        ports = [
            item
            for item in self.selected_device["ports"]
            if item["port_id"] != port["port_id"]
        ]

        self.save_connections(ports)

    def save_connections(self, ports):

        original = self.selected_device

        if original is None:
            return

        try:

            updated = revise_device(
                original, ports=ports
            )

            if updated != original:
                self.store.register(updated)

        except (OSError, ValueError, KeyError, TypeError) as error:

            show_error(
                self,
                "Connections could not be saved",
                str(error),
            )
            return

        self.selected_device = updated
        self.reload()
        self.tabs.setCurrentIndex(1)


    def render_profile(self, device):

        reference = device["profile_ref"]

        if reference:

            profile = self.store.resolve_profile(device)

            card = QFrame()
            card.setObjectName("equipmentLinkedProfile")

            layout = QVBoxLayout(card)
            layout.setContentsMargins(15, 15, 15, 15)
            layout.setSpacing(8)

            status = QLabel("LINKED HARDWARE PROFILE")
            status.setObjectName("equipmentAccent")
            layout.addWidget(status)

            title = QLabel(
                profile["manufacturer"] + " "
                + profile["model"] + " — "
                + profile["firmware"]
            )

            title.setObjectName("equipmentSection")
            title.setWordWrap(True)
            layout.addWidget(title)

            revision = QLabel(
                f"Profile revision {reference['revision']}"
                + f"  ·  {len(profile['parameters'])} parameters"
            )

            revision.setObjectName("equipmentMuted")
            layout.addWidget(revision)

            self.profile_layout.addWidget(card)

            actions = QHBoxLayout()

            change = QPushButton("Change profile")
            change.clicked.connect(self.link_profile)
            actions.addWidget(change)

            unlink = QPushButton("Unlink")
            unlink.clicked.connect(self.unlink_profile)
            actions.addWidget(unlink)

            self.profile_layout.addLayout(actions)

        else:

            title = QLabel("No hardware profile linked")
            title.setObjectName("equipmentSection")
            self.profile_layout.addWidget(title)

            guidance = QLabel(
                "Link a hardware profile to reuse its parameters "
                "and modelling capabilities."
            )

            guidance.setObjectName("equipmentMuted")
            guidance.setWordWrap(True)
            self.profile_layout.addWidget(guidance)

            link = QPushButton("Link hardware profile")
            link.clicked.connect(self.link_profile)
            self.profile_layout.addWidget(link)

        self.profile_layout.addStretch(1)

    def link_profile(self):

        from .sly_profile_library import ProfileLibraryDialog
        from .sly_rig_setup import hardware_reference
        from .sly_dialogs import confirm

        original = deepcopy(self.selected_device)

        if original is None:
            return

        dialog = ProfileLibraryDialog(
            self,
            store=self.store.hardware_store,
            intention="link",
        )

        if not dialog.exec():
            return

        profile = dialog.selected_profile
        reference = hardware_reference(profile)

        fields = ("manufacturer", "model", "firmware")

        differences = [
            field for field in fields
            if original[field] != profile[field]
        ]

        if differences:

            lines = [
                "The equipment identity differs from "
                "the selected hardware profile.",
                "",
            ]

            for field in differences:

                current = original[field] or "Not documented"

                lines.append(
                    field.capitalize() + ": "
                    + current + " → " + profile[field]
                )

            lines.extend([
                "",
                "Only continue if this is the same physical device.",
                "",
                "Its serial number, ports, permanent identity "
                "and previous revisions will be preserved.",
            ])

            approved = confirm(
                self,
                "Review equipment identity",
                chr(10).join(lines),
                accept_text="Correct identity & link",
            )

            if not approved:
                return

            updated = correct_device_identity(
                original,
                manufacturer=profile["manufacturer"],
                model=profile["model"],
                firmware=profile["firmware"],
                profile_ref=reference,
                reason=(
                    "User-confirmed descriptive identity "
                    "correction during hardware profile association"
                ),
            )

        else:

            if original["profile_ref"] == reference:
                return

            approved = confirm(
                self,
                "Link hardware profile",
                "Associate this physical device with "
                + profile["manufacturer"] + " "
                + profile["model"] + " — "
                + profile["firmware"]
                + f" (revision {profile['revision']})?",
                accept_text="Link profile",
            )

            if not approved:
                return

            updated = revise_device(
                original,
                profile_ref=reference,
            )

        self.save_profile_association(updated)

    def unlink_profile(self):

        from .sly_dialogs import confirm

        original = self.selected_device

        if original is None:
            return

        if original["profile_ref"] is None:
            return

        if not confirm(
            self,
            "Unlink hardware profile?",
            "The equipment will no longer be associated "
            "with this profile. Previous equipment revisions "
            "and the hardware profile will remain available.",
            accept_text="Unlink profile",
        ):
            return

        updated = revise_device(
            original,
            profile_ref=None,
        )

        self.save_profile_association(updated)

    def save_profile_association(self, updated):

        try:

            self.store.register(updated)

        except (OSError, ValueError, KeyError, TypeError) as error:

            show_error(
                self,
                "Profile association could not be saved",
                str(error),
            )
            return

        self.selected_device = updated
        self.reload()
        self.tabs.setCurrentIndex(2)
