"""SLY Design System — application theme and typography."""

from PySide6.QtGui import QFontDatabase

from .signals import asset_path


def system_font():

    font = QFontDatabase.systemFont(
        QFontDatabase.SystemFont.GeneralFont
    )

    font.setPointSize(12)

    return font


def application_stylesheet():

    qss = """
    QWidget {
        background-color: #101216;
        color: #F0F2F5;
        font-size: 13px;
    }

    QMainWindow, QDialog {
        background-color: #101216;
    }

    QLabel {
        background: transparent;
        border: none;
    }

    QLabel#title {
        font-size: 27px;
        font-weight: 600;
    }

    QLabel#section {
        font-size: 16px;
        font-weight: 600;
    }

    QLabel#eyebrow {
        font-size: 10px;
        font-weight: 600;
        color: #939BA7;
    }

    QLabel#muted {
        color: #939BA7;
    }

    QFrame#card {
        background: #1C2026;
        border: 1px solid #30353D;
        border-radius: 9px;
    }

    QPushButton, QToolButton {
        background: #252A32;
        border: 1px solid #373D46;
        border-radius: 6px;
        color: #F0F2F5;
        padding: 5px 12px;
        min-height: 20px;
        font-weight: 500;
    }

    QPushButton:hover, QToolButton:hover {
        background: #303741;
        border-color: #515A66;
    }

    QPushButton:pressed, QToolButton:pressed {
        background: #1B2027;
    }

    QPushButton:disabled, QToolButton:disabled {
        background: #1A1E24;
        color: #626B76;
        border-color: #292E36;
    }

    QPushButton#primary {
        background: #BBD972;
        border: 1px solid #BBD972;
        color: #101216;
        font-weight: 600;
    }

    QPushButton#primary:hover {
        background: #CEE692;
    }

    QPushButton#primary:disabled {
        background: #30392B;
        border-color: #30392B;
        color: #79866C;
    }

    QPushButton#danger {
        background: transparent;
        border-color: #573A40;
        color: #E68189;
    }

    QPushButton#danger:hover {
        background: #39262C;
    }

    QPushButton#danger:disabled {
        color: #626B76;
        border-color: #292E36;
    }

    QLineEdit, QComboBox, QSpinBox,
    QDoubleSpinBox, QPlainTextEdit, QTextEdit {
        background: #15181E;
        border: 1px solid #373D46;
        border-radius: 5px;
        padding: 5px 8px;
        selection-background-color: #35452F;
        selection-color: #F0F2F5;
        min-height: 20px;
    }

    QLineEdit:focus, QComboBox:focus,
    QSpinBox:focus, QDoubleSpinBox:focus,
    QPlainTextEdit:focus {
        border-color: #BBD972;
    }

    QComboBox::drop-down {
        border: none;
        width: 24px;
    }

    QComboBox::down-arrow {
        image: url(ASSET_ROOT/chevron.svg);
        width: 10px;
        height: 10px;
    }

    QComboBox QAbstractItemView {
        background: #1C2026;
        border: 1px solid #373D46;
        selection-background-color: #293329;
        selection-color: #BBD972;
        outline: none;
    }

    QCheckBox, QRadioButton {
        background: transparent;
        spacing: 8px;
    }

    QCheckBox::indicator {
        width: 15px;
        height: 15px;
        border: 1px solid #515A66;
        border-radius: 4px;
        background: #15181E;
    }

    QCheckBox::indicator:checked {
        background: #BBD972;
        border-color: #BBD972;
        image: url(CHECKMARK_URL);
    }

    QTableWidget, QTableView, QListWidget {
        background: #15181E;
        alternate-background-color: #191D23;
        border: 1px solid #30353D;
        border-radius: 6px;
        gridline-color: #292E36;
        selection-background-color: #293329;
        selection-color: #BBD972;
        outline: none;
    }

    QTableView::item, QListView::item {
        padding: 4px 8px;
        border-bottom: 1px solid #292E36;
    }

    QHeaderView::section {
        background: #1C2026;
        color: #939BA7;
        border: none;
        border-right: 1px solid #30353D;
        border-bottom: 1px solid #30353D;
        padding: 8px;
        font-weight: 500;
    }

    QTabWidget::pane {
        border: 1px solid #30353D;
        border-radius: 6px;
    }

    QTabBar::tab {
        background: transparent;
        color: #939BA7;
        padding: 8px 14px;
        border-bottom: 2px solid transparent;
    }

    QTabBar::tab:selected {
        color: #BBD972;
        border-bottom-color: #BBD972;
    }

    QTabBar::tab:hover {
        color: #F0F2F5;
    }

    QScrollArea {
        border: none;
        background: transparent;
    }

    QScrollBar:vertical {
        background: transparent;
        width: 8px;
    }

    QScrollBar:horizontal {
        background: transparent;
        height: 8px;
    }

    QScrollBar::handle {
        background: #414852;
        border-radius: 4px;
        min-height: 24px;
        min-width: 24px;
    }

    QScrollBar::add-line, QScrollBar::sub-line {
        width: 0;
        height: 0;
    }

    QScrollBar::add-page, QScrollBar::sub-page {
        background: transparent;
    }

    QProgressBar {
        background: #292E36;
        border: none;
        border-radius: 4px;
        text-align: center;
        color: #F0F2F5;
        min-height: 8px;
    }

    QProgressBar::chunk {
        background: #BBD972;
        border-radius: 4px;
    }

    QGroupBox {
        border: 1px solid #30353D;
        border-radius: 6px;
        margin-top: 12px;
        padding-top: 12px;
    }

    QGroupBox::title {
        subcontrol-origin: margin;
        left: 10px;
        color: #939BA7;
    }

    QToolTip {
        color: #F0F2F5;
        background: #252A32;
        border: 1px solid #373D46;
        padding: 6px;
    }

    QSplitter::handle {
        background: #30353D;
    }
    """

    return (
        qss.replace(
            "CHECKMARK_URL",
            asset_path("checkmark.svg").as_posix()
        ).replace(
            "ASSET_ROOT",
            asset_path("checkmark.svg").parent.as_posix()
        )
    )


_base_application_stylesheet = application_stylesheet


def application_stylesheet():

    return _base_application_stylesheet() + """
        QFrame#card {
            background: #1B2026;
            border: none;
            border-radius: 9px;
        }

        QLabel#title {
            font-weight: 500;
        }

        QLabel#section {
            font-weight: 500;
        }

        QPushButton, QToolButton {
            border-color: transparent;
            font-weight: 400;
        }

        QPushButton:hover, QToolButton:hover {
            border-color: transparent;
        }

        QListWidget#slyRecentProjects {
            background: #1B2026;
            border: none;
        }
    """
