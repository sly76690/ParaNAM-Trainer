"""Native Qt offline workflow. Preview renders a WAV; never opens an audio stream."""

from pathlib import Path
import json
import threading
from uuid import uuid4
import numpy as np
import soundfile as sf
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QComboBox,
    QDoubleSpinBox,
    QSpinBox,
    QPlainTextEdit,
    QProgressBar,
    QFileDialog,
)
from nam.capture.project import CaptureProject, atomic_write_json
from .capture_manager import safe_path
from . import storage
from .virtual_reamp import (
    Stage,
    Cancelled,
    check_cancel,
    render_audio,
    render_file,
    levels,
)
from .virtual_dataset import DerivedJob


class ReampWorker(QThread):
    progress = Signal(float, str)
    result = Signal(dict)
    failed = Signal(str)

    def __init__(
        self, operation, source, destination, stages, parent=None, *, library_root=None
    ):
        super().__init__(parent)
        self.operation, self.source, self.destination, self.stages = (
            operation,
            Path(source),
            Path(destination),
            stages,
        )
        self.library_root = Path(library_root) if library_root else None
        self.stopping = threading.Event()

    def run(self):
        try:
            check_cancel(self.stopping.is_set)
            if (
                self.operation == "create"
                and (self.destination / "capture_project.json").is_file()
            ):
                from .virtual_project_migration import validate_project

                validation = validate_project(
                    self.destination, allow_metadata_edits=True
                )
                checkpoint = json.loads(
                    (self.destination / "virtual-reamp-job.json").read_text()
                )
                config = checkpoint["config"]
                if Path(config["source"]).resolve() != self.source.resolve() or config[
                    "stages"
                ] != [stage.receipt() for stage in self.stages]:
                    raise ValueError(
                        "Existing project uses a different source or chain; open it normally or choose a new destination"
                    )
                from .sly_library import CaptureLibrary

                CaptureLibrary(self.library_root).register_project(self.destination)
                self.result.emit(
                    dict(
                        status="complete",
                        destination=str(self.destination),
                        completed=len(checkpoint["completed"]),
                        total=len(checkpoint["completed"]),
                        metadata_edits=validation["metadata_edits"],
                        clipped=sum(
                            bool(
                                record["receipt"].get("levels")
                                and record["receipt"]["levels"][-1]["after"][
                                    "clipped_samples"
                                ]
                            )
                            for record in checkpoint["completed"].values()
                        ),
                    )
                )
                return
            if self.operation in ("generate", "create"):
                job = DerivedJob(self.source, self.destination, self.stages)
                if self.operation == "generate":
                    result = job.generate(
                        cancel=self.stopping.is_set, progress=self.progress.emit
                    )
                else:
                    job.create_project(self.library_root, register=True)
                    result = job.summary()
                self.result.emit(result)
                return
            project = CaptureProject.model_validate_json(
                (self.source / "capture_project.json").read_text()
            )
            entries = [
                e
                for e in project.captured_entries()
                if not e.synthetic_mute and e.split in ("train", "validation")
            ]
            if not entries:
                raise ValueError("No recorded capture to analyze")
            if self.operation == "preview":
                entries = entries[:1]
            reports = []
            for i, entry in enumerate(entries):
                check_cancel(self.stopping.is_set)
                source = safe_path(self.source, entry.y_path)
                update = lambda p: self.progress.emit(
                    (i + p) / len(entries), entry.y_path
                )
                if self.operation == "preview":
                    target = (
                        (self.library_root / "VirtualPreviews" if self.library_root else storage.active().path("previews")) / (uuid4().hex + ".wav")
                    )
                    receipt = render_file(
                        source,
                        target,
                        self.stages,
                        cancel=self.stopping.is_set,
                        progress=update,
                    )
                    atomic_write_json(target.with_suffix(".json"), receipt)
                    reports.append(
                        dict(file=entry.y_path, preview=str(target), **receipt)
                    )
                else:
                    samples, rate = sf.read(source, dtype="float32", always_2d=True)
                    if samples.shape[1] != 1:
                        raise ValueError("Only mono audio is supported")
                    output, receipt = render_audio(
                        samples[:, 0],
                        rate,
                        self.stages,
                        cancel=self.stopping.is_set,
                        progress=update,
                    )
                    reports.append(
                        dict(
                            file=entry.y_path,
                            input=levels(samples[:, 0]),
                            output=levels(output),
                            processing=receipt,
                        )
                    )
            self.result.emit(
                dict(
                    status="preview" if self.operation == "preview" else "analyzed",
                    captures=reports,
                    playback="not started; preview is an offline WAV file",
                    clipping_warning=any(
                        (r.get("output") or r["levels"][-1]["after"])["clipped_samples"]
                        for r in reports
                    ),
                )
            )
        except Cancelled as error:
            self.result.emit(
                dict(
                    status="cancelled",
                    message=str(error),
                    destination=str(self.destination),
                )
            )
        except Exception as error:
            self.failed.emit(str(error))


