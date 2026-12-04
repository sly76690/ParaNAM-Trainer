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
)

from PySide6.QtCore import Qt

from .rig_context import RigContext
from .rig_parameter_editor import RigParameterEditor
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
        self.resize(1250, 920)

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

        form.addRow("Rig template", template_actions)

        self.name = QLineEdit()
        form.addRow("Context name", self.name)

        self.hardware = QPlainTextEdit()
        form.addRow("Hardware (JSON)", self.hardware)

        self.parameters = RigParameterEditor()
        form.addRow("Parameters", self.parameters)

        self.chain = QPlainTextEdit()
        form.addRow("Signal chain (JSON)", self.chain)

        self.calibration = QPlainTextEdit()
        form.addRow("Calibration (JSON)", self.calibration)

        self.evidence = QPlainTextEdit()
        form.addRow("Evidence / notes", self.evidence)

        self.verification = QComboBox()
        self.verification.addItems([
            "unverified",
            "documented",
            "verified",
        ])

        form.addRow("Verification", self.verification)

        for widget in (
            self.hardware,
            self.chain,
            self.calibration,
            self.evidence,
        ):
            widget.setMinimumHeight(45)
            widget.setMaximumHeight(100)

        splitter.addWidget(editor)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([240, 810])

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

        self.contexts.clearSelection()
        self.current = None

        self.name.clear()
        self.hardware.setPlainText("[]")
        self.chain.setPlainText("[]")
        self.calibration.setPlainText("{}")
        self.evidence.clear()

        self.parameters.set_rows([
            (control.name, "Variable", None)
            for control in
            self.workspace.project.control_specs()
        ])

        self.verification.setCurrentText("unverified")
        self.activate_button.setEnabled(False)
        self.history_button.setEnabled(False)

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

            self.hardware.setPlainText(
                self.json_text(context.hardware)
            )

            self.parameters.set_rows(
                parameter_rows(context)
            )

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

            self.hardware.setPlainText(
                self.json_text(context.hardware)
            )

            self.parameters.set_rows(
                parameter_rows(context)
            )

            self.chain.setPlainText(
                self.json_text(context.signal_chain)
            )

            self.calibration.setPlainText(
                self.json_text(context.calibration)
            )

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
                "hardware": self.read_json(
                    self.hardware, list
                ),
                **self.parameters.settings(),
                "signal_chain": self.read_json(
                    self.chain, list
                ),
                "calibration": self.read_json(
                    self.calibration, dict
                ),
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
