"""Lightweight native QPainter interactive charts with smooth animations & hover tooltips.

Designed specifically for Windows 8GB RAM laptops: zero matplotlib/numpy overhead,
full Light & Dark theme support, and subject-wise colors.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from config import get_palette


class CircularProgressWidget(QWidget):
    """Animated circular ring showing Daily Goal completion % and remaining count."""

    def __init__(self, size: int = 156, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._value = 0.0
        self._target = 100.0
        self._display_ratio = 0.0
        self._theme = "light"
        self._accent = "#2563EB"
        self._center_label = "0%"
        self._sub_label = "0 / 0"
        self.setMinimumSize(min(130, size), min(130, size))
        self.setMaximumSize(size + 24, size + 24)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(420)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def set_progress(self, completed: int, total: int, accent: str = "#2563EB", sub_label: str | None = None) -> None:
        self._value = max(0, completed)
        self._target = max(1, total)
        self._accent = accent
        ratio = min(1.0, self._value / self._target) if self._target else 0.0
        pct = int(round(ratio * 100))
        self._center_label = f"{pct}%"
        self._sub_label = sub_label if sub_label is not None else f"{int(completed)} / {int(total)}"
        self._anim.stop()
        self._anim.setStartValue(self._display_ratio)
        self._anim.setEndValue(ratio)
        self._anim.start()

    def _on_anim(self, val) -> None:
        self._display_ratio = float(val)
        self.update()

    def paintEvent(self, _event) -> None:
        p = get_palette(self._theme)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        side = min(self.width(), self.height()) - 18
        rect = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        pen_width = max(10, side * 0.11)

        track_pen = QPen(QColor(p["gridline"]), pen_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(track_pen)
        painter.drawArc(rect, 0, 360 * 16)

        if self._display_ratio > 0.001:
            accent_color = QColor("#22C55E" if self._display_ratio >= 1.0 else self._accent)
            arc_pen = QPen(accent_color, pen_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(arc_pen)
            span = -int(round(self._display_ratio * 360 * 16))
            painter.drawArc(rect, 90 * 16, span)

        painter.setPen(QColor(p["text_main"]))
        f_big = QFont("Segoe UI", max(16, int(side * 0.18)), QFont.Weight.Bold)
        painter.setFont(f_big)
        painter.drawText(QRectF(rect.left(), rect.top() + side * 0.25, side, side * 0.34), Qt.AlignmentFlag.AlignCenter, self._center_label)

        painter.setPen(QColor(p["text_muted"]))
        f_sub = QFont("Segoe UI", max(9, int(side * 0.085)))
        painter.setFont(f_sub)
        painter.drawText(QRectF(rect.left(), rect.top() + side * 0.56, side, side * 0.22), Qt.AlignmentFlag.AlignCenter, self._sub_label)


class AnimatedProgressBar(QWidget):
    """Rounded animated progress bar for Daily Practice and Weekly Goal tracking."""

    def __init__(self, height: int = 12, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ratio = 0.0
        self._theme = "light"
        self._color = "#2563EB"
        self.setFixedHeight(height)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(350)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def set_progress(self, completed: int, total: int, color: str = "#2563EB") -> None:
        self._color = "#22C55E" if total > 0 and completed >= total else color
        target = min(1.0, max(0.0, completed / max(1, total)))
        self._anim.stop()
        self._anim.setStartValue(self._ratio)
        self._anim.setEndValue(target)
        self._anim.start()

    def _on_anim(self, val) -> None:
        self._ratio = float(val)
        self.update()

    def paintEvent(self, _event) -> None:
        p = get_palette(self._theme)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.height() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p["gridline"]))
        painter.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), r, r)
        if self._ratio > 0.005:
            w = max(self.height(), self.width() * self._ratio)
            painter.setBrush(QColor(self._color))
            painter.drawRoundedRect(QRectF(0, 0, min(self.width(), w), self.height()), r, r)


class BarChartWidget(QWidget):
    """Interactive vertical bar chart with rounded caps, animated growth, and hover tooltips."""

    def __init__(self, unit: str = "", default_color: str = "#2563EB", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[dict] = []
        self._unit = unit
        self._default_color = default_color
        self._theme = "light"
        self._progress = 1.0
        self._bar_rects: list[tuple[QRectF, str]] = []
        self._hover_idx = -1
        self.setMinimumSize(140, 175)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding)
        self.setMouseTracking(True)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(380)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def set_data(self, items: list[dict], unit: str | None = None, color: str | None = None) -> None:
        """items: [{'label': str, 'value': float, 'tooltip': str, 'color': optional str}]"""
        self._items = items
        if unit is not None:
            self._unit = unit
        if color is not None:
            self._default_color = color
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

    def _on_anim(self, val) -> None:
        self._progress = float(val)
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        hit = -1
        for i, (rect, tip) in enumerate(self._bar_rects):
            if rect.adjusted(-4, -10, 4, 8).contains(pos):
                hit = i
                QToolTip.showText(event.globalPosition().toPoint(), tip, self)
                break
        if hit != self._hover_idx:
            self._hover_idx = hit
            self.update()
        if hit < 0:
            QToolTip.hideText()

    def leaveEvent(self, _event) -> None:
        if self._hover_idx >= 0:
            self._hover_idx = -1
            self.update()

    def paintEvent(self, _event) -> None:
        p = get_palette(self._theme)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._bar_rects = []

        w = self.width()
        h = self.height()
        left, right, top, bottom = 34, 14, 16, 28
        plot_w = max(10, w - left - right)
        plot_h = max(10, h - top - bottom)

        max_val = max((float(i.get("value", 0)) for i in self._items), default=0.0)
        scale_max = max(4.0, math.ceil(max_val * 1.15))

        # Horizontal gridlines + Y ticks
        painter.setFont(QFont("Segoe UI", 8))
        for step in range(5):
            frac = step / 4.0
            y = top + plot_h * (1.0 - frac)
            painter.setPen(QPen(QColor(p["gridline"]), 1))
            painter.drawLine(QPointF(left, y), QPointF(w - right, y))
            painter.setPen(QColor(p["text_muted"]))
            tick_val = scale_max * frac
            txt = f"{tick_val:.0f}" if tick_val >= 10 or tick_val == int(tick_val) else f"{tick_val:.1f}"
            painter.drawText(QRectF(0, y - 8, left - 6, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, txt)

        n = len(self._items)
        if n == 0:
            painter.setPen(QColor(p["text_muted"]))
            painter.drawText(QRectF(left, top, plot_w, plot_h), Qt.AlignmentFlag.AlignCenter, "No data recorded yet")
            return

        slot = plot_w / n
        bar_w = max(6.0, min(32.0, slot * 0.56))

        for i, item in enumerate(self._items):
            val = max(0.0, float(item.get("value", 0)))
            bar_h = (val / scale_max) * plot_h * self._progress
            x = left + i * slot + (slot - bar_w) / 2.0
            y = top + plot_h - bar_h
            bar_rect = QRectF(x, y, bar_w, max(0.0, bar_h))

            col = QColor(str(item.get("color") or self._default_color))
            if i == self._hover_idx:
                col = col.lighter(115)

            painter.setPen(Qt.PenStyle.NoPen)
            # Subtle background slot for zero readability
            painter.setBrush(QColor(p["gridline"]))
            painter.drawRoundedRect(QRectF(x, top, bar_w, plot_h), 5, 5)
            if bar_h > 1.0:
                painter.setBrush(col)
                painter.drawRoundedRect(bar_rect, 5, 5)

            label = str(item.get("label", ""))
            painter.setPen(QColor(p["text_main"] if i == self._hover_idx else p["text_muted"]))
            painter.setFont(QFont("Segoe UI", 8))
            painter.drawText(QRectF(left + i * slot, h - bottom + 4, slot, 18), Qt.AlignmentFlag.AlignCenter, label)

            tip = str(item.get("tooltip") or f"{label}: {val:g} {self._unit}".strip())
            self._bar_rects.append((QRectF(x, top, bar_w, plot_h), tip))


class LineChartWidget(QWidget):
    """Interactive smooth line chart for monthly question completion trends."""

    def __init__(self, color: str = "#8B5CF6", unit: str = "questions", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[dict] = []
        self._color = color
        self._unit = unit
        self._theme = "light"
        self._points: list[tuple[QPointF, str]] = []
        self._hover_idx = -1
        self.setMinimumSize(140, 175)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding)
        self.setMouseTracking(True)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def set_data(self, items: list[dict], color: str | None = None) -> None:
        self._items = items
        if color:
            self._color = color
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        hit = -1
        best_dist = 18.0
        for i, (pt, tip) in enumerate(self._points):
            d = math.hypot(pos.x() - pt.x(), pos.y() - pt.y())
            if d < best_dist:
                best_dist = d
                hit = i
        if hit != self._hover_idx:
            self._hover_idx = hit
            self.update()
        if hit >= 0:
            QToolTip.showText(event.globalPosition().toPoint(), self._points[hit][1], self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, _event) -> None:
        if self._hover_idx >= 0:
            self._hover_idx = -1
            self.update()

    def paintEvent(self, _event) -> None:
        p = get_palette(self._theme)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._points = []

        w, h = self.width(), self.height()
        left, right, top, bottom = 34, 14, 16, 28
        plot_w = max(10, w - left - right)
        plot_h = max(10, h - top - bottom)

        max_val = max((float(i.get("value", 0)) for i in self._items), default=0.0)
        scale_max = max(5.0, math.ceil(max_val * 1.2))

        painter.setFont(QFont("Segoe UI", 8))
        for step in range(5):
            frac = step / 4.0
            y = top + plot_h * (1.0 - frac)
            painter.setPen(QPen(QColor(p["gridline"]), 1))
            painter.drawLine(QPointF(left, y), QPointF(w - right, y))
            painter.setPen(QColor(p["text_muted"]))
            painter.drawText(QRectF(0, y - 8, left - 6, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{scale_max * frac:.0f}")

        n = len(self._items)
        if n == 0:
            painter.setPen(QColor(p["text_muted"]))
            painter.drawText(QRectF(left, top, plot_w, plot_h), Qt.AlignmentFlag.AlignCenter, "No progress recorded yet")
            return

        pts: list[QPointF] = []
        for i, item in enumerate(self._items):
            x = left + (plot_w * i / max(1, n - 1))
            val = max(0.0, float(item.get("value", 0)))
            y = top + plot_h * (1.0 - val / scale_max)
            pt = QPointF(x, y)
            pts.append(pt)
            tip = str(item.get("tooltip") or f"{item.get('date', item.get('label', ''))}: {val:g} {self._unit}")
            self._points.append((pt, tip))

        # Soft area fill
        fill_path = QPainterPath()
        fill_path.moveTo(pts[0].x(), top + plot_h)
        for pt in pts:
            fill_path.lineTo(pt)
        fill_path.lineTo(pts[-1].x(), top + plot_h)
        fill_path.closeSubpath()
        fill_col = QColor(self._color)
        fill_col.setAlpha(38 if self._theme == "light" else 55)
        painter.fillPath(fill_path, fill_col)

        # Crisp line
        line_path = QPainterPath()
        line_path.moveTo(pts[0])
        for pt in pts[1:]:
            line_path.lineTo(pt)
        painter.setPen(QPen(QColor(self._color), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(line_path)

        # Dots & sparse X-axis labels
        step_lbl = max(1, n // 7)
        for i, pt in enumerate(pts):
            if i == self._hover_idx or float(self._items[i].get("value", 0)) > 0:
                r = 5.0 if i == self._hover_idx else 3.0
                painter.setPen(QPen(QColor(p["card"]), 1.5))
                painter.setBrush(QColor(self._color))
                painter.drawEllipse(pt, r, r)
            if i % step_lbl == 0 or i == n - 1:
                painter.setPen(QColor(p["text_muted"]))
                painter.drawText(QRectF(pt.x() - 18, h - bottom + 4, 36, 18), Qt.AlignmentFlag.AlignCenter, str(self._items[i].get("label", "")))


class DonutChartWidget(QWidget):
    """Interactive subject-wise donut chart with distinct Blue/Purple/Teal/Orange segments."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[dict] = []
        self._theme = "light"
        self._hover_idx = -1
        self._slices: list[tuple[float, float, str]] = []
        self.setMinimumSize(160, 175)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding)
        self.setMouseTracking(True)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.update()

    def set_data(self, items: list[dict]) -> None:
        """items: [{'name': str, 'value': int, 'color': str}]"""
        self._items = items
        self.update()

    def _chart_rect(self) -> QRectF:
        side = min(self.width() * 0.48, self.height() - 24)
        side = max(76.0, side)
        return QRectF(10, (self.height() - side) / 2.0, side, side)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        rect = self._chart_rect()
        center = rect.center()
        dx = event.position().x() - center.x()
        dy = event.position().y() - center.y()
        dist = math.hypot(dx, dy)
        r_outer = rect.width() / 2.0
        r_inner = r_outer * 0.55
        if r_inner <= dist <= r_outer + 6:
            angle = (math.degrees(math.atan2(-dy, dx)) + 360.0) % 360.0
            # Convert from math degrees (0=right, CCW) to top-clockwise offset
            cw = (90.0 - angle + 360.0) % 360.0
            for idx, (start_deg, span_deg, tip) in enumerate(self._slices):
                if start_deg <= cw <= start_deg + span_deg:
                    self._hover_idx = idx
                    QToolTip.showText(event.globalPosition().toPoint(), tip, self)
                    self.update()
                    return
        if self._hover_idx >= 0:
            self._hover_idx = -1
            self.update()
        QToolTip.hideText()

    def leaveEvent(self, _event) -> None:
        if self._hover_idx >= 0:
            self._hover_idx = -1
            self.update()

    def paintEvent(self, _event) -> None:
        p = get_palette(self._theme)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._slices = []

        rect = self._chart_rect()
        thickness = max(14.0, rect.width() * 0.21)
        draw_rect = rect.adjusted(thickness / 2, thickness / 2, -thickness / 2, -thickness / 2)
        total = sum(max(0, int(i.get("value", 0))) for i in self._items)

        if total == 0:
            painter.setPen(QPen(QColor(p["gridline"]), thickness))
            painter.drawArc(draw_rect, 0, 360 * 16)
        else:
            start_cw = 0.0
            for idx, item in enumerate(self._items):
                val = max(0, int(item.get("value", 0)))
                if val <= 0:
                    continue
                span_deg = (val / total) * 360.0
                col = QColor(str(item.get("color", "#2563EB")))
                pen_w = thickness + (4.0 if idx == self._hover_idx else 0.0)
                painter.setPen(QPen(col, pen_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
                qt_start = int(round((90.0 - start_cw) * 16))
                qt_span = -int(round(span_deg * 16))
                painter.drawArc(draw_rect, qt_start, qt_span)
                pct = int(round((val * 100.0) / total))
                self._slices.append((start_cw, span_deg, f"{item['name']}: {val} completed ({pct}%)"))
                start_cw += span_deg

        # Center total readout
        painter.setPen(QColor(p["text_main"]))
        painter.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        painter.drawText(rect.adjusted(0, -10, 0, 0), Qt.AlignmentFlag.AlignCenter, str(total))
        painter.setPen(QColor(p["text_muted"]))
        painter.setFont(QFont("Segoe UI", 8))
        painter.drawText(rect.adjusted(0, 22, 0, 0), Qt.AlignmentFlag.AlignCenter, "Completed")

        # Right-side color-coded legend
        leg_x = rect.right() + 18
        leg_w = max(40, self.width() - leg_x - 8)
        y = max(18.0, (self.height() - len(self._items) * 28) / 2.0)
        for item in self._items:
            col = QColor(str(item.get("color", "#2563EB")))
            val = int(item.get("value", 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(col)
            painter.drawRoundedRect(QRectF(leg_x, y + 4, 10, 10), 3, 3)

            painter.setPen(QColor(p["text_main"]))
            painter.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
            name = str(item.get("short") or item.get("name", ""))
            painter.drawText(QRectF(leg_x + 16, y, leg_w - 50, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)

            painter.setPen(QColor(p["text_muted"]))
            painter.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
            painter.drawText(QRectF(leg_x + leg_w - 40, y, 36, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(val))
            y += 28
