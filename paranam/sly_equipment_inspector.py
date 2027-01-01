"""Contextual equipment inspector for Visual Wiring."""

from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
)

from .sly_signal_chain import resolve_chain


class EquipmentInspector(QFrame):

    def __init__(
        self,
        builder,
        parent=None,
        *,
        target_controls=None,
    ):

        super().__init__(parent)

        self.builder = builder
        self.target_controls = target_controls
        self.selected_identity = None

        self.setObjectName("equipmentInspector")

        self.setStyleSheet("""
            QFrame#equipmentInspector {
                background: #1C2026;
                border: 1px solid #30353D;
                border-radius: 12px;
            }

            
            QComboBox {
                color: #F0F2F5;
                background: #15181E;
                border: 1px solid #30353D;
                border-radius: 8px;
                padding: 8px 12px;
                min-height: 20px;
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

            QLabel#chainAccent {
                color: #BBD972;
                font-size: 12px;
            }

            QLabel#inspectorTitle {
                color: #F0F2F5;
                font-size: 15px;
                font-weight: 600;
            }

            QLabel#inspectorMuted {
                color: #939BA7;
                font-size: 12px;
            }

            QLabel#inspectorAccent {
                color: #BBD972;
                font-size: 12px;
            }
        """)

        root = QVBoxLayout(self)

        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        heading = QLabel("SELECTED EQUIPMENT")
        heading.setObjectName("inspectorAccent")

        root.addWidget(heading)

        self.title = QLabel("Select an equipment")
        self.title.setObjectName("inspectorTitle")
        self.title.setWordWrap(True)

        root.addWidget(self.title)

        self.subtitle = QLabel(
            "Click an equipment in the wiring diagram."
        )

        self.subtitle.setObjectName("inspectorMuted")
        self.subtitle.setWordWrap(True)

        root.addWidget(self.subtitle)

        self.content = QWidget()

        self.fields = QVBoxLayout(self.content)
        self.fields.setContentsMargins(0, 0, 0, 0)
        self.fields.setSpacing(8)

        root.addWidget(self.content)

        self.mode_container = QWidget()

        mode_layout = QVBoxLayout(self.mode_container)
        mode_layout.setContentsMargins(0, 0, 0, 0)

        if self.target_controls is not None:

            self.target_controls.setParent(
                self.mode_container
            )

            mode_layout.addWidget(
                self.target_controls
            )

        root.addWidget(self.mode_container)

        self.mode_container.hide()

        self.builder.changed.connect(
            self.refresh
        )

    def clear_fields(self):

        while self.fields.count():

            item = self.fields.takeAt(0)
            widget = item.widget()

            if widget is not None:

                widget.hide()
                widget.deleteLater()

    def select_equipment(self, identity):

        self.selected_identity = identity

        self.refresh()

    def refresh(self, *_):

        self.clear_fields()

        self.mode_container.hide()

        if self.selected_identity is None:

            return

        try:

            entries = resolve_chain(
                self.builder.configuration(),
                self.builder.store,
            )

        except (
            OSError, ValueError, KeyError, TypeError
        ) as error:

            self.title.setText(
                "Equipment unavailable"
            )

            self.subtitle.setText(str(error))
            return

        item = next(
            (
                entry for entry in entries
                if entry["stage"]["stage_id"]
                == self.selected_identity
            ),
            None,
        )

        if item is None:

            self.selected_identity = None

            self.title.setText(
                "Select an equipment"
            )

            self.subtitle.setText(
                "Click an equipment in the wiring diagram."
            )

            return

        stage = item["stage"]
        device = item["device"]

        self.title.setText(
            device["manufacturer"]
            + " "
            + device["model"]
        )

        role = stage["role"]

        details = [
            "Capture target"
            if role == "target"
            else device["category"].replace("_", " ")
        ]

        if device.get("firmware"):

            details.append(
                "Firmware " + device["firmware"]
            )

        if device.get("serial"):

            details.append(
                "S/N " + device["serial"]
            )

        self.subtitle.setText(" - ".join(details))

        if role != "source":

            self.fields.addWidget(
                self.builder.port_selector(
                    stage, device, "input"
                )
            )

        if role != "recording":

            self.fields.addWidget(
                self.builder.port_selector(
                    stage, device, "output"
                )
            )

        self.mode_container.setVisible(
            role == "target"
            and self.target_controls is not None
        )
