"""Small native widgets for navigation, recent projects and capture selection."""

import math

from PySide6.QtCore import Qt, QSize, QRectF, QPointF
from PySide6.QtGui import (
    QColor,
    QBrush,
    QFont,
    QFontMetrics,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPalette,
)
from PySide6.QtWidgets import (
    QTableWidget,
    QStyledItemDelegate,
    QStyle,
    QStyleOptionViewItem,
)


class PreserveSelectionTextDelegate(QStyledItemDelegate):
    """Keep each table cell's original foreground color when its row is selected."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        brush = index.data(Qt.ItemDataRole.ForegroundRole)
        if brush is not None:
            for group in (
                QPalette.ColorGroup.Active,
                QPalette.ColorGroup.Inactive,
                QPalette.ColorGroup.Disabled,
            ):
                option.palette.setBrush(group, QPalette.ColorRole.HighlightedText, brush)


    def paint(self, painter, option, index):
        if not option.state & QStyle.StateFlag.State_Selected:
            return super().paint(painter, option, index)

        # Qt's native styles (and QStyleSheetStyle) can paint the OS selection
        # blue even when State_Selected is removed from a copied style option.
        # Capture and Queue cells contain plain text; paint BOTH the selected
        # background and the original ForegroundRole ourselves so the result
        # is identical on Windows, Linux, and macOS.
        foreground = index.data(Qt.ItemDataRole.ForegroundRole)
        brush = (
            foreground if isinstance(foreground, QBrush)
            else QBrush(foreground)
            if isinstance(foreground, QColor)
            else option.palette.brush(QPalette.ColorRole.Text)
        )
        painter.save()
        painter.setClipRect(option.rect)
        painter.fillRect(option.rect, QColor("#3f3f3f"))
        painter.setPen(brush.color())
        painter.setFont(option.font)
        text_rect = option.rect.adjusted(5, 0, -5, 0)
        alignment = index.data(Qt.ItemDataRole.TextAlignmentRole)
        if alignment is None:
            alignment = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        text = painter.fontMetrics().elidedText(
            text, Qt.TextElideMode.ElideRight, max(0, text_rect.width())
        )
        painter.drawText(text_rect, alignment, text)
        painter.restore()


class CaptureTable(QTableWidget):
    @property
    def selection_locked(self):
        return getattr(self, "_selection_locked", False)

    @selection_locked.setter
    def selection_locked(self, value):
        self._selection_locked = value
        self.verticalHeader().setSectionsClickable(not value)
        self.horizontalHeader().setSectionsClickable(not value)

    def mousePressEvent(self, event):
        if self.selection_locked:
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.selection_locked:
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def mouseReleaseEvent(self, event):
        if self.selection_locked:
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if self.selection_locked:
            scrollbar = self.verticalScrollBar()
            delta = {
                Qt.Key.Key_Down: scrollbar.singleStep(),
                Qt.Key.Key_Up: -scrollbar.singleStep(),
                Qt.Key.Key_PageDown: scrollbar.pageStep(),
                Qt.Key.Key_PageUp: -scrollbar.pageStep(),
            }.get(event.key())
            if delta is not None:
                scrollbar.setValue(scrollbar.value() + delta)
            event.accept()
        else:
            super().keyPressEvent(event)


class RecentProjectDelegate(QStyledItemDelegate):
    """SLY project list with explicit text baselines."""

    @staticmethod
    def fonts():

        from .sly_theme import system_font

        title = system_font()
        title.setPixelSize(13)
        title.setWeight(QFont.Weight.Medium)

        path = system_font()
        path.setPixelSize(11)
        path.setWeight(QFont.Weight.Normal)

        return title, path

    def sizeHint(self, option, index):

        title, path = self.fonts()

        return QSize(
            200,
            max(
                52,
                QFontMetrics(title).height()
                + QFontMetrics(path).height()
                + 18,
            ),
        )

    def paint(self, painter, option, index):

        from .sly_design import navigation_icon

        title, _, path = str(
            index.data() or ""
        ).partition("\n")

        selected = bool(
            option.state & QStyle.StateFlag.State_Selected
        )

        hovered = bool(
            option.state & QStyle.StateFlag.State_MouseOver
        )

        painter.save()

        try:

            painter.setClipRect(option.rect)

            painter.setRenderHint(
                QPainter.RenderHint.Antialiasing
            )

            painter.fillRect(
                option.rect, QColor("#1C2026")
            )

            if selected or hovered:

                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(
                    "#293329" if selected else "#252B32"
                ))

                painter.drawRoundedRect(
                    QRectF(option.rect.adjusted(3, 2, -3, -2)),
                    6, 6,
                )

            icon = navigation_icon(0)

            from PySide6.QtCore import QRect

            icon_rect = QRect(
                option.rect.x() + 14,
                option.rect.y()
                + (option.rect.height() - 18) // 2,
                18, 18,
            )

            icon.paint(
                painter,
                icon_rect,
                Qt.AlignmentFlag.AlignCenter,
                QIcon.Mode.Normal,
                QIcon.State.On if selected
                else QIcon.State.Off,
            )

            title_font, path_font = self.fonts()

            tm = QFontMetrics(title_font)
            pm = QFontMetrics(path_font)

            gap = 3

            total = tm.height() + gap + pm.height()

            x = option.rect.x() + 46

            top = (
                option.rect.y()
                + (option.rect.height() - total) // 2
            )

            width = max(
                0, option.rect.width() - 60
            )

            painter.setFont(title_font)

            painter.setPen(QColor(
                "#BBD972" if selected else "#F0F2F5"
            ))

            painter.drawText(
                QPointF(x, top + tm.ascent()),
                tm.elidedText(
                    title,
                    Qt.TextElideMode.ElideRight,
                    width,
                ),
            )

            painter.setFont(path_font)
            painter.setPen(QColor("#939BA7"))

            painter.drawText(
                QPointF(
                    x,
                    top + tm.height()
                    + gap + pm.ascent(),
                ),
                pm.elidedText(
                    path,
                    Qt.TextElideMode.ElideMiddle,
                    width,
                ),
            )

        finally:
            painter.restore()


def navigation_icon(kind):
    icon = QIcon()
    for state, color in ((QIcon.State.Off, "#b0b0b0"), (QIcon.State.On, "#ef3636")):
        pixmap = QPixmap(48, 48)
        pixmap.fill(Qt.GlobalColor.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(2, 2)
        p.setPen(
            QPen(QColor(color), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        p.setBrush(Qt.BrushStyle.NoBrush)
        if kind == 0:  # Projects folder.
            p.drawRoundedRect(QRectF(2, 7, 20, 14), 2, 2)
            p.drawPolyline(
                [QPointF(3, 7), QPointF(3, 3), QPointF(10, 3), QPointF(13, 7)]
            )
        elif kind == 1:  # Knob.
            p.drawArc(QRectF(3, 3, 18, 18), 220 * 16, -260 * 16)
            p.drawEllipse(QRectF(6, 6, 12, 12))
            p.drawLine(12, 12, 15, 8)
        elif kind == 2:  # Capture waveform.
            for x, height in ((3, 3), (7, 7), (11, 10), (15, 5), (19, 8), (23, 2)):
                p.drawLine(x, 12 - height, x, 12 + height)
        elif kind == 3:  # Neural network.
            for a in (6, 18):
                for b in (4, 12, 20):
                    p.drawLine(3, a, 12, b)
                    p.drawLine(12, b, 21, a)
            # Keep nodes in the same icon layer as the links: the inactive icon
            # is grey and the complete neural-network glyph becomes red on Train.
            p.setBrush(QColor(color))
            for x, ys in ((3, (6, 18)), (12, (4, 12, 20)), (21, (6, 18))):
                for y in ys:
                    p.drawEllipse(QPointF(x, y), 2, 2)
        elif kind == 4:  # Queue.
            for y in (5, 12, 19):
                p.drawEllipse(QPointF(4, y), 1, 1)
                p.drawLine(9, y, 21, y)
        elif kind == 5:  # Guitar.
            p.save()
            p.translate(12, 12)
            p.rotate(38)
            p.drawRoundedRect(QRectF(-1, -9, 2, 11), 0.4, 0.4)
            p.drawRoundedRect(QRectF(-1, -12, 3, 4), 0.8, 0.8)
            body = QPainterPath(QPointF(-1, 1))
            body.cubicTo(-3, 1, -2, -5, -4, -3)
            body.cubicTo(-7, 0, -3, 1, -6, 5)
            body.cubicTo(-9, 12, 8, 13, 6, 5)
            body.cubicTo(5, 2, 3, 3, 4, 0)
            body.cubicTo(5, -4, 2, -3, 1, 1)
            body.closeSubpath()
            p.drawPath(body)
            p.drawLine(-2, 4, 2, 4)
            p.drawLine(-2, 7, 2, 7)
            p.restore()
        elif kind == 6:  # Settings cog, with eight solid teeth.
            outline = QPainterPath()
            for i in range(32):
                angle = math.radians(i * 360 / 32 - 5.625)
                radius = 10 if i % 4 in (0, 1) else 7.8
                point = QPointF(
                    12 + radius * math.cos(angle), 12 + radius * math.sin(angle)
                )
                if i == 0:
                    outline.moveTo(point)
                else:
                    outline.lineTo(point)
            outline.closeSubpath()
            p.drawPath(outline)
            p.drawEllipse(QPointF(12, 12), 3, 3)
        elif kind == 8:  # Editor: document with a diagonal pencil.
            p.drawRoundedRect(QRectF(3, 2, 15, 20), 1.5, 1.5)
            p.drawLine(6, 7, 14, 7)
            p.drawLine(6, 11, 12, 11)
            p.save()
            p.translate(15, 17)
            p.rotate(42)
            p.drawRoundedRect(QRectF(-2, -8, 4, 13), 0.5, 0.5)
            p.drawLine(-2, 2, 2, 2)
            nib = QPainterPath(QPointF(-2, 5))
            nib.lineTo(2, 5)
            nib.lineTo(0, 8)
            nib.closeSubpath()
            p.drawPath(nib)
            p.restore()
        elif kind == 7:  # Recorded-audio transport.
            path = QPainterPath(QPointF(7, 3))
            path.lineTo(21, 12)
            path.lineTo(7, 21)
            path.closeSubpath()
            p.setBrush(QColor(color))
            p.drawPath(path)
        p.end()
        icon.addPixmap(pixmap, QIcon.Mode.Normal, state)
    return icon
