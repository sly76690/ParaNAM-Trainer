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
)

from .acquisition_session import plan_session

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

        self.setWindowTitle("Acquisition Intelligence")
        self.resize(1000, 740)

        layout = QVBoxLayout(self)

        layout.addWidget(QLabel(
            "<h2>SLY Acquisition Intelligence</h2>"
        ))

        layout.addWidget(QLabel(
            f"Target dimensions: {len(preview.axes)} | "
            f"Theoretical grid: {preview.total_combinations} | "
            f"Historical candidates: "
            f"{preview.historical_candidates}"
        ))

        settings_layout = QHBoxLayout()
        layout.addLayout(settings_layout)

        session_group = QGroupBox("Session Settings")
        form = QFormLayout(session_group)
        form.setSpacing(6)

        weights_group = QGroupBox("Parameter Weights")
        weights_form = QFormLayout(weights_group)
        weights_form.setSpacing(6)

        settings_layout.addWidget(session_group, 1)
        settings_layout.addWidget(weights_group, 1)

        self.strategy = QComboBox()

        self.strategy.addItem(
            "Smart Sampling — Weighted Maximin",
            "smart",
        )

        self.strategy.addItem(
            "Exhaustive — All eligible coordinates",
            "exhaustive",
        )

        form.addRow("Strategy", self.strategy)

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

        layout.addWidget(self.table, 1)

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

        reset.clicked.connect(self.reset_weights)
        self.generate_button.clicked.connect(
            self.generate_plan
        )

    def invalidate_plan(self, *_):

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

        self.budget.setEnabled(not exhaustive)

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

            self.plan = plan_session(
                self.preview.project,
                self.preview.historical_train,
                self.preview.historical_validation,
                self.budget.value(),
                validation_count=self.validation.value(),
                weights={
                    name: editor.value()
                    for name, editor
                    in self.weights.items()
                },
            )

            plan = self.plan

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

        except (ValueError, TypeError, KeyError) as exc:

            self.save_button.setEnabled(False)
            self.plan = None
            self.table.setRowCount(0)
            self.coverage.setValue(0)
            self.coverage.setFormat("Invalid plan")
            self.summary.setText(str(exc))


    def save_session(self, *_):

        if (
            self.plan is None
            or self.source_project is None
            or self.plan.planned_count == 0
        ):
            return

        try:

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
