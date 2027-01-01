"""Interactive native capture coverage matrix."""

from collections import defaultdict

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QFormLayout, QComboBox, QLabel,
    QTableWidget, QTableWidgetItem,
    QAbstractItemView, QHeaderView,
    QPushButton, QMessageBox,
)

from nam.capture.plan_rules import allows
from .capture_tracker import parameter_axes, capture_rows
from .capture_manager import key, CaptureManager


class CaptureTrackerMatrix(QWidget):

    COLORS = {
        "Recorded": "#246b45",
        "Virtual": "#69459b",
        "Pending": "#936022",
        "Missing": "#404040",
        "Issue": "#992f35",
        "Excluded": "#705747",
        "Mute": "#326a85",
    }

    def __init__(self, parent=None):
        super().__init__(parent)

        self.workspace = None
        self.axes = {}
        self.filters = {}
        self.rows = []
        self.ready = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        title = QLabel("Parameter Coverage Map")
        title.setObjectName("title")
        layout.addWidget(title)

        selectors = QHBoxLayout()
        selectors.setSpacing(12)

        self.x_axis = QComboBox()
        self.y_axis = QComboBox()

        for combo in (self.x_axis, self.y_axis):
            combo.setMinimumWidth(220)
            combo.setMaximumWidth(260)

        selectors.addWidget(QLabel("X axis"))
        selectors.addWidget(self.x_axis)
        selectors.addWidget(QLabel("Y axis"))
        selectors.addWidget(self.y_axis)

        selectors.addStretch()
        layout.addLayout(selectors)

        self.filter_layout = QFormLayout()
        layout.addLayout(self.filter_layout)

        legend = QLabel(
            "Green: Train | Purple: Validation | "
            "Orange: Pending | Grey: Missing | Brown: Excluded | "
            "Red: Issue | Blue: Mute or T/V | "
            "T: Train | V: Validation"
        )
        legend.setWordWrap(True)
        legend.setObjectName("muted")
        layout.addWidget(legend)

        self.matrix = QTableWidget()
        self.matrix.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.matrix.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.matrix.setMinimumHeight(260)
        self.matrix.horizontalHeader().setMinimumSectionSize(45)
        self.matrix.verticalHeader().setDefaultSectionSize(36)
        self.matrix.setWordWrap(False)
        self.matrix.setCornerButtonEnabled(False)
        layout.addWidget(self.matrix)

        actions = QHBoxLayout()

        self.select_missing_button = QPushButton("Select Missing")

        self.split_selector = QComboBox()
        self.split_selector.addItem("Train", "train")
        self.split_selector.addItem("Validation", "validation")

        self.preview_button = QPushButton("Preview Capture Plan")
        self.preview_button.setEnabled(False)

        self.generate_button = QPushButton("Generate Capture Plan")
        self.generate_button.setEnabled(False)
        self.generate_button.setToolTip(
            "Add selected missing combinations to the native capture plan."
        )

        self.selection_count = QLabel("0 selected")

        actions.addWidget(self.select_missing_button)
        actions.addWidget(self.split_selector)
        actions.addWidget(self.preview_button)
        actions.addWidget(self.generate_button)
        actions.addWidget(self.selection_count)
        actions.addStretch()

        layout.addLayout(actions)

        self.select_missing_button.clicked.connect(
            self.select_missing
        )
        self.preview_button.clicked.connect(
            self.preview_selection
        )
        self.generate_button.clicked.connect(
            self.generate_selection
        )
        self.matrix.itemSelectionChanged.connect(
            self.update_selection
        )

        self.details = QLabel("Select a cell to inspect its settings.")
        self.details.setWordWrap(True)
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.details)

        self.x_axis.currentIndexChanged.connect(
            self.rebuild_filters
        )
        self.y_axis.currentIndexChanged.connect(
            self.rebuild_filters
        )
        self.matrix.cellClicked.connect(self.inspect_cell)

    def set_workspace(self, workspace):

        self.ready = False

        previous = (
            self.x_axis.currentText(),
            self.y_axis.currentText(),
        )

        if workspace is not self.workspace:
            previous = ("", "")

        self.workspace = workspace

        valid = (
            workspace is not None
            and workspace.project.capture_type == "parametric"
        )

        self.axes = parameter_axes(workspace) if valid else {}
        self.rows = capture_rows(workspace) if valid else []

        names = list(self.axes)

        for combo in (self.x_axis, self.y_axis):
            combo.clear()
            combo.addItems(names)

        if names:
            self.x_axis.setCurrentText(
                previous[0] if previous[0] in names else names[0]
            )
            self.y_axis.setCurrentText(
                previous[1] if previous[1] in names else names[-1]
            )

        self.ready = True
        self.rebuild_filters()

    def rebuild_filters(self, *_):

        if not self.ready:
            return

        previous = {
            name: combo.currentData()
            for name, combo in self.filters.items()
        }

        self.filters.clear()

        while self.filter_layout.rowCount():
            self.filter_layout.removeRow(0)

        selected = {
            self.x_axis.currentText(),
            self.y_axis.currentText(),
        }

        for name, values in self.axes.items():

            if name in selected:
                continue

            combo = QComboBox()

            for value in values:
                combo.addItem(str(value), value)

            old_index = combo.findData(previous.get(name))

            if old_index >= 0:
                combo.setCurrentIndex(old_index)

            self.filters[name] = combo
            self.filter_layout.addRow(name, combo)

            combo.currentIndexChanged.connect(self.render)

        self.render()

    def render(self, *_):

        if not self.ready:
            return

        self.matrix.clear()
        self.matrix.setRowCount(0)
        self.matrix.setColumnCount(0)

        x = self.x_axis.currentText()
        y = self.y_axis.currentText()

        if not self.axes:
            self.details.setText("No parametric project.")
            return

        single_axis = len(self.axes) == 1

        if x == y and not single_axis:
            self.details.setText("Select two different axes.")
            return

        xs = self.axes[x]
        ys = (None,) if single_axis else self.axes[y]

        if len(xs) * len(ys) > 2500:
            self.details.setText(
                "Matrix exceeds 2500 cells. Select smaller axes."
            )
            return

        fixed = {
            name: combo.currentData()
            for name, combo in self.filters.items()
        }

        rules = tuple(
            r for r in self.workspace.project.plan_rules
            if r.kind == "avoid"
        )

        grouped = defaultdict(list)

        for row in self.rows:
            if row["split"] in ("train", "validation"):
                grouped[key(row["params"])].append(row)

        self.matrix.setColumnCount(len(xs))
        self.matrix.setRowCount(len(ys))

        self.matrix.setHorizontalHeaderLabels(
            [str(v) for v in xs]
        )
        self.matrix.setVerticalHeaderLabels(
            ["Coverage"] if single_axis else [str(v) for v in ys]
        )

        for ri, y_value in enumerate(ys):
            for ci, x_value in enumerate(xs):

                params = dict(fixed)
                params[x] = x_value

                if not single_axis:
                    params[y] = y_value

                entries = grouped.get(key(params), [])
                state = self.cell_state(params, entries, rules)

                details = [
                    f"{name}: {value}"
                    for name, value in params.items()
                ]

                details.append(f"Status: {state}")

                for row in entries:
                    details.append(
                        f"{row['split']} | {row['state']} | "
                        f"{row['path']}"
                    )

                splits = {
                    r["split"] for r in entries
                    if r["state"] == "captured"
                    and r["file_exists"] is True
                }

                symbols = {
                    "Pending": "...",
                    "Missing": "+",
                    "Issue": "!",
                    "Excluded": "X",
                    "Mute": "M",
                }

                if state in ("Recorded", "Virtual"):
                    symbol = "/".join(
                        text for split, text in (
                            ("train", "T"),
                            ("validation", "V"),
                        )
                        if split in splits
                    )
                else:
                    symbol = symbols.get(state, state)

                item = QTableWidgetItem(symbol)
                color = self.COLORS[state]

                if state in ("Recorded", "Virtual"):
                    if splits == {"train", "validation"}:
                        color = "#326a85"
                    elif "validation" in splits:
                        color = "#69459b"
                    else:
                        color = "#246b45"

                details.append(f"Origin: {state}")
                item.setData(
                    Qt.ItemDataRole.UserRole,
                    {"params": params, "state": state}
                )
                item.setBackground(QColor(color))
                item.setForeground(QColor("#ffffff"))
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignCenter
                )
                item.setToolTip("\n".join(details))

                self.matrix.setItem(ri, ci, item)

        header = self.matrix.horizontalHeader()

        if len(xs) <= 12:
            header.setSectionResizeMode(
                QHeaderView.ResizeMode.Stretch
            )
        else:
            header.setSectionResizeMode(
                QHeaderView.ResizeMode.Interactive
            )
            self.matrix.resizeColumnsToContents()

        self.matrix.verticalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Fixed
        )

        axis_description = (
            x if single_axis else f"Rows: {y} | Columns: {x}"
        )

        self.details.setText(
            axis_description + " | Select a cell to inspect."
        )

    @staticmethod
    def cell_state(params, entries, rules):

        if not allows(rules, params):
            return "Excluded"

        available = [
            r for r in entries
            if r["state"] == "captured"
            and r["file_exists"] is True
        ]

        if available:
            if any(not r.get("virtual") for r in available):
                return "Recorded"
            return "Virtual"

        states = {r["state"] for r in entries}

        if any(
            r["state"] == "mute"
            and r["synthetic"]
            and r["native_status"] == "captured"
            for r in entries
        ):
            return "Mute"

        if states & {"error", "missing_file", "unavailable"}:
            return "Issue"

        if "pending" in states:
            return "Pending"

        if states & {"excluded", "skipped"}:
            return "Excluded"

        return "Missing"

    def selected_missing(self):

        result = {}

        for item in self.matrix.selectedItems():
            data = item.data(Qt.ItemDataRole.UserRole)

            if data and data["state"] == "Missing":
                params = data["params"]
                result[key(params)] = params

        return list(result.values())

    def update_selection(self):

        count = len(self.selected_missing())

        self.selection_count.setText(
            f"{count} missing selected"
        )
        self.preview_button.setEnabled(count > 0)
        self.generate_button.setEnabled(count > 0)

    def select_missing(self):

        self.matrix.clearSelection()
        self.matrix.blockSignals(True)

        try:
            for row in range(self.matrix.rowCount()):
                for column in range(self.matrix.columnCount()):

                    item = self.matrix.item(row, column)

                    if item is None:
                        continue

                    data = item.data(Qt.ItemDataRole.UserRole)

                    if data and data["state"] == "Missing":
                        item.setSelected(True)
        finally:
            self.matrix.blockSignals(False)

        self.update_selection()

    def preview_selection(self):

        selected = self.selected_missing()

        if not selected:
            return

        split = self.split_selector.currentData()

        lines = [
            ", ".join(
                f"{name}={value}"
                for name, value in params.items()
            )
            for params in selected[:20]
        ]

        if len(selected) > 20:
            lines.append(
                f"... and {len(selected) - 20} more"
            )

        message = (
            f"New combinations: {len(selected)}"
            + chr(10)
            + f"Target split: {split}"
            + chr(10) * 2
            + chr(10).join(lines)
            + chr(10) * 2
            + "Preview only. No project changes."
        )

        QMessageBox.information(
            self,
            "Capture Plan Preview",
            message,
        )

    def generate_selection(self):

        workspace = self.workspace
        selected = self.selected_missing()

        if workspace is None or not selected:
            return

        parent = self.parentWidget()
        wizard = getattr(parent, "wizard", None)

        if wizard is None or wizard.workspace is not workspace:
            QMessageBox.warning(
                self, "Capture Plan",
                "The active project could not be verified."
            )
            return

        if wizard.busy():
            QMessageBox.warning(
                self, "Capture Plan",
                "Stop the current operation first."
            )
            return

        split = self.split_selector.currentData()

        answer = QMessageBox.question(
            self,
            "Generate Capture Plan",
            f"Add {len(selected)} new {split} combinations?"
            + chr(10) * 2
            + "Existing recordings will be preserved."
            + chr(10)
            + "No audio recording will start automatically.",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        if wizard.workspace is not workspace or wizard.busy():
            return

        try:
            manager = CaptureManager(workspace)
            added = manager.add([
                (split, params) for params in selected
            ])
        except (OSError, ValueError, RuntimeError) as error:
            QMessageBox.warning(
                self, "Capture Plan Error", str(error)
            )
            return

        try:
            wizard.refresh_captures()
            parent.refresh()
        except Exception as error:
            QMessageBox.warning(
                self,
                "Capture Plan Saved",
                f"{len(added)} combinations were added."
                + chr(10)
                + f"Refresh failed: {error}"
            )
            return

        QMessageBox.information(
            self,
            "Capture Plan Updated",
            f"{len(added)} new captures added to the plan."
        )

    def inspect_cell(self, row, column):

        item = self.matrix.item(row, column)

        if item is not None:
            self.details.setText(item.toolTip())
