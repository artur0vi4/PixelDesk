"""Виджет «Календарь» — месяц с навигацией, выходными и праздниками РФ.

Выходные (суббота/воскресенье) — красная подложка; российские
нерабочие праздничные дни — жирным красным с точкой-маркером.
Переносы выходных по ежегодным постановлениям правительства не
учитываются — только фиксированный список праздников.
"""
from __future__ import annotations

import calendar as calendar_mod
from datetime import date

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen

from .base import PixelWidget
from .. import theme
from .. import i18n

# Нерабочие праздничные дни РФ (ТК РФ ст. 112), (месяц, день).
# 1–8 января включают Рождество 7 января.
RU_HOLIDAYS: set = {
    (1, 1), (1, 2), (1, 3), (1, 4), (1, 5), (1, 6), (1, 7), (1, 8),
    (2, 23),   # День защитника Отечества
    (3, 8),    # Международный женский день
    (5, 1),    # Праздник Весны и Труда
    (5, 9),    # День Победы
    (6, 12),   # День России
    (11, 4),   # День народного единства
}


def is_ru_holiday(d: date) -> bool:
    """Нерабочий праздничный день РФ (фиксированный список)."""
    return (d.month, d.day) in RU_HOLIDAYS


def _add_months(d: date, n: int) -> date:
    y = d.year + (d.month - 1 + n) // 12
    m = (d.month - 1 + n) % 12 + 1
    return date(y, m, 1)


