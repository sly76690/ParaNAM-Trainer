"""SLY — reusable studio configuration interface."""

import json

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QFrame,
    QLabel,
    QLineEdit,
    QComboBox,
    QPushButton,
    QCheckBox,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QScrollArea,
)

from .sly_visual_wiring import VisualWiringWidget
from .sly_dialogs import error, confirm
from .sly_connection_editor import ConnectionEditorDialog
from .sly_hardware_inventory import revise_device
from .sly_signal_chain_ui import equipment_pixmap

from .sly_native_audio_bridge import (
    extract_remembered_environment,
)

from .sly_studio import (
    create_studio,
    revise_studio,
    resolve_studio_device,
)

from .sly_studio_store import StudioStore
from .sly_default_studio import DefaultStudioManager


class StudioDialog(QDialog):

    def __init__(
        self,
        parent=None,
        *,
        store=None,
        settings=None,
        environment=None,
        studio=None,
    ):

        super().__init__(parent)

        self.store = store if store is not None else StudioStore()

        self.settings = (
            settings if settings is not None
            else QSettings("DLC86", "ParaNAM Trainer")
        )

        self.manager = DefaultStudioManager(
            self.settings,
            self.store,
        )

        self.original = studio
        self.studio = None

        self.environment = (
            environment if environment is not None
            else self.read_environment()
        )

        self.setWindowTitle("My Studio")
        self.setMinimumSize(680, 620)
        self.resize(800, 820)

        self.setObjectName("studioDialog")

        self.setStyleSheet("""
            QDialog#studioDialog,
            QWidget#studioContent {
                background: #101216;
                color: #F0F2F5;
            }

            QLabel {
                color: #F0F2F5;
                background: transparent;
            }

            QLabel#studioTitle {
                font-size: 25px;
                font-weight: 600;
            }

            QLabel#studioSection {
                color: #BBD972;
                font-size: 12px;
                font-weight: 600;
            }

            QLabel#studioMuted {
                color: #939BA7;
                font-size: 12px;
            }

            QLabel#studioDevice {
                font-size: 17px;
                font-weight: 600;
            }

            QFrame#studioCard {
                background: #1C2026;
                border: 1px solid #30353D;
                border-radius: 12px;
            }

            QLineEdit, QComboBox {
                background: #15181E;
                color: #F0F2F5;
                border: 1px solid #30353D;
                border-radius: 7px;
                padding: 9px;
                min-height: 22px;
            }

            QComboBox QAbstractItemView {
                background: #1C2026;
                color: #F0F2F5;
                selection-background-color: #293329;
            }

            QPushButton {
                color: #F0F2F5;
                background: #252B33;
                border: 1px solid #30353D;
                border-radius: 8px;
                padding: 10px 18px;
            }

            QPushButton:hover {
                border-color: #BBD972;
            }

            QPushButton#studioPrimary {
                background: #BBD972;
                color: #101216;
                font-weight: 600;
            }

            QPushButton:disabled {
                color: #737B86;
                background: #252B33;
            }

            QCheckBox {
                color: #F0F2F5;
                spacing: 9px;
            }

            QScrollArea {
                background: #101216;
                border: none;
            }
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(14)

        root.addWidget(
            self.label("SLY TRAINER / LIBRARY", "studioSection")
        )

        root.addWidget(
            self.label("My Studio", "studioTitle")
        )

        root.addWidget(
            self.label(
                "Configure once. Reuse across acquisitions.",
                "studioMuted",
            )
        )

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content.setObjectName("studioContent")

        body = QVBoxLayout(content)
        body.setContentsMargins(0, 4, 8, 8)
        body.setSpacing(16)

        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        body.addWidget(self.label("Studio name"))

        self.name = QLineEdit(
            studio["name"] if studio else "Main Studio"
        )

        body.addWidget(self.name)

        audio_card, audio_layout = self.card()

        identity = self.environment.get("audio_identity")

        if identity:
            host, device_name = json.loads(identity)
        else:
            host = "Not documented"
            device_name = "No remembered audio device"

        device_header = QHBoxLayout()
        device_header.setSpacing(12)

        emblem = QLabel()
        emblem.setPixmap(equipment_pixmap(1))
        emblem.setFixedSize(44, 44)
        emblem.setAlignment(Qt.AlignmentFlag.AlignCenter)
        emblem.setStyleSheet(
            "background: #293329;"
            "border-radius: 9px;"
        )

        device_header.addWidget(emblem)

        device_details = QVBoxLayout()
        device_details.setSpacing(4)

        device_details.addWidget(
            self.label(device_name, "studioDevice")
        )

        device_details.addWidget(
            self.label(
                host + " / Remembered native configuration",
                "studioMuted",
            )
        )

        device_header.addLayout(device_details, 1)

        audio_layout.addLayout(device_header)

        audio_layout.addWidget(
            self.label("Associated physical equipment")
        )

        self.equipment = QComboBox()

        audio_layout.addWidget(self.equipment)

        routing = self.environment["routing"]

        form = QFormLayout()
        form.setSpacing(12)

        form.setFormAlignment(
            Qt.AlignmentFlag.AlignLeft
        )

        form.setLabelAlignment(
            Qt.AlignmentFlag.AlignLeft
        )

        form.addRow(
            "Signal output",
            self.label(
                self.channel_text(routing.get("output_channel"))
            ),
        )

        form.addRow(
            "Recording input",
            self.label(
                self.channel_text(routing.get("input_channel"))
            ),
        )

        audio_layout.addLayout(form)

        audio_layout.addWidget(
            self.label(
                "PHYSICAL CONNECTIONS",
                "studioSection",
            )
        )

        self.output = QComboBox()
        self.input = QComboBox()

        audio_layout.addWidget(self.label("Physical output"))
        output_row = QHBoxLayout()

        output_row.addWidget(self.output, 1)

        self.add_output = QPushButton("+")
        self.add_output.setToolTip("Define physical output")
        self.add_output.setFixedWidth(44)

        self.add_output.clicked.connect(
            lambda: self.add_physical_port("output")
        )

        output_row.addWidget(self.add_output)

        audio_layout.addLayout(output_row)

        audio_layout.addWidget(self.label("Physical input"))
        input_row = QHBoxLayout()

        input_row.addWidget(self.input, 1)

        self.add_input = QPushButton("+")
        self.add_input.setToolTip("Define physical input")
        self.add_input.setFixedWidth(44)

        self.add_input.clicked.connect(
            lambda: self.add_physical_port("input")
        )

        input_row.addWidget(self.add_input)

        audio_layout.addLayout(input_row)

        audio_layout.addWidget(
            self.label(
                "Only map ports whose physical connection "
                "you can confirm. Unknown ports may remain "
                "undocumented.",
                "studioMuted",
            )
        )

        diagram_card, diagram_layout = self.card()

        diagram_layout.addWidget(
            self.label("Visual wiring")
        )

        self.visual_wiring = VisualWiringWidget(self)
        diagram_layout.addWidget(self.visual_wiring)

        diagram_layout.addWidget(
            self.label(
                "Dashed cables indicate incomplete documentation. "
                "Channel numbers refer to native audio routing.",
                "studioMuted",
            )
        )

        body.addWidget(diagram_card)

        body.addWidget(audio_card)

        loopback_card, loopback_layout = self.card()

        loopback_layout.addWidget(
            self.label("Loopback circuit")
        )

        routing = self.environment["routing"]

        self.loopback_enabled = (
            routing.get("loopback_enabled") is True
        )

        self.loopback_output = QComboBox()
        self.loopback_input = QComboBox()

        for direction, combo in (
            ("output", self.loopback_output),
            ("input", self.loopback_input),
        ):

            channel = routing.get(
                "loopback_" + direction + "_channel"
            )

            loopback_layout.addWidget(
                self.label(
                    "Loopback " + direction
                    + " - Channel "
                    + str(channel or "Not documented")
                )
            )

            row = QHBoxLayout()
            row.addWidget(combo, 1)

            button = QPushButton("+")
            button.setFixedWidth(44)

            button.setToolTip(
                "Define physical loopback " + direction
            )

            button.clicked.connect(
                lambda checked=False, d=direction:
                    self.add_physical_port(
                        d, loopback=True
                    )
            )

            setattr(
                self,
                "add_loopback_" + direction,
                button,
            )

            row.addWidget(button)
            loopback_layout.addLayout(row)

            combo.currentIndexChanged.connect(
                self.refresh_status
            )

        self.loopback_status = self.label(
            "",
            "studioMuted",
        )

        loopback_layout.addWidget(
            self.loopback_status
        )

        body.addWidget(loopback_card)


        advanced_card, advanced_layout = self.card()

        self.advanced_button = QPushButton(
            "Audio settings && calibration  +"
        )

        self.advanced_button.setCheckable(True)
        advanced_layout.addWidget(self.advanced_button)

        self.advanced = QWidget()

        advanced_form = QFormLayout(self.advanced)
        advanced_form.setContentsMargins(0, 8, 0, 0)
        advanced_form.setSpacing(10)

        for label, key in (
            ("Buffer size", "blocksize"),
            ("Sample rate", "sample_rate"),
            ("Loopback enabled", "loopback_enabled"),
            ("Loopback output", "loopback_output_channel"),
            ("Loopback input", "loopback_input_channel"),
        ):

            advanced_form.addRow(
                label,
                self.label(
                    self.value_text(routing.get(key))
                ),
            )

        calibration = self.environment.get(
            "remembered_calibration", {}
        )

        for label, key in (
            ("Capture level (dBFS)", "capture_level_dbfs"),
            ("Input level (dBu)", "input_level_dbu"),
            ("Output level (dBu)", "output_level_dbu"),
            ("Calibration frequency (Hz)", "calibration_frequency"),
        ):

            advanced_form.addRow(
                label,
                self.label(
                    self.value_text(calibration.get(key))
                ),
            )

        advanced_form.addRow(
            "Calibration status",
            self.label("Not verified", "studioMuted"),
        )

        advanced_layout.addWidget(self.advanced)
        self.advanced.hide()

        self.advanced_button.toggled.connect(
            self.toggle_advanced
        )

        body.addWidget(advanced_card)

        self.use_default = QCheckBox(
            "Use this studio for new rigs"
        )

        self.use_default.setChecked(studio is None)

        root.addWidget(self.use_default)

        self.status = self.label("", "studioMuted")
        body.addWidget(self.status)

        body.addStretch(1)

        footer = QHBoxLayout()
        footer.addStretch(1)

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)

        self.save_button = QPushButton("Save studio")
        self.save_button.setObjectName("studioPrimary")
        self.save_button.clicked.connect(self.save_studio)

        footer.addWidget(cancel)
        footer.addWidget(self.save_button)

        root.addLayout(footer)

        self.equipment.currentIndexChanged.connect(
            self.refresh_ports
        )

        self.output.currentIndexChanged.connect(
            self.refresh_status
        )

        self.input.currentIndexChanged.connect(
            self.refresh_status
        )

        self.storage_error = None

        from PySide6.QtWidgets import QApplication
        from .storage_connection import install_storage_controller

        self.storage_controller = install_storage_controller(
            QApplication.instance()
        )

        self.storage_controller.state_changed.connect(
            self.network_state_changed
        )

        self.storage_controller.status_changed.connect(
            self.network_status_changed
        )

        self.storage_controller.storage_restored.connect(
            self.network_storage_restored
        )

        self.load_equipment()

        if self.storage_error:
            self.storage_controller.check()

    def read_environment(self):

        settings = self.settings

        setup = json.loads(
            settings.value("last_audio_setup", "") or "{}"
        )

        routes = json.loads(
            settings.value("audio_device_routes", "{}") or "{}"
        )

        return extract_remembered_environment(setup, routes)

    @staticmethod
    def label(text, name=None):

        label = QLabel(text)

        if name:
            label.setObjectName(name)

        label.setWordWrap(True)

        return label

    @staticmethod
    def card():

        frame = QFrame()
        frame.setObjectName("studioCard")

        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        return frame, layout

    @staticmethod
    def channel_text(value):

        if value is None:
            return "Not documented"

        return f"Channel {value}"

    @staticmethod
    def value_text(value):

        if value is None:
            return "Not documented"

        if isinstance(value, bool):
            return "Enabled" if value else "Disabled"

        return str(value)

    def toggle_advanced(self, checked):

        self.advanced.setVisible(checked)

        self.advanced_button.setText(
            "Audio settings && calibration  -"
            if checked else
            "Audio settings && calibration  +"
        )

    def network_state_changed(self, state):

        if self.storage_error and state == "connecting":

            self.status.setText(
                "Reconnecting network storage..."
            )

    def network_status_changed(self, result):

        if result.status == "not_configured":
            return

        if result.status == "unsupported":
            return

        if not result.connected:

            self.storage_error = result.message

            self.refresh_status()

    def network_storage_restored(self):

        if self.storage_error:

            self.load_equipment()

    def load_equipment(self):

        self.storage_error = None

        previous_device = self.equipment.currentData()
        previous_output = self.output.currentData()
        previous_input = self.input.currentData()

        previous_loopback_output = (
            self.loopback_output.currentData()
        )

        previous_loopback_input = (
            self.loopback_input.currentData()
        )
        previous_default = self.use_default.isChecked()

        self.equipment.blockSignals(True)
        self.equipment.clear()

        self.equipment.addItem(
            "Select physical audio interface",
            None,
        )

        try:

            devices, errors = self.store.inventory.list_devices()

            interfaces = [
                device for device in devices
                if device["category"] == "audio_interface"
            ]

            if self.original is not None:

                pinned = resolve_studio_device(
                    self.original,
                    self.store.inventory,
                )

                interfaces = [
                    device for device in interfaces
                    if device["device_id"] != pinned["device_id"]
                ]

                interfaces.insert(0, pinned)

            for device in interfaces:

                self.equipment.addItem(
                    device["manufacturer"] + " " + device["model"],
                    device,
                )

            if self.original is not None:
                self.equipment.setCurrentIndex(1)

            if errors:
                self.status.setText(
                    "Some equipment records require review."
                )

        except (OSError, ValueError, KeyError, TypeError) as exc:

            self.storage_error = str(exc)

        finally:

            self.equipment.blockSignals(False)

        self.refresh_ports()

        if self.original is not None:

            mapping = self.original["mapping"]

            for combo, key in (
                (self.output, "output_port_id"),
                (self.input, "input_port_id"),
                (
                    self.loopback_output,
                    "loopback_output_port_id",
                ),
                (
                    self.loopback_input,
                    "loopback_input_port_id",
                ),
            ):

                index = combo.findData(mapping.get(key))

                if index >= 0:
                    combo.setCurrentIndex(index)

            try:

                selected = self.manager.reference()

                self.use_default.setChecked(
                    selected is not None
                    and selected.get("studio_id")
                    == self.original["studio_id"]
                    and selected.get("revision")
                    == self.original["revision"]
                )

            except (OSError, ValueError, KeyError, TypeError):

                self.use_default.setChecked(False)

        if not self.storage_error and previous_device is not None:

            self.use_default.setChecked(previous_default)

            for index in range(self.equipment.count()):

                candidate = self.equipment.itemData(index)

                if candidate == previous_device:

                    self.equipment.setCurrentIndex(index)

                    for combo, value in (
                        (self.output, previous_output),
                        (self.input, previous_input),
                            (
                                self.loopback_output,
                                previous_loopback_output,
                            ),
                            (
                                self.loopback_input,
                                previous_loopback_input,
                            ),
                    ):

                        selected = combo.findData(value)

                        if selected >= 0:
                            combo.setCurrentIndex(selected)

                    break

            else:

                self.equipment.setCurrentIndex(0)

        self.refresh_status()

    def add_physical_port(self, direction, *, loopback=False):

        if self.storage_error:

            error(
                self,
                "Storage unavailable",
                self.storage_error,
            )

            return

        device = self.equipment.currentData()

        if device is None:
            return

        previous_output = self.output.currentData()
        previous_input = self.input.currentData()

        previous_loopback_output = (
            self.loopback_output.currentData()
        )

        previous_loopback_input = (
            self.loopback_input.currentData()
        )

        editor = ConnectionEditorDialog(
            self,
            direction=direction,
            equipment_name=(
                device["manufacturer"] + " " + device["model"]
            ),
        )

        if not editor.exec():
            return

        port = editor.port

        if port is None:
            return

        if port["direction"] not in (
            direction, "bidirectional"
        ):

            error(
                self,
                "Invalid port direction",
                "Define a physical " + direction + " port.",
            )

            return

        try:

            latest = self.store.inventory.latest(
                device["device_id"]
            )

            if latest != device:

                raise ValueError(
                    "Equipment has changed. Reopen My Studio "
                    "before editing its ports."
                )

            if any(
                existing["name"].strip().casefold()
                == port["name"].strip().casefold()
                and existing["direction"] == port["direction"]
                for existing in device["ports"]
            ):

                raise ValueError(
                    "This physical port already exists."
                )

            if not confirm(
                self,
                "Add physical port",
                "Save this port permanently in My Equipment? "
                "It will remain available even if you cancel "
                "this studio configuration.",
                accept_text="Add port",
            ):
                return

            updated = revise_device(
                device,
                ports=[*device["ports"], port],
            )

            self.store.inventory.register(updated)

        except (OSError, ValueError, KeyError, TypeError) as exc:

            error(
                self,
                "Physical port could not be saved",
                str(exc),
            )

            return

        self.equipment.blockSignals(True)

        self.equipment.setItemData(
            self.equipment.currentIndex(),
            updated,
        )

        self.equipment.blockSignals(False)

        self.refresh_ports()

        for combo, previous, port_direction in (
            (
                self.loopback_output,
                previous_loopback_output,
                "output",
            ),
            (
                self.loopback_input,
                previous_loopback_input,
                "input",
            ),
        ):

            selected = (
                port["port_id"]
                if loopback and direction == port_direction
                else previous
            )

            index = combo.findData(selected)

            if index >= 0:
                combo.setCurrentIndex(index)


        for combo, selected in (
            (
                self.output,
                port["port_id"]
                if direction == "output" and not loopback
                else previous_output,
            ),
            (
                self.input,
                port["port_id"]
                if direction == "input" and not loopback
                else previous_input,
            ),
        ):

            index = combo.findData(selected)

            if index >= 0:
                combo.setCurrentIndex(index)

        self.refresh_status()

    def refresh_ports(self):

        device = self.equipment.currentData()

        for combo, direction in (
            (self.output, "output"),
            (self.input, "input"),
            (self.loopback_output, "output"),
            (self.loopback_input, "input"),
        ):

            combo.blockSignals(True)
            combo.clear()

            combo.addItem("Not documented", None)

            if device:

                for port in device.get("ports", []):

                    if port["direction"] in (
                        direction, "bidirectional"
                    ):

                        combo.addItem(
                            port["name"],
                            port["port_id"],
                        )

            is_loopback = combo in (
                self.loopback_output,
                self.loopback_input,
            )

            combo.setEnabled(
                device is not None
                and (
                    not is_loopback
                    or self.loopback_enabled
                )
            )
            combo.blockSignals(False)

        self.add_output.setEnabled(device is not None)
        self.add_input.setEnabled(device is not None)

        self.refresh_status()

    def refresh_visual_wiring(self):

        required = (
            "visual_wiring",
            "equipment",
            "output",
            "input",
            "loopback_output",
            "loopback_input",
        )

        if not all(hasattr(self, name) for name in required):
            return

        device = (
            None
            if getattr(self, "storage_error", None)
            else self.equipment.currentData()
        )

        self.visual_wiring.studio_diagram(
            device,
            self.environment["routing"],
            {
                "output_port_id": self.output.currentData(),
                "input_port_id": self.input.currentData(),
                "loopback_output_port_id":
                    self.loopback_output.currentData(),
                "loopback_input_port_id":
                    self.loopback_input.currentData(),
            },
        )

    def refresh_status(self):

        self.refresh_visual_wiring()


        if hasattr(self, "loopback_status"):

            available_loopback = (
                not self.storage_error
                and self.equipment.currentData() is not None
                and self.loopback_enabled
            )

            for widget in (
                self.loopback_output,
                self.loopback_input,
                self.add_loopback_output,
                self.add_loopback_input,
            ):
                widget.setEnabled(available_loopback)

            if not self.loopback_enabled:
                message = "Native loopback disabled"

            elif (
                self.loopback_output.currentData()
                and self.loopback_input.currentData()
            ):
                message = (
                    "Physical loopback ports selected"
                )

            else:
                message = (
                    "Physical loopback mapping incomplete"
                )

            self.loopback_status.setText(message)


        if self.storage_error:

            self.equipment.setEnabled(False)
            self.output.setEnabled(False)
            self.input.setEnabled(False)
            self.add_output.setEnabled(False)
            self.add_input.setEnabled(False)
            self.save_button.setEnabled(False)

            self.status.setText(
                "Storage unavailable: " + self.storage_error
            )

            return

        self.equipment.setEnabled(True)

        available = self.equipment.currentData() is not None

        self.output.setEnabled(available)
        self.input.setEnabled(available)
        self.add_output.setEnabled(available)
        self.add_input.setEnabled(available)

        device = self.equipment.currentData()
        identity = self.environment.get("audio_identity")
        conflicts = self.environment.get("routing_conflicts")

        self.save_button.setEnabled(
            bool(device and identity and not conflicts)
        )

        if not identity:
            message = "Configure native audio settings first."

        elif conflicts:
            message = "Native routing conflicts require review."

        elif not device:
            message = "Associate your physical audio interface."

        elif not self.output.currentData() or not self.input.currentData():
            message = (
                "Physical mapping incomplete. "
                "Studio may be saved for later completion."
            )

        else:
            message = (
                "Physical mapping selected. "
                "Calibration must still be verified before capture."
            )

        self.status.setText(message)

    def save_studio(self):

        if self.storage_error:

            error(
                self,
                "Storage unavailable",
                self.storage_error,
            )

            return

        device = self.equipment.currentData()

        if device is None:
            return

        try:

            values = dict(
                output_port_id=self.output.currentData(),
                input_port_id=self.input.currentData(),
                loopback_output_port_id=(
                    self.loopback_output.currentData()
                    if self.loopback_enabled else None
                ),
                loopback_input_port_id=(
                    self.loopback_input.currentData()
                    if self.loopback_enabled else None
                ),
            )

            if not confirm(
                self,
                "Confirm studio association",
                "Confirm that the selected physical interface "
                "corresponds to the remembered native audio device.",
                accept_text="Save studio",
            ):
                return

            if self.original is None:

                candidate = create_studio(
                    self.name.text(),
                    self.environment,
                    device,
                    **values,
                )

            else:

                candidate = revise_studio(
                    self.original,
                    self.environment,
                    device,
                    name=self.name.text(),
                    **values,
                )

            self.studio = self.store.register(candidate)

            if self.use_default.isChecked():
                self.manager.select(self.studio)

        except (OSError, ValueError, KeyError, TypeError) as exc:

            error(
                self,
                "Studio could not be fully saved",
                str(exc),
            )

            return

        self.accept()
