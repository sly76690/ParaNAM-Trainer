"""SLY User First — visual physical signal chain builder."""

from copy import deepcopy

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor, QPainter
from .sly_design import navigation_icon
from PySide6.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton,
    QComboBox, QVBoxLayout, QHBoxLayout,
    QDialog, QScrollArea,
)

from .sly_hardware_inventory import device_label
from .sly_hardware_inventory_ui import category_label
from .sly_signal_chain import (
    create_chain,
    create_stage,
    validate_chain,
    resolve_chain,
    wiring_memo,
)
from .sly_signal_compatibility import assess_chain
from .sly_dialogs import warning


ROLE_LABELS = {
    "source": "Signal source",
    "intermediate": "Signal processing",
    "target": "Capture target",
    "recording": "Recording input",
}

STATUS_COLORS = {
    "compatible": "#939BA7",
    "requires_review": "#D8BC83",
    "incompatible": "#F09B9B",
}


def equipment_pixmap(index=1, size=28):

    """Render an existing navigation icon in SLY accent green."""

    pixmap = navigation_icon(index).pixmap(
        QSize(size, size)
    )

    painter = QPainter(pixmap)

    painter.setCompositionMode(
        QPainter.CompositionMode.CompositionMode_SourceIn
    )

    painter.fillRect(
        pixmap.rect(),
        QColor("#BBD972"),
    )

    painter.end()

    return pixmap


class EquipmentPickerDialog(QDialog):

    def __init__(
        self, store, parent=None, *, category=None
    ):

        super().__init__(parent)

        self.store = store
        self.category = category
        self.device = None
        self.devices = []

        self.setWindowTitle("Select equipment")
        self.resize(540, 300)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        title = QLabel("Select equipment")
        title.setObjectName("chainTitle")
        root.addWidget(title)

        subtitle = QLabel(
            "Choose a physical device from My Equipment."
        )
        subtitle.setWordWrap(True)
        subtitle.setObjectName("chainMuted")
        root.addWidget(subtitle)

        self.selector = QComboBox()
        root.addWidget(self.selector)

        add = QPushButton("+ Add new equipment")
        add.clicked.connect(self.add_equipment)
        root.addWidget(add)

        root.addStretch(1)

        footer = QHBoxLayout()
        footer.addStretch(1)

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)

        self.accept_button = QPushButton("Select equipment")
        self.accept_button.setObjectName("chainPrimary")
        self.accept_button.clicked.connect(self.select_device)
        footer.addWidget(self.accept_button)

        root.addLayout(footer)

        self.selector.currentIndexChanged.connect(
            self.update_validation
        )

        self.reload()

    def reload(self):

        self.selector.clear()
        self.selector.addItem("Select a device", None)

        try:

            devices, errors = self.store.list_devices()

            self.devices = [
                device for device in devices
                if self.category is None
                or device["category"] == self.category
            ]

            if errors:
                warning(
                    self,
                    "Equipment inventory",
                    f"{len(errors)} records require review.",
                )

            for device in sorted(
                self.devices,
                key=lambda item: device_label(item).casefold(),
            ):

                self.selector.addItem(
                    device_label(device)
                    + " · "
                    + category_label(device["category"]),
                    device["device_id"],
                )

        except (OSError, ValueError, KeyError, TypeError) as error:

            warning(
                self,
                "Equipment unavailable",
                str(error),
            )

        self.update_validation()

    def update_validation(self, *_):

        self.accept_button.setEnabled(
            self.selector.currentData() is not None
        )

    def add_equipment(self):

        from .sly_equipment_editor import EquipmentEditorDialog

        dialog = EquipmentEditorDialog(self)

        if not dialog.exec():
            return

        try:

            self.store.register(dialog.device)

        except (OSError, ValueError, KeyError, TypeError) as error:

            warning(
                self,
                "Equipment could not be saved",
                str(error),
            )
            return

        self.reload()

        index = self.selector.findData(
            dialog.device["device_id"]
        )

        if index >= 0:
            self.selector.setCurrentIndex(index)

    def select_device(self):

        identity = self.selector.currentData()

        self.device = next(
            (
                deepcopy(device)
                for device in self.devices
                if device["device_id"] == identity
            ),
            None,
        )

        if self.device is not None:
            self.accept()


