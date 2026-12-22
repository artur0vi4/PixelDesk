"""Виджет «Дата» — день недели, число и месяц + приветствие (At a Glance)."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QFont, QFontMetrics, QPainter

from .base import PixelWidget
from .. import theme
from .. import i18n

GAP = 0.12          # зазор между строками в долях кегля строки 1
LINE2_RATIO = 0.50  # кегль приветствия относительно строки 1

_GREET_KEYS = ((5, 12, "greet_morning"), (12, 18, "greet_day"),
               (18, 23, "greet_evening"))


def greeting(hour: int) -> str:
    for lo, hi, key in _GREET_KEYS:
        if lo <= hour < hi:
            return i18n.t(key)
    return i18n.t("greet_night")


class DateWidget(PixelWidget):
    TITLE = "w_date"

    def __init__(self, app_cfg: dict):
        super().__init__(app_cfg, "date")
        self.setMinimumSize(230, 92)
        self._timer = QTimer(self)
        self._timer.setInterval(20000)
        self._timer.timeout.connect(self.update)
        self._timer.start()

    def paint_content(self, p: QPainter) -> None:
        now = datetime.now()
        area = QRectF(self.rect()).adjusted(
            self.pad(), self.pad(), -self.pad(), -self.pad())

        line1 = i18n.date_line(now.weekday(), now.day, now.month - 1)

        # Кегль считается ТОЧНО по измеренным метрикам активного шрифта.
        # ВАЖНО: метрики можно сравнивать только с фиксированным бюджетом —
        # размером карточки. Прежняя проверка «height() > кегль * 1.24»
        # сравнивала метрику с величиной, растущей вместе со шрифтом:
        # у Segoe UI и Roboto высота строки 1.32–1.33 кегля, условие
        # не выполнялось никогда, и текст схлопывался до минимума
        # независимо от растягивания и масштаба.
        ref = 100.0
        fm_ref = QFontMetrics(self.f(ref, QFont.Bold))
        fm_ref2 = QFontMetrics(self.f(ref, QFont.Normal))
        px_w = fm_ref.horizontalAdvance(line1) / ref          # ширина на 1px
        r1 = fm_ref.height() / ref                            # высота на 1px
        r2 = fm_ref2.height() / ref

        by_width = area.width() * 0.995 / max(px_w, 0.01)
        by_height = area.height() / (r1 + GAP + LINE2_RATIO * r2)
        h1 = max(10.0, min(by_width, by_height))

        # Страховка от округления метрик: бюджет фиксированный (карточка),
        # поэтому цикл всегда сходится на любом шрифте.
        f1 = self.f(h1, QFont.Bold)
        fm1 = QFontMetrics(f1)
        while h1 > 9 and (
                fm1.horizontalAdvance(line1) > area.width()
                or fm1.height() + GAP * h1
                + QFontMetrics(self.f(h1 * LINE2_RATIO, QFont.Normal)).height()
                > area.height()):
            h1 *= 0.96
            f1 = self.f(h1, QFont.Bold)
            fm1 = QFontMetrics(f1)

        self._text(p, QRectF(area.left(), area.top(), area.width(), fm1.height()),
                   Qt.AlignLeft | Qt.AlignVCenter, line1,
                   theme.C("on_surface"), f1)

        # вторая строка: акцентная точка + приветствие
        f2 = self.f(max(8.0, h1 * LINE2_RATIO), QFont.Medium)
        fm2 = QFontMetrics(f2)
        y2 = area.top() + fm1.height() + GAP * h1
        line_h = fm2.height()
        avail_w = area.width()
        dot_r = max(2.0, f2.pixelSize() * 0.17)
        text_x = min(avail_w, dot_r * 2 + f2.pixelSize() * 0.5)
        if y2 + line_h <= area.bottom() + 2:
            p.setPen(Qt.NoPen)
            p.setBrush(theme.rgba("primary", 0.95))
            p.drawEllipse(QPointF(area.left() + dot_r, y2 + line_h / 2),
                          dot_r, dot_r)
        greet = self._elide(greeting(now.hour), f2, max(10.0, avail_w - text_x))
        self._text(p, QRectF(area.left() + text_x, y2,
                             max(10.0, avail_w - text_x), line_h + 2),
                   Qt.AlignLeft | Qt.AlignVCenter, greet,
                   theme.rgba("on_surface_variant", 0.95), f2)
