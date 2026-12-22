"""Виджет «Загрузка системы»: CPU, RAM, GPU, сеть — с живыми графиками."""
from __future__ import annotations

from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetrics,
                           QLinearGradient, QPainter, QPainterPath, QPen)

from . import icons
from .base import PixelWidget
from .. import theme
from .. import i18n

HIST = 60  # точек на графике (секунд)


class SystemWidget(PixelWidget):
    TITLE = "w_system"
    disabled = Signal(str)

    def __init__(self, app_cfg: dict, monitor):
        super().__init__(app_cfg, "system")
        self.setMinimumSize(280, 250)
        self.monitor = monitor
        # истории пустые: график растёт справа налево по мере накопления
        # данных, без фальшивых нулей в начале работы
        self.cpu = deque(maxlen=HIST)
        self.ram = deque(maxlen=HIST)
        self.gpu_hist = deque(maxlen=HIST)
        self.down = deque(maxlen=HIST)
        self.up = deque(maxlen=HIST)
        self._last = {"cpu": 0.0, "ram": 0.0, "down": 0.0, "up": 0.0}
        self.gpu_val: dict | None = None
        self._gpu_missing = False
        monitor.tick.connect(self._on_tick)
        monitor.gpu.connect(self._on_gpu)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.update)
        self._timer.start()

    # ------------------------------------------------------------------ #
    def _on_tick(self, d: dict) -> None:
        self._last = d
        self.cpu.append(d["cpu"])
        self.ram.append(d["ram"])
        self.down.append(d["down"])
        self.up.append(d["up"])

    def _on_gpu(self, g) -> None:
        if g is None:
            self._gpu_missing = True
            self.gpu_hist.append(0.0)
        else:
            self._gpu_missing = False
            self.gpu_val = g
            self.gpu_hist.append(float(g.get("util") or 0.0))

    # ------------------------------------------------------------------ #
    @staticmethod
    def _fmt_speed(v: float) -> str:
        return f"{v:.1f}" if v < 10 else f"{v:.0f}"

    def _spark(self, p: QPainter, rect: QRectF, hist, color: str,
               vmax: float = 100.0, fill: bool = True,
               width_mul: float = 1.0) -> None:
        """Сглаженный график с градиентной заливкой и точкой «сейчас».

        Точки занимают правую часть шкалы (последние HIST секунд):
        пока данных меньше HIST, линия растёт от правого края.
        """
        if rect.width() < 4 or rect.height() < 3 or not len(hist):
            return
        total = max(HIST, len(hist))
        first = total - len(hist)
        pts = []
        for i, v in enumerate(hist):
            x = rect.left() + rect.width() * ((first + i) / (total - 1))
            y = rect.bottom() - rect.height() * (
                max(0.0, min(float(v), vmax)) / vmax)
            pts.append(QPointF(x, y))

        path = QPainterPath(pts[0])
        for i in range(1, len(pts)):
            p0, p1 = pts[i - 1], pts[i]
            dx = (p1.x() - p0.x()) * 0.5
            path.cubicTo(QPointF(p0.x() + dx, p0.y()),
                         QPointF(p1.x() - dx, p1.y()), p1)
        base_col = QColor(color)
        if fill and len(pts) > 1:
            fpath = QPainterPath(path)
            fpath.lineTo(pts[-1].x(), rect.bottom())
            fpath.lineTo(pts[0].x(), rect.bottom())
            fpath.closeSubpath()
            g = QLinearGradient(0, rect.top(), 0, rect.bottom())
            c1 = QColor(base_col)
            c1.setAlphaF(0.42 if theme.is_dark() else 0.30)
            cm = QColor(base_col)
            cm.setAlphaF(0.12 if theme.is_dark() else 0.08)
            c2 = QColor(base_col)
            c2.setAlphaF(0.03)
            g.setColorAt(0.0, c1)
            g.setColorAt(0.55, cm)
            g.setColorAt(1.0, c2)
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(g))
            p.drawPath(fpath)
        pen = QPen(base_col)
        pen.setWidthF(max(1.3, 2.0 * self.s) * width_mul)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        # «сейчас»: яркая точка с мягким ореолом на конце линии
        last = pts[-1]
        halo = QColor(base_col)
        halo.setAlphaF(0.26)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(last, 6.0 * self.s * width_mul, 6.0 * self.s * width_mul)
        p.setBrush(base_col)
        p.drawEllipse(last, 2.7 * self.s * width_mul, 2.7 * self.s * width_mul)

    def _chart(self, p: QPainter, tray: QRectF, hist, color: str,
               vmax: float, dual: bool = False) -> None:
        """Мини-панель графика: скруглённая подложка, сетка и кривые."""
        dark = theme.is_dark()
        radius = 12.0 * self.s
        p.setPen(QPen(theme.rgba("on_surface", 0.08 if dark else 0.07), 1.0))
        p.setBrush(theme.rgba("on_surface", 0.045 if dark else 0.032))
        p.drawRoundedRect(tray, radius, radius)

        path = QPainterPath()
        path.addRoundedRect(tray, radius, radius)
        p.save()
        p.setClipPath(path)
        # горизонтальная сетка: 25 / 50 / 75 % высоты
        grid_pen = QPen(theme.rgba("on_surface", 0.075 if dark else 0.065), 1.0)
        grid_pen.setDashPattern([2.0, 4.0])
        p.setPen(grid_pen)
        x1, x2 = tray.left() + 7 * self.s, tray.right() - 7 * self.s
        for frac in (0.25, 0.5, 0.75):
            gy = tray.top() + tray.height() * frac
            p.drawLine(QPointF(x1, gy), QPointF(x2, gy))
        # область кривых с отступами от рамки
        plot = tray.adjusted(7 * self.s, 5 * self.s, -7 * self.s, -5 * self.s)
        if dual:
            self._spark(p, plot, self.up, theme.C("tertiary"),
                        vmax=vmax, fill=False, width_mul=0.85)
            self._spark(p, plot, hist, color, vmax=vmax, fill=True)
        else:
            self._spark(p, plot, hist, color, vmax=vmax, fill=True)
        p.restore()

    @staticmethod
    def _dot_label(p: QPainter, x: float, cy: float, color: QColor,
                   text: str, font: QFont) -> None:
        """Цветная точка-легенда + подпись строки."""
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        r = max(2.5, font.pixelSize() * 0.21)
        p.drawEllipse(QPointF(x + r, cy), r, r)
        p.setFont(font)
        p.setPen(theme.rgba("on_surface_variant", 0.95))
        p.drawText(QRectF(x + r * 2 + 7, cy - 12, 600, 24),
                   int(Qt.AlignLeft | Qt.AlignVCenter), text)

    @staticmethod
    def _segments_right(p: QPainter, right: float, cy: float, h: float,
                        segs: list) -> float:
        """Рисует сегменты значения справа налево; возвращает левую границу."""
        x = right
        for text, font, color in reversed(segs):
            fm = QFontMetrics(font)
            w = fm.horizontalAdvance(text)
            p.setFont(font)
            p.setPen(QColor(color))
            p.drawText(QRectF(x - w - 2, cy - h / 2, w + 4, h),
                       int(Qt.AlignRight | Qt.AlignVCenter), text)
            x -= w
        return x

    def paint_content(self, p: QPainter) -> None:
        area = QRectF(self.rect()).adjusted(
            self.pad() * 0.9, self.pad() * 0.75, -self.pad() * 0.9, -self.pad() * 0.85)
        s = self.s

        down = self._last["down"]
        up = self._last["up"]

        hw = self.gpu_val or {}
        ct = hw.get("cpu_temp")
        # значение — тем же размером, что и название строки, только жирным:
        # не пестрит и не отнимает место у графиков
        f_val = self.f(12.5 * s, QFont.Bold)
        value_col = theme.C("on_surface")

        cpu_txt = f"{self._last['cpu']:.0f}%"
        if ct is not None:
            cpu_txt += f"  ·  {ct:.0f}°C"
        cpu_segs = [(cpu_txt, f_val, value_col)]

        gpu_parts = []
        if hw.get("util") is not None:
            gpu_parts.append(f"{hw['util']:.0f}%")
        if hw.get("temp") is not None:
            gpu_parts.append(f"{hw['temp']:.0f}°C")
        gpu_segs = [("  ·  ".join(gpu_parts), f_val, value_col)] if gpu_parts else [
            ("—", f_val, theme.rgba("on_surface_variant", 0.85))]

        net_vmax = 5.0
        for v in list(self.down) + list(self.up):
            if v > net_vmax:
                net_vmax = v
        net_vmax *= 1.25

        rows = [
            (i18n.t("lbl_cpu"), cpu_segs, self.cpu,
             theme.C("primary"), 100.0, None),
            (i18n.t("lbl_ram"),
             [(f"{self._last['ram']:.0f}%", f_val, value_col)],
             self.ram, theme.C("tertiary"), 100.0, None),
            (i18n.t("lbl_gpu"), gpu_segs, self.gpu_hist,
             theme.C("secondary"), 100.0, None),
            (i18n.t("lbl_net"), None, self.down, theme.C("primary"),
             net_vmax, True),
        ]

        n = len(rows)
        row_h = area.height() / n
        f_lab = self.f(12.5 * s, QFont.DemiBold)
        for i, (lab, segs, hist, color, vmax, dual) in enumerate(rows):
            ry = area.top() + i * row_h
            head_cy = ry + 9.5 * s
            self._dot_label(p, area.left(), head_cy, QColor(color),
                            lab, f_lab)
            if dual:
                # сеть: ↓ скорость (основной цвет) · ↑ скорость (tertiary)
                f_net = self.f(12.5 * s, QFont.Bold)
                f_u = self.f(12.5 * s, QFont.Medium)
                fm_u = QFontMetrics(f_u)
                unit_w = fm_u.horizontalAdvance(i18n.t("unit_mbit"))
                x = area.right() - unit_w
                p.setFont(f_u)
                p.setPen(theme.rgba("on_surface_variant", 0.78))
                p.drawText(QRectF(x - 2, head_cy - 12 * s, unit_w + 4, 24 * s),
                           int(Qt.AlignRight | Qt.AlignVCenter),
                           i18n.t("unit_mbit"))
                x -= 6 * s
                arrow = 11.0 * s
                fm_v = QFontMetrics(f_net)
                for val, col_key, up_icon in ((up, "tertiary", True),
                                              (down, "primary", False)):
                    txt = self._fmt_speed(val)
                    tw = fm_v.horizontalAdvance(txt)
                    x -= tw
                    p.setFont(f_net)
                    p.setPen(QColor(theme.C(col_key)))
                    p.drawText(QRectF(x - 2, head_cy - 12 * s, tw + 4, 24 * s),
                               int(Qt.AlignRight | Qt.AlignVCenter), txt)
                    x -= arrow + 2.5 * s
                    icons.draw_arrow(
                        p, QRectF(x, head_cy - arrow / 2, arrow, arrow),
                        up_icon, QColor(theme.C(col_key)), width=14.0)
                    x -= 10 * s
            else:
                self._segments_right(p, area.right(), head_cy, 24 * s, segs)
            # мини-панель графика: компактная шапка — максимум места кривым
            tray = QRectF(area.left(), ry + 20.5 * s, area.width(),
                          max(8.0, row_h - 24.5 * s))
            self._chart(p, tray, hist, color, vmax, dual=dual)
