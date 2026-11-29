"""Small additions to the existing wizard; no replacement navigation or queue UI."""

from __future__ import annotations

import csv
from pathlib import Path
from PySide6.QtCore import Qt, QUrl, QEvent
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QDialogButtonBox,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QLabel,
    QLineEdit,
    QComboBox,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QPushButton,
    QMenu,
    QMessageBox,
    QFileDialog,
    QInputDialog,
)
from nam.capture.params import KnobSpec, SwitchSpec
from .capture_manager import CaptureManager, capture_state
from . import capture_merge


class CaptureValuesDialog(QDialog):
    def __init__(self, workspace, parent=None, entry=None, batch=False):
        super().__init__(parent)
        self.setWindowTitle("Edit Pending Capture" if entry else "Add Capture")
        layout, form = QVBoxLayout(self), QFormLayout()
        self.split = QComboBox()
        self.split.addItems(["train", "validation"])
        if entry:
            self.split.setCurrentText(entry.split)
            self.split.setEnabled(False)
        form.addRow("Dataset", self.split)
        self.controls = workspace.project.control_specs()
        self.fields = {}
        self.batch = batch
        if batch:
            layout.addWidget(
                QLabel(
                    "One capture per line. Control order: "
                    + ", ".join(c.name for c in self.controls)
                )
            )
            self.rows = QPlainTextEdit()
            self.rows.setPlaceholderText("6.5, Lead")
            layout.addWidget(self.rows)
        else:
            for control in self.controls:
                if isinstance(control, SwitchSpec):
                    field = QComboBox()
                    field.addItems(control.enum_names)
                    field.setCurrentText(
                        entry.params[control.name]
                        if entry
                        else control.enum_names[control.default]
                    )
                else:
                    field = QLineEdit(
                        str(entry.params[control.name] if entry else control.default)
                    )
                    field.setToolTip(
                        "Allowed: "
                        + str(control.allowed_values or f"Step {control.step}")
                    )
                self.fields[control.name] = field
                form.addRow(control.name, field)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self):
        if self.batch:
            result = []
            for values in csv.reader(
                self.rows.toPlainText().splitlines(), skipinitialspace=True
            ):
                if not values:
                    continue
                if len(values) != len(self.controls):
                    raise ValueError("Each line must provide every control")
                result.append(
                    (
                        self.split.currentText(),
                        dict(zip((c.name for c in self.controls), values)),
                    )
                )
            return result
        return [
            (
                self.split.currentText(),
                {
                    name: (
                        field.currentText()
                        if isinstance(field, QComboBox)
                        else field.text()
                    )
                    for name, field in self.fields.items()
                },
            )
        ]


