"""SLY Design System — reusable application dialogs."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QWidget, QFrame, QLabel,
    QPushButton, QVBoxLayout, QHBoxLayout,
    QScrollArea,
)


DIALOG_STYLES = {
    "confirm": ("#BBD972", "#293329", "✓"),
    "warning": ("#D8BC83", "#342E24", "!"),
    "error": ("#F09B9B", "#49272D", "×"),
    "information": ("#A8BCD8", "#26313F", "i"),
    "success": ("#BBD972", "#293329", "✓"),
}


class SlyDialog(QDialog):

    def __init__(
        self,
        title,
        message,
        *,
        kind="information",
        subtitle=None,
        sections=None,
        details=None,
        accept_text="Continue",
        cancel_text=None,
        parent=None,
    ):

        super().__init__(parent)

        if kind not in DIALOG_STYLES:
            raise ValueError("Invalid dialog kind")

        color, background, symbol = DIALOG_STYLES[kind]

        self.setWindowTitle(title)
        self.setMinimumWidth(360)
        self.resize(540, 300)

        root = QVBoxLayout(self)
        root.setContentsMargins(25, 24, 25, 22)
        root.setSpacing(18)

        header = QHBoxLayout()
        header.setSpacing(14)

        emblem = QLabel(symbol)
        emblem.setFixedSize(46, 46)
        emblem.setAlignment(Qt.AlignmentFlag.AlignCenter)

        emblem.setStyleSheet(
            f"background: {background};"
            f"color: {color};"
            "border-radius: 12px;"
            "font-size: 24px;"
            "font-weight: 500;"
        )

        header.addWidget(
            emblem,
            0,
            Qt.AlignmentFlag.AlignTop,
        )

        heading = QVBoxLayout()
        heading.setSpacing(5)

        title_label = QLabel(title)
        title_label.setWordWrap(True)
        title_label.setTextFormat(
            Qt.TextFormat.PlainText
        )
        title_label.setObjectName("dialogTitle")

        heading.addWidget(title_label)

        if subtitle:

            label = QLabel(subtitle)
            label.setWordWrap(True)
            label.setTextFormat(
                Qt.TextFormat.PlainText
            )
            label.setObjectName("dialogMuted")

            heading.addWidget(label)

        header.addLayout(heading, 1)
        root.addLayout(header)

        body = QLabel(message)
        body.setWordWrap(True)
        body.setTextFormat(Qt.TextFormat.PlainText)
        body.setObjectName("dialogBody")

        root.addWidget(body)

        if sections:

            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)

            content = QWidget()
            content.setObjectName("dialogSections")

            section_layout = QVBoxLayout(content)
            section_layout.setContentsMargins(
                15, 14, 15, 14
            )
            section_layout.setSpacing(14)

            for name, values in sections.items():

                values = list(values)

                line = QHBoxLayout()

                label = QLabel(str(name))
                label.setObjectName("dialogSectionTitle")
                label.setTextFormat(
                    Qt.TextFormat.PlainText
                )

                line.addWidget(label, 1)

                count = QLabel(
                    f"{len(values)} positions"
                )

                count.setObjectName("dialogMuted")
                line.addWidget(count)

                section_layout.addLayout(line)

                value_label = QLabel(
                    "   ·   ".join(
                        f"{v:g}"
                        if isinstance(v, (int, float))
                        else str(v)
                        for v in values
                    )
                )

                value_label.setWordWrap(True)
                value_label.setTextFormat(
                    Qt.TextFormat.PlainText
                )

                value_label.setStyleSheet(
                    "background: #30353D;"
                    f"color: {color};"
                    "border-radius: 7px;"
                    "padding: 10px;"
                    "font-size: 13px;"
                    "font-weight: 400;"
                )

                section_layout.addWidget(value_label)

            section_layout.addStretch(1)

            scroll.setWidget(content)
            scroll.setMinimumHeight(120)
            scroll.setMaximumHeight(300)

            root.addWidget(scroll, 1)

        if details:

            toggle = QPushButton("Technical details  ▾")
            toggle.setCheckable(True)
            toggle.setObjectName("dialogDetailsToggle")

            root.addWidget(toggle)

            detail_scroll = QScrollArea()
            detail_scroll.setWidgetResizable(True)
            detail_scroll.setMaximumHeight(180)
            detail_scroll.setFrameShape(
                QFrame.Shape.NoFrame
            )

            detail_label = QLabel(str(details))
            detail_label.setWordWrap(True)
            detail_label.setTextFormat(
                Qt.TextFormat.PlainText
            )

            detail_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )

            detail_label.setObjectName("dialogDetails")

            detail_scroll.setWidget(detail_label)
            detail_scroll.hide()

            root.addWidget(detail_scroll)

            def toggle_details(expanded):

                detail_scroll.setVisible(expanded)

                toggle.setText(
                    "Technical details  ▴"
                    if expanded
                    else "Technical details  ▾"
                )

            toggle.toggled.connect(toggle_details)

        root.addStretch(1)

        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet(
            "background: #30353D;"
            "border: none;"
        )

        root.addWidget(divider)

        footer = QHBoxLayout()

        self.cancel_button = None

        if cancel_text:

            self.cancel_button = QPushButton(
                cancel_text
            )

            self.cancel_button.setObjectName(
                "dialogSecondary"
            )

            self.cancel_button.clicked.connect(
                self.reject
            )

            footer.addWidget(self.cancel_button)

        footer.addStretch(1)

        self.accept_button = QPushButton(accept_text)
        self.accept_button.setObjectName("dialogPrimary")

        self.accept_button.clicked.connect(self.accept)

        footer.addWidget(self.accept_button)

        root.addLayout(footer)

        self.setStyleSheet("""
            QDialog {
                background: #101216;
            }

            QLabel {
                background: transparent;
                color: #F0F2F5;
                font-weight: 400;
            }

            QLabel#dialogTitle {
                font-size: 22px;
                font-weight: 600;
            }

            QLabel#dialogBody {
                color: #BDC3CC;
                font-size: 14px;
                font-weight: 400;
            }

            QLabel#dialogMuted {
                color: #939BA7;
                font-size: 12px;
                font-weight: 400;
            }

            QLabel#dialogSectionTitle {
                font-size: 14px;
                font-weight: 500;
            }

            QWidget#dialogSections {
                background: #1C2026;
                border-radius: 10px;
            }

            QScrollArea {
                background: transparent;
                border: none;
            }

            QLabel#dialogDetails {
                background: #1C2026;
                color: #939BA7;
                border-radius: 8px;
                padding: 12px;
                font-size: 12px;
                font-weight: 400;
            }

            QPushButton#dialogPrimary {
                background: #BBD972;
                color: #101216;
                border: none;
                border-radius: 8px;
                padding: 11px 17px;
                font-weight: 500;
                font-size: 13px;
            }

            QPushButton#dialogPrimary:hover {
                background: #CBE68F;
            }

            QPushButton#dialogSecondary {
                background: #252B33;
                color: #BDC3CC;
                border: none;
                border-radius: 8px;
                padding: 11px 17px;
                font-weight: 500;
                font-size: 13px;
            }

            QPushButton#dialogSecondary:hover {
                background: #30353D;
            }

            QPushButton#dialogDetailsToggle {
                background: transparent;
                color: #939BA7;
                border: none;
                text-align: left;
                padding: 6px 0;
                font-weight: 400;
            }
        """)

        if self.cancel_button:

            self.accept_button.setAutoDefault(False)
            self.accept_button.setDefault(False)

            self.cancel_button.setAutoDefault(True)
            self.cancel_button.setDefault(True)
            self.cancel_button.setFocus()

        else:

            self.accept_button.setDefault(True)


def confirm(
    parent,
    title,
    message,
    *,
    subtitle=None,
    sections=None,
    accept_text="Continue",
    cancel_text="Cancel",
    kind="confirm",
):

    dialog = SlyDialog(
        title,
        message,
        kind=kind,
        subtitle=subtitle,
        sections=sections,
        accept_text=accept_text,
        cancel_text=cancel_text,
        parent=parent,
    )

    return dialog.exec() == QDialog.DialogCode.Accepted


def warning(parent, title, message):

    SlyDialog(
        title,
        message,
        kind="warning",
        accept_text="Understood",
        parent=parent,
    ).exec()


def error(parent, title, message, *, details=None):

    SlyDialog(
        title,
        message,
        kind="error",
        details=details,
        accept_text="Close",
        parent=parent,
    ).exec()


def information(parent, title, message):

    SlyDialog(
        title,
        message,
        kind="information",
        accept_text="OK",
        parent=parent,
    ).exec()


def success(parent, title, message):

    SlyDialog(
        title,
        message,
        kind="success",
        accept_text="Done",
        parent=parent,
    ).exec()
