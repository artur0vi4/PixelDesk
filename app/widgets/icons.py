"""Векторные иконки PixelDesk — рисуются QPainter'ом, без эмодзи и картинок.

Погодные иконки строятся по коду WMO и выглядят одинаково на любой
системе (эмодзи зависят от шрифта и в Roboto/на части ПК превращаются
в квадратики). Все иконки рисуются в условном квадрате 100×100 и
масштабируются под нужный прямоугольник.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient)

from .. import theme


# ---------------------------------------------------------------------- #
#  Код WMO -> вид иконки
# ---------------------------------------------------------------------- #
def weather_kind(code: int, is_day: bool = True) -> str:
    """Вид векторной иконки для кода WMO."""
    try:
        c = int(code)
    except Exception:
        c = 3
    if c == 0:
        return "sun" if is_day else "moon"
    if c in (1, 2):
        return "partly" if is_day else "partly_night"
    if c in (45, 48):
        return "fog"
    if c in (51, 53, 55, 56, 57):
        return "drizzle"
    if c in (61, 80):
        return "rain_light"
    if c in (63, 81):
        return "rain"
    if c in (65, 82):
        return "rain_heavy"
    if c in (66, 67):
        return "sleet"
    if c in (71, 77, 85):
        return "snow_light"
    if c in (73,):
        return "snow"
    if c in (75, 86):
        return "snow_heavy"
    if c in (95, 96, 99):
        return "thunder"
    return "cloud"


# ---------------------------------------------------------------------- #
#  Палитра иконок (подстраивается под тёмную/светлую тему)
# ---------------------------------------------------------------------- #
class _Col:
    def __init__(self) -> None:
        dark = theme.is_dark()
        self.sun = QColor("#FFC24B" if dark else "#F5A623")
        self.sun_hi = QColor("#FFD98A" if dark else "#FFC85A")
        self.moon = QColor("#F5E3AE" if dark else "#E0A93B")
        self.moon_hi = QColor("#FFF3CC" if dark else "#F0C060")
        self.cloud_top = QColor("#F3F6FC" if dark else "#FFFFFF")
        self.cloud_bot = QColor("#BFCBE0" if dark else "#AEBED4")
        self.cloud_back = QColor("#8E9BB3" if dark else "#9FB0C8")
        self.rain = QColor("#74B9FF" if dark else "#2F7FE0")
        self.snow = QColor("#C9E4FF" if dark else "#5E9FE6")
        self.bolt = QColor("#FFD166")
        self.mist = QColor("#D7DFEE" if dark else "#8FA1B8")


def _cloud_grad(y0: float = 34.0, y1: float = 78.0) -> QLinearGradient:
    c = _Col()
    g = QLinearGradient(0, y0, 0, y1)
    g.setColorAt(0.0, c.cloud_top)
    g.setColorAt(1.0, c.cloud_bot)
    return g


def _draw_sun(p: QPainter, cx: float, cy: float, r: float, rays: int = 8,
              ray_in: float = 1.42, ray_out: float = 1.95,
              width: float = 6.2) -> None:
    c = _Col()
    # лучи
    pen = QPen(c.sun)
    pen.setWidthF(width)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    for i in range(rays):
        a = 2 * math.pi * i / rays - math.pi / 2
        ca, sa = math.cos(a), math.sin(a)
        p.drawLine(QPointF(cx + ca * r * ray_in, cy + sa * r * ray_in),
                   QPointF(cx + ca * r * ray_out, cy + sa * r * ray_out))
    # диск с мягким градиентом
    g = QRadialGradient(cx - r * 0.3, cy - r * 0.3, r * 1.6)
    g.setColorAt(0.0, c.sun_hi)
    g.setColorAt(1.0, c.sun)
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(cx, cy), r, r)


def _draw_cloud(p: QPainter, grad: QBrush | None = None,
                dx: float = 0.0, dy: float = 0.0, scale: float = 1.0) -> None:
    p.save()
    p.translate(dx, dy)
    if scale != 1.0:
        p.translate(50, 55)
        p.scale(scale, scale)
        p.translate(-50, -55)
    p.setPen(Qt.NoPen)
    p.setBrush(grad or QBrush(_cloud_grad()))
    # основание + четыре округлых «бугра» — сливаются в одно облако,
    # потому что заливка одна и та же (градиент в координатах painter'а)
    p.drawRoundedRect(QRectF(20, 54, 62, 22), 11, 11)
    p.drawEllipse(QPointF(34, 57), 14, 14)
    p.drawEllipse(QPointF(49, 47), 18, 18)
    p.drawEllipse(QPointF(65, 54), 15, 15)
    p.drawEllipse(QPointF(76, 62), 11, 11)
    p.restore()


def _draw_moon(p: QPainter, cx: float, cy: float, r: float,
               stars: bool = True) -> None:
    c = _Col()
    path = QPainterPath()
    path.addEllipse(QPointF(cx, cy), r, r)
    cut = QPainterPath()
    cut.addEllipse(QPointF(cx + r * 0.42, cy - r * 0.24), r * 0.92, r * 0.92)
    crescent = path.subtracted(cut)
    g = QLinearGradient(cx - r, cy - r, cx + r, cy + r)
    g.setColorAt(0.0, c.moon_hi)
    g.setColorAt(1.0, c.moon)
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawPath(crescent)
    if stars:
        p.setBrush(c.moon)
        for sx, sy, sr in ((cx + r * 0.95, cy - r * 0.62, r * 0.15),
                           (cx + r * 1.18, cy + r * 0.02, r * 0.10),
                           (cx - r * 0.92, cy + r * 0.72, r * 0.11)):
            _draw_sparkle(p, sx, sy, sr)


def _draw_sparkle(p: QPainter, cx: float, cy: float, r: float) -> None:
    """Четырёхлучевая звёздочка."""
    path = QPainterPath()
    path.moveTo(cx, cy - r)
    path.quadTo(cx + r * 0.22, cy - r * 0.22, cx + r, cy)
    path.quadTo(cx + r * 0.22, cy + r * 0.22, cx, cy + r)
    path.quadTo(cx - r * 0.22, cy + r * 0.22, cx - r, cy)
    path.quadTo(cx - r * 0.22, cy - r * 0.22, cx, cy - r)
    p.drawPath(path)


def _drops(p: QPainter, xs, y0: float, y1: float, width: float = 6.0,
           slant: float = -4.0, color: QColor | None = None) -> None:
    c = color or _Col().rain
    pen = QPen(c)
    pen.setWidthF(width)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    for x in xs:
        p.drawLine(QPointF(x, y0), QPointF(x + slant, y1))


def _drizzle(p: QPainter, xs, y0: float, y1: float) -> None:
    c = _Col().rain
    pen = QPen(c)
    pen.setWidthF(4.6)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    for x in xs:
        p.drawLine(QPointF(x, y0), QPointF(x - 1.2, y1))


def _flakes(p: QPainter, spots, r: float = 6.0) -> None:
    """Снежинки: шесть коротких лучей из центра."""
    c = _Col().snow
    pen = QPen(c)
    pen.setWidthF(max(2.0, r * 0.42))
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    for x, y in spots:
        for k in range(3):
            a = math.pi * k / 3 + math.pi / 6
            dx, dy = math.cos(a) * r, math.sin(a) * r
            p.drawLine(QPointF(x - dx, y - dy), QPointF(x + dx, y + dy))


def _bolt(p: QPainter, scale: float = 1.0) -> None:
    c = _Col().bolt
    p.save()
    p.translate(50, 86)
    p.scale(scale, scale)
    p.translate(-50, -86)
    path = QPainterPath()
    path.moveTo(55, 68)
    path.lineTo(38, 87)
    path.lineTo(48, 87)
    path.lineTo(42, 101)
    path.lineTo(63, 80)
    path.lineTo(52, 80)
    path.lineTo(58, 68)
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(c)
    p.drawPath(path)
    p.restore()


# ---------------------------------------------------------------------- #
#  Публичная отрисовка погодной иконки
# ---------------------------------------------------------------------- #
def draw_weather(p: QPainter, rect: QRectF, code: int,
                 is_day: bool = True) -> None:
    """Рисует погодную иконку по коду WMO в квадрате rect."""
    kind = weather_kind(code, is_day)
    side = min(rect.width(), rect.height())
    if side <= 2:
        return
    p.save()
    p.setRenderHint(QPainter.Antialiasing, True)
    p.translate(rect.center().x() - side / 2.0,
                rect.center().y() - side / 2.0)
    p.scale(side / 100.0, side / 100.0)
    _paint_kind(p, kind)
    p.restore()


def _paint_kind(p: QPainter, kind: str) -> None:
    c = _Col()
    if kind == "sun":
        _draw_sun(p, 50, 50, 18.5)
    elif kind == "moon":
        _draw_moon(p, 46, 52, 27)
    elif kind == "partly":
        _draw_sun(p, 36, 34, 12.5, ray_in=1.38, ray_out=1.95, width=5.0)
        _draw_cloud(p, QBrush(_cloud_grad(46, 84)), dx=8, dy=12, scale=0.9)
    elif kind == "partly_night":
        _draw_moon(p, 32, 32, 15, stars=False)
        _draw_cloud(p, QBrush(_cloud_grad(46, 84)), dx=8, dy=12, scale=0.9)
    elif kind == "cloud":
        _draw_cloud(p, QBrush(_cloud_grad(30, 78)), dx=0, dy=3, scale=1.0)
    elif kind == "fog":
        _draw_cloud(p, QBrush(_cloud_grad(22, 64)), dx=0, dy=-6, scale=0.92)
        pen = QPen(c.mist)
        pen.setWidthF(5.4)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        for y, x0, x1 in ((76, 20, 78), (86, 28, 84), (96, 20, 68)):
            p.drawLine(QPointF(x0, y), QPointF(x1, y))
    elif kind == "drizzle":
        _draw_cloud(p, QBrush(_cloud_grad(28, 76)), dy=-2)
        _drizzle(p, (36, 52, 68), 82, 90)
    elif kind == "rain_light":
        _draw_cloud(p, QBrush(_cloud_grad(28, 76)), dy=-2)
        _drops(p, (40, 60), 82, 93, width=5.6)
    elif kind == "rain":
        _draw_cloud(p, QBrush(_cloud_grad(28, 76)), dy=-2)
        _drops(p, (30, 50, 70), 82, 94, width=5.8)
    elif kind == "rain_heavy":
        _draw_cloud(p, QBrush(_cloud_grad(24, 72)), dy=-4)
        _drops(p, (27, 45, 63, 79), 78, 92, width=5.8)
        _drops(p, (36, 54, 72), 93, 101, width=4.6)
    elif kind == "sleet":
        _draw_cloud(p, QBrush(_cloud_grad(28, 76)), dy=-2)
        _drops(p, (34, 62), 82, 94, width=5.6)
        _flakes(p, ((48, 87),), r=5.2)
    elif kind == "snow_light":
        _draw_cloud(p, QBrush(_cloud_grad(28, 76)), dy=-2)
        _flakes(p, ((40, 86), (62, 90)), r=5.4)
    elif kind == "snow":
        _draw_cloud(p, QBrush(_cloud_grad(28, 76)), dy=-2)
        _flakes(p, ((32, 85), (50, 93), (68, 85)), r=5.4)
    elif kind == "snow_heavy":
        _draw_cloud(p, QBrush(_cloud_grad(24, 72)), dy=-4)
        _flakes(p, ((30, 82), (50, 88), (70, 82)), r=5.4)
        _flakes(p, ((40, 96), (62, 97)), r=4.6)
    elif kind == "thunder":
        _draw_cloud(p, QBrush(_cloud_grad(24, 70)), dy=-6)
        _drops(p, (28, 73), 80, 92, width=5.4)
        _bolt(p, scale=0.98)
    else:
        _draw_cloud(p)


# ---------------------------------------------------------------------- #
#  Мелкие служебные иконки
# ---------------------------------------------------------------------- #
def _unit(p: QPainter, rect: QRectF) -> float:
    """Готовит painter к рисованию в квадрате 100×100; возвращает сторону."""
    side = min(rect.width(), rect.height())
    p.save()
    p.setRenderHint(QPainter.Antialiasing, True)
    p.translate(rect.center().x() - side / 2.0,
                rect.center().y() - side / 2.0)
    p.scale(side / 100.0, side / 100.0)
    return side


def draw_arrow(p: QPainter, rect: QRectF, up: bool, color: QColor,
               width: float = 11.0) -> None:
    """Стрелка вверх/вниз (для «ощущается», восхода/заката, сети)."""
    if _unit(p, rect) <= 1:
        p.restore()
        return
    pen = QPen(color)
    pen.setWidthF(width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    if up:
        p.drawLine(QPointF(50, 90), QPointF(50, 12))
        p.drawPolyline([QPointF(22, 40), QPointF(50, 12), QPointF(78, 40)])
    else:
        p.drawLine(QPointF(50, 10), QPointF(50, 88))
        p.drawPolyline([QPointF(22, 60), QPointF(50, 88), QPointF(78, 60)])
    p.restore()


def draw_pin(p: QPainter, rect: QRectF, color: QColor, hole: QColor) -> None:
    """Метка местоположения."""
    if _unit(p, rect) <= 1:
        p.restore()
        return
    path = QPainterPath()
    path.addEllipse(QPointF(50, 38), 30, 30)
    path.moveTo(22, 52)
    path.lineTo(50, 96)
    path.lineTo(78, 52)
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPath(path.simplified())
    p.setBrush(hole)
    p.drawEllipse(QPointF(50, 38), 11, 11)
    p.restore()


def draw_sun_event(p: QPainter, rect: QRectF, rising: bool,
                   color: QColor) -> None:
    """Восход/закат: солнце над горизонтом + стрелка вверх/вниз."""
    if _unit(p, rect) <= 1:
        p.restore()
        return
    pen = QPen(color)
    pen.setWidthF(10)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    # горизонт
    p.setPen(pen)
    p.drawLine(QPointF(8, 88), QPointF(92, 88))
    # половинка солнца
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    dome = QPainterPath()
    dome.moveTo(22, 88)
    dome.arcTo(QRectF(22, 52, 56, 72), 180, -180)
    dome.closeSubpath()
    p.drawPath(dome)
    # стрелка
    p.setBrush(Qt.NoBrush)
    p.setPen(pen)
    if rising:
        p.drawPolyline([QPointF(34, 36), QPointF(50, 20), QPointF(66, 36)])
    else:
        p.drawPolyline([QPointF(34, 20), QPointF(50, 36), QPointF(66, 20)])
    p.restore()
