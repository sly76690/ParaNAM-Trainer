"""Reusable SLY visual wiring component."""

from PySide6.QtCore import Qt, QRectF, Signal
from PySide6.QtGui import (
    QColor, QPen, QBrush, QFont,
    QPainter, QPainterPath,
)
from PySide6.QtWidgets import (
    QFrame, QGraphicsScene, QGraphicsView, QGraphicsPathItem,
)

CAPTURE = "#BBD972"
LOOPBACK = "#D8BC83"
BACKGROUND = "#101216"
SURFACE = "#1C2026"
BORDER = "#30353D"
PRIMARY = "#F0F2F5"
MUTED = "#939BA7"


class WiringHitArea(QGraphicsPathItem):

    def __init__(
        self, rect, callback, *, selected=False,
        tooltip="",
    ):

        path = QPainterPath()
        path.addRoundedRect(rect, 12, 12)

        super().__init__(path)

        self.callback = callback
        self.selected = selected

        self.setZValue(5)

        self.setAcceptHoverEvents(True)

        self.setAcceptedMouseButtons(
            Qt.MouseButton.LeftButton
        )

        self.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        self.setToolTip(tooltip)

        self.update_style()

    def update_style(self, hovered=False):

        active = self.selected or hovered

        color = QColor(CAPTURE)

        self.setPen(
            QPen(color, 2)
            if active
            else QPen(Qt.PenStyle.NoPen)
        )

        color.setAlpha(
            20 if active else 0
        )

        self.setBrush(QBrush(color))

    def hoverEnterEvent(self, event):

        self.update_style(True)

        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):

        self.update_style(False)

        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event):

        event.accept()

    def mouseReleaseEvent(self, event):

        callback = self.callback

        event.accept()

        callback()


