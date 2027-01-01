"""SLY User First — reusable rig setup editor."""

from copy import deepcopy
from math import isfinite

from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (
    QDialog, QWidget, QFrame, QLabel,
    QPushButton, QLineEdit, QScrollArea,
    QVBoxLayout, QHBoxLayout, QGridLayout,
)

from .sly_design import navigation_icon
from .sly_signal_chain_ui import equipment_pixmap
from .sly_profile_library import profile_name
from .sly_dialogs import warning
from .sly_hardware_modes import operating_modes
from .sly_mode_selector import CompactOperatingModeSelector
from .sly_rig_setup import (
    create_setup,
    revise_setup,
    hardware_reference,
    attach_signal_chain,
)


CALIBRATION_LABELS = {
    "sample_rate": "Sample rate (Hz)",
    "capture_level_dbfs": "Capture level (dBFS)",
    "input_level_dbu": "Input level (dBu)",
    "output_level_dbu": "Output level (dBu)",
    "alignment_lead_samples": "Alignment lead (samples)",
    "alignment_reference": "Alignment reference",
    "output_gain": "Output gain",
}


class RigEditorDialog(QDialog):

    def __init__(
        self,
        profile,
        setup=None,
        parent=None,
        *,
        inventory_store=None,
        target_device=None,
    ):

        super().__init__(parent)

        self.profile = deepcopy(profile)
        self.original = deepcopy(setup)
        self.setup = None
        self.chain_fields = []

        self.inventory_store = inventory_store
        self.target_device = deepcopy(target_device)
        self.visual_builder = None

        if (
            self.target_device is not None
            and self.inventory_store is None
        ):
            raise ValueError(
                "Physical equipment requires an inventory store"
            )

        if self.target_device is not None:

            if (
                self.target_device.get("profile_ref")
                != hardware_reference(profile)
            ):
                raise ValueError(
                    "Physical target and hardware profile mismatch"
                )

        if setup and setup.get("structured_signal_chain") is not None:

            if self.inventory_store is None:

                raise ValueError(
                    "Structured rigs require an inventory store"
                )

            from .sly_rig_setup import resolve_structured_chain

            resolved = resolve_structured_chain(
                setup, self.inventory_store
            )

            stored_target = next(
                item["device"] for item in resolved
                if item["stage"]["role"] == "target"
            )

            if (
                self.target_device is not None
                and self.target_device != stored_target
            ):
                raise ValueError(
                    "Historical physical target mismatch"
                )

            self.target_device = stored_target

        elif setup is not None and self.target_device is not None:

            raise ValueError(
                "Legacy rigs require explicit conversion"
            )
        self.calibration_fields = {}

        if setup is not None:

            if setup["equipment"] != hardware_reference(profile):

                raise ValueError(
                    "Rig equipment revision mismatch"
                )

        self.setWindowTitle("My Rigs")
        self.resize(820, 780)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        breadcrumb = QLabel(
            "PROFILE LIBRARY / MY RIGS"
        )

        breadcrumb.setObjectName("rigBreadcrumb")
        root.addWidget(breadcrumb)

        title = QLabel(
            "Edit your rig" if setup
            else "Create your rig"
        )

        title.setObjectName("rigTitle")
        root.addWidget(title)

        subtitle = QLabel(
            "Define a reusable capture setup."
        )

        subtitle.setObjectName("rigMuted")
        root.addWidget(subtitle)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()

        content.setObjectName("rigScrollContent")
        content.setAutoFillBackground(True)

        content.setStyleSheet(
            "QWidget#rigScrollContent {"
            "background: #101216;"
            "}"
        )

        scroll.setStyleSheet(
            "QScrollArea {"
            "background: #101216;"
            "border: none;"
            "}"
        )

        scroll.viewport().setObjectName("rigViewport")

        scroll.viewport().setStyleSheet(
            "QWidget#rigViewport {"
            "background: #101216;"
            "}"
        )

        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 4, 12, 12)
        layout.setSpacing(18)

        layout.addWidget(QLabel("Rig name"))

        guidance = QLabel(
            "Give this reusable setup a recognizable name."
        )

        guidance.setObjectName("rigMuted")
        guidance.setWordWrap(True)

        layout.addWidget(guidance)

        self.name = QLineEdit(
            setup["name"] if setup else ""
        )

        self.name.setPlaceholderText(
            "e.g. Studio preamp setup"
        )

        layout.addWidget(self.name)

        equipment_title = QLabel(
            "01 — CAPTURE TARGET"
        )

        equipment_title.setObjectName("rigPanelTitle")
        layout.addWidget(equipment_title)

        equipment, equipment_layout = self.panel()

        header = QHBoxLayout()

        emblem = QLabel()

        emblem.setPixmap(
            equipment_pixmap(1, 30)
        )

        emblem.setFixedSize(44, 44)

        emblem.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        emblem.setStyleSheet(
            "background: #293329;"
            "border-radius: 9px;"
        )

        header.addWidget(emblem)

        description = QVBoxLayout()
        description.setSpacing(4)

        model = QLabel(profile_name(profile))
        model.setObjectName("rigPanelTitle")
        model.setWordWrap(True)

        description.addWidget(model)

        firmware = QLabel(
            f"Firmware {profile['firmware']}"
            + f" · Profile revision {profile['revision']}"
        )

        firmware.setObjectName("rigMuted")
        firmware.setWordWrap(True)

        description.addWidget(firmware)
        header.addLayout(description, 1)

        equipment_layout.addLayout(header)

        fields = QGridLayout()
        fields.setSpacing(9)

        device = setup["device"] if setup else {}

        self.serial = QLineEdit(
            device.get("serial", "")
        )

        self.serial.setPlaceholderText(
            "Serial number"
        )

        fields.addWidget(
            QLabel("Serial number"), 0, 0
        )

        fields.addWidget(self.serial, 1, 0)

        fields.setColumnStretch(0, 1)

        equipment_layout.addLayout(fields)

        modes = operating_modes(profile)

        if modes:

            mode_title = QLabel(
                "Which sound are you capturing?"
            )

            mode_title.setObjectName("rigPanelTitle")
            mode_title.setWordWrap(True)

            equipment_layout.addWidget(mode_title)

            explanation = QLabel(
                "Select the preamp mode currently active "
                "on your equipment. This is not a MIDI channel."
            )

            explanation.setObjectName("rigMuted")
            explanation.setWordWrap(True)

            equipment_layout.addWidget(explanation)

            self.mode = CompactOperatingModeSelector(
                profile,
                device.get("mode", ""),
            )

            equipment_layout.addWidget(self.mode)

        else:

            self.mode = QLineEdit(
                device.get("mode", "")
            )

            self.mode.setPlaceholderText(
                "Operating mode, if applicable"
            )

            if profile.get("operating_modes") == []:

                self.mode.hide()

            else:

                equipment_layout.addWidget(
                    QLabel("Sound / operating mode")
                )

                equipment_layout.addWidget(self.mode)

        layout.addWidget(equipment)

        section = QLabel("02 — SIGNAL CHAIN")
        section.setObjectName("rigPanelTitle")

        layout.addWidget(section)

        chain_help = QLabel(
            "Describe the signal path in order, from your "
            "audio interface output to its recording input. "
            "Include the equipment being captured."
        )

        chain_help.setObjectName("rigMuted")
        chain_help.setWordWrap(True)

        layout.addWidget(chain_help)

        chain_panel, chain_layout = self.panel()

        self.chain_rows = QVBoxLayout()
        self.chain_rows.setSpacing(8)

        chain_layout.addLayout(self.chain_rows)

        self.add_button = QPushButton(
            "+ Add device"
        )

        self.add_button.setObjectName("rigSubtle")
        self.add_button.clicked.connect(
            lambda: self.add_stage("")
        )

        chain_layout.addWidget(self.add_button)

        layout.addWidget(chain_panel)

        initial_chain = (
            setup["signal_chain"]
            if setup else [profile_name(profile)]
        )

        if self.target_device is not None:

            from .sly_signal_chain_ui import SignalChainWidget

            chain_panel.hide()
            equipment_title.hide()
            equipment.hide()

            chain_help.hide()

            self.serial.setText(
                self.target_device["serial"]
            )

            self.serial.setReadOnly(True)

            structured = (
                setup.get("structured_signal_chain")
                if setup else None
            )

            self.studio_initialization_message = ""
            self.associated_studio = None

            from .sly_studio_store import StudioStore
            from .sly_rig_studio_binding import resolve_rig_studio

            self.rig_studio_store = StudioStore(
                inventory=self.inventory_store
            )

            if setup is not None:

                self.associated_studio = resolve_rig_studio(
                    setup,
                    self.rig_studio_store,
                )

                if self.associated_studio is not None:

                    self.studio_initialization_message = (
                        "Studio: "
                        + self.associated_studio["name"]
                        + " - Revision "
                        + str(self.associated_studio["revision"])
                    )

            if setup is None:

                from PySide6.QtCore import QSettings

                from .sly_studio_store import StudioStore
                from .sly_default_studio import DefaultStudioManager
                from .sly_studio import initialize_rig_chain
                from .sly_native_audio_bridge import (
                    extract_remembered_environment,
                )

                import json

                try:

                    settings = QSettings(
                        "DLC86", "ParaNAM Trainer"
                    )

                    studio_store = StudioStore(
                        inventory=self.inventory_store
                    )

                    manager = DefaultStudioManager(
                        settings, studio_store
                    )

                    default_studio = manager.resolve()

                    if default_studio is not None:

                        remembered_setup = json.loads(
                            settings.value(
                                "last_audio_setup", "{}"
                            ) or "{}"
                        )

                        remembered_routes = json.loads(
                            settings.value(
                                "audio_device_routes", "{}"
                            ) or "{}"
                        )

                        environment = extract_remembered_environment(
                            remembered_setup,
                            remembered_routes,
                        )

                        structured = initialize_rig_chain(
                            default_studio,
                            environment,
                            self.target_device,
                            self.inventory_store,
                        )
                        self.associated_studio = default_studio

                        self.studio_initialization_message = (
                            "Studio: "
                            + default_studio["name"]
                            + " — audio connections restored"
                        )

                    else:

                        self.studio_initialization_message = (
                            "No default studio configured. "
                            "Select your audio connections manually."
                        )

                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                ) as exc:

                    structured = None

                    self.studio_initialization_message = (
                        "Default studio requires review: "
                        + str(exc)
                    )

            self.visual_builder = SignalChainWidget(
                self.inventory_store,
                self.target_device,
                self,
                chain=structured,
            )

            self.visual_builder.set_embedded(True)

            if self.studio_initialization_message:

                self.visual_builder.heading_guidance.setText(
                    self.studio_initialization_message
                )


            target_controls = QWidget()

            controls_layout = QVBoxLayout(target_controls)
            controls_layout.setContentsMargins(0, 0, 0, 0)
            controls_layout.setSpacing(6)

            operating_label = QLabel("Operating mode")
            operating_label.setObjectName("rigMuted")

            controls_layout.addWidget(operating_label)

            self.mode.setParent(target_controls)

            controls_layout.addWidget(self.mode)


            from .sly_visual_wiring import VisualWiringWidget

            wiring_title = QLabel("Visual wiring")
            wiring_title.setObjectName("rigMuted")

            layout.addWidget(wiring_title)

            self.rig_wiring = VisualWiringWidget(self)
            self.rig_wiring.setMinimumHeight(340)

            layout.addWidget(self.rig_wiring)

            from .sly_equipment_inspector import EquipmentInspector

            self.equipment_inspector = EquipmentInspector(
                self.visual_builder,
                self,
                target_controls=target_controls,
            )

            layout.addWidget(
                self.equipment_inspector
            )

            self.rig_wiring.equipment_selected.connect(
                self.equipment_inspector.select_equipment
            )

            self.rig_wiring.setMinimumHeight(420)


            def refresh_wiring(chain=None):

                if chain is None:

                    chain = self.visual_builder.configuration()

                self.rig_wiring.rig_diagram(
                    chain,
                    self.inventory_store,
                    studio=self.associated_studio,
                )

            self.visual_builder.changed.connect(
                refresh_wiring
            )

            def configure_connector(identity, direction):

                from PySide6.QtGui import QCursor
                from PySide6.QtWidgets import QMenu
                from .sly_signal_chain import resolve_chain

                if direction not in ("input", "output"):
                    return

                try:

                    entries = resolve_chain(
                        self.visual_builder.configuration(),
                        self.inventory_store,
                    )

                except (
                    OSError, ValueError, KeyError, TypeError
                ) as error:

                    warning(
                        self,
                        "Equipment unavailable",
                        str(error),
                    )

                    return

                entry = next(
                    (
                        item for item in entries
                        if item["stage"]["stage_id"] == identity
                    ),
                    None,
                )

                if entry is None:
                    return

                stage = entry["stage"]
                device = entry["device"]

                field = direction + "_port_id"

                current = stage.get(field)

                menu = QMenu(self)

                menu.setStyleSheet("""
                    QMenu {
                        background: #1C2026;
                        color: #F0F2F5;
                        border: 1px solid #30353D;
                        border-radius: 8px;
                        padding: 6px;
                        font-size: 13px;
                    }

                    QMenu::item {
                        padding: 9px 18px;
                        border-radius: 5px;
                    }

                    QMenu::item:selected {
                        background: #293329;
                        color: #BBD972;
                    }

                    QMenu::item:disabled {
                        color: #939BA7;
                    }

                    QMenu::separator {
                        height: 1px;
                        background: #30353D;
                        margin: 5px 8px;
                    }
                """)

                heading = menu.addAction(
                    device["manufacturer"]
                    + " "
                    + device["model"]
                    + " - "
                    + direction.upper()
                )

                heading.setEnabled(False)

                menu.addSeparator()

                actions = {}

                for port in device["ports"]:

                    if port["direction"] not in (
                        direction, "bidirectional"
                    ):
                        continue

                    label = " | ".join(
                        value for value in (
                            port["name"],
                            port["signal_type"],
                            port.get("connector", ""),
                        )
                        if value
                    )

                    action = menu.addAction(label)

                    action.setCheckable(True)

                    action.setChecked(
                        port["port_id"] == current
                    )

                    actions[action] = port["port_id"]

                menu.addSeparator()

                empty = menu.addAction("Not documented")
                empty.setCheckable(True)
                empty.setChecked(current is None)

                actions[empty] = None

                selected = menu.exec(QCursor.pos())

                if selected is not None and selected in actions:

                    value = actions[selected]

                    if value != current:

                        self.visual_builder.update_port(
                            identity,
                            field,
                            value,
                        )

                menu.deleteLater()

            self.rig_wiring.connector_selected.connect(
                configure_connector
            )

            self.rig_wiring.insertion_requested.connect(
                self.visual_builder.insert_equipment
            )

            self.rig_wiring.removal_requested.connect(
                self.visual_builder.remove_stage
            )

            refresh_wiring()

            target_stage = next(
                (
                    stage
                    for stage in
                    self.visual_builder.configuration()["stages"]
                    if stage["role"] == "target"
                ),
                None,
            )

            if target_stage is not None:

                self.rig_wiring.select_equipment(
                    target_stage["stage_id"]
                )


            self.wiring_details_toggle = QPushButton(
                "Detailed wiring configuration    +"
            )

            self.wiring_details_toggle.setCheckable(True)
            self.wiring_details_toggle.setChecked(False)
            self.wiring_details_toggle.setMinimumHeight(36)
            self.wiring_details_toggle.setStyleSheet("""
    QPushButton {
        background: #1C2026;
        color: #F0F2F5;
        border: 1px solid #30353D;
        border-radius: 8px;
        padding: 9px 14px;
        text-align: left;
        font-size: 12px;
        font-weight: 500;
    }

    QPushButton:hover {
        background: #232830;
        border-color: #839C53;
    }

    QPushButton:checked {
        background: #293329;
        color: #BBD972;
        border-color: #839C53;
    }
""")

            layout.addWidget(self.wiring_details_toggle)
            layout.addWidget(self.visual_builder)

            self.visual_builder.hide()

            def toggle_wiring_details(expanded):

                self.visual_builder.setVisible(expanded)

                self.wiring_details_toggle.setText(
                    "Detailed wiring configuration    "
                    + ("-" if expanded else "+")
                )

            self.wiring_details_toggle.toggled.connect(
                toggle_wiring_details
            )

        else:

            for stage in initial_chain:

                self.add_stage(stage)

        conditions = QLabel(
            "03 — CAPTURE CONDITIONS"
        )

        conditions.setObjectName("rigPanelTitle")
        layout.addWidget(conditions)

        conditions_help = QLabel(
            "Enter your actual recording settings. "
            "Leave unknown values empty."
        )

        conditions_help.setObjectName("rigMuted")
        conditions_help.setWordWrap(True)

        layout.addWidget(conditions_help)

        self.advanced_toggle = QPushButton(
            "Calibration & advanced settings    ▾"
        )

        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.setObjectName("rigSubtle")

        basic_panel, basic_layout = self.panel()

        self.acquisition_toggle = QPushButton(
            "Acquisition settings    +"
        )

        self.acquisition_toggle.setCheckable(True)
        self.acquisition_toggle.setChecked(False)
        self.acquisition_toggle.setMinimumHeight(36)
        self.acquisition_toggle.setStyleSheet("""
    QPushButton {
        background: #1C2026;
        color: #F0F2F5;
        border: 1px solid #30353D;
        border-radius: 8px;
        padding: 9px 14px;
        text-align: left;
        font-size: 12px;
        font-weight: 500;
    }

    QPushButton:hover {
        background: #232830;
        border-color: #839C53;
    }

    QPushButton:checked {
        background: #293329;
        color: #BBD972;
        border-color: #839C53;
    }
""")

        layout.addWidget(self.acquisition_toggle)
        layout.addWidget(basic_panel)
        layout.addWidget(self.advanced_toggle)

        self.advanced_panel, advanced = self.panel()

        calibration = (
            setup["calibration"] if setup else {}
        )

        for key, label in CALIBRATION_LABELS.items():

            target_layout = (
                basic_layout
                if key in (
                    "sample_rate",
                    "capture_level_dbfs",
                )
                else advanced
            )

            target_layout.addWidget(QLabel(label))

            value = calibration.get(key)

            field = QLineEdit(
                "" if value is None else str(value)
            )

            field.setPlaceholderText("Not documented")

            target_layout.addWidget(field)

            self.calibration_fields[key] = field

        notice = QLabel(
            "Leave unknown values empty. "
            "Never estimate calibration data."
        )

        notice.setWordWrap(True)
        notice.setObjectName("rigMuted")

        advanced.addWidget(notice)

        layout.addWidget(self.advanced_panel)

        conditions.hide()
        conditions_help.hide()
        basic_panel.hide()
        self.advanced_toggle.hide()
        self.advanced_panel.hide()

        def toggle_acquisition(expanded):

            conditions.setVisible(expanded)
            conditions_help.setVisible(expanded)
            basic_panel.setVisible(expanded)

            self.advanced_toggle.setVisible(expanded)

            self.advanced_panel.setVisible(
                expanded
                and self.advanced_toggle.isChecked()
            )

            self.acquisition_toggle.setText(
                "Acquisition settings    "
                + ("-" if expanded else "+")
            )

        self.acquisition_toggle.toggled.connect(
            toggle_acquisition
        )
        self.advanced_panel.hide()

        self.advanced_toggle.toggled.connect(
            self.toggle_advanced
        )

        layout.addStretch(1)

        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        footer = QHBoxLayout()

        status = QLabel("Reusable capture setup")
        status.setObjectName("rigMuted")
        status.setWordWrap(True)

        footer.addWidget(status, 1)

        cancel = QPushButton("Cancel")
        cancel.setObjectName("rigSecondary")
        cancel.setMinimumHeight(40)
        cancel.clicked.connect(self.reject)

        footer.addWidget(cancel)

        self.save_button = QPushButton("Save rig")
        self.save_button.setObjectName("rigPrimary")
        self.save_button.setMinimumHeight(40)

        self.save_button.clicked.connect(
            self.save_setup
        )

        footer.addWidget(self.save_button)
        root.addLayout(footer)

        self.setStyleSheet("""
            QDialog {
                background: #101216;
            }

            QLabel {
                color: #F0F2F5;
                background: transparent;
                font-size: 13px;
                font-weight: 400;
            }

            QLabel#rigTitle {
                font-size: 26px;
                font-weight: 600;
            }

            QLabel#rigBreadcrumb {
                color: #BBD972;
                font-size: 11px;
                font-weight: 500;
            }

            QLabel#rigMuted {
                color: #939BA7;
                font-size: 12px;
            }

            QLabel#rigPanelTitle {
                color: #939BA7;
                font-size: 12px;
                font-weight: 500;
            }

            QFrame#rigPanel {
                background: #1C2026;
                border: 1px solid #30353D;
                border-radius: 12px;
            }

            QLineEdit {
                background: #15181E;
                border: 1px solid #30353D;
                border-radius: 8px;
                padding: 9px 12px;
                color: #F0F2F5;
                font-weight: 400;
                font-size: 13px;
            }

            QLineEdit:focus {
                border-color: #839C53;
            }

            QPushButton#rigSubtle {
                color: #F0F2F5;
                background: #1C2026;
                border: 1px solid #30353D;
                border-radius: 8px;
                text-align: left;
                padding: 10px 14px;
                font-weight: 400;
            }

            QPushButton#rigSubtle:hover {
                color: #BBD972;
            }

            QPushButton#rigStageAction {
                background: #30353D;
                border: none;
                border-radius: 6px;
                color: #939BA7;
                padding: 6px;
            }

            QPushButton#rigSecondary {
                background: #252B33;
                color: #F0F2F5;
                border: 1px solid #30353D;
                border-radius: 8px;
                padding: 10px 20px;
                font-weight: 500;
            }

            QPushButton#rigSecondary:hover {
                border-color: #839C53;
            }

            QPushButton#rigPrimary {
                background: #BBD972;
                color: #101216;
                border: none;
                border-radius: 8px;
                padding: 11px 20px;
                font-weight: 500;
            }

            QPushButton#rigPrimary:hover {
                background: #CBE68F;
            }
        """)

    def panel(self):

        panel = QFrame()
        panel.setObjectName("rigPanel")

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)

        return panel, layout

    def toggle_advanced(self, expanded):

        self.advanced_panel.setVisible(expanded)

        self.advanced_toggle.setText(
            "Audio settings & calibration    "
            + ("▴" if expanded else "▾")
        )

    def add_stage(self, value=""):

        row = QWidget()
        layout = QHBoxLayout(row)

        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        field = QLineEdit(value)
        field.setPlaceholderText(
            "Device or signal chain stage"
        )

        layout.addWidget(field, 1)

        for text, action in (
            ("↑", lambda: self.move_stage(row, -1)),
            ("↓", lambda: self.move_stage(row, 1)),
            ("×", lambda: self.remove_stage(row)),
        ):

            button = QPushButton(text)
            button.setObjectName("rigStageAction")
            button.setFixedWidth(30)

            button.clicked.connect(
                lambda checked=False, a=action: a()
            )

            layout.addWidget(button)

        self.chain_fields.append((row, field))
        self.chain_rows.addWidget(row)

    def move_stage(self, row, direction):

        index = next(
            i for i, item in enumerate(self.chain_fields)
            if item[0] is row
        )

        target = index + direction

        if not 0 <= target < len(self.chain_fields):
            return

        self.chain_fields[index], self.chain_fields[target] = (
            self.chain_fields[target],
            self.chain_fields[index],
        )

        self.chain_rows.removeWidget(row)
        self.chain_rows.insertWidget(target, row)

    def remove_stage(self, row):

        self.chain_fields = [
            item for item in self.chain_fields
            if item[0] is not row
        ]

        self.chain_rows.removeWidget(row)
        row.hide()
        row.deleteLater()

    def calibration(self):

        result = deepcopy(
            self.original["calibration"]
            if self.original else {}
        )

        for key, field in self.calibration_fields.items():

            text = field.text().strip()

            if not text:
                result[key] = None
                continue

            if key == "alignment_reference":
                result[key] = text
                continue

            try:
                value = float(text.replace(",", "."))
            except ValueError:
                raise ValueError(
                    f"Invalid value: {CALIBRATION_LABELS[key]}"
                )

            if not isfinite(value):
                raise ValueError(
                    f"Non-finite calibration: {key}"
                )

            if key == "sample_rate" and value <= 0:
                raise ValueError("Sample rate must be positive")

            if key == "capture_level_dbfs" and value > 0:
                raise ValueError(
                    "Capture level cannot exceed 0 dBFS"
                )

            if key == "alignment_lead_samples" and (
                value < 0 or not value.is_integer()
            ):
                raise ValueError(
                    "Alignment lead must be a non-negative integer"
                )

            result[key] = value

        return result

    def save_setup(self):

        print("[SLY SAVE] Button triggered", flush=True)

        try:

            print(
                "[SLY SAVE] Mode:",
                repr(self.mode.text()),
                flush=True,
            )

            if isinstance(
                self.mode,
                CompactOperatingModeSelector,
             ) and self.mode.text() not in {
                mode["id"] for mode in self.mode.modes
            }:

                raise ValueError(
                    "Select the active sound mode "
                    "on your equipment."
                )

            if self.visual_builder is not None:

                chain = [
                    item["equipment"]
                    for item in self.visual_builder.memo()
                ]

            else:

                chain = [
                    field.text().strip()
                    for _, field in self.chain_fields
                ]

            if any(not stage for stage in chain):
                raise ValueError(
                    "Complete or remove empty signal chain stages."
                )

            calibration = self.calibration()

            if self.original:

                device = deepcopy(self.original["device"])

                device.update({
                    "serial": self.serial.text().strip(),
                    "mode": self.mode.text().strip(),
                })

                changes = {
                    "name": self.name.text().strip(),
                    "device": device,
                    "signal_chain": chain,
                    "calibration": calibration,
                }

                if (
                    self.visual_builder is not None
                    and self.associated_studio is not None
                ):
                    from .sly_rig_studio_binding import studio_reference

                    changes["studio_ref"] = studio_reference(
                        self.associated_studio
                    )

                if self.visual_builder is not None:

                    changes["structured_signal_chain"] = (
                        self.visual_builder.configuration()
                    )

                if all(

                    self.original.get(key) == value
                    for key, value in changes.items()
                ):

                    self.setup = deepcopy(self.original)

                else:

                    self.setup = revise_setup(
                        self.original,
                        **changes,
                    )

            else:

                self.setup = create_setup(
                    self.name.text(),
                    self.profile,
                    serial=self.serial.text(),
                    mode=self.mode.text(),
                    signal_chain=chain,
                    calibration=calibration,
                )

            if self.visual_builder is not None:

                self.setup = attach_signal_chain(
                    self.setup,
                    self.visual_builder.configuration(),
                    self.inventory_store,
                )

                if self.associated_studio is not None:

                    from .sly_rig_studio_binding import attach_rig_studio

                    self.setup = attach_rig_studio(
                        self.setup,
                        self.associated_studio,
                        self.rig_studio_store,
                    )

            print(
                "[SLY SAVE] Rig validated",
                flush=True,
            )

            self.accept()

        except (
            OSError, ValueError, TypeError, KeyError
        ) as error:

            import traceback

            print(
                "[SLY SAVE] Validation failed:",
                repr(error),
                flush=True,
            )

            traceback.print_exc()

            self.setup = None

            warning(
                self,
                "Review your rig",
                str(error),
            )