class VirtualReampPage(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner, self.worker = owner, None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        title = QLabel("Virtual Reamp & Model Fusion")
        title.setObjectName("title")
        layout.addWidget(title)
        note = QLabel(
            "Offline serial NAM processing. Originals stay intact. No per-file normalization or automatic training. Preview creates a WAV without starting playback."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        self.source, self.destination = QLineEdit(), QLineEdit()
        form = QFormLayout()
        self.edit_actions = []
        for label, field, callback in [
            ("Select Source Project", self.source, self.choose_source),
            ("Derived destination", self.destination, self.choose_destination),
        ]:
            row = QHBoxLayout()
            row.addWidget(field)
            action = QPushButton(label)
            action.clicked.connect(callback)
            self.edit_actions.append(action)
            row.addWidget(action)
            form.addRow(row)
        layout.addLayout(form)
        self.chain = QTableWidget(0, 6)
        self.chain.setHorizontalHeaderLabels(
            [
                "NAM Model (serial order)",
                "Size",
                "Input Gain (dB)",
                "Output Gain (dB)",
                "Verified latency (samples)",
                "Fixed controls (JSON)",
            ]
        )
        self.chain.horizontalHeader().setStretchLastSection(True)
        self.chain.setMinimumHeight(155)
        layout.addWidget(self.chain)
        row = QHBoxLayout()
        self.model_button = QPushButton("Select NAM Model")
        self.model_button.clicked.connect(self.choose_model)
        row.addWidget(self.model_button)
        for text, step in [("Move Up", -1), ("Move Down", 1)]:
            action = QPushButton(text)
            action.clicked.connect(
                lambda checked=False, step=step: self.move_stage(step)
            )
            row.addWidget(action)
            self.edit_actions.append(action)
        remove = QPushButton("Remove Model")
        remove.clicked.connect(
            lambda: (
                self.chain.removeRow(self.chain.currentRow())
                if self.chain.currentRow() >= 0
                else None
            )
        )
        row.addWidget(remove)
        self.edit_actions.append(remove)
        row.addStretch()
        layout.addLayout(row)
        row = QHBoxLayout()
        self.actions = {}
        for text, operation in [
            ("Preview Audio", "preview"),
            ("Analyze Levels", "analyze"),
            ("Generate Virtual Captures", "generate"),
            ("Create Derived Project", "create"),
        ]:
            action = QPushButton(text)
            action.clicked.connect(
                lambda checked=False, operation=operation: self.start(operation)
            )
            row.addWidget(action)
            self.actions[operation] = action
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.cancel)
        self.cancel_button.setEnabled(False)
        row.addWidget(self.cancel_button)
        layout.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        layout.addWidget(self.progress)
        self.status = QLabel(
            "Choose a source project and one or more NAM stages. Generate can resume a matching cancelled job."
        )
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        layout.addWidget(self.report)
        self.create_ready = False
        self._operation = None
        self._pending_project = None
        self._successful = False
        self.actions["create"].setEnabled(False)

    def running(self):
        return self.worker is not None

    def choose_source(self):
        path = self.owner.choose_project_directory(
            "Select Source Project (read-only)", project=True
        )
        if path:
            self.source.setText(path)
            self.destination.setText(
                str(
                    (storage.active().path("datasets") if storage.config_file().exists() else Path(self.owner.projects_directory()))
                    / (Path(path).name + "_Virtual")
                )
            )

    def choose_destination(self):
        path = self.owner.choose_project_directory(
            "Choose empty or resumable derived destination", project=True
        )
        if path:
            self.destination.setText(path)

    def choose_model(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select NAM Model",
            self.owner.dialog_directory(self.owner.projects_directory()),
            "NAM / PNAM (*.nam *.pnam)",
        )
        if path:
            self.owner.remember_directory(path)
            self.add_stage(Stage(path))

    def add_stage(self, stage):
        index = self.chain.rowCount()
        self.chain.insertRow(index)
        self.chain.setItem(index, 0, QTableWidgetItem(stage.model))
        size = QComboBox()
        size.addItems(["full", "lite"])
        size.setCurrentText(stage.size)
        self.chain.setCellWidget(index, 1, size)
        for column, value in ((2, stage.input_db), (3, stage.output_db)):
            field = QDoubleSpinBox()
            field.setRange(-120, 120)
            field.setDecimals(2)
            field.setValue(value)
            self.chain.setCellWidget(index, column, field)
        latency = QSpinBox()
        latency.setRange(0, 480000)
        latency.setValue(stage.latency_samples)
        self.chain.setCellWidget(index, 4, latency)
        self.chain.setItem(index, 5, QTableWidgetItem(json.dumps(stage.parameters)))
        self.chain.setCurrentCell(index, 0)

    def stages(self):
        return [
            Stage(
                self.chain.item(i, 0).text(),
                self.chain.cellWidget(i, 1).currentText(),
                self.chain.cellWidget(i, 2).value(),
                self.chain.cellWidget(i, 3).value(),
                json.loads(self.chain.item(i, 5).text()),
                self.chain.cellWidget(i, 4).value(),
            )
            for i in range(self.chain.rowCount())
        ]

    def move_stage(self, step):
        index = self.chain.currentRow()
        target = index + step
        if index < 0 or not 0 <= target < self.chain.rowCount():
            return
        try:
            stages = self.stages()
            stages[index], stages[target] = stages[target], stages[index]
            self.chain.setRowCount(0)
            for stage in stages:
                self.add_stage(stage)
            self.chain.setCurrentCell(target, 0)
        except Exception as error:
            self.failure(str(error))

    def start(self, operation):
        if self.running() or self.owner.busy():
            return
        try:
            if not self.source.text().strip():
                raise ValueError("Select Source Project")
            stages = self.stages()
            if not stages:
                raise ValueError("Select NAM Model")
            if (
                operation in ("generate", "create")
                and not self.destination.text().strip()
            ):
                raise ValueError("Choose a separate derived destination")
            self._operation = operation
            self._pending_project = None
            self._successful = False
            self.worker = ReampWorker(
                operation,
                self.source.text(),
                self.destination.text() or ".",
                stages,
                self,
            )
            self.worker.progress.connect(self.advance)
            self.worker.result.connect(self.completed)
            self.worker.failed.connect(self.failure)
            self.worker.finished.connect(self.finished)
            self.worker.finished.connect(self.worker.deleteLater)
            for action in self.actions.values():
                action.setEnabled(False)
            for field in (self.chain, self.source, self.destination, self.model_button):
                field.setEnabled(False)
            self.cancel_button.setEnabled(True)
            self.progress.setValue(100 if operation == "create" else 0)
            self.status.setText("Offline processing…")
            self.owner.update_enabled()
            self.worker.start()
        except Exception as error:
            self.failure(str(error))
            self.finished()

    def advance(self, value, message):
        if self._successful:
            return
        self.progress.setValue(max(0, min(100, round(value * 100))))
        self.status.setText(message)

    def completed(self, result):
        self._successful = result["status"] in (
            "rendered",
            "complete",
            "preview",
            "analyzed",
        )
        if self._successful:
            self.progress.setValue(100)
        if result["status"] in ("rendered", "complete") and result.get("destination"):
            self.owner.remember_project_directory(result["destination"], project=True)
        if result["status"] == "complete" and self._operation == "create":
            self._pending_project = result.get("destination") or self.destination.text()
        self.create_ready = result["status"] in ("rendered", "complete")
        self.report.setPlainText(json.dumps(result, indent=2, ensure_ascii=False))
        clipped = result.get("clipping_warning") or result.get("clipped", 0)
        self.status.setText(
            (
                "Clipping warning — adjust gains. Derived clipped takes stay excluded. "
                if clipped
                else ""
            )
            + result["status"]
            + ". No training started."
        )

    def failure(self, message):
        self._successful = False
        self._pending_project = None
        self.create_ready = False
        self.status.setText(message)
        self.report.setPlainText(message)

    def finished(self):
        self.worker = None
        for action in self.actions.values():
            action.setEnabled(True)
        self.actions["create"].setEnabled(self.create_ready)
        for field in (self.chain, self.source, self.destination, self.model_button):
            field.setEnabled(True)
        self.cancel_button.setEnabled(False)
        for action in self.edit_actions:
            action.setEnabled(True)
        self.owner.update_enabled()
        if self._successful:
            self.progress.setValue(100)
        destination, self._pending_project = self._pending_project, None
        if destination:
            self.owner.open_project(Path(destination), train=True)

    def cancel(self):
        if self.worker:
            self.worker.stopping.set()
            self.status.setText(
                "Cancellation requested. Completed outputs are kept for resume; atomic publication may finish first."
            )