class VisualWiringWidget(QGraphicsView):

    equipment_selected = Signal(str)
    connector_selected = Signal(str, str)
    insertion_requested = Signal(int)
    removal_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.canvas = QGraphicsScene(self)
        self.setScene(self.canvas)
        self.canvas.setSceneRect(0, 0, 680, 300)

        self.setBackgroundBrush(QBrush(QColor(BACKGROUND)))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setFrameShape(QFrame.Shape.NoFrame)

        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self.setMinimumHeight(285)

    def text(self, value, x, y, color=PRIMARY,
             size=12, bold=False):

        font = QFont()
        font.setPointSize(size)
        font.setBold(bold)

        item = self.canvas.addSimpleText(str(value), font)
        item.setBrush(QBrush(QColor(color)))
        item.setPos(
            x - item.boundingRect().width() / 2,
            y,
        )
        return item

    def panel(self, x, y, width, height):

        path = QPainterPath()
        path.addRoundedRect(
            QRectF(x, y, width, height), 12, 12
        )

        self.canvas.addPath(
            path,
            QPen(QColor(BORDER), 1.2),
            QBrush(QColor(SURFACE)),
        )

    def cable(self, points, color, documented):

        path = QPainterPath()
        path.moveTo(*points[0])

        for point in points[1:]:
            path.lineTo(*point)

        pen = QPen(QColor(color), 3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)

        if not documented:
            pen.setStyle(Qt.PenStyle.DashLine)

        self.canvas.addPath(path, pen)

    def socket(self, x, y, color, documented):

        self.canvas.addEllipse(
            x - 13, y - 13, 26, 26,
            QPen(QColor(color if documented else MUTED), 2),
            QBrush(QColor(BACKGROUND)),
        )

        self.canvas.addEllipse(
            x - 5, y - 5, 10, 10,
            QPen(Qt.PenStyle.NoPen),
            QBrush(QColor(BORDER)),
        )

    def studio_diagram(self, device, routing, mapping):

        self.canvas.clear()

        if device is None:
            self.text(
                "Select your audio interface",
                340, 110, MUTED, 15,
            )
            self.fit_diagram()
            return

        ports = {
            port["port_id"]: port
            for port in device.get("ports", [])
        }

        def selected(key):
            return ports.get(mapping.get(key))

        def documented(key):
            port = selected(key)
            if not port:
                return False
            direction = "output" if "output" in key else "input"
            return port["direction"] in (
                direction, "bidirectional"
            )

        enabled = routing.get("loopback_enabled") is True

        entries = [
            (80, "OUT", "output_channel",
             "output_port_id", CAPTURE),

            (245, "OUT", "loopback_output_channel",
             "loopback_output_port_id", LOOPBACK),

            (435, "IN", "loopback_input_channel",
             "loopback_input_port_id", LOOPBACK),

            (600, "IN", "input_channel",
             "input_port_id", CAPTURE),
        ]

        self.panel(20, 15, 640, 135)

        self.text(
            device["manufacturer"] + " " + device["model"],
            340, 28, PRIMARY, 15, True,
        )

        self.cable(
            [(80, 135), (80, 238)],
            CAPTURE,
            documented("output_port_id"),
        )

        self.cable(
            [(600, 238), (600, 135)],
            CAPTURE,
            documented("input_port_id"),
        )

        self.text("Capture send", 80, 250, CAPTURE, 11)
        self.text("Capture return", 600, 250, CAPTURE, 11)

        loop_complete = (
            documented("loopback_output_port_id")
            and documented("loopback_input_port_id")
        )

        active_ids = [
            mapping.get(key)
            for _, _, _, key, _ in entries
            if (enabled or not key.startswith("loopback"))
            and mapping.get(key) is not None
        ]

        conflict = len(active_ids) != len(set(active_ids))

        if enabled:
            conflict = conflict or any(
                routing.get(loop_key) is not None
                and routing.get(loop_key) == routing.get(capture_key)
                for capture_key, loop_key in (
                    ("output_channel", "loopback_output_channel"),
                    ("input_channel", "loopback_input_channel"),
                )
            )

            self.cable(
                [(245, 135), (245, 190),
                 (435, 190), (435, 135)],
                LOOPBACK,
                loop_complete and not conflict,
            )

            self.text(
                "LOOPBACK", 340, 204, LOOPBACK, 11, True
            )

            status = (
                "Routing conflict - review required"
                if conflict
                else "Physical mapping documented"
                if loop_complete
                else "Physical mapping incomplete"
            )

            self.text(status, 340, 224, MUTED, 10)

        else:
            self.text(
                "Loopback disabled", 340, 185, MUTED, 11
            )

        for x, label, channel_key, key, color in entries:

            active = enabled or not key.startswith("loopback")
            display_color = color if active else MUTED

            channel = routing.get(channel_key)
            port = selected(key)

            name = port["name"] if port else "Not documented"

            if len(name) > 22:
                name = name[:19] + "..."

            self.text(
                label + " " + str(channel or "?"),
                x, 63, display_color, 12, True,
            )

            self.text(
                name if active else "Disabled",
                x, 87, MUTED, 9,
            )

            self.socket(
                x, 135, display_color,
                active and documented(key),
            )

        self.fit_diagram()

    def arrow(self, x, y, direction, color):

        vectors = {
            "right": [(-8, -5), (0, 0), (-8, 5)],
            "left": [(8, -5), (0, 0), (8, 5)],
            "down": [(-5, -8), (0, 0), (5, -8)],
            "up": [(-5, 8), (0, 0), (5, 8)],
        }

        self.cable(
            [(x + dx, y + dy)
             for dx, dy in vectors[direction]],
            color,
            True,
        )

    def connection_warning(self, x, y, message, color):

        path = QPainterPath()

        path.moveTo(x, y - 11)
        path.lineTo(x + 12, y + 10)
        path.lineTo(x - 12, y + 10)
        path.closeSubpath()

        icon = self.canvas.addPath(
            path,
            QPen(QColor(BACKGROUND), 1.5),
            QBrush(QColor(color)),
        )

        icon.setZValue(10)
        icon.setToolTip(message)

        label = self.text(
            "!", x, y - 9,
            BACKGROUND, 11, True,
        )

        label.setZValue(11)
        label.setToolTip(message)

    def select_equipment(self, identity):

        self.selected_stage_id = identity

        for item in self.canvas.items():

            if isinstance(item, WiringHitArea):

                item.selected = (
                    getattr(item, "stage_id", None)
                    == identity
                )

                item.update_style()

        self.equipment_selected.emit(identity)

    def equipment_hit_area(
        self, identity, x, y, width, height, label
    ):

        area = WiringHitArea(
            QRectF(x, y, width, height),
            lambda: self.select_equipment(identity),
            selected=(
                getattr(self, "selected_stage_id", None)
                == identity
            ),
            tooltip="Configure " + label,
        )

        area.stage_id = identity

        self.canvas.addItem(area)

        return area

    def connector_hit_area(
        self, identity, direction, x, y
    ):

        area = WiringHitArea(
            QRectF(x - 15, y - 15, 30, 30),
            lambda: self.activate_connector(
                identity, direction
            ),
            tooltip="Configure physical " + direction,
        )

        area.setZValue(8)

        self.canvas.addItem(area)

        return area

    def activate_connector(self, identity, direction):

        self.select_equipment(identity)

        self.connector_selected.emit(
            identity, direction
        )

    def insertion_button(self, index, x, y):

        circle = self.canvas.addEllipse(
            x - 11, y - 11, 22, 22,
            QPen(QColor(CAPTURE), 1.4),
            QBrush(QColor(SURFACE)),
        )

        circle.setZValue(12)

        for x1, y1, x2, y2 in (
            (x - 5, y, x + 5, y),
            (x, y - 5, x, y + 5),
        ):

            line = self.canvas.addLine(
                x1, y1, x2, y2,
                QPen(QColor(CAPTURE), 1.5),
            )

            line.setZValue(13)

        area = WiringHitArea(
            QRectF(x - 14, y - 14, 28, 28),
            lambda: self.insertion_requested.emit(index),
            tooltip="Insert equipment here",
        )

        area.setZValue(14)

        self.canvas.addItem(area)

        return area

    def removal_button(self, identity, x, y):

        color = "#F09B9B"

        circle = self.canvas.addEllipse(
            x - 10, y - 10, 20, 20,
            QPen(QColor(color), 1.4),
            QBrush(QColor("#392526")),
        )

        circle.setZValue(12)

        line = self.canvas.addLine(
            x - 5, y, x + 5, y,
            QPen(QColor(color), 1.8),
        )

        line.setZValue(13)

        area = WiringHitArea(
            QRectF(x - 13, y - 13, 26, 26),
            lambda: self.removal_requested.emit(identity),
            tooltip="Remove equipment from rig",
        )

        area.setZValue(14)

        self.canvas.addItem(area)

    def rig_diagram(
        self,
        chain,
        inventory,
        *,
        studio=None,
    ):

        from .sly_signal_chain import resolve_chain
        from .sly_signal_compatibility import assess_connection
        from .sly_studio import resolve_studio_device

        REVIEW = "#D8BC83"
        INCOMPATIBLE = "#F09B9B"

        self.canvas.clear()

        try:
            resolved = resolve_chain(chain, inventory)

            studio_device = (
                resolve_studio_device(studio, inventory)
                if studio is not None
                else None
            )

        except (OSError, ValueError, KeyError, TypeError) as exc:

            self.canvas.setSceneRect(0, 0, 680, 300)

            self.text(
                "Wiring diagram unavailable",
                340, 90, MUTED, 15, True,
            )

            item = self.text(
                "Equipment references require review",
                340, 125, MUTED, 11,
            )

            item.setToolTip(str(exc))
            self.fit_diagram()
            return

        external = [
            entry for entry in resolved
            if entry["stage"]["role"] not in (
                "source", "recording"
            )
        ]

        source_entry = next(
            (
                entry for entry in resolved
                if entry["stage"]["role"] == "source"
            ),
            None,
        )

        recording_entry = next(
            (
                entry for entry in resolved
                if entry["stage"]["role"] == "recording"
            ),
            None,
        )

        width = max(680, 90 + len(external) * 280)

        self.canvas.setSceneRect(
            0, 0, width, 460
        )

        self.panel(20, 15, width - 40, 135)

        matching_studio = (
            studio_device is not None
            and source_entry is not None
            and recording_entry is not None
            and source_entry["stage"]["device_ref"]
                == studio["device_ref"]
            and recording_entry["stage"]["device_ref"]
                == studio["device_ref"]
            and source_entry["stage"]["output_port_id"]
                == studio["mapping"]["output_port_id"]
            and recording_entry["stage"]["input_port_id"]
                == studio["mapping"]["input_port_id"]
        )

        if matching_studio:

            title = (
                studio_device["manufacturer"]
                + " " + studio_device["model"]
            )

        else:

            title = "Audio routing - review studio association"

        self.text(
            title,
            width / 2, 28, PRIMARY, 14, True,
        )

        send_x = 80
        return_x = width - 80

        loop_out_x = width / 2 - 95
        loop_in_x = width / 2 + 95

        def port_name(port):

            if not port:
                return "Not documented"

            return port["name"]

        source_port = (
            source_entry["output_port"]
            if source_entry else None
        )

        return_port = (
            recording_entry["input_port"]
            if recording_entry else None
        )

        routing = (
            studio["routing_snapshot"]
            if matching_studio else {}
        )

        self.text(
            "OUT " + str(routing.get("output_channel") or "?"),
            send_x, 63, CAPTURE, 12, True,
        )

        self.text(
            "IN " + str(routing.get("input_channel") or "?"),
            return_x, 63, CAPTURE, 12, True,
        )

        self.text(
            port_name(source_port),
            send_x, 87, MUTED, 9,
        )

        self.text(
            port_name(return_port),
            return_x, 87, MUTED, 9,
        )

        self.socket(
            send_x, 135, CAPTURE, bool(source_port)
        )

        self.socket(
            return_x, 135, CAPTURE, bool(return_port)
        )

        if (
            matching_studio
            and routing.get("loopback_enabled") is True
        ):

            mapping = studio["mapping"]

            ports = {
                port["port_id"]: port
                for port in studio_device["ports"]
            }

            out_port = ports.get(
                mapping.get("loopback_output_port_id")
            )

            in_port = ports.get(
                mapping.get("loopback_input_port_id")
            )

            for x, label, channel, port in (
                (
                    loop_out_x, "OUT",
                    routing.get("loopback_output_channel"),
                    out_port,
                ),
                (
                    loop_in_x, "IN",
                    routing.get("loopback_input_channel"),
                    in_port,
                ),
            ):

                self.text(
                    label + " " + str(channel or "?"),
                    x, 63, LOOPBACK, 12, True,
                )

                self.text(
                    port_name(port),
                    x, 87, MUTED, 9,
                )

            self.cable(
                [
                    (loop_out_x, 135),
                    (loop_out_x, 190),
                    (loop_in_x, 190),
                    (loop_in_x, 135),
                ],
                LOOPBACK,
                bool(out_port and in_port),
            )

            self.socket(
                loop_out_x, 135,
                LOOPBACK, bool(out_port),
            )

            self.socket(
                loop_in_x, 135,
                LOOPBACK, bool(in_port),
            )

            self.arrow(
                loop_in_x, 150, "up", LOOPBACK
            )

            self.text(
                "LOOPBACK",
                width / 2, 204, LOOPBACK, 11, True,
            )

        elif not matching_studio:

            self.text(
                "Loopback association not established",
                width / 2, 190, MUTED, 11,
            )

        node_width = 220
        node_y = 270
        node_height = 130

        spacing = (width - 100) / max(
            len(external), 1
        )

        positions = {}

        for index, entry in enumerate(external):

            stage = entry["stage"]
            device = entry["device"]

            center = 50 + spacing * (index + 0.5)

            left = center - node_width / 2
            right = center + node_width / 2

            positions[stage["stage_id"]] = (
                left, right, node_y + 65
            )

            self.panel(
                left, node_y,
                node_width, node_height,
            )

            is_target = stage["role"] == "target"

            label = (
                device["manufacturer"]
                + " " + device["model"]
            )

            from PySide6.QtGui import QFontMetrics

            font = QFont()
            font.setPointSize(10)
            font.setBold(True)

            metrics = QFontMetrics(font)

            lines = []
            current = ""

            for word in label.split():

                proposed = (
                    current + " " + word
                ).strip()

                if (
                    current
                    and metrics.horizontalAdvance(proposed)
                    > node_width - 24
                ):
                    lines.append(current)
                    current = word
                else:
                    current = proposed

            if current:
                lines.append(current)

            for index, line in enumerate(lines[:2]):

                displayed = metrics.elidedText(
                    line,
                    Qt.TextElideMode.ElideRight,
                    node_width - 24,
                )

                item = self.text(
                    displayed,
                    center,
                    node_y + 5 + index * 16,
                    PRIMARY, 10, True,
                )

                item.setToolTip(label)

            self.text(
                "Capture target" if is_target
                else device["category"].replace("_", " "),
                center, node_y + 38,
                CAPTURE if is_target else MUTED,
                10,
            )

            self.text(
                "IN: " + port_name(entry["input_port"]),
                center, node_y + 66, MUTED, 9,
            )

            self.text(
                "OUT: " + port_name(entry["output_port"]),
                center, node_y + 91, MUTED, 9,
            )

            self.socket(
                left, node_y + 65,
                CAPTURE, bool(entry["input_port"]),
            )

            self.socket(
                right, node_y + 65,
                CAPTURE, bool(entry["output_port"]),
            )

            self.equipment_hit_area(
                stage["stage_id"],
                left,
                node_y,
                node_width,
                node_height,
                label,
            )

            self.connector_hit_area(
                stage["stage_id"],
                "input",
                left,
                node_y + 65,
            )

            self.connector_hit_area(
                stage["stage_id"],
                "output",
                right,
                node_y + 65,
            )

            if stage["role"] == "intermediate":

                self.removal_button(
                    stage["stage_id"],
                    right - 5,
                    node_y + 5,
                )

        for previous, following in zip(
            resolved, resolved[1:]
        ):

            out_port = previous["output_port"]
            in_port = following["input_port"]

            assessment = assess_connection(
                out_port, in_port
            )

            status = assessment["status"]

            complete = bool(out_port and in_port)

            color = (
                INCOMPATIBLE
                if status == "incompatible"
                else CAPTURE
            )

            a = previous["stage"]
            b = following["stage"]

            if a["role"] == "source":

                start = (send_x, 150)

            else:

                position = positions.get(a["stage_id"])

                if position is None:
                    continue

                start = (position[1], position[2])

            if b["role"] == "recording":

                end = (return_x, 150)

            else:

                position = positions.get(b["stage_id"])

                if position is None:
                    continue

                end = (position[0], position[2])

            if a["role"] == "source":

                points = [
                    start,
                    (30, start[1]),
                    (30, end[1]),
                    end,
                ]

                arrow_direction = "right"

            elif b["role"] == "recording":

                points = [
                    start,
                    (width - 30, start[1]),
                    (width - 30, end[1]),
                    end,
                ]

                arrow_direction = "left"

            else:

                points = [start, end]
                arrow_direction = "right"

            self.cable(points, color, complete)

            if complete and status != "compatible":

                segments = list(zip(points, points[1:]))

                first, second = max(
                    segments,
                    key=lambda pair: (
                        abs(pair[1][0] - pair[0][0])
                        + abs(pair[1][1] - pair[0][1])
                    ),
                )

                warning_x = (first[0] + second[0]) / 2
                warning_y = (first[1] + second[1]) / 2

                self.connection_warning(
                    warning_x,
                    warning_y,
                    (
                        "Incompatible connection"
                        if status == "incompatible"
                        else "Connection requires review"
                    ),
                    (
                        INCOMPATIBLE
                        if status == "incompatible"
                        else REVIEW
                    ),
                )

            if complete:

                self.arrow(
                    end[0], end[1],
                    arrow_direction, color,
                )

            insertion_index = next(
                i for i, stage in enumerate(chain["stages"])
                if stage["stage_id"] == b["stage_id"]
            )

            segments = list(zip(points, points[1:]))

            first, second = max(
                segments,
                key=lambda pair: (
                    abs(pair[1][0] - pair[0][0])
                    + abs(pair[1][1] - pair[0][1])
                ),
            )

            insert_x = (first[0] + second[0]) / 2
            insert_y = (first[1] + second[1]) / 2

            if complete and status != "compatible":

                if first[0] == second[0]:
                    insert_y += 27
                else:
                    insert_y += 30

            self.insertion_button(
                insertion_index,
                insert_x,
                insert_y,
            )

        self.text(
            "Wiring documentation - not electrical certification",
            width / 2, 425, MUTED, 10,
        )

        self.fit_diagram()

    def fit_diagram(self):

        self.fitInView(
            self.canvas.sceneRect(),
            Qt.AspectRatioMode.KeepAspectRatio,
        )

    def resizeEvent(self, event):

        super().resizeEvent(event)
        self.fit_diagram()