class SignalChainWidget(QWidget):

    changed = Signal(object)

    def __init__(
        self, store, target, parent=None, *, chain=None
    ):

        super().__init__(parent)

        self.store = store
        self.target = deepcopy(target)
        self.target_controls = None

        self.chain = deepcopy(chain) if chain is not None else (
            create_chain([
                create_stage(target, "target")
            ])
        )

        validate_chain(self.chain)

        self.setObjectName("chainRoot")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        heading = QHBoxLayout()

        title = QLabel("Build your signal chain")
        self.heading_title = title
        title.setObjectName("chainTitle")
        heading.addWidget(title, 1)

        self.count = QLabel()
        self.count.setObjectName("chainMuted")
        heading.addWidget(self.count)

        root.addLayout(heading)

        guidance = QLabel(
            "Select your equipment and its physical ports. "
            "Follow the signal from output to recording input."
        )
        guidance.setObjectName("chainMuted")
        self.heading_guidance = guidance
        guidance.setWordWrap(True)
        root.addWidget(guidance)

        self.source_button = QPushButton(
            "+ Select signal source"
        )
        self.source_button.clicked.connect(
            self.select_source
        )
        self.source_button.hide()

        self.cards = QVBoxLayout()
        self.cards.setSpacing(8)
        root.addLayout(self.cards)

        self.recording_button = QPushButton(
            "+ Select recording input"
        )
        self.recording_button.clicked.connect(
            self.select_recording
        )
        self.recording_button.hide()

        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setObjectName("chainMuted")
        root.addWidget(self.summary)

        self.setStyleSheet("""
            QWidget#chainRoot {
                background: #101216;
            }

            QLabel {
                color: #F0F2F5;
                background: transparent;
                font-size: 13px;
            }

            QLabel#chainTitle {
                font-size: 20px;
                font-weight: 500;
            }

            QLabel#chainMuted {
                color: #939BA7;
                font-size: 12px;
            }

            QLabel#chainAccent {
                color: #939BA7;
                font-size: 11px;
                font-weight: 500;
            }

            QLabel#chainDeviceName {
                color: #F0F2F5;
                font-size: 15px;
                font-weight: 500;
            }

            QFrame#chainCard {
                background: #1C2026;
                border: 1px solid #30353D;
                border-radius: 12px;
            }

            QFrame#chainTarget {
                background: #1C2026;
                border: 1px solid #BBD972;
                border-radius: 12px;
            }

            QComboBox {
                color: #F0F2F5;
                background: #15181E;
                border: 1px solid #30353D;
                border-radius: 7px;
                padding: 8px 10px;
            }

            QComboBox QAbstractItemView {
                color: #F0F2F5;
                background: #1C2026;
                selection-background-color: #293329;
                selection-color: #BBD972;
            }

            QPushButton {
                color: #F0F2F5;
                background: #252B33;
                border: 1px solid #30353D;
                border-radius: 7px;
                padding: 7px 12px;
            }

            QPushButton:hover {
                border-color: #839C53;
            }

            QPushButton#chainPrimary {
                background: #BBD972;
                color: #101216;
                font-weight: 500;
            }

            QPushButton:disabled {
                color: #687560;
            }
        """)

        self.render()

    def set_embedded(self, embedded=True):

        self.heading_title.setVisible(not embedded)
        self.heading_guidance.setVisible(not embedded)

    def set_target_controls(self, controls):

        self.target_controls = controls
        controls.setParent(self)
        self.render()

    def clear_cards(self):

        if self.target_controls is not None:

            self.target_controls.hide()
            self.target_controls.setParent(self)


        while self.cards.count():

            item = self.cards.takeAt(0)
            widget = item.widget()

            if widget is not None:
                widget.hide()
                widget.deleteLater()

    def configuration(self):

        return deepcopy(validate_chain(self.chain))

    def memo(self):

        return wiring_memo(self.chain, self.store)

    def assessment(self):

        return assess_chain(self.chain, self.store)

    def apply_stages(self, stages):

        candidate = deepcopy(self.chain)
        candidate["stages"] = deepcopy(stages)

        try:

            validate_chain(candidate)
            resolve_chain(candidate, self.store)

        except (OSError, ValueError, KeyError, TypeError) as error:

            warning(
                self,
                "Review signal chain",
                str(error),
            )

            return False

        self.chain = candidate
        self.render()
        self.changed.emit(self.configuration())

        return True

    def choose_equipment(self, category=None):

        dialog = EquipmentPickerDialog(
            self.store,
            self,
            category=category,
        )

        dialog.setStyleSheet(self.styleSheet())

        if dialog.exec():
            return dialog.device

        return None

    def pinned_device(self, device):

        for stage in self.chain["stages"]:

            reference = stage["device_ref"]

            if reference["device_id"] == device["device_id"]:

                return self.store.load(
                    reference["device_id"],
                    reference["revision"],
                )

        return device

    def select_source(self):

        device = self.choose_equipment()

        if device is None:
            return

        device = self.pinned_device(device)

        stages = [
            stage for stage in self.chain["stages"]
            if stage["role"] != "source"
        ]

        stages.insert(
            0, create_stage(device, "source")
        )

        self.apply_stages(stages)

    def select_recording(self):

        device = self.choose_equipment()

        if device is None:
            return

        device = self.pinned_device(device)

        stages = [
            stage for stage in self.chain["stages"]
            if stage["role"] != "recording"
        ]

        stages.append(
            create_stage(device, "recording")
        )

        self.apply_stages(stages)

    def insert_equipment(self, index):

        device = self.choose_equipment()

        if device is None:
            return

        device = self.pinned_device(device)

        stages = deepcopy(self.chain["stages"])

        stages.insert(
            index,
            create_stage(device, "intermediate"),
        )

        self.apply_stages(stages)

    def remove_stage(self, identity):

        stages = [
            stage for stage in self.chain["stages"]
            if stage["stage_id"] != identity
            or stage["role"] == "target"
        ]

        self.apply_stages(stages)

    def move_stage(self, identity, direction):

        stages = deepcopy(self.chain["stages"])

        index = next(
            i for i, stage in enumerate(stages)
            if stage["stage_id"] == identity
        )

        target = index + direction

        if not 0 <= target < len(stages):
            return

        if stages[index]["role"] != "intermediate":
            return

        if stages[target]["role"] in (
            "source", "recording"
        ):
            return

        stages[index], stages[target] = (
            stages[target], stages[index]
        )

        self.apply_stages(stages)

    def update_port(self, identity, field, value):

        stages = deepcopy(self.chain["stages"])

        for stage in stages:

            if stage["stage_id"] == identity:
                stage[field] = value
                break

        self.apply_stages(stages)

    def port_selector(
        self, stage, device, direction
    ):

        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        label = QLabel(
            "Input" if direction == "input" else "Output"
        )
        label.setObjectName("chainAccent")
        label.setFixedWidth(58)
        layout.addWidget(label)

        selector = QComboBox()
        selector.addItem("Select physical port", None)

        for port in device["ports"]:

            if port["direction"] in (
                direction, "bidirectional"
            ):

                selector.addItem(
                    port["name"]
                    + " · "
                    + port["signal_type"].replace("_", " "),
                    port["port_id"],
                )

        field = direction + "_port_id"

        index = selector.findData(stage.get(field))
        selector.setCurrentIndex(max(0, index))

        selector.currentIndexChanged.connect(
            lambda _, s=stage["stage_id"],
            f=field, combo=selector:
            self.update_port(s, f, combo.currentData())
        )

        layout.addWidget(selector, 1)

        return row

    def endpoint_placeholder(self, role):

        card = QFrame()
        card.setObjectName("chainCard")

        root = QVBoxLayout(card)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        heading = QHBoxLayout()
        heading.setSpacing(12)

        emblem = QLabel()
        emblem.setPixmap(equipment_pixmap(1))
        emblem.setFixedSize(44, 44)
        emblem.setAlignment(Qt.AlignmentFlag.AlignCenter)
        emblem.setStyleSheet(
            "background: #293329;"
            "border-radius: 9px;"
        )

        heading.addWidget(emblem)

        description = QVBoxLayout()
        description.setSpacing(4)

        is_source = role == "source"

        title = QLabel(
            "1. Send the signal"
            if is_source
            else "3. Record the signal"
        )

        title.setObjectName("chainDeviceName")
        description.addWidget(title)

        subtitle = QLabel(
            "Which device sends the signal?"
            if is_source
            else "Where does the signal return?"
        )

        subtitle.setObjectName("chainMuted")
        subtitle.setWordWrap(True)
        description.addWidget(subtitle)

        heading.addLayout(description, 1)
        root.addLayout(heading)

        button = QPushButton(
            "Select output device"
            if is_source
            else "Select recording device"
        )

        button.clicked.connect(
            self.select_source
            if is_source
            else self.select_recording
        )

        root.addWidget(button)

        return card

    def stage_card(self, item):

        stage = item["stage"]
        device = item["device"]
        role = stage["role"]

        card = QFrame()

        card.setObjectName(
            "chainTarget" if role == "target"
            else "chainCard"
        )

        root = QVBoxLayout(card)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        heading = QHBoxLayout()

        marker = QLabel()

        marker.setPixmap(
            equipment_pixmap(1)
        )

        marker.setToolTip(
            ROLE_LABELS[role]
        )

        marker.setFixedSize(44, 44)

        marker.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        marker.setStyleSheet(
            "background: #293329;"
            "color: #BBD972;"
            "border-radius: 8px;"
            "font-weight: 500;"
        )

        heading.addWidget(marker)

        description = QVBoxLayout()

        name = QLabel(device_label(device))
        name.setObjectName("chainDeviceName")
        name.setWordWrap(True)
        description.addWidget(name)

        subtitle = QLabel({
            "source": "1. Send the signal",
            "target": "2. Capture your equipment",
            "recording": "3. Record the signal",
            "intermediate": category_label(device["category"]),
        }[role])

        subtitle.setObjectName("chainMuted")
        subtitle.setWordWrap(True)
        description.addWidget(subtitle)

        heading.addLayout(description, 1)

        identity = stage["stage_id"]

        if role == "intermediate":

            for symbol, direction in (
                ("↑", -1), ("↓", 1)
            ):

                button = QPushButton(symbol)
                button.clicked.connect(
                    lambda checked=False,
                    s=identity, d=direction:
                    self.move_stage(s, d)
                )
                heading.addWidget(button)

        if role != "target":

            remove = QPushButton("×")
            remove.clicked.connect(
                lambda checked=False, s=identity:
                self.remove_stage(s)
            )
            heading.addWidget(remove)

        root.addLayout(heading)

        if role == "target":

            identity = " · ".join(
                value for value in (
                    device.get("firmware", ""),
                    device.get("serial", ""),
                )
                if value
            )

            if identity:

                details = QLabel(identity)
                details.setObjectName("chainMuted")
                root.addWidget(details)

            if self.target_controls is not None:

                root.addWidget(self.target_controls)
                self.target_controls.show()

        if role != "source":

            root.addWidget(
                self.port_selector(stage, device, "input")
            )

        if role != "recording":

            root.addWidget(
                self.port_selector(stage, device, "output")
            )

        if role == "target" and device["profile_ref"]:

            profile = QLabel(
                "Linked hardware profile · Revision "
                + str(device["profile_ref"]["revision"])
            )

            profile.setObjectName("chainAccent")
            root.addWidget(profile)

        return card

    def connection_row(self, index, result=None):

        widget = QWidget()

        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 2, 0, 2)

        layout.addStretch(1)

        status = (
            result["status"] if result else "requires_review"
        )

        color = STATUS_COLORS[status]

        arrow = QLabel("↓")
        arrow.setStyleSheet(
            f"color: {color}; font-size: 20px;"
        )

        layout.addWidget(arrow)

        if result:

            labels = {
                "compatible": "Nominal match",
                "requires_review": "Requires review",
                "incompatible": "Incompatible",
            }

            label = QLabel(labels[status])
            label.setStyleSheet(
                f"color: {color}; font-size: 11px;"
            )

            label.setToolTip(result["message"])

            layout.addWidget(label)

        add = QPushButton("+ Insert equipment")

        add.setToolTip(
            "Insert an intermediate device at this position"
        )

        add.clicked.connect(
            lambda checked=False, i=index:
            self.insert_equipment(i)
        )

        layout.addWidget(add)
        layout.addStretch(1)

        return widget

    def render(self):

        self.clear_cards()

        stages = self.chain["stages"]

        roles = {
            stage["role"] for stage in stages
        }

        self.source_button.setVisible(
            "source" not in roles
        )

        self.recording_button.setVisible(
            "recording" not in roles
        )

        self.count.setText(
            f"{len(stages)} stage" + ("s" if len(stages) != 1 else "")
        )

        try:

            resolved = resolve_chain(
                self.chain, self.store
            )

            report = self.assessment()

        except (OSError, ValueError, KeyError, TypeError) as error:

            self.summary.setText(
                "Signal chain unavailable: " + str(error)
            )

            return

        if "source" not in roles:

            self.cards.addWidget(
                self.endpoint_placeholder("source")
            )

            if resolved:
                self.cards.addWidget(
                    self.connection_row(0)
                )

        for index, item in enumerate(resolved):

            if index:

                self.cards.addWidget(
                    self.connection_row(
                        index,
                        report["connections"][index - 1],
                    )
                )

            self.cards.addWidget(
                self.stage_card(item)
            )

        if "recording" not in roles:

            if resolved:

                self.cards.addWidget(
                    self.connection_row(len(stages))
                )

            self.cards.addWidget(
                self.endpoint_placeholder("recording")
            )

        physical_devices = len({
            stage["device_ref"]["device_id"]
            for stage in stages
        })

        review = sum(
            item["status"] == "requires_review"
            for item in report["connections"]
        )

        incompatible = sum(
            item["status"] == "incompatible"
            for item in report["connections"]
        )

        color = STATUS_COLORS[report["status"]]

        self.summary.setStyleSheet(
            f"color: {color}; font-size: 12px;"
        )

        self.summary.setText(
            f"{physical_devices} "
            + ("device" if physical_devices == 1 else "devices")
            + " · "
            f"{len(report['connections'])} connections · "
            f"{review} to review · "
            f"{incompatible} incompatible"
            + chr(10)
            + (
                f"{len(report['documentation_gaps'])} missing configuration details."
                + chr(10)
                if report["documentation_gaps"] else ""
            )
            + "Electrical compatibility not independently verified."
        )
