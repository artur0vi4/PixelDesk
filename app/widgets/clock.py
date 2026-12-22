"""Виджет «Часы» — крупные цифры 24-часового формата, как на Pixel."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QFont, QFontMetrics, QPainter

from .base import PixelWidget
from .. import theme
from .. import i18n


class ClockWidget(PixelWidget):
    TITLE = "w_clock"

    def __init__(self, app_cfg: dict):
        super().__init__(app_cfg, "clock")
        self.setMinimumSize(170, 96)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._sync_timer()
        self._timer.start()

    def _show_seconds(self) -> bool:
        return bool(self.cfg.get("show_seconds", False))

    def _sync_timer(self) -> None:
        self._timer.setInterval(1000 if self._show_seconds() else 3000)

    def extra_menu(self, menu) -> None:
        act = menu.addAction(i18n.t("clock_seconds"))
        act.setCheckable(True)
        act.setChecked(self._show_seconds())
        act.setData("show_seconds")

    def handle_menu_data(self, data) -> bool:
        if data == "show_seconds":
            self.cfg["show_seconds"] = not self._show_seconds()
            self._sync_timer()
            self.update()
            self.persist()
            return True
        return False

    def paint_content(self, p: QPainter) -> None:
        now = datetime.now()
        text = f"{now.hour:02d}:{now.minute:02d}"
        show_sec = self._show_seconds()
        sec_txt = f"{now.second:02d}" if show_sec else ""
        area = QRectF(self.rect()).adjusted(
            self.pad() * 0.9, self.pad() * 0.32, -self.pad() * 0.9, -self.pad() * 0.32)
        # реальное отношение высоты строки к кеглю у активного шрифта
        # (Manrope ~1.36, DejaVu 1.17 — различие заметное)
        ratio = QFontMetrics(self.f(100.0, QFont.ExtraBold)).height() / 100.0
        size = area.height() * 0.90 / max(1.0, ratio)
        # страховка: бюджет фиксированный (карточка) — цикл сходится
        while size > 10:
            font = self.f(size, QFont.ExtraBold)
            fm = QFontMetrics(font)
            total_w = fm.horizontalAdvance(text)
            if show_sec:
                total_w += size * 0.10 + QFontMetrics(
                    self.f(size * 0.40, QFont.Bold)).horizontalAdvance(sec_txt)
            if total_w <= area.width() and fm.height() <= area.height():
                break
            size *= 0.95
        font = self.f(size, QFont.ExtraBold)
        fm = QFontMetrics(font)
        self._text(p, area, Qt.AlignLeft | Qt.AlignVCenter, text,
                   theme.C("on_surface"), font)
        if show_sec:
            # секунды — меньшим кеглем на одной базовой линии, акцентным цветом
            f_sec = self.f(size * 0.40, QFont.Bold)
            fm_s = QFontMetrics(f_sec)
            x = area.left() + fm.horizontalAdvance(text) + size * 0.08
            baseline = area.center().y() + (fm.ascent() - fm.descent()) / 2.0
            self._text(p, QRectF(x, baseline - fm_s.ascent(),
                                 fm_s.horizontalAdvance(sec_txt) + 4,
                                 fm_s.height()),
                       Qt.AlignLeft | Qt.AlignTop, sec_txt,
                       theme.C("primary"), f_sec)