class CaptureReviewDialog(QDialog):
    def __init__(self, rows, summary, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Review captures before changing the project")
        self.resize(900, 500)
        layout = QVBoxLayout(self)
        description = QLabel(summary if isinstance(summary, str) else "")
        description.setWordWrap(True)
        layout.addWidget(description)
        self.rows = rows
        self.table = QTableWidget(len(rows), 4)
        self.table.setHorizontalHeaderLabels(
            ["Select", "Split / Source", "Control settings", "Result / Compatibility"]
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for i, row in enumerate(rows):
            check = QTableWidgetItem()
            check.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | (
                    Qt.ItemFlag.ItemIsUserCheckable
                    if row.get("selectable", True)
                    else Qt.ItemFlag.NoItemFlags
                )
            )
            check.setCheckState(
                Qt.CheckState.Checked
                if row.get("checked", False)
                else Qt.CheckState.Unchecked
            )
            self.table.setItem(i, 0, check)
            for column, value in enumerate(
                (row["source"], str(row["params"]), row["description"]), 1
            ):
                self.table.setItem(i, column, QTableWidgetItem(value))
        layout.addWidget(self.table)
        self.table.resizeColumnsToContents()
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(
            "Confirm selected captures"
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if callable(summary):
            update = lambda *_: description.setText(summary(self.selected()))
            self.table.itemChanged.connect(update)
            update()

    def selected(self):
        return [
            r
            for i, r in enumerate(self.rows)
            if self.table.item(i, 0).checkState() == Qt.CheckState.Checked
        ]


class ImportFactsDialog(QDialog):
    def __init__(self, sources, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Verify missing capture metadata")
        self.sources, self.fields = sources, []
        layout = QVBoxLayout(self)
        label = QLabel(
            "Enter only facts you can verify. Empty fields remain unknown. Source files are never edited; incompatible recordings stay excluded."
        )
        label.setWordWrap(True)
        layout.addWidget(label)
        form = QFormLayout()
        for source in sources:
            form.addRow(QLabel(str(source.root)))
            fields = {}
            for key, title in (
                ("input_level_dbu", "Return calibration (dBu)"),
                ("output_level_dbu", "Send calibration (dBu)"),
                ("capture_level_dbfs", "Capture output level (dBFS)"),
                (
                    "alignment_reference",
                    "Recorded legacy alignment reference (samples)",
                ),
                ("alignment_lead_samples", "Recorded peak alignment lead (samples)"),
                ("fixed_settings", "Fixed rig settings (preset, unchanged controls)"),
            ):
                value = source.raw.get(key)
                if key == "fixed_settings":
                    value = source.raw.get("user_metadata", {}).get(key, value)
                field = QLineEdit("" if value is None else str(value))
                field.setReadOnly(value is not None)
                fields[key] = field
                form.addRow(title, field)
            self.fields.append(fields)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def verified(self):
        result = {}
        for source, fields in zip(self.sources, self.fields):
            facts = {}
            for name, field in fields.items():
                if field.isReadOnly() or not field.text().strip():
                    continue
                facts[name] = (
                    {"description": field.text().strip()}
                    if name == "fixed_settings"
                    else float(field.text())
                )
            result[str(source.root)] = facts
        return result


class SlyCaptureActions:
    def _sly_confirm(self, title, message):
        return (
            QMessageBox.question(
                self,
                title,
                message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        )

    def _sly_selection(self):
        return [
            self._capture_entries[i.row()]
            for i in self.capture_table.selectionModel().selectedRows()
            if i.row() < len(self._capture_entries)
        ]

    def _sly_change(self, operation):
        if not self.workspace or self.busy():
            return False
        try:
            operation(CaptureManager(self.workspace))
            self.refresh_captures()
            self.update_enabled()
            return True
        except Exception as error:
            self.notify_error(error)
            return False

    def update_enabled(self, *args):
        super().update_enabled(*args)
        if not hasattr(self, "sly_toolbar"):
            return
        ready = self.workspace is not None and not self.busy()
        self.sly_toolbar.setEnabled(not self.busy())
        selected = ready and bool(self._sly_selection())
        for name, action in self.sly_capture_buttons.items():
            action.setEnabled(
                ready
                if name not in ("Import", "Recapture", "Exclude", "Include", "Delete")
                else not self.busy() if name == "Import" else selected
            )
        for action in self._sly_parametric_buttons:
            action.setEnabled(
                ready and self.workspace.project.capture_type == "parametric"
            )

    def _sly_tools(self, layout):
        self.sly_toolbar = QWidget()
        self.sly_toolbar.setAccessibleName("Capture Manager")
        row = QHBoxLayout(self.sly_toolbar)
        row.setContentsMargins(0, 0, 0, 0)
        self.sly_capture_buttons = {}
        for title, callback in (
            ("Add Capture", self._sly_add),
            ("Extend Grid", self._sly_grid),
            ("Generate Missing", self._sly_missing),
            ("Import", lambda: self._sly_import(new=True)),
            ("Recapture", self._sly_recapture),
            ("Exclude", lambda: self._sly_state("excluded")),
            ("Include", lambda: self._sly_state("included")),
            ("Delete", self._sly_delete),
        ):
            action = QPushButton(title)
            action.setAccessibleName(title)
            action.clicked.connect(callback)
            row.addWidget(action)
            self.sly_capture_buttons[title] = action
        row.addStretch()
        self._sly_parametric_buttons = [
            self.sly_capture_buttons[name]
            for name in ("Add Capture", "Extend Grid", "Generate Missing")
        ]
        self.sly_capture_counts = QLabel(
            "Open a project to view existing and missing captures."
        )
        self.sly_capture_counts.setObjectName("muted")
        index = layout.indexOf(self.capture_table)
        layout.insertWidget(index, self.sly_toolbar)
        layout.insertWidget(index + 1, self.sly_capture_counts)
        self.capture_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.capture_table.customContextMenuRequested.connect(self._sly_context)
        self.capture_table.itemSelectionChanged.connect(self.update_enabled)

    def _sly_refresh_counts(self):
        entries = self.workspace.project.entries
        captured = sum(e.status == "captured" for e in entries)
        pending = sum(e.status == "pending" for e in entries)
        extra = "—"
        if self.workspace.project.capture_type == "parametric":
            try:
                extra = str(
                    sum(
                        r["action"] != "pending"
                        for r in CaptureManager(self.workspace).missing()
                    )
                )
            except ValueError:
                extra = "manual selection"
        self.sly_capture_counts.setText(
            f"Existing: {captured} recorded · Pending: {pending} · Additional combinations: {extra}"
        )
        self.sly_capture_counts.setToolTip(
            "Existing recordings are retained. Pending combinations are already planned. "
            "Generate Missing adds only selected additional combinations, retaining validation splits."
        )

    def _sly_context(self, point):
        index = self.capture_table.indexAt(point)
        if index.isValid() and not self.capture_table.selectionModel().isRowSelected(
            index.row(), self.capture_table.rootIndex()
        ):
            self.capture_table.selectRow(index.row())
        self._sly_menu(position=self.capture_table.viewport().mapToGlobal(point))

    def _sly_menu(self, _checked=False, position=None):
        if self.busy():
            return
        menu = QMenu(self)
        for text, callback in (
            ("Add Capture", self._sly_add),
            ("Add Multiple Captures", lambda: self._sly_add(batch=True)),
            ("Edit Pending Capture", self._sly_edit),
            ("Exclude", lambda: self._sly_state("excluded")),
            ("Include", lambda: self._sly_state("included")),
            ("Skip", lambda: self._sly_state("skipped")),
            ("Recapture", self._sly_recapture),
            ("Delete", self._sly_delete),
            ("Open Audio File", self._sly_open_audio),
            ("Import Existing Project", lambda: self._sly_import(new=True)),
            ("Import Captures", self._sly_import),
            ("Merge Projects", lambda: self._sly_import(merge=True)),
            ("Extend Parameter Grid", self._sly_grid),
            ("Generate Missing Captures", self._sly_missing),
        ):
            menu.addAction(text).triggered.connect(callback)
        menu.exec(
            position
            or self.capture_table.mapToGlobal(self.capture_table.rect().center())
        )

    def _sly_add(self, _checked=False, batch=False):
        if not self.workspace or self.busy():
            return
        dialog = CaptureValuesDialog(self.workspace, self, batch=batch)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._sly_change(lambda manager: manager.add(dialog.values()))

    def _sly_edit(self):
        selected = self._sly_selection()
        if len(selected) != 1 or not self.workspace or self.busy():
            return
        try:
            if CaptureManager(self.workspace)._recorded(selected[0]):
                raise ValueError(
                    "Recorded parameters are locked. Queue Recapture before editing."
                )
            dialog = CaptureValuesDialog(self.workspace, self, entry=selected[0])
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self._sly_change(
                    lambda manager: manager.edit(
                        selected[0].y_path, dialog.values()[0][1]
                    )
                )
        except Exception as error:
            self.notify_error(error)

    def _sly_state(self, state):
        paths = [e.y_path for e in self._sly_selection()]
        self._sly_change(lambda manager: manager.set_state(paths, state))

    def _sly_recapture(self):
        paths = [e.y_path for e in self._sly_selection()]
        if paths and self._sly_confirm(
            "Recapture",
            "Queue new Pending takes? All previous audio will be kept. Set the rig and use the native Record button to acquire them.",
        ):
            self._sly_change(lambda manager: manager.recapture(paths, confirmed=True))

    def _sly_delete(self):
        paths = [e.y_path for e in self._sly_selection()]
        if paths and self._sly_confirm(
            "Delete",
            "Remove selected entries? Original WAVs and metadata history will be kept.",
        ):
            self._sly_change(lambda manager: manager.delete(paths, confirmed=True))

    def _sly_open_audio(self):
        selected = self._sly_selection()
        if len(selected) == 1 and self.workspace and not self.busy():
            try:
                path = CaptureManager(self.workspace)._path(selected[0])
                if path.is_file():
                    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
            except Exception as error:
                self.notify_error(error)

    def _sly_grid(self):
        if not self.workspace or self.busy():
            return
        names = [
            c.name
            for c in self.workspace.project.control_specs()
            if isinstance(c, KnobSpec)
        ]
        name, ok = QInputDialog.getItem(
            self, "Extend Parameter Grid", "Knob", names, 0, False
        )
        if not ok:
            return
        text, ok = QInputDialog.getText(
            self,
            "Allowed positions",
            "Comma-separated values (existing acquisitions are retained)",
        )
        if ok and self._sly_change(
            lambda manager: manager.extend_grid(
                name, [float(v.strip()) for v in text.split(",")]
            )
        ):
            self._attach_controls_only()

    def _attach_controls_only(self):
        # Native controls are refreshed without reopening devices or changing pages.
        if hasattr(self, "refresh_controls"):
            self.refresh_controls(refresh_recommendation=False)

    def _sly_missing(self):
        if not self.workspace or self.busy():
            return
        try:
            rows = CaptureManager(self.workspace).missing()
            dialog = CaptureReviewDialog(
                [
                    {
                        "source": r["split"],
                        "params": r["params"],
                        "description": r["action"],
                        "checked": r["action"] != "pending",
                        "capture": r,
                    }
                    for r in rows
                ],
                "Select only the additional combinations needed. Existing validation settings keep their split. Recapture queues a new take and keeps the old WAV.",
                self,
            )
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self._sly_change(
                    lambda manager: manager.generate_missing(
                        [r["params"] for r in dialog.selected()], confirmed=True
                    )
                )
        except Exception as error:
            self.notify_error(error)

    def _sly_import(self, _checked=False, *, new=False, merge=False):
        if self.busy():
            return
        if not new and not self.workspace:
            new = True
        sources = []
        while True:
            directory = self.choose_project_directory(
                "Choose original project (read-only)", project=True
            )
            if not directory:
                return
            sources.append(directory)
            if not merge or not self._sly_confirm(
                "Merge Projects", "Add another source project?"
            ):
                break
        try:
            review = capture_merge.preview(sources, None if new else self.workspace)
            combining = not new or len(sources) > 1
            if combining and any(r["warnings"] for r in review.rows):
                note, accepted = QInputDialog.getMultiLineText(
                    self,
                    "Document merge conditions",
                    "Unknown metadata was found. To validate the merge, document how you "
                    "verified that hardware settings remained identical and alignment is valid. "
                    "Leave empty to keep these captures excluded. No calibration will be invented.",
                )
                if (
                    accepted
                    and note.strip()
                    and self._sly_confirm(
                        "Confirm documented merge",
                        "I confirm that the hardware settings remained identical and alignment "
                        "was verified as documented. Native timing evidence will also be checked. "
                        "Known incompatibilities and invalid captures remain blocked.",
                    )
                ):
                    review = capture_merge.preview(
                        sources,
                        None if new else self.workspace,
                        manual_review={
                            "note": note.strip(),
                            "hardware_unchanged": True,
                            "alignment_verified": True,
                        },
                    )
            rows = [
                {
                    "id": r["id"],
                    "params": r["entry"].params,
                    "source": f"{review.sources[r['source']].root.name} / {r['entry'].split}",
                    "description": r["kind"]
                    + ": "
                    + "; ".join(r["issues"] + r["warnings"]),
                    "checked": (not combining)
                    or (r["kind"] in ("compatible", "pending") and not r["issues"]),
                    "selectable": r["kind"] != "duplicate",
                }
                for r in review.rows
            ]

            def summary(selected):
                counts = review.summary({row["id"] for row in selected})
                return (
                    " | ".join(f"{key}: {value}" for key, value in counts.items())
                    + ". Unknown metadata remains unknown and is shown as a warning. Merging unknown conditions requires documented validation; originals are never modified."
                )

            dialog = CaptureReviewDialog(rows, summary, self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            destination = (
                self.choose_project_directory(
                    "Choose separate empty destination", project=True
                )
                if new
                else self.workspace.directory
            )
            if not destination:
                return
            capture_merge.apply(
                review,
                destination,
                selected=[r["id"] for r in dialog.selected()],
                confirmed=True,
            )
            if new:
                self.open_project(Path(destination))
            else:
                self.refresh_captures()
                self.update_enabled()
        except Exception as error:
            self.notify_error(error)
