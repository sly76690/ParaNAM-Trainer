"""SLY User First — acquisition range configuration."""

from copy import deepcopy
from math import prod

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QWidget, QFrame, QLabel,
    QPushButton, QScrollArea, QSpinBox,
    QVBoxLayout, QHBoxLayout, QGridLayout,
    QProgressBar,
)

from .hardware_acquisition_policy import preferred_positions
from .sly_profile_library import profile_name
from .sly_dialogs import confirm


class AcquisitionAxisCard(QFrame):

    def __init__(
        self,
        name,
        values,
        parameter,
        on_change,
        parent=None,
    ):

        super().__init__(parent)

        self.name = name
        self.values = sorted(set(values))
        self.parameter = deepcopy(parameter)
        self.on_change = on_change

        self.confirmed = set(
            parameter["confirmed_values"]
        )

        self.preferred = (
            set(preferred_positions(parameter))
            & set(self.values)
        )

        self.selected = (
            set(self.preferred)
            if len(self.preferred) >= 2
            else set(self.values)
        )

        self.buttons = {}
        self.columns = 0

        self.setObjectName("acquisitionAxisCard")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 14, 15, 12)
        layout.setSpacing(10)

        heading = QHBoxLayout()

        title = QLabel(name)

        title.setStyleSheet(
            "color: #F0F2F5;"
            "font-size: 17px;"
            "font-weight: 600;"
            "background: transparent;"
        )

        heading.addWidget(title, 1)

        self.count = QLabel()

        self.count.setStyleSheet(
            "color: #BBD972;"
            "background: transparent;"
        )

        heading.addWidget(self.count)

        layout.addLayout(heading)

        self.grid = QGridLayout()
        self.grid.setSpacing(7)

        for value in self.values:

            label = f"{value:g}"

            if value not in self.confirmed:
                label += " *"

            button = QPushButton(label)
            button.setCheckable(True)
            button.setMinimumHeight(36)

            button.setCursor(
                Qt.CursorShape.PointingHandCursor
            )

            button.setToolTip(
                "Physically confirmed"
                if value in self.confirmed
                else "Physical position not yet verified"
            )

            button.clicked.connect(
                lambda checked, v=value:
                self.toggle_position(v, checked)
            )

            self.buttons[value] = button

        layout.addLayout(self.grid)

        actions = QHBoxLayout()

        for label, callback in (
            ("Preferred", self.select_preferred),
            ("Confirmed", self.select_confirmed),
            ("Select all", self.select_all),
            ("Clear", self.clear_selection),
        ):

            button = QPushButton(label)

            button.setObjectName("axisAction")
            button.clicked.connect(callback)

            actions.addWidget(button)

        actions.addStretch(1)

        layout.addLayout(actions)

        self.setStyleSheet("""
            QFrame#acquisitionAxisCard {
                background: #1C2026;
                border: none;
                border-radius: 12px;
            }

            QPushButton#axisAction {
                background: transparent;
                border: none;
                color: #939BA7;
                padding: 5px 3px;
                font-size: 12px;
            }

            QPushButton#axisAction:hover {
                color: #BBD972;
            }
        """)

        self.reflow(7)
        self.refresh()

    def reflow(self, columns):

        if columns == self.columns:
            return

        while self.grid.count():
            self.grid.takeAt(0)

        self.columns = columns

        for index, button in enumerate(
            self.buttons.values()
        ):

            self.grid.addWidget(
                button,
                index // columns,
                index % columns,
            )

        for column in range(7):

            self.grid.setColumnStretch(
                column,
                1 if column < columns else 0,
            )

    def resizeEvent(self, event):

        super().resizeEvent(event)

        if not hasattr(self, "grid"):
            return

        width = event.size().width()

        columns = (
            3 if width < 330
            else 4 if width < 440
            else 5 if width < 560
            else 7
        )

        self.reflow(columns)

    def toggle_position(self, value, checked):

        if checked:
            self.selected.add(value)
        else:
            self.selected.discard(value)

        self.refresh()
        self.on_change()

    def set_selection(self, values):

        self.selected = (
            set(values) & set(self.values)
        )

        self.refresh()
        self.on_change()

    def select_preferred(self):
        self.set_selection(self.preferred)

    def select_confirmed(self):
        self.set_selection(self.confirmed)

    def select_all(self):
        self.set_selection(self.values)

    def clear_selection(self):
        self.set_selection([])

    def refresh(self):

        self.count.setText(
            f"{len(self.selected)} positions"
        )

        for value, button in self.buttons.items():

            selected = value in self.selected
            confirmed = value in self.confirmed

            background = (
                "#293C2B" if selected else "#30353D"
            )

            foreground = (
                "#BBD972" if selected else "#939BA7"
            )

            border = (
                "#839C53" if selected and confirmed
                else "#A18B62" if selected
                else "transparent"
            )

            button.setChecked(selected)

            button.setStyleSheet(
                f"background: {background};"
                f"color: {foreground};"
                f"border: 1px solid {border};"
                "border-radius: 7px;"
                "font-weight: 500;"
                "padding: 6px;"
            )


