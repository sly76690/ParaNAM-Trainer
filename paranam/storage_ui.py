"""Native storage preferences, integrity diagnostics and reviewed relocation."""

import json
from pathlib import Path
from threading import Event

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import storage, storage_relocation as relocation
from .sly_library import CaptureLibrary


class Worker(QThread):
    progress = Signal(int, int)
    result = Signal(object)
    error = Signal(str)

    def __init__(self, fn, parent):
        super().__init__(parent)
        self.fn = fn
        self.stop = Event()

    def run(self):
        try:
            self.result.emit(self.fn(self.stop.is_set, self.progress.emit))
        except Exception as error:
            self.error.emit(str(error))


class StorageDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Storage & Relocation Manager")
        self.resize(960, 680)
        self.plan = self.worker = None
        self.tabs = QTabWidget()
        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs)
        form = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(form)
        self.tabs.addTab(scroll, "Storage paths")
        fields = QFormLayout(form)
        self.names = QComboBox()
        self.active_label = QLabel()
        fields.addRow("Active profile", self.active_label)
        fields.addRow("Edit profile", self.names)
        self.name = QLineEdit()
        fields.addRow("Save as", self.name)
        self.kind = QComboBox()
        self.kind.addItems(["Local", "External", "Network", "Hybrid"])
        fields.addRow("Storage type", self.kind)
        self.paths = {}
        self.states = {}
        self.alts = {}
        for role in ["root", *storage.FOLDERS]:
            line = QLineEdit()
            self.paths[role] = line
            row = QHBoxLayout()
            row.addWidget(line)
            self.button(row, "Browse…", lambda _, field=line: self.pick(field))
            fields.addRow(role.title(), row)
            self.states[role] = QLabel()
            fields.addRow("", self.states[role])
            if role in ("projects", "library", "originals", "root"):
                alt = QLineEdit()
                alt.setPlaceholderText(
                    "Alternate roots in priority order, separated by |"
                )
                fields.addRow("Alternatives", alt)
                self.alts[role] = alt
        buttons = QHBoxLayout()
        self.button(buttons, "Reset fields", self.reset_paths)
        self.button(buttons, "Save and activate profile", self.save)
        self.button(buttons, "Refresh availability", self.check_availability)
        self.button(buttons, "Initialize new catalogue…", self.initialize)
        fields.addRow(buttons)
        self.names.currentTextChanged.connect(self.load_profile)
        page = QWidget()
        self.tabs.addTab(page, "Relocation")
        box = QVBoxLayout(page)
        self.map = QTableWidget(0, 2)
        self.map.setHorizontalHeaderLabels(["Previous directory", "New directory"])
        self.map.horizontalHeader().setStretchLastSection(True)
        box.addWidget(self.map)
        row = QHBoxLayout()
        box.addLayout(row)
        self.button(row, "Add mapping…", self.add_mapping)
        self.button(row, "Remove", lambda: self.map.removeRow(self.map.currentRow()))
        self.mode = QComboBox()
        self.mode.addItems(["Relocation Only", "Copy & Relocate"])
        row.addWidget(self.mode)
        self.button(row, "Analyze", self.analyze)
        self.commit = self.button(row, "Apply reviewed plan…", self.apply)
        self.map.itemChanged.connect(self.invalidate)
        self.map.model().rowsRemoved.connect(self.invalidate)
        self.mode.currentTextChanged.connect(self.invalidate)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        box.addWidget(self.preview)
        page = QWidget()
        self.tabs.addTab(page, "Integrity")
        box = QVBoxLayout(page)
        self.button(box, "Verify catalogue", self.inspect)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter paths, errors or fingerprints")
        box.addWidget(self.filter)
        self.diagnostic = QPlainTextEdit()
        self.diagnostic.setReadOnly(True)
        box.addWidget(self.diagnostic)
        self.lines = []
        self.filter.textChanged.connect(self.filter_rows)
        page = QWidget()
        self.tabs.addTab(page, "Migration history")
        box = QVBoxLayout(page)
        self.history = QComboBox()
        box.addWidget(self.history)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        box.addWidget(self.report)
        self.history.currentIndexChanged.connect(self.show_report)
        self.button(box, "Refresh history", self.refresh_history)
        self.button(box, "Restore selected backup…", self.restore)
        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.cancel = self.button(
            layout,
            "Cancel operation",
            lambda: self.worker.stop.set() if self.worker else None,
        )
        self.cancel.setEnabled(False)
        self.reload()

    def button(self, layout, text, callback):
        button = QPushButton(text)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    def reload(self):
        name, self.items = storage.profiles()
        self.active_label.setText(name)
        self.names.blockSignals(True)
        self.names.clear()
        self.names.addItems(self.items)
        self.names.setCurrentText(name)
        self.names.blockSignals(False)
        self.load_profile()
        self.invalidate()
        self.refresh_history()

    def load_profile(self, *_):
        profile = self.items[self.names.currentText()]
        self.name.setText(profile.name)
        self.kind.setCurrentText(profile.kind)
        for key, field in self.paths.items():
            field.setText(profile.root if key == "root" else profile.paths.get(key, ""))
            root = Path(profile.root) if profile.root else storage.default_root()
            field.setPlaceholderText(
                str(root if key == "root" else root / storage.FOLDERS[key])
            )
            self.states[key].setText("Checking…")
        for key, field in self.alts.items():
            field.setText("|".join(profile.alternatives.get(key, [])))

        self.check_availability()

    def check_availability(self):
        profile = self.items[self.names.currentText()]
        roles = tuple(self.paths)

        def probe(cancel, progress):
            statuses = {}
            for i, role in enumerate(roles, 1):
                relocation.check(cancel)
                statuses[role] = profile.status(role)
                progress(i, len(roles))
            return statuses

        def display(statuses):
            for role, status in statuses.items():
                self.states[role].setText(status)
            self.status.setText("Storage availability updated.")

        self.start(probe, display)

    def reset_paths(self):
        for field in [*self.paths.values(), *self.alts.values()]:
            field.clear()

    def pick(self, field):
        path = QFileDialog.getExistingDirectory(self, "Select directory", field.text())
        if path:
            field.setText(path)

    def save(self):
        try:
            profile = storage.Profile(
                self.name.text().strip(),
                self.kind.currentText(),
                self.paths["root"].text(),
                {
                    k: f.text()
                    for k, f in self.paths.items()
                    if k != "root" and f.text()
                },
                list(self.items[self.names.currentText()].mounts),
                {
                    k: [p.strip() for p in f.text().split("|") if p.strip()]
                    for k, f in self.alts.items()
                },
            )
            storage.save(profile)
            self.reload()
            self.status.setText("Profile saved and activated.")
        except Exception as error:
            self.status.setText(str(error))

    def confirm(self, text):
        return (
            QMessageBox.question(
                self, "Storage", text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            == QMessageBox.Yes
        )

    def initialize(self):
        try:
            lib = CaptureLibrary()
            if self.confirm(f"Create a new empty catalogue at {lib.catalog}?"):
                lib.initialize_empty()
                self.status.setText("Catalogue initialized.")
        except Exception as error:
            self.status.setText(str(error))

    def add_mapping(self):
        old = QFileDialog.getExistingDirectory(
            self, "Previous directory (cancel to type a missing path)"
        )
        new = QFileDialog.getExistingDirectory(self, "New directory")
        if new:
            i = self.map.rowCount()
            self.map.insertRow(i)
            for col, value in enumerate((old, new)):
                self.map.setItem(i, col, QTableWidgetItem(value))

    def invalidate(self, *_):
        self.plan = None
        self.commit.setEnabled(False)
        self.preview.clear()

    def start(self, fn, callback):
        if self.worker:
            return
        self.worker = Worker(fn, self)
        self.tabs.setEnabled(False)
        self.cancel.setEnabled(True)
        self.progress.setRange(0, 0)
        self.status.setText("Working…")
        self.worker.progress.connect(self.advance)
        self.worker.result.connect(callback)
        self.worker.error.connect(self.status.setText)
        self.worker.finished.connect(self.worker_finished)
        self.worker.start()

    def advance(self, done, total):
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(done)

    def worker_finished(self):
        self.worker.deleteLater()
        self.worker = None
        self.tabs.setEnabled(True)
        self.cancel.setEnabled(False)
        self.advance(1, 1)

    def analyze(self):
        self.invalidate()
        pairs = [
            (self.map.item(i, 0).text(), self.map.item(i, 1).text())
            for i in range(self.map.rowCount())
        ]
        mode = self.mode.currentText()
        self.start(
            lambda c, p: relocation.build(CaptureLibrary(), pairs, mode, c, p),
            self.review,
        )

    def review(self, plan):
        self.plan = plan
        self.preview.setPlainText(
            "\n".join(
                [
                    *plan.errors,
                    *plan.warnings,
                    *(f"{src} → {dst}  {h}" for src, dst, h in plan.changes),
                ]
            )
        )
        self.commit.setEnabled(bool(plan.changes) and not plan.errors)
        self.status.setText(f"{len(plan.changes)} changes, {len(plan.errors)} errors")

    def apply(self):
        plan = self.plan
        if plan and self.confirm(
            f"Apply {len(plan.changes)} changes to {plan.catalogue}?"
        ):
            self.invalidate()
            self.start(
                lambda c, p: relocation.apply(
                    CaptureLibrary(), plan, confirmed=True, cancel=c, progress=p
                ),
                self.applied,
            )

    def applied(self, path):
        self.status.setText(f"Migration complete. Report: {path}")
        self.refresh_history()
        self.tabs.setCurrentIndex(3)

    def inspect(self):
        self.start(
            lambda c, p: relocation.inspect(CaptureLibrary(), c, p), self.inspected
        )

    def inspected(self, result):
        self.lines = [json.dumps(row, ensure_ascii=False) for row in result.pop("rows")]
        selections = result.pop("selections")
        self.lines.extend(
            f"Selection {name}: {value}" for name, value in selections.items()
        )
        for label in ("affected_projects", "offline_project_directories"):
            self.lines.extend(f"{label}: {pid}" for pid in result.pop(label))
        self.status.setText(
            " · ".join(f"{key}: {value}" for key, value in result.items())
        )
        self.filter_rows()

    def filter_rows(self, *_):
        self.diagnostic.setPlainText(
            "\n".join(
                s for s in self.lines if self.filter.text().casefold() in s.casefold()
            )
        )

    def refresh_history(self):
        self.history.clear()
        try:
            for path in sorted(
                relocation.journal(CaptureLibrary()).glob("*/report.json"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            ):
                record = json.loads(path.read_bytes())
                self.history.addItem(
                    f"{record['date']} · {record['profile']} · {record['status']}",
                    str(path.parent),
                )
        except (ValueError, OSError) as error:
            self.status.setText(str(error))

    def show_report(self, *_):
        folder = self.history.currentData()
        try:
            self.report.setPlainText(
                (Path(folder) / "report.json").read_text() if folder else ""
            )
        except OSError as error:
            self.status.setText(str(error))

    def restore(self):
        folder = self.history.currentData()
        if folder and self.confirm(
            "Restore the catalogue bytes from the selected backup?"
        ):
            self.start(
                lambda c, p: relocation.restore(
                    CaptureLibrary(), folder, confirmed=True
                ),
                self.restored,
            )

    def restored(self, _):
        self.invalidate()
        self.refresh_history()
        self.status.setText("Catalogue restored.")

    def reject(self):
        if not self.worker:
            super().reject()

    def closeEvent(self, event):
        if self.worker:
            event.ignore()
        else:
            super().closeEvent(event)
