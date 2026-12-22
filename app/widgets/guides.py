"""Направляющие линии привязки, видимые во время перетаскивания.

Пока виджет тащат или растягивают, поверх всего рабочего стола (на всех
мониторах) показывается прозрачное для мыши окно с тонкими линиями в
цвете акцента: они отмечают края/центры других виджетов и экрана, с
которыми виджет сейчас совмещён.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

from .. import theme

_overlay = None


class SnapOverlay(QWidget):
    """Прозрачное окно-подсказка с линиями привязки."""

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
            | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.NoFocus)
        self._v: tuple = ()
        self._h: tuple = ()

    def set_guides(self, vertical=(), horizontal=()) -> None:
        v, h = tuple(vertical), tuple(horizontal)
        if not v and not h:
            self.clear()
            return
        if (v, h) == (self._v, self._h) and self.isVisible():
            return
        self._v, self._h = v, h
        rect = QRect()
        for scr in QApplication.screens():
            rect = rect.united(scr.geometry())
        if rect.isEmpty():
            rect = QRect(0, 0, 1920, 1080)
        if self.geometry() != rect:
            self.setGeometry(rect)
        self.show()
        self.raise_()
        self.update()

    def clear(self) -> None:
        self._v = ()
        self._h = ()
        if self.isVisible():
            self.hide()

    def paintEvent(self, event) -> None:
        if not self._v and not self._h:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        base = QColor(theme.C("primary"))
        glow = QColor(base)
        glow.setAlphaF(0.22)
        line = QColor(base)
        line.setAlphaF(0.92)
        w, h = self.width(), self.height()
        ox, oy = self.x(), self.y()
        for gx in self._v:
            x = float(gx - ox) + 0.5
            p.setPen(QPen(glow, 5.0))
            p.drawLine(QPointF(x, 0), QPointF(x, h))
            p.setPen(QPen(line, 1.0))
            p.drawLine(QPointF(x, 0), QPointF(x, h))
        for gy in self._h:
            y = float(gy - oy) + 0.5
            p.setPen(QPen(glow, 5.0))
            p.drawLine(QPointF(0, y), QPointF(w, y))
            p.setPen(QPen(line, 1.0))
            p.drawLine(QPointF(0, y), QPointF(w, y))
        p.end()


def show_guides(vertical=(), horizontal=()) -> None:
    """Показать направляющие (координаты рабочего стола) или скрыть."""
    global _overlay
    if QApplication.instance() is None:
        return
    if _overlay is None:
        _overlay = SnapOverlay()
    _overlay.set_guides(vertical, horizontal)


def clear_guides() -> None:
    """Скрыть направляющие."""
    if _overlay is not None:
        _overlay.clear()
