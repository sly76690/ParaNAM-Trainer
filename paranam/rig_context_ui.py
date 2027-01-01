"""Native Qt interface for the SLY Rig Context Registry."""

import json

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QLabel,
    QPushButton,
    QLineEdit,
    QPlainTextEdit,
    QComboBox,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QSplitter,
    QScrollArea,
)

from PySide6.QtCore import Qt

from PySide6.QtWidgets import QTabWidget, QSizePolicy
from PySide6.QtCore import Qt
from .rig_context import RigContext
from .rig_project_import import import_current_project
from .rig_provenance_ui import RigProvenanceInspector
from pathlib import Path

from .rig_historical_recovery import recover_historical_context
from .rig_historical_review import HistoricalReviewDialog
from .rig_parameter_editor import RigParameterEditor
from .rig_calibration_editor import RigCalibrationEditor
from .rig_hardware_editor import (
    RigHardwareEditor,
    RigSignalChainEditor,
)
from .rig_templates import (
    list_templates,
    create_from_template,
    parameter_rows,
)
from .rig_context_registry import RigContextRegistry
from .rig_context_binding import (
    PROJECT_KEY,
    activate_context,
    active_reference,
)


class RigContextDialog(QDialog):

    def __init__(self, workspace, parent=None, registry=None):

        super().__init__(parent)

        self.workspace = workspace
        self.registry = registry or RigContextRegistry()
        self.current = None

        self.setWindowTitle("SLY Rig Context")
        self.resize(1200, 740)

        layout = QVBoxLayout(self)

        title = QLabel("Rig Context Manager")
        title.setObjectName("title")
        layout.addWidget(title)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.contexts = QListWidget()
        self.contexts.setMinimumWidth(240)
        splitter.addWidget(self.contexts)

        from PySide6.QtWidgets import QWidget

        editor = QWidget()
        form = QFormLayout(editor)

        self.template_selector = QComboBox()

        for identity, label in list_templates():
            self.template_selector.addItem(label, identity)

        self.template_button = QPushButton("Load Template")

        template_actions = QHBoxLayout()
        template_actions.addWidget(self.template_selector, 1)
        template_actions.addWidget(self.template_button)

        self.import_button = QPushButton("Import Current Project")
        template_actions.addWidget(self.import_button)

        self.import_button.clicked.connect(
            self.import_project_context
        )

        form.addRow("Rig template", template_actions)

        self.name = QLineEdit()
        form.addRow("Context name", self.name)

        self.hardware = RigHardwareEditor()


        self.parameters = RigParameterEditor()


        self.chain = RigSignalChainEditor()


        self.calibration = RigCalibrationEditor()


        self.evidence = QPlainTextEdit()

        self.verification = QComboBox()
        self.verification.addItems([
            "unverified",
            "documented",
            "verified",
        ])


        for widget in (
            self.evidence,
        ):
            widget.setMinimumHeight(45)
            widget.setMaximumHeight(100)

        # Structured editor tabs.
        self.tabs = QTabWidget()

        self.tabs.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )

        self.tabs.setDocumentMode(True)

        for label, widget in (
            ("Hardware", self.hardware),
            ("Parameters", self.parameters),
            ("Signal chain", self.chain),
            ("Calibration", self.calibration),
        ):
            widget.setSizePolicy(
                QSizePolicy.Policy.Expanding,
                QSizePolicy.Policy.Expanding,
            )

            self.tabs.addTab(widget, label)

        # Move existing evidence and verification into Notes.
        notes_page = QWidget()
        notes_layout = QVBoxLayout(notes_page)

        notes_layout.addWidget(QLabel("Evidence / notes"))

        self.evidence.setMaximumHeight(16777215)
        self.evidence.setMinimumHeight(180)

        notes_layout.addWidget(self.evidence, 1)
        notes_layout.addWidget(QLabel("Verification"))
        notes_layout.addWidget(self.verification)

        self.provenance = RigProvenanceInspector()

        self.tabs.addTab(
            self.provenance, "Provenance"
        )

        self.tabs.addTab(notes_page, "Notes")

        self.tabs.currentChanged.connect(
            self.refresh_provenance
        )

        self.recovery_button = QPushButton(
            "Recover Historical Settings"
        )

        self.parameters.layout().addWidget(
            self.recovery_button
        )

        self.recovery_button.clicked.connect(
            self.recover_historical_settings
        )

        self.tabs.setCurrentIndex(1)

        form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )

        form.setFormAlignment(
            Qt.AlignmentFlag.AlignTop
            | Qt.AlignmentFlag.AlignLeft
        )

        form.setLabelAlignment(
            Qt.AlignmentFlag.AlignLeft
        )

        self.name.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

        form.addRow(self.tabs)

        editor.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(editor)

        splitter.addWidget(scroll)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([210, 990])

        layout.addWidget(splitter, 1)

        actions = QHBoxLayout()

        self.new_button = QPushButton("New Context")
        self.save_button = QPushButton("Save Context / Revision")
        self.activate_button = QPushButton("Activate Selected")
        self.history_button = QPushButton("History")
        close_button = QPushButton("Close")

        for button in (
            self.new_button,
            self.save_button,
            self.activate_button,
            self.history_button,
            close_button,
        ):
            actions.addWidget(button)

        layout.addLayout(actions)

        self.contexts.currentItemChanged.connect(
            self.select_context
        )

        self.template_button.clicked.connect(self.load_template)
        self.new_button.clicked.connect(self.new_context)
        self.save_button.clicked.connect(self.save_context)
        self.activate_button.clicked.connect(self.activate)
        self.history_button.clicked.connect(self.show_history)
        close_button.clicked.connect(self.accept)

        self.new_context()
        self.refresh()

    @staticmethod
    def json_text(value):
        return json.dumps(
            value,
            indent=2,
            ensure_ascii=False,
        )

    @staticmethod
    def lines(widget):
        return [
            line.strip()
            for line in widget.toPlainText().splitlines()
            if line.strip()
        ]

    @staticmethod
    def read_json(widget, expected):

        value = json.loads(widget.toPlainText())

        if not isinstance(value, expected):
            raise ValueError(
                f"Expected JSON {expected.__name__}"
            )

        return value

    def warn(self, error):

        QMessageBox.warning(
            self,
            "Rig Context",
            str(error),
        )

    def refresh(self, identity=None):

        try:

            contexts = self.registry.list_contexts()

            reference = active_reference(
                self.workspace.project,
                self.registry,
            )

            active_id = (
                reference["context_id"]
                if reference else None
            )

            self.status.setText(
                "Active context: "
                + (
                    self.registry.load(active_id).name
                    if active_id else "None"
                )
            )

            self.contexts.blockSignals(True)
            self.contexts.clear()

            selected = None

            for context in contexts:

                label = context.name

                if context.context_id == active_id:
                    label += " [ACTIVE]"

                item = QListWidgetItem(label)

                item.setData(
                    Qt.ItemDataRole.UserRole,
                    context.context_id,
                )

                self.contexts.addItem(item)

                if context.context_id == (
                    identity or active_id
                ):
                    selected = item

            self.contexts.blockSignals(False)

            if selected is not None:
                self.contexts.setCurrentItem(selected)

            elif self.contexts.count():
                self.contexts.setCurrentRow(0)

        except Exception as error:

            self.contexts.blockSignals(False)
            self.status.setText(
                f"Registry unavailable: {error}"
            )

    def new_context(self):

        self.parameters.set_native_controls([])


        self.contexts.clearSelection()
        self.current = None

        self.name.clear()
        self.hardware.set_hardware([])
        self.chain.set_chain([])
        self.calibration.set_calibration({})
        self.evidence.clear()

        self.parameters.set_rows([
            (control.name, "Variable", None)
            for control in
            self.workspace.project.control_specs()
        ])

        self.protect_current_project_controls()

        self.verification.setCurrentText("unverified")
        self.activate_button.setEnabled(False)
        self.history_button.setEnabled(False)

    def protect_current_project_controls(self):

        controls = [
            {"name": control.name}
            for control in
            self.workspace.project.control_specs()
        ]

        self.parameters.set_native_controls(controls)

    def restore_native_controls(self, controls=None):

        if controls is None:

            controls = self.calibration.structured.get(
                "native_control_specs", []
            )

        self.parameters.set_native_controls(controls)

    def refresh_provenance(self, *_):

        if self.tabs.currentWidget() is not self.provenance:
            return

        # Read only preserved structured metadata.
        # Do not validate unrelated calibration edits.
        self.provenance.set_provenance(
            self.calibration.structured
        )

    def recover_historical_settings(self):

        try:

            settings = self.parameters.settings()

            eligible = settings["unknown_settings"]

            if not eligible:

                QMessageBox.information(
                    self,
                    "Historical Context Recovery",
                    "No unknown parameters to recover.",
                )

                return

            directory = Path(
                self.workspace.directory
            ).resolve()

            roots = [
                directory.parent,
                directory.parent.parent,
                directory.parent.parent / "CaptureLibrary",
            ]

            result = recover_historical_context(
                directory,
                eligible,
                search_roots=roots,
                template_id=self.template_selector.currentData(),
            )

            if result["status"] != "review_required":

                QMessageBox.warning(
                    self,
                    "Historical Context Recovery",
                    "Source recovery blocked: "
                    + result["status"],
                )

                return

            if not result["proposals"]:

                QMessageBox.information(
                    self,
                    "Historical Context Recovery",
                    "No documented fixed settings found.",
                )

                return

            dialog = HistoricalReviewDialog(
                result, self
            )

            if not dialog.exec():
                return

            confirmed = dialog.confirmed_settings()

            if not confirmed:
                return

            table = self.parameters.table

            applied = {}

            for row in range(table.rowCount()):

                name = table.item(row, 0).text()

                status = table.cellWidget(row, 1)

                if name not in confirmed:
                    continue

                if status.currentText() != "Unknown":
                    continue

                status.setCurrentText("Fixed")

                table.cellWidget(
                    row, 3
                ).setCurrentText("Number")

                table.item(
                    row, 2
                ).setText(str(confirmed[name]))

                applied[name] = confirmed[name]

            if applied:

                from datetime import datetime, timezone
                from copy import deepcopy

                previous = self.calibration.structured.get(
                    "historical_recovery", {}
                )

                history = deepcopy(
                    previous.get("reviews", [])
                )

                review = {
                    "reviewed_at": datetime.now(
                        timezone.utc
                    ).isoformat(),
                    "source": result["source"],
                    "source_verification": deepcopy(
                        result.get("verification")
                    ),
                    "confirmed_settings": deepcopy(applied),
                    "original_notes": result.get("notes", ""),
                    "original_proposals": deepcopy(
                        result["proposals"]
                    ),
                    "scope": "context_draft_only",
                    "capture_bindings_modified": False,
                }

                history.append(review)

                self.calibration.structured[
                    "historical_recovery"
                ] = {
                    "schema_version": 1,
                    "reviews": history,
                }

                self.refresh_provenance()


                evidence = [
                    "",
                    "HISTORICAL SETTINGS REVIEW",
                    "Reviewed at: "
                    + datetime.now(timezone.utc).isoformat(),
                    "Source: " + result["source"],
                    "Scope: user-confirmed context draft only.",
                    "Existing capture bindings unchanged.",
                ]

                for proposal in result["proposals"]:

                    name = proposal["parameter"]

                    if name not in applied:
                        continue

                    evidence.append(
                        f"{name}: {applied[name]}"
                        f' | original evidence: '
                        f'{proposal["evidence"]}'
                    )

                self.evidence.appendPlainText(
                    chr(10).join(evidence)
                )

                self.verification.setCurrentText(
                    "unverified"
                )

            QMessageBox.information(
                self,
                "Historical Context Recovery",
                f"{len(applied)} settings applied to draft."
                + chr(10)
                + "No project or capture has been modified.",
            )

        except Exception as error:

            self.warn(error)

    def import_project_context(self):

        try:

            result = import_current_project(
                self.workspace,
                self.template_selector.currentData(),
            )

            context = result["context"]

            controls = result["controls"]
            provenance = result["provenance"]

            preview = [
                "Project: " + context.name,
                "",
                "VARIABLE CONTROLS",
            ]

            for control in controls:

                preview.append(
                    f'{control["name"]}: '
                    f'{control.get("min", "?")} - '
                    f'{control.get("max", "?")} '
                    f'(step {control.get("step", "?")})'
                )

            preview.extend([
                "",
                "CAPTURE PROVENANCE",
            ])

            for key, value in provenance["counts"].items():
                preview.append(f"{key}: {value}")

            preview.extend([
                "",
                "HISTORICAL NOTES",
                result["historical_notes"],
                "",
                "Import as an unverified draft?",
                "Unsaved editor changes will be replaced.",
                "No original captures will be modified.",
            ])

            answer = QMessageBox.question(
                self,
                "Import Current Project",
                chr(10).join(preview),
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )

            if answer != QMessageBox.StandardButton.Yes:
                return

            self.new_context()

            self.name.setText(context.name)

            self.hardware.set_hardware(context.hardware)

            self.parameters.set_rows(
                parameter_rows(context)
            )

            # Preserve native control ranges and provenance
            # as structured reference metadata.

            calibration = dict(context.calibration)

            calibration["native_control_specs"] = controls
            calibration["capture_provenance"] = provenance
            calibration["native_audio_configuration"] = (
                result["audio_configuration"]
            )

            self.calibration.set_calibration(calibration)

            self.chain.set_chain(context.signal_chain)

            self.evidence.setPlainText(
                chr(10).join(context.evidence)
            )

            self.verification.setCurrentText("unverified")

            self.restore_native_controls(controls)

            self.tabs.setCurrentIndex(1)

        except Exception as error:
            self.warn(error)

    def load_template(self):

        answer = QMessageBox.question(
            self,
            "Load Rig Template",
            "Start a new context from this template?"
            + chr(10)
            + "Unsaved editor changes will be discarded.",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:

            context = create_from_template(
                self.template_selector.currentData(),
                [
                    control.name
                    for control in
                    self.workspace.project.control_specs()
                ],
            )

            self.new_context()

            self.name.setText(context.name)

            self.hardware.set_hardware(
                context.hardware
            )

            self.parameters.set_rows(
                parameter_rows(context)
            )

            self.protect_current_project_controls()

        except Exception as error:
            self.warn(error)

    def select_context(self, item, previous=None):

        if item is None:
            return

        try:

            identity = item.data(
                Qt.ItemDataRole.UserRole
            )

            context = self.registry.load(identity)
            self.current = context

            self.name.setText(context.name)

            self.hardware.set_hardware(
                context.hardware
            )

            self.parameters.set_rows(
                parameter_rows(context)
            )

            self.chain.set_chain(
                context.signal_chain
            )

            self.calibration.set_calibration(
                context.calibration
            )

            self.restore_native_controls()


            self.evidence.setPlainText(
                chr(10).join(
                    str(value)
                    for value in context.evidence
                )
            )

            self.verification.setCurrentText(
                context.verification
            )

            self.activate_button.setEnabled(True)
            self.history_button.setEnabled(True)

        except Exception as error:

            self.current = None
            self.activate_button.setEnabled(False)
            self.history_button.setEnabled(False)
            self.warn(error)

    def save_context(self):

        try:

            values = {
                "name": self.name.text().strip(),
                "hardware": self.hardware.hardware(),
                **self.parameters.settings(),
                "signal_chain": self.chain.chain(),
                "calibration": self.calibration.calibration(),
            }

            if self.current is None:

                context = RigContext(
                    **values,
                    evidence=self.lines(self.evidence),
                    verification=self.verification.currentText(),
                ).validate()

            else:

                context = self.current.revise(**values)

                # Revisions must be reviewed independently.
                context.verification = "unverified"
                context.evidence = []
                context.validate()

            answer = QMessageBox.question(
                self,
                "Save Rig Context",
                "Register this configuration permanently?"
                + chr(10)
                + "Existing contexts will not be overwritten.",
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )

            if answer != QMessageBox.StandardButton.Yes:
                return

            self.registry.register(context)
            self.refresh(context.context_id)

        except Exception as error:
            self.warn(error)

    def activate(self):

        if self.current is None:
            return

        project = self.workspace.project

        if self.workspace.plan_changed():

            self.warn(
                "Apply or discard pending plan changes first."
            )

            return

        answer = QMessageBox.question(
            self,
            "Activate Rig Context",
            "Use the selected saved context for future captures?"
            + chr(10)
            + "Unsaved editor changes are not included."
            + chr(10)
            + "Historical capture bindings will not change.",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        previous = project.user_metadata.get(PROJECT_KEY)

        try:

            activate_context(
                project,
                self.current.context_id,
                self.registry,
            )

            self.workspace.save()

        except Exception as error:

            if previous is None:
                project.user_metadata.pop(PROJECT_KEY, None)
            else:
                project.user_metadata[PROJECT_KEY] = previous

            self.warn(error)
            return

        self.refresh(self.current.context_id)

    def show_history(self):

        if self.current is None:
            return

        try:

            history = self.registry.history(
                self.current.context_id
            )

            text = (chr(10) * 2).join(
                f"{item.name} | {item.created_at}"
                + chr(10)
                + item.context_id
                for item in history
            )

            QMessageBox.information(
                self,
                "Rig Context History",
                text,
            )

        except Exception as error:
            self.warn(error)