class CalendarWidget(PixelWidget):
    TITLE = "w_calendar"

    def __init__(self, app_cfg: dict):
        super().__init__(app_cfg, "calendar")
        self.setMinimumSize(250, 320)
        self._month = date.today().replace(day=1)
        self._prev_rect = QRect()
        self._next_rect = QRect()
        self._hover: str | None = None

    # ------------------------------------------------------------------ #
    def _arrow_zone(self) -> float:
        return 30.0 * self.s

    def _chevron(self, p: QPainter, rect: QRect, right: bool,
                 hot: bool = False) -> None:
        """Круглая кнопка-стрелка: мягкая подложка + шеврон."""
        cx, cy = rect.center().x(), rect.center().y()
        r = rect.width() * 0.44
        p.setPen(Qt.NoPen)
        p.setBrush(theme.rgba("primary", 0.20) if hot
                   else theme.rgba("on_surface", 0.07))
        p.drawEllipse(QPointF(cx, cy), r, r)
        pen = QPen(QColor(theme.C("primary") if hot
                          else theme.C("on_surface_variant")))
        pen.setWidthF(max(1.6, 2.0 * self.s))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        k = rect.width() * 0.15
        if right:
            pts = [QPointF(cx - k * 0.8, cy - k), QPointF(cx + k * 0.6, cy),
                   QPointF(cx - k * 0.8, cy + k)]
        else:
            pts = [QPointF(cx + k * 0.8, cy - k), QPointF(cx - k * 0.6, cy),
                   QPointF(cx + k * 0.8, cy + k)]
        p.drawPolyline(pts)

    def paint_content(self, p: QPainter) -> None:
        area = QRectF(self.rect()).adjusted(
            self.pad(), self.pad(), -self.pad(), -self.pad())
        zone = self._arrow_zone()
        title_h = 30.0 * self.s

        # --- заголовок «Октябрь 2026» (месяц — жирным, год — светлее) ---
        month_txt = i18n.month_nom(self._month.month - 1)
        year_txt = str(self._month.year)
        title_w = area.width() - 2.4 * zone
        px = title_h * 0.96
        while px > 9:
            f_m = self.f(px, QFont.Bold)
            f_y = self.f(px, QFont.Medium)
            fm_m, fm_y = QFontMetrics(f_m), QFontMetrics(f_y)
            gap = fm_m.horizontalAdvance(" ") * 0.7
            total = fm_m.horizontalAdvance(month_txt) + gap + fm_y.horizontalAdvance(year_txt)
            if total <= title_w and fm_m.height() <= title_h:
                break
            px -= 0.8
        f_m = self.f(px, QFont.Bold)
        f_y = self.f(px, QFont.Medium)
        fm_m, fm_y = QFontMetrics(f_m), QFontMetrics(f_y)
        gap = fm_m.horizontalAdvance(" ") * 0.9
        self._text(p, QRectF(area.left(), area.top(),
                             fm_m.horizontalAdvance(month_txt) + 2, title_h),
                   Qt.AlignLeft | Qt.AlignVCenter, month_txt,
                   theme.C("on_surface"), f_m)
        x_year = area.left() + fm_m.horizontalAdvance(month_txt) + gap
        self._text(p, QRectF(x_year, area.top(),
                             fm_y.horizontalAdvance(year_txt) + 2, title_h),
                   Qt.AlignLeft | Qt.AlignVCenter, year_txt,
                   theme.rgba("on_surface_variant", 0.78), f_y)

        cy = area.top() + title_h / 2
        self._prev_rect = QRect(int(area.right() - 2 * zone - 4 * self.s),
                                int(cy - zone / 2), int(zone), int(zone))
        self._next_rect = QRect(int(area.right() - zone),
                                int(cy - zone / 2), int(zone), int(zone))
        self._chevron(p, self._prev_rect, right=False, hot=self._hover == "prev")
        self._chevron(p, self._next_rect, right=True, hot=self._hover == "next")

        # --- шапка дней недели ---
        wy = area.top() + title_h + 6 * self.s
        header_h = 20.0 * self.s
        cell_w = area.width() / 7.0
        f_head = self.f(11 * self.s, QFont.DemiBold)
        for i in range(7):
            wd = i18n.wd_short(i)
            color = (theme.rgba("error", 0.92) if i >= 5
                     else theme.rgba("on_surface_variant", 0.85))
            self._text(p, QRectF(area.left() + i * cell_w, wy, cell_w, header_h),
                       Qt.AlignCenter, wd, color, f_head)

        # --- сетка дней ---
        gy = wy + header_h + 4 * self.s
        rows = 6
        row_h = (area.height() - (gy - area.top())) / rows
        first_off = self._month.weekday()          # Пн = 0
        days_in = calendar_mod.monthrange(self._month.year, self._month.month)[1]
        prev_m = _add_months(self._month, -1)
        days_prev = calendar_mod.monthrange(prev_m.year, prev_m.month)[1]
        today = date.today()

        f_day_px = max(9.0, min(13.5 * self.s, row_h * 0.42))
        f_day = self.f(f_day_px, QFont.Normal)
        f_day_m = self.f(f_day_px, QFont.Medium)
        f_day_b = self.f(f_day_px, QFont.Bold)
        dim = theme.rgba("outline", 0.42)
        err = QColor(theme.C("error"))

        for row in range(rows):
            for col in range(7):
                idx = row * 7 + col
                dnum = idx - first_off + 1
                cell = QRectF(area.left() + col * cell_w,
                              gy + row * row_h, cell_w, row_h)
                if 1 <= dnum <= days_in:
                    d = date(self._month.year, self._month.month, dnum)
                    holiday = is_ru_holiday(d)
                    weekend = col >= 5
                    cc = cell.center()
                    if d == today:
                        # сегодня — акцентный круг с мягким ореолом
                        r = min(cell.width(), cell.height()) * 0.36
                        p.setPen(Qt.NoPen)
                        p.setBrush(theme.rgba("primary", 0.16))
                        p.drawEllipse(cc, r * 1.22, r * 1.22)
                        p.setBrush(QColor(theme.C("primary")))
                        p.drawEllipse(cc, r, r)
                        p.setFont(f_day_b)
                        p.setPen(QColor(theme.C("on_primary")))
                    else:
                        p.setFont(f_day_m if weekend and not holiday else
                                  (f_day_b if holiday else f_day))
                        if holiday:
                            p.setPen(err)
                        elif weekend:
                            p.setPen(theme.rgba("error", 0.95))
                        else:
                            p.setPen(QColor(theme.C("on_surface")))
                    p.drawText(cell, int(Qt.AlignCenter), str(dnum))
                    if d != today and holiday:
                        # точка-маркер праздника под числом
                        p.setPen(Qt.NoPen)
                        p.setBrush(err)
                        dot_y = cc.y() + min(cell.width(), cell.height()) * 0.33
                        p.drawEllipse(QPointF(cc.x(), dot_y),
                                      1.8 * self.s, 1.8 * self.s)
                else:
                    n = days_prev + dnum if dnum < 1 else dnum - days_in
                    p.setFont(f_day)
                    p.setPen(dim)
                    p.drawText(cell, int(Qt.AlignCenter), str(n))

    # ------------------------------------------------------------------ #
    def mousePressEvent(self, e) -> None:
        pos = e.position().toPoint()
        if e.button() == Qt.LeftButton:
            if self._next_rect.contains(pos):
                self._month = _add_months(self._month, 1)
                self.update()
                return
            if self._prev_rect.contains(pos):
                self._month = _add_months(self._month, -1)
                self.update()
                return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:
        if not (e.buttons() & Qt.LeftButton):
            pos = e.position().toPoint()
            h = ("next" if self._next_rect.contains(pos)
                 else "prev" if self._prev_rect.contains(pos) else None)
            if h != self._hover:
                self._hover = h
                self.update()
        super().mouseMoveEvent(e)

    def leaveEvent(self, e) -> None:
        if self._hover is not None:
            self._hover = None
            self.update()
        super().leaveEvent(e)

    def hover_cursor(self, pos):
        if self._next_rect.contains(pos) or self._prev_rect.contains(pos):
            return Qt.PointingHandCursor
        return None

    def extra_menu(self, menu) -> None:
        act = menu.addAction(i18n.t("cal_today"))
        act.setData("today")

    def handle_menu_data(self, data) -> bool:
        if data == "today":
            self._month = date.today().replace(day=1)
            self.update()
            return True
        return False