class AcquisitionConfigurationDialog(QDialog):

    def __init__(self, configuration, parent=None):

        super().__init__(parent)

        self.configuration = deepcopy(configuration)

        if self.configuration["intention"] != "pnam":
            raise ValueError("PNAM configuration required")

        self.profile = self.configuration["hardware_profile"]
        self.acquisition = None
        self.axis_cards = {}

        self.setWindowTitle("Create a PNAM")
        self.resize(820, 780)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        breadcrumb = QLabel(
            "CREATE A PNAM / ACQUISITION"
        )

        breadcrumb.setStyleSheet(
            "color: #BBD972;"
            "font-size: 11px;"
        )

        root.addWidget(breadcrumb)

        title = QLabel("Choose your modelling range")

        title.setWordWrap(True)

        title.setStyleSheet(
            "font-size: 26px;"
            "font-weight: 600;"
            "color: #F0F2F5;"
        )

        root.addWidget(title)

        subtitle = QLabel(
            profile_name(self.profile)
            + " · Select the positions you want to explore."
        )

        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("color: #939BA7;")

        root.addWidget(subtitle)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()

        rows = QVBoxLayout(content)
        rows.setContentsMargins(0, 0, 5, 0)
        rows.setSpacing(12)

        for name in self.configuration["variable_settings"]:

            card = AcquisitionAxisCard(
                name,
                self.configuration["physical_axes"][name],
                self.profile["parameters"][name],
                self.refresh_summary,
            )

            self.axis_cards[name] = card
            rows.addWidget(card)

        rows.addStretch(1)

        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        legend = QLabel(
            "Green: selected · Grey: not selected"
            " · * Physical position not yet verified"
        )

        legend.setWordWrap(True)

        legend.setStyleSheet(
            "color: #939BA7; font-size: 12px;"
        )

        root.addWidget(legend)

        budget_panel = QFrame()

        budget_panel.setObjectName("acquisitionBudget")

        budget_panel.setStyleSheet("""
            QFrame#acquisitionBudget {
                background: #1C2026;
                border-radius: 12px;
            }

            QLabel {
                background: transparent;
            }
        """)

        budget_layout = QVBoxLayout(budget_panel)

        budget_layout.setContentsMargins(
            16, 14, 16, 14
        )

        budget_layout.setSpacing(9)

        heading = QHBoxLayout()

        label = QLabel("Acquisition budget")

        label.setStyleSheet(
            "font-size: 16px; font-weight: 600;"
        )

        heading.addWidget(label, 1)

        self.budget = QSpinBox()
        self.budget.setRange(1, 1000000)
        self.budget.setValue(15)
        self.budget.setMinimumWidth(90)
        self.budget.setSuffix(" takes")

        heading.addWidget(self.budget)

        budget_layout.addLayout(heading)

        self.combinations = QLabel()

        self.combinations.setStyleSheet(
            "font-size: 23px;"
            "font-weight: 600;"
            "color: #BBD972;"
        )

        budget_layout.addWidget(self.combinations)

        self.coverage = QProgressBar()
        self.coverage.setRange(0, 1000)
        self.coverage.setTextVisible(False)
        self.coverage.setFixedHeight(7)

        self.coverage.setStyleSheet("""
            QProgressBar {
                background: #30353D;
                border: none;
                border-radius: 3px;
            }

            QProgressBar::chunk {
                background: #BBD972;
                border-radius: 3px;
            }
        """)

        budget_layout.addWidget(self.coverage)

        self.notice = QLabel()
        self.notice.setWordWrap(True)

        self.notice.setStyleSheet(
            "color: #939BA7; font-size: 12px;"
        )

        budget_layout.addWidget(self.notice)

        root.addWidget(budget_panel)

        footer = QHBoxLayout()

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)

        footer.addWidget(cancel)
        footer.addStretch(1)

        self.continue_button = QPushButton(
            "Plan acquisition  →"
        )

        self.continue_button.setMinimumHeight(40)

        self.continue_button.setStyleSheet(
            "QPushButton {"
            "background: #BBD972;"
            "color: #101216;"
            "border: none;"
            "border-radius: 8px;"
            "padding: 10px 18px;"
            "font-weight: 600;"
            "}"
            "QPushButton:disabled {"
            "background: #293329;"
            "color: #687560;"
            "}"
        )

        self.continue_button.clicked.connect(
            self.accept_acquisition
        )

        footer.addWidget(self.continue_button)
        root.addLayout(footer)

        self.budget.valueChanged.connect(
            self.refresh_summary
        )

        self.refresh_summary()

    def selected_axes(self):

        return {
            name: sorted(card.selected)
            for name, card in self.axis_cards.items()
        }

    def total_combinations(self):

        axes = self.selected_axes()

        if not axes:
            return 0

        return prod(
            len(values) for values in axes.values()
        )

    def unverified_positions(self):

        return {
            name: sorted(
                card.selected - card.confirmed
            )
            for name, card in self.axis_cards.items()
            if card.selected - card.confirmed
        }

    def refresh_summary(self, *_):

        if not hasattr(self, "budget"):
            return

        total = self.total_combinations()

        valid_axes = bool(self.axis_cards) and all(
            len(card.selected) >= 2
            for card in self.axis_cards.values()
        )

        self.budget.blockSignals(True)

        self.budget.setMaximum(
            max(1, min(total, 1000000))
        )

        self.budget.blockSignals(False)

        budget = self.budget.value()

        ratio = budget / total if total else 0

        self.combinations.setText(
            f"{total:,} theoretical combinations"
        )

        self.coverage.setValue(
            min(1000, round(ratio * 1000))
        )

        messages = [
            f"{budget} requested captures"
            f" · {ratio * 100:.1f}% of the grid"
        ]

        if not valid_axes:

            messages.append(
                "Select at least two positions per dimension."
            )

        unverified = self.unverified_positions()

        if unverified:

            count = sum(
                len(values)
                for values in unverified.values()
            )

            messages.append(
                f"{count} selected positions still require"
                " physical verification."
            )

        messages.append(
            "Existing compatible captures will be checked"
            " during planning."
        )

        self.notice.setText("\n".join(messages))

        self.continue_button.setEnabled(valid_axes)

    def accept_acquisition(self):

        if not self.continue_button.isEnabled():
            return

        unverified = self.unverified_positions()

        if unverified:

            count = sum(
                len(values)
                for values in unverified.values()
            )

            accepted = confirm(
                self,
                "Physical verification required",
                "You can continue planning your acquisition. "
                "These positions must be verified before recording.",
                kind="warning",
                subtitle=(
                    f"{count} positions have not yet been confirmed."
                ),
                sections=unverified,
                accept_text="Continue planning",
                cancel_text="Review positions",
            )

            if not accepted:
                return

        self.acquisition = {
            **deepcopy(self.configuration),
            "acquisition_axes": self.selected_axes(),
            "requested_budget": self.budget.value(),
            "theoretical_combinations": (
                self.total_combinations()
            ),
            "unverified_positions": unverified,
        }

        self.accept()
