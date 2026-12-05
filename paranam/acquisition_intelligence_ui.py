"""Non-destructive acquisition intelligence planning dialog."""

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QGroupBox,
    QMessageBox,
    QLabel,
    QSpinBox,
    QDoubleSpinBox,
    QComboBox,
    QPushButton,
    QDialogButtonBox,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QProgressBar,
    QScrollArea,
    QAbstractItemView,
    QInputDialog,
    QWidget,
)

from .acquisition_session import plan_session
from .acquisition_manual_editor import ManualAcquisitionEditor
from .hardware_profile_store import HardwareProfileStore
from .hardware_registry import (
    validate_profile,
    triaxis_v1,
)

from .acquisition_session_store import (
    AcquisitionSessionStore,
    fingerprint,
)

from .acquisition_progress_store import (
    AcquisitionProgressStore,
)


class AcquisitionIntelligenceDialog(QDialog):

    def __init__(
        self,
        preview,
        parent=None,
        *,
        source_project=None,
        session_store=None,
    ):

        super().__init__(parent)

        self.preview = preview
        self.source_project = source_project
        self.session_store = session_store
        self.saved_session_id = None

        self.source_fingerprint = (
            fingerprint(source_project.model_dump(mode="json"))
            if source_project is not None
            else None
        )
        self.plan = None
        self.weights = {}
        self.manual_editor = None

        self.hardware_profile = None

        for device in preview.context.hardware:

            profile = device.get("parameter_profile")

            if profile:
                validate_profile(profile)
                self.hardware_profile = profile
                break

        self.setWindowTitle("SLY Acquisition Studio")
        self.resize(1000, 740)

        layout = QVBoxLayout(self)

        layout.addWidget(QLabel(
            "<h2>Acquisition Studio</h2>"
        ))

        domain_summary = QLabel(
            f"Target dimensions: {len(preview.axes)} | "
            f"Theoretical grid: {preview.total_combinations} | "
            f"Historical candidates: "
            f"{preview.historical_candidates}"
        )

        domain_summary.setWordWrap(True)
        layout.addWidget(domain_summary)

        settings_layout = QHBoxLayout()
        layout.addLayout(settings_layout)

        session_group = QGroupBox("Session Settings")
        form = QFormLayout(session_group)
        form.setSpacing(6)

        weights_group = QGroupBox("Parameter Weights")

        weights_layout = QVBoxLayout(weights_group)

        weights_scroll = QScrollArea()
        weights_scroll.setWidgetResizable(True)
        weights_scroll.setMinimumHeight(100)
        weights_scroll.setMaximumHeight(220)

        weights_content = QWidget()

        weights_form = QFormLayout(weights_content)
        weights_form.setSpacing(6)

        weights_scroll.setWidget(weights_content)
        weights_layout.addWidget(weights_scroll)

        settings_layout.addWidget(session_group, 1)
        settings_layout.addWidget(weights_group, 1)

        self.strategy = QComboBox()

        self.strategy.addItem(
            "Intelligent — Neutral exploration",
            "smart",
        )

        self.strategy.addItem(
            "Assisted — User preferences",
            "assisted",
        )

        self.strategy.addItem(
            "Manual — Build your own plan",
            "manual",
        )

        self.strategy.addItem(
            "Exhaustive — All eligible coordinates",
            "exhaustive",
        )

        form.addRow("Strategy", self.strategy)

        self.preference_strength = QSpinBox()
        self.preference_strength.setRange(0, 100)
        self.preference_strength.setSuffix(" %")
        self.preference_strength.setValue(50)
        self.preference_strength.setEnabled(False)

        form.addRow(
            "Training preference influence",
            self.preference_strength,
        )

        self.validation_preference_strength = QSpinBox()
        self.validation_preference_strength.setRange(0, 100)
        self.validation_preference_strength.setSuffix(" %")
        self.validation_preference_strength.setValue(0)
        self.validation_preference_strength.setEnabled(False)

        form.addRow(
            "Validation preference influence",
            self.validation_preference_strength,
        )

        self.profile_status = QLabel()

        self.profile_status.setWordWrap(True)

        self.profile_status.setText(
            "Rig Context profile — revision "
            + str(self.hardware_profile["revision"])
            if self.hardware_profile is not None
            else "No hardware profile associated"
        )

        form.addRow(self.profile_status)

        self.load_profile_button = QPushButton(
            "Select / Update Hardware Profile"
        )

        self.load_profile_button.setEnabled(True)

        self.load_profile_button.clicked.connect(
            self.load_latest_profile
        )

        form.addRow(self.load_profile_button)

        self.budget = QSpinBox()
        self.budget.setRange(
            0, min(50000, preview.theoretical_remaining)
        )
        self.budget.setValue(
            min(15, self.budget.maximum())
        )

        form.addRow("Session budget", self.budget)

        self.validation = QSpinBox()
        self.validation.setRange(
            0, self.budget.value()
        )
        self.validation.setValue(
            min(3, self.budget.value())
        )

        form.addRow(
            "New validation captures",
            self.validation,
        )

        for name in preview.axes:

            editor = QDoubleSpinBox()
            editor.setRange(0.1, 10.0)
            editor.setDecimals(2)
            editor.setSingleStep(0.1)
            editor.setValue(1.0)

            self.weights[name] = editor

            weights_form.addRow(
                name,
                editor,
            )

        controls = QHBoxLayout()
        layout.addLayout(controls)

        self.generate_button = QPushButton(
            "Generate Acquisition Plan"
        )
        controls.addWidget(self.generate_button)

        reset = QPushButton("Reset Weights")
        controls.addWidget(reset)

        self.save_button = QPushButton("Save Session")
        self.save_button.setEnabled(False)
        controls.addWidget(self.save_button)

        self.save_button.clicked.connect(
            self.save_session
        )

        self.summary = QLabel(
            "Configure the next acquisition session."
        )
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)

        self.coverage = QProgressBar()
        self.coverage.setRange(0, 1000)
        self.coverage.setValue(0)
        layout.addWidget(self.coverage)

        names = list(preview.axes)

        self.table = QTableWidget(
            0, len(names) + 2
        )

        self.table.setHorizontalHeaderLabels(
            ["#", "Split"] + names
        )

        self.table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )

        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(260)

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        layout.addWidget(self.table, 1)

        edit_actions = QHBoxLayout()

        self.add_capture = QPushButton("Add")
        self.edit_capture = QPushButton("Edit")
        self.remove_capture = QPushButton("Remove")
        self.move_capture = QPushButton("Change Split")
        self.restore_plan = QPushButton("Restore Recommendations")

        self.manual_buttons = (
            self.add_capture,
            self.edit_capture,
            self.remove_capture,
            self.move_capture,
            self.restore_plan,
        )

        for button in self.manual_buttons:

            button.setEnabled(False)
            edit_actions.addWidget(button)

        layout.addLayout(edit_actions)

        self.add_capture.clicked.connect(
            self.add_manual_capture
        )

        self.edit_capture.clicked.connect(
            self.edit_manual_capture
        )

        self.remove_capture.clicked.connect(
            self.remove_manual_capture
        )

        self.move_capture.clicked.connect(
            self.move_manual_capture
        )

        self.restore_plan.clicked.connect(
            self.restore_recommendations
        )

        self.table.itemSelectionChanged.connect(
            self.update_manual_actions
        )

        notice = QLabel(
            "Planning only. Historical recordings remain "
            "candidates pending audio qualification. "
            "No capture, training or project creation."
        )
        notice.setWordWrap(True)
        layout.addWidget(notice)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Close
        )
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.budget.valueChanged.connect(
            self.budget_changed
        )
        self.validation.valueChanged.connect(
            self.invalidate_plan
        )
        self.strategy.currentIndexChanged.connect(
            self.strategy_changed
        )

        for editor in self.weights.values():
            editor.valueChanged.connect(
                self.invalidate_plan
            )

        self.preference_strength.valueChanged.connect(
            self.invalidate_plan
        )

        self.validation_preference_strength.valueChanged.connect(
            self.invalidate_plan
        )

        reset.clicked.connect(self.reset_weights)
        self.generate_button.clicked.connect(
            self.generate_plan
        )

    def load_latest_profile(self):

        try:

            store = HardwareProfileStore()

            if self.hardware_profile is None:

                default = triaxis_v1()

                selection, accepted = QInputDialog.getItem(
                    self,
                    "Select Hardware Profile",
                    "Select the hardware used for this session:",
                    ["Mesa Boogie TriAxis V1"],
                    0,
                    False,
                )

                if not accepted:
                    return

                answer = QMessageBox.question(
                    self,
                    "Confirm Hardware Association",
                    "Confirm that this session uses a physical "
                    "Mesa Boogie TriAxis with V1 firmware. "
                    "Historical Rig Contexts will remain unchanged.",
                )

                if answer != QMessageBox.StandardButton.Yes:
                    return

                latest = store.latest(default["profile_id"])

                self.hardware_profile = (
                    latest if latest is not None
                    else default
                )

                self.profile_status.setText(
                    ("Central registry" if latest is not None
                     else "Provisional built-in profile")
                    + " — revision "
                    + str(self.hardware_profile["revision"])
                )

                self.invalidate_plan()
                return

            latest = store.latest(
                self.hardware_profile["profile_id"]
            )

            if latest is None:
                self.profile_status.setText(
                    "No saved revision found"
                )
                return

            self.hardware_profile = latest

            self.profile_status.setText(
                "Central registry — revision "
                + str(latest["revision"])
            )

            self.invalidate_plan()

        except (OSError, ValueError, KeyError) as error:

            QMessageBox.warning(
                self,
                "Hardware Profile",
                str(error),
            )

    def invalidate_plan(self, *_):

        self.manual_editor = None
        self.update_manual_actions()

        self.save_button.setEnabled(False)
        self.saved_session_id = None
        self.plan = None
        self.table.setRowCount(0)
        self.coverage.setValue(0)
        self.coverage.setFormat(
            "Generate a new plan"
        )
        self.summary.setText(
            "Settings changed. Generate a new plan."
        )

    def budget_changed(self, *_):

        self.validation.setMaximum(
            self.budget.value()
        )
        self.invalidate_plan()

    def strategy_changed(self, *_):

        exhaustive = (
            self.strategy.currentData()
            == "exhaustive"
        )

        mode = self.strategy.currentData()

        self.preference_strength.setEnabled(
            mode == "assisted"
        )

        self.validation_preference_strength.setEnabled(
            mode == "assisted"
        )

        self.budget.setEnabled(
            not exhaustive and mode != "manual"
        )

        self.validation.setEnabled(
            mode != "manual"
        )

        if exhaustive:
            self.budget.setValue(
                self.budget.maximum()
            )

        self.invalidate_plan()

    def reset_weights(self):

        for editor in self.weights.values():
            editor.setValue(1.0)

        self.invalidate_plan()

    def generate_plan(self, *_):

        self.invalidate_plan()

        try:

            mode = self.strategy.currentData()

            if mode == "assisted" and self.hardware_profile is None:

                raise ValueError(
                    "Associate a hardware profile to use "
                    "assisted recommendations."
                )

            budget = (
                0 if mode == "manual"
                else self.budget.value()
            )

            validation_count = (
                0 if mode == "manual"
                else self.validation.value()
            )

            self.plan = plan_session(
                self.preview.project,
                self.preview.historical_train,
                self.preview.historical_validation,
                budget,
                validation_count=validation_count,
                hardware_profile=self.hardware_profile,
                preference_strength=(
                    self.preference_strength.value() / 100
                    if mode == "assisted" else 0
                ),
                validation_preference_strength=(
                    self.validation_preference_strength.value() / 100
                    if mode == "assisted" else 0
                ),
                weights={
                    name: editor.value()
                    for name, editor
                    in self.weights.items()
                },
            )

            plan = self.plan

            plan.planning_metadata["strategy"] = mode
            plan.planning_metadata["policy"] = "human-in-control"

            self.manual_editor = ManualAcquisitionEditor(
                self.preview.project,
                plan,
                existing_train=self.preview.historical_train,
                existing_validation=self.preview.historical_validation,
                hardware_profile=self.hardware_profile,
            )

            self.render_plan()

        except (ValueError, TypeError, KeyError) as exc:

            self.save_button.setEnabled(False)
            self.plan = None
            self.table.setRowCount(0)
            self.coverage.setValue(0)
            self.coverage.setFormat("Invalid plan")
            self.summary.setText(str(exc))


    def render_plan(self):

        plan = self.plan

        if plan is None:
            return

        proposals = [
            ("Train", point)
            for point in plan.train
        ] + [
            ("Validation", point)
            for point in plan.validation
        ]

        # Limit rendered rows without discarding the plan.
        displayed = proposals[:2000]

        self.table.setRowCount(len(displayed))

        for row, (split, point) in enumerate(displayed):

            values = [
                row + 1,
                split,
            ] + [
                point[name]
                for name in self.preview.axes
            ]

            for column, value in enumerate(values):

                self.table.setItem(
                    row,
                    column,
                    QTableWidgetItem(str(value)),
                )

        total = self.preview.total_combinations

        potential = (
            self.preview.historical_candidates
            + plan.planned_count
        )

        ratio = potential / total if total else 0

        self.coverage.setValue(
            min(1000, round(ratio * 1000))
        )

        self.coverage.setFormat(
            f"{ratio * 100:.1f}% potential coverage"
        )

        self.summary.setText(
            f"Historical candidates — "
            f"Train: {plan.existing_train} | "
            f"Validation: {plan.existing_validation}\n"
            f"New captures — "
            f"Train: {len(plan.train)} | "
            f"Validation: {len(plan.validation)} | "
            f"Remaining: {plan.remaining_after_session}\n"
            f"Displayed proposals: "
            f"{len(displayed)} / {plan.planned_count}"
        )

        self.save_button.setEnabled(
            self.source_project is not None
            and plan.planned_count > 0
        )


        self.update_manual_actions()

    def update_manual_actions(self, *_):

        active = self.manual_editor is not None

        selected = (
            active
            and len(
                self.table.selectionModel().selectedRows()
            ) == 1
        )

        self.add_capture.setEnabled(active)
        self.edit_capture.setEnabled(selected)
        self.remove_capture.setEnabled(selected)
        self.move_capture.setEnabled(selected)
        self.restore_plan.setEnabled(
            active and bool(self.manual_editor.history)
        )

    def selected_capture(self):

        rows = self.table.selectionModel().selectedRows()

        if len(rows) != 1:
            raise ValueError("Select one capture.")

        row = rows[0].row()

        training = len(self.manual_editor.plan.train)

        if row < training:
            return "train", row

        return "validation", row - training

    def coordinate_dialog(
        self,
        *,
        point=None,
        split="train",
    ):

        dialog = QDialog(self)
        dialog.setWindowTitle("Acquisition Coordinates")
        dialog.resize(440, 340)

        layout = QVBoxLayout(dialog)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)

        content = QWidget()
        form = QFormLayout(content)

        split_editor = QComboBox()
        split_editor.addItem("Training", "train")
        split_editor.addItem("Validation", "validation")

        split_editor.setCurrentIndex(
            0 if split == "train" else 1
        )

        form.addRow("Capture split", split_editor)

        editors = {}

        for name, axis in self.preview.axes.items():

            editor = QComboBox()

            for value in axis:
                editor.addItem(str(value), value)

            if point is not None:

                index = editor.findData(point[name])

                if index >= 0:
                    editor.setCurrentIndex(index)

            editors[name] = editor
            form.addRow(name, editor)

        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )

        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)

        layout.addWidget(buttons)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None

        return (
            split_editor.currentData(),
            {
                name: editor.currentData()
                for name, editor in editors.items()
            },
        )

    def confirm_coordinates(self, point):

        from numbers import Real

        from .hardware_acquisition_policy import (
            require_physical_compatibility,
        )

        if self.hardware_profile is None:
            return True

        assessments = require_physical_compatibility(
            self.hardware_profile,
            {
                name: value
                for name, value in point.items()
                if isinstance(value, Real)
                and not isinstance(value, bool)
            },
        )

        warnings = [
            f"{item.parameter}={item.value:g}: "
            + item.message
            for item in assessments.values()
            if item.status != "confirmed"
        ]

        if not warnings:
            return True

        answer = QMessageBox.question(
            self,
            "Physical Verification",
            "\n".join(warnings)
            + "\n\nContinue with these coordinates?",
        )

        return answer == QMessageBox.StandardButton.Yes

    def refresh_manual_plan(self):

        self.plan = self.manual_editor.finalize()

        self.saved_session_id = None

        self.render_plan()

    def add_manual_capture(self):

        try:

            result = self.coordinate_dialog()

            if result is None:
                return

            split, point = result

            if not self.confirm_coordinates(point):
                return

            self.manual_editor.add(split, point)
            self.refresh_manual_plan()

        except (ValueError, TypeError, KeyError) as error:

            QMessageBox.warning(
                self, "Add Capture", str(error)
            )

    def edit_manual_capture(self):

        from copy import deepcopy

        try:

            split, index = self.selected_capture()

            result = self.coordinate_dialog(
                point=self.manual_editor.rows(split)[index],
                split=split,
            )

            if result is None:
                return

            target, point = result

            if not self.confirm_coordinates(point):
                return

            candidate = deepcopy(self.manual_editor)

            candidate.replace(split, index, point)

            if target != split:
                candidate.move(split, index, target)

            self.manual_editor = candidate

            self.refresh_manual_plan()

        except (ValueError, TypeError, KeyError, IndexError) as error:

            QMessageBox.warning(
                self, "Edit Capture", str(error)
            )

    def remove_manual_capture(self):

        try:

            split, index = self.selected_capture()

            self.manual_editor.remove(split, index)
            self.refresh_manual_plan()

        except (ValueError, IndexError) as error:

            QMessageBox.warning(
                self, "Remove Capture", str(error)
            )

    def move_manual_capture(self):

        try:

            split, index = self.selected_capture()

            target = (
                "validation"
                if split == "train"
                else "train"
            )

            self.manual_editor.move(
                split, index, target
            )

            self.refresh_manual_plan()

        except (ValueError, IndexError) as error:

            QMessageBox.warning(
                self, "Change Split", str(error)
            )

    def restore_recommendations(self):

        answer = QMessageBox.question(
            self,
            "Restore Recommendations",
            "Discard manual changes and restore the original plan?",
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        self.manual_editor.reset()

        self.refresh_manual_plan()


    def save_session(self, *_):

        if (
            self.plan is None
            or self.source_project is None
            or self.plan.planned_count == 0
        ):
            return

        try:

            if (
                self.saved_session_id is None
                and self.strategy.currentData() != "manual"
                and self.plan.planned_count
                > self.plan.requested_budget
            ):

                answer = QMessageBox.question(
                    self,
                    "Session Budget",
                    f"Initial budget: {self.plan.requested_budget}"
                    + f"\\nFinal selection: {self.plan.planned_count}"
                    + "\\n\\nSave the expanded session?",
                )

                if answer != QMessageBox.StandardButton.Yes:
                    return

            current_fingerprint = fingerprint(
                self.source_project.model_dump(mode="json")
            )

            if current_fingerprint != self.source_fingerprint:

                raise ValueError(
                    "Source project changed. "
                    "Reopen Progressive Enrichment."
                )

            if self.session_store is None:
                self.session_store = AcquisitionSessionStore()

            store = self.session_store

            if self.saved_session_id is None:

                self.saved_session_id = store.create(
                    source_project=self.source_project.name,
                    source_fingerprint=self.source_fingerprint,
                    target_context=self.preview.context,
                    target_project=self.preview.project,
                    plan=self.plan,
                    weights={
                        name: editor.value()
                        for name, editor
                        in self.weights.items()
                    },
                )

            progress = AcquisitionProgressStore(store)

            progress.initialize(self.saved_session_id)

            self.save_button.setEnabled(False)

            QMessageBox.information(
                self,
                "Session saved",
                f"Session: {self.saved_session_id}\\n"
                f"Planned captures: {self.plan.planned_count}\\n"
                f"Storage: {store.root}\\n\\n"
                "Planning only. Audio qualification required.",
            )

        except (OSError, ValueError, TypeError, KeyError) as exc:

            QMessageBox.warning(
                self,
                "Session save failed",
                str(exc),
            )
