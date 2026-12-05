"""SLY Engineering Hub — Design System V1."""

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtGui import QPainter


PALETTE = {
    "accent": "#BBD972",
    "background": "#101216",
    "sidebar": "#15181E",
    "surface": "#1C2026",
    "border": "#30353D",
    "text": "#F0F2F5",
    "muted": "#939BA7",
    "selected": "#293329",
}

SIDEBAR_WIDTH = 190
NAV_HEIGHT = 34
ICON_SIZE = 18


ICON_PATHS = {
    "projects": '<path d="M3 7V5a1 1 0 0 1 1-1h5l2 3h9a1 1 0 0 1 1 1v11H3Z"/>',
    "plan": '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="8" cy="6" r="2"/><circle cx="16" cy="12" r="2"/><circle cx="10" cy="18" r="2"/>',
    "capture": '<path d="M3 12h3l3-7 4 14 3-10 2 3h3"/>',
    "train": '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 3v3m6-3v3M9 18v3m6-3v3M3 9h3m-3 6h3m12-6h3m-3 6h3"/>',
    "queue": '<rect x="4" y="4" width="16" height="4" rx="1"/><rect x="4" y="10" width="16" height="4" rx="1"/><rect x="4" y="16" width="16" height="4" rx="1"/>',
    "compare": '<path d="M4 7h15l-4-4M20 17H5l4 4M19 7l-4 4M5 17l4-4"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/><circle cx="12" cy="12" r="7"/>',
    "editor": '<path d="M4 20l5-1L21 7l-4-4L5 15Z M14 6l4 4"/>',
    "reamp": '<rect x="3" y="3" width="6" height="6" rx="1"/><rect x="15" y="15" width="6" height="6" rx="1"/><path d="M9 6h9v9M15 12l3 3 3-3"/>',
    "tracker": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18M15 3v18M3 9h18M3 15h18"/>',
}


NAVIGATION = (
    "projects",
    "plan",
    "capture",
    "train",
    "queue",
    "compare",
    "settings",
    "editor",
    "reamp",
    "tracker",
)


def svg_pixmap(svg, size):

    renderer = QSvgRenderer(
        QByteArray(svg.encode("utf-8"))
    )

    if not renderer.isValid():
        raise ValueError("Invalid SVG asset")

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)

    try:
        renderer.render(painter)
    finally:
        painter.end()

    return pixmap


def navigation_icon(index):

    name = NAVIGATION[index]
    icon = QIcon()

    for mode, state, color in (
        (
            QIcon.Mode.Normal,
            QIcon.State.Off,
            PALETTE["muted"],
        ),
        (
            QIcon.Mode.Normal,
            QIcon.State.On,
            PALETTE["accent"],
        ),
        (
            QIcon.Mode.Active,
            QIcon.State.Off,
            PALETTE["text"],
        ),
        (
            QIcon.Mode.Active,
            QIcon.State.On,
            PALETTE["accent"],
        ),
        (
            QIcon.Mode.Disabled,
            QIcon.State.Off,
            "#505761",
        ),
    ):

        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'viewBox="0 0 24 24" fill="none" '
            f'stroke="{color}" stroke-width="1.6" '
            'stroke-linecap="round" '
            'stroke-linejoin="round">'
            + ICON_PATHS[name]
            + "</svg>"
        )

        icon.addPixmap(
            svg_pixmap(svg, 36),
            mode,
            state,
        )

    return icon


def sidebar_stylesheet():

    return """
    QFrame#sidebar {
        background: #15181E;
        border: none;
        border-right: 1px solid #30353D;
    }

    QPushButton#step {
        background: transparent;
        color: #C3C8D0;
        border: none;
        border-radius: 6px;
        padding: 0px 10px;
        text-align: left;
        font-size: 13px;
        font-weight: 400;
        min-height: 34px;
        max-height: 34px;
    }

    QPushButton#step:hover {
        background: #222830;
        color: #F0F2F5;
    }

    QPushButton#step:checked {
        background: #293329;
        color: #BBD972;
        font-weight: 600;
    }

    QPushButton#step:disabled {
        background: transparent;
        color: #555D68;
    }

    QPushButton#step:focus {
        border: 1px solid #62774C;
    }

    QLabel#brand {
        background: transparent;
        color: #F0F2F5;
        font-size: 19px;
        font-weight: 700;
    }

    QLabel#version {
        background: transparent;
        color: #939BA7;
        font-size: 10px;
        font-weight: 400;
    }

    QLabel#slySection {
        color: #939BA7;
        background: transparent;
        font-size: 10px;
        font-weight: 500;
        padding: 8px 10px 3px 10px;
    }

    QLabel#slyFooter {
        background: transparent;
        color: #939BA7;
        font-size: 9px;
        padding: 8px;
    }

    QPushButton#slyLogo, QToolButton#slyLogo {
        background: transparent;
        border: none;
        padding: 0;
    }
    """


def configure_navigation(buttons):

    for index, button in enumerate(buttons):

        button.setIcon(navigation_icon(index))

        button.setIconSize(
            QSize(ICON_SIZE, ICON_SIZE)
        )

        button.setFixedHeight(NAV_HEIGHT)
        button.setText(button.text().strip())


_previous_sidebar_stylesheet = sidebar_stylesheet


def sidebar_stylesheet():

    return _previous_sidebar_stylesheet() + """
        QFrame#sidebar QPushButton#step {
            padding: 0px 8px;
            min-height: 32px;
            max-height: 32px;
            font-size: 13px;
        }

        QFrame#sidebar[collapsed="true"] QPushButton#step {
            padding: 0px;
            text-align: center;
        }

        QToolButton#sidebarToggle {
            background: #1C2026;
            border: 1px solid #30353D;
            border-radius: 5px;
            color: #939BA7;
            font-size: 18px;
            padding: 0;
        }

        QToolButton#sidebarToggle:hover {
            color: #BBD972;
        }
    """


_base_sidebar_stylesheet = sidebar_stylesheet


def sidebar_stylesheet():

    return _base_sidebar_stylesheet() + """
        QFrame#sidebar {
            background: #17191E;
            border-right: 1px solid #292E36;
        }

        QLabel#brand {
            font-size: 19px;
            font-weight: 500;
        }

        QLabel#slySection {
            font-size: 10px;
            font-weight: 400;
            padding: 8px 8px 3px 8px;
        }

        QFrame#sidebar QPushButton#step {
            font-size: 13px;
            font-weight: 400;
            border-radius: 6px;
        }

        QFrame#sidebar QPushButton#step:checked {
            font-weight: 500;
        }
    """
