"""Виджет «Аналоговые часы» — круглый циферблат в стиле Material You.

Круглая карточка (вместо прямоугольной), классические цифры 1–12,
тонкая минутная шкала, часовая/минутная/секундная стрелки. Секундная
стрелка идёт плавно (без рывков раз в секунду). Всё рисуется от меньшей
стороны окна — растягивается и масштабируется вместе с виджетом.
"""
from __future__ import annotations

import math
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QPainter, QPen,
                           QRadialGradient)

from .base import PixelWidget
from .. import theme


class AnalogClockWidget(PixelWidget):
    TITLE = "w_clock_analog"

    def __init__(self, app_cfg: dict):
        super().__init__(app_cfg, "clock_analog")
        self.setMinimumSize(120, 120)
        self._timer = QTimer(self)
        self._timer.setInterval(40)   # плавный ход секундной стрелки (~25 к/с)
        self._timer.timeout.connect(self.update)
        self._timer.start()

    # ------------------------------------------------------------------ #
    def paintEvent(self, event) -> None:
        """Карточка той же формы, что у остальных виджетов, + циферблат."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        self.paint_card_bg(p, rect, self.radius())

        c = QPointF(self.width() / 2.0, self.height() / 2.0)
        # циферблат вписан в карточку с небольшим отступом от краёв
        inner_pad = max(7.0, 8.0 * self.s)
        r = min(self.width(), self.height()) / 2.0 - inner_pad - 1.0
        if r < 4:
            return

        # мягкое сияние в центре циферблата
        g = QRadialGradient(c.x(), c.y() - r * 0.15, r * 1.05)
        g.setColorAt(0.0, theme.rgba("primary", 0.10 if theme.is_dark() else 0.07))
        g.setColorAt(1.0, theme.rgba("primary", 0.0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(c, r * 0.99, r * 0.99)

        # тонкое кольцо по краю циферблата
        p.setPen(QPen(theme.rgba("on_surface", 0.09), max(1.0, 0.010 * r)))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, r, r)

        now = datetime.now()
        self._face(p, c, r)
        self._hands(p, c, r, now)
        self._paint_grip(p)

    def _face(self, p: QPainter, c: QPointF, r: float) -> None:
        """Минутная шкала (60 меток) + классические цифры 1–12.
        Четвертные (12-3-6-9) — крупнее, ярче и полужирные."""
        # --- минутная шкала по краю ------------------------------------- #
        for i in range(60):
            a = math.radians(i * 6.0)
            hour_tick = (i % 5 == 0)
            quarter = (i % 15 == 0)
            sa, ca = math.sin(a), math.cos(a)
            if hour_tick:
                r1 = (0.868 if quarter else 0.878) * r
                r2 = (0.935 if quarter else 0.928) * r
            else:
                r1 = 0.902 * r
                r2 = 0.925 * r
            if quarter:
                col = theme.rgba("on_surface", 0.62)
            elif hour_tick:
                col = theme.rgba("on_surface_variant", 0.55)
            else:
                col = theme.rgba("on_surface_variant", 0.30)
            pen = QPen(col)
            pen.setWidthF(max(1.0, (0.016 if quarter else
                                    0.011 if hour_tick else 0.007) * r))
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(c.x() + r1 * sa, c.y() - r1 * ca),
                       QPointF(c.x() + r2 * sa, c.y() - r2 * ca))

        # --- цифры ------------------------------------------------------- #
        for i in range(12):
            n = 12 if i == 0 else i
            quarter = (i % 3 == 0)
            a = math.radians(i * 30.0)
            pos = QPointF(c.x() + 0.715 * r * math.sin(a),
                          c.y() - 0.715 * r * math.cos(a))
            font = self.f((0.170 if quarter else 0.148) * r,
                          QFont.Weight.Bold if quarter
                          else QFont.Weight.DemiBold)
            p.setFont(font)
            p.setPen(QColor(theme.C("on_surface" if quarter
                                    else "on_surface_variant")))
            # центр глифа точно в точке pos (учёт реальных метрик цифры)
            br = QFontMetrics(font).tightBoundingRect(str(n))
            p.drawText(QPointF(pos.x() - br.center().x(),
                               pos.y() - br.center().y()), str(n))

    def _hands(self, p: QPainter, c: QPointF, r: float, now: datetime) -> None:
        # плавные доли: секундная стрелка движется непрерывно
        frac = now.microsecond / 1_000_000.0
        sec = now.second + frac
        minute = now.minute + sec / 60.0
        hour = (now.hour % 12) + minute / 60.0

        def hand(angle_deg: float, length: float, width: float,
                 color, tail: float = 0.0) -> None:
            a = math.radians(angle_deg)
            pen = QPen(color)
            pen.setWidthF(max(2.0, width * r))
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(c.x() + tail * r * math.sin(a),
                               c.y() - tail * r * math.cos(a)),
                       QPointF(c.x() + length * r * math.sin(a),
                               c.y() - length * r * math.cos(a)))

        hand(hour * 30.0, 0.43, 0.056, QColor(theme.C("on_surface")))
        hand(minute * 6.0, 0.63, 0.040, QColor(theme.C("on_surface")))

        # секундная стрелка с акцентной точкой на конце
        acc = math.radians(sec * 6.0)
        primary = QColor(theme.C("primary"))
        hand(sec * 6.0, 0.80, 0.016, primary, tail=0.17)
        p.setPen(Qt.NoPen)
        p.setBrush(primary)
        p.drawEllipse(QPointF(c.x() + 0.80 * r * math.sin(acc),
                              c.y() - 0.80 * r * math.cos(acc)),
                      0.030 * r, 0.030 * r)

        p.setBrush(primary)
        p.drawEllipse(c, 0.048 * r, 0.048 * r)
        p.setBrush(QColor(theme.C("on_primary")))
        p.drawEllipse(c, 0.020 * r, 0.020 * r)
