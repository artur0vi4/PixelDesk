"""Единое оформление меню PixelDesk.

QProxyStyle рисует галочки и стрелки подменю в цветах активной темы
(стандартные тёмные пиксельные глифы на тёмном фоне выглядят чужеродно),
а polish_menu() включает прозрачный фон — тогда работают скруглённые
углы из таблицы стилей QMenu.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QMenu, QProxyStyle, QStyle

from . import theme


class MenuStyle(QProxyStyle):
    """Галочки и стрелки подменю, нарисованные в цветах темы."""

    def drawPrimitive(self, element, option, painter, widget=None) -> None:
        if element == QStyle.PrimitiveElement.PE_IndicatorMenuCheckMark:
            self._check(painter, option.rect)
            return
        if element == QStyle.PrimitiveElement.PE_IndicatorArrowRight:
            self._chevron(painter, option.rect)
            return
        super().drawPrimitive(element, option, painter, widget)

    @staticmethod
    def _check(painter: QPainter, rect) -> None:
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor(theme.C("primary")))
        pen.setWidthF(2.0)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        cx, cy = rect.center().x(), rect.center().y()
        s = max(4.0, min(rect.width(), rect.height()) * 0.5)
        painter.drawPolyline([
            QPointF(cx - s * 0.62, cy + s * 0.02),
            QPointF(cx - s * 0.16, cy + s * 0.46),
            QPointF(cx + s * 0.66, cy - s * 0.46),
        ])
        painter.restore()

    @staticmethod
    def _chevron(painter: QPainter, rect) -> None:
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor(theme.C("on_surface_variant")))
        pen.setWidthF(1.8)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        cx, cy = rect.center().x(), rect.center().y()
        s = max(3.5, min(rect.width(), rect.height()) * 0.5) * 0.82
        painter.drawPolyline([
            QPointF(cx - s * 0.42, cy - s * 0.78),
            QPointF(cx + s * 0.38, cy),
            QPointF(cx - s * 0.42, cy + s * 0.78),
        ])
        painter.restore()


def polish_menu(menu: QMenu) -> QMenu:
    """Скруглённые углы для меню и всех его подменю."""
    seen: set[int] = set()

    def walk(m: QMenu) -> None:
        if id(m) in seen:
            return
        seen.add(id(m))
        m.setWindowFlags(m.windowFlags() | Qt.FramelessWindowHint
                         | Qt.NoDropShadowWindowHint)
        m.setAttribute(Qt.WA_TranslucentBackground, True)
        for act in m.actions():
            sub = act.menu()
            if sub is not None:
                walk(sub)

    walk(menu)
    return menu
