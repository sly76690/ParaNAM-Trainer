"""Read-only capture provenance inspector."""

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QTreeWidget,
    QTreeWidgetItem,
    QHeaderView,
    QAbstractItemView,
)


class RigProvenanceInspector(QWidget):

    def __init__(self, parent=None):

        super().__init__(parent)

        layout = QVBoxLayout(self)

        layout.setContentsMargins(0, 0, 0, 0)

        self.summary = QLabel(
            "No provenance information imported."
        )

        self.summary.setWordWrap(True)

        layout.addWidget(self.summary)

        self.tree = QTreeWidget()

        self.tree.setColumnCount(2)

        self.tree.setHeaderLabels([
            "Provenance / Property",
            "Value",
        ])

        self.tree.header().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Interactive
        )

        self.tree.header().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )

        self.tree.header().resizeSection(0, 300)

        self.tree.setAlternatingRowColors(True)

        self.tree.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        layout.addWidget(self.tree, 1)

    def add_value(self, parent, key, value):

        if isinstance(value, dict):

            item = QTreeWidgetItem([
                str(key),
                f"{len(value)} properties",
            ])

            parent.addChild(item)

            for name, child in value.items():
                self.add_value(item, name, child)

        elif isinstance(value, list):

            item = QTreeWidgetItem([
                str(key),
                f"{len(value)} entries",
            ])

            parent.addChild(item)

            for index, child in enumerate(value):
                self.add_value(item, index + 1, child)

        else:

            text = (
                "Unknown"
                if value is None
                else str(value)
            )

            item = QTreeWidgetItem([
                str(key),
                text,
            ])

            item.setToolTip(1, text)

            parent.addChild(item)

    def set_provenance(self, calibration):

        self.tree.clear()

        provenance = calibration.get(
            "capture_provenance"
        ) or {}

        controls = calibration.get(
            "native_control_specs"
        ) or []

        audio = calibration.get(
            "native_audio_configuration"
        ) or {}

        counts = provenance.get("counts") or {}

        if provenance:

            self.summary.setText(
                f'Total entries: '
                f'{provenance.get("total_entries", 0)}'
                f' | Physical: '
                f'{counts.get("physical", 0)}'
                f' | Virtual: '
                f'{counts.get("virtual", 0)}'
                f' | Synthetic: '
                f'{counts.get("synthetic", 0)}'
                f' | Legacy unclassified: '
                f'{counts.get("legacy_unclassified", 0)}'
            )

        else:

            self.summary.setText(
                "No provenance information imported."
            )

        root = self.tree.invisibleRootItem()

        for label, value in (
            ("Capture provenance", provenance),
            ("Native control specifications", controls),
            ("Native audio configuration", audio),
            (
                "Historical recovery",
                calibration.get(
                    "historical_recovery", {}
                ),
            ),
        ):

            if value:
                self.add_value(root, label, value)

        for index in range(
            self.tree.topLevelItemCount()
        ):
            self.tree.topLevelItem(index).setExpanded(
                True
            )
