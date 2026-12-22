"""Базовый класс виджета: карточка Material You без рамки.

Возможности:
  - полупрозрачный фон со скруглением (уровень прозрачности настраивается);
  - перетаскивание мышью за любую точку карточки;
  - изменение размера за правый-нижний угол;
  - масштабирование: Ctrl + колесо мыши или пункты меню;
  - контекстное меню: «поверх всех окон», прозрачность, масштаб, скрытие;
  - запоминание позиции/размера/настроек в config.json.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetrics,
                           QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import QApplication, QFrame, QMenu

from .. import config, layout, theme
from .. import i18n
from ..menu_style import polish_menu
from .guides import clear_guides, show_guides

FONT_FAMILY = "Segoe UI" if os.name == "nt" else None

SCALE_MIN, SCALE_MAX = 0.55, 2.4
OPACITY_PRESETS = (100, 90, 80, 70, 60, 50)
SCALE_PRESETS = (70, 85, 100, 120, 140, 170, 200)


class PixelWidget(QFrame):
    """Общий предок всех виджетов."""

    TITLE = "Виджет"
    HAS_REFRESH = False
    disabled = Signal(str)   # ключ виджета — после «Скрыть виджет»

    def __init__(self, app_cfg: dict, key: str):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint)
        self.key = key
        self.app_cfg = app_cfg
        self.cfg = app_cfg["widgets"][key]
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setWindowTitle(i18n.t(self.TITLE))
        self.setMinimumSize(150, 80)
        self._apply_window_flags()
        self.resize(int(self.cfg["w"]), int(self.cfg["h"]))
        self.move(int(self.cfg["x"]), int(self.cfg["y"]))
        self._drag_offset: QPoint | None = None
        self._resize_mode = False
        self._moved = False
        self._active = False        # карточку тащат или растягивают
        self._hover_grip = False    # курсор над уголком-ручкой

    # ------------------------------------------------------------------ #
    #  Геометрия и масштаб
    # ------------------------------------------------------------------ #
    @property
    def s(self) -> float:
        """Масштаб шрифтов и отступов."""
        return float(self.cfg.get("scale", 1.0))

    def pad(self) -> float:
        return 24.0 * self.s

    def radius(self) -> float:
        return 26.0 * self.s

    def f(self, px: float, weight: QFont.Weight = QFont.DemiBold,
          family: str | None = None) -> QFont:
        """Шрифт заданного размера. Вызывающий код УЖЕ умножает на
        масштаб (N * s) — второго умножения здесь быть не должно,
        иначе шрифты растут квадратично (s²) и вылезают за карточку."""
        fam = family or FONT_FAMILY
        font = QFont(fam) if fam else QFont()
        font.setPixelSize(max(7, int(round(px))))
        font.setWeight(weight)
        return font

    def _apply_window_flags(self) -> None:
        self.setWindowFlag(Qt.WindowStaysOnTopHint, bool(self.cfg.get("on_top", True)))
        self.setWindowFlag(Qt.WindowDoesNotAcceptFocus, True)

    def apply_zoom(self, factor: float) -> None:
        """Пропорционально меняет размер окна и шрифтов."""
        new_s = max(SCALE_MIN, min(SCALE_MAX, self.s * factor))
        factor = new_s / self.s
        if abs(factor - 1.0) < 1e-3:
            return
        self.cfg["scale"] = round(new_s, 3)
        self.resize(max(self.minimumWidth(), int(self.width() * factor)),
                    max(self.minimumHeight(), int(self.height() * factor)))
        self.ensure_on_screen()   # выросла за край экрана — возвращаем обратно
        self.update()
        self.persist()

    def persist(self) -> None:
        self.cfg["x"] = self.x()
        self.cfg["y"] = self.y()
        self.cfg["w"] = self.width()
        self.cfg["h"] = self.height()
        config.save(self.app_cfg)

    # ------------------------------------------------------------------ #
    #  Карточка не должна теряться за краем экрана
    # ------------------------------------------------------------------ #
    def rect_tuple(self) -> tuple:
        """(x, y, w, h) без Qt-типов — для app.layout."""
        return (self.x(), self.y(), self.width(), self.height())

    @staticmethod
    def screen_areas() -> list:
        """Доступные области всех мониторов — (x, y, w, h)."""
        areas = []
        for scr in QApplication.screens():
            g = scr.availableGeometry()
            areas.append((g.x(), g.y(), g.width(), g.height()))
        return areas

    def can_be_reached(self) -> bool:
        """True, если карточку видно настолько, что за неё можно взяться."""
        try:
            return any(layout.is_reachable(self.rect_tuple(), a)
                       for a in self.screen_areas())
        except Exception:
            return True

    def ensure_on_screen(self) -> bool:
        """Возвращает карточку на экран, если её увели за край.

        Срабатывает после перетаскивания и изменения размера: утащить
        виджет за пределы монитора мышь не запрещает, а найти его потом
        невозможно (именно так «улетал» календарь). True — карточку сдвинули.
        """
        try:
            primary = QApplication.primaryScreen().availableGeometry()
            fallback = (primary.x(), primary.y(),
                        primary.width(), primary.height())
            nx, ny, _, _ = layout.ensure_reachable(
                self.rect_tuple(), self.screen_areas(), fallback)
        except Exception:
            return False
        if (nx, ny) != (self.x(), self.y()):
            self.move(int(nx), int(ny))
            return True
        return False

    def set_on_top(self, on: bool) -> None:
        self.cfg["on_top"] = bool(on)
        # ВАЖНО: смена флагов скрывает видимое окно, поэтому видимость
        # запоминаем ДО _apply_window_flags(), иначе show() не вызовется
        # и виджет «исчезнет» (баг 1.1.x).
        was_visible = self.isVisible()
        self._apply_window_flags()
        if was_visible:
            self.show()
        self.persist()
        self.update()

    def hide_me(self) -> None:
        clear_guides()
        self.cfg["enabled"] = False
        self.persist()
        self.disabled.emit(self.key)
        self.close()

    # ------------------------------------------------------------------ #
    #  Привязка к сетке и другим виджетам
    # ------------------------------------------------------------------ #
    def _snap_settings(self) -> tuple[bool, int]:
        sc = self.app_cfg.get("snap") or {}
        try:
            step = int(sc.get("step", layout.DEFAULT_SNAP_STEP) or layout.DEFAULT_SNAP_STEP)
        except Exception:
            step = layout.DEFAULT_SNAP_STEP
        return bool(sc.get("enabled", True)), max(2, step)

    def _snap_others(self) -> list:
        """Прямоугольники остальных видимых виджетов рабочего стола."""
        out = []
        for w in QApplication.topLevelWidgets():
            if w is self or not isinstance(w, PixelWidget):
                continue
            if w.isVisible():
                out.append(w.rect_tuple())
        return out

    @staticmethod
    def _apply_snap_guides(vertical, horizontal) -> None:
        if vertical or horizontal:
            show_guides(vertical, horizontal)
        else:
            clear_guides()

    # ------------------------------------------------------------------ #
    #  Мышь: drag, resize, курсоры
    # ------------------------------------------------------------------ #
    def _grip_rect(self) -> QRect:
        g = int(26 * self.s) + 12
        return QRect(self.width() - g, self.height() - g, g, g)

    def hover_cursor(self, pos: QPoint):
        """Подкласс может вернуть курсор для интерактивных зон."""
        return None

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.LeftButton:
            pos = e.position().toPoint()
            if self._grip_rect().contains(pos):
                self._resize_mode = True
                self._drag_offset = None
            else:
                self._resize_mode = False
                self._drag_offset = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
                if not self.cfg.get("on_top", True):
                    self.raise_()
            self._moved = False
            self._active = True
            self.update()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:
        pos = e.position().toPoint()
        buttons = e.buttons()
        if self._resize_mode and (buttons & Qt.LeftButton):
            raw_w = max(self.minimumWidth(), pos.x() + int(14 * self.s))
            raw_h = max(self.minimumHeight(), pos.y() + int(14 * self.s))
            snap_on, step = self._snap_settings()
            if snap_on:
                nw, nh, vg, hg = layout.snap_resize(
                    self.x(), self.y(), raw_w, raw_h, self._snap_others(),
                    self.screen_areas(), step=step,
                    min_w=self.minimumWidth(), min_h=self.minimumHeight())
                self._apply_snap_guides(vg, hg)
            else:
                nw, nh = raw_w, raw_h
                clear_guides()
            self.resize(nw, nh)
            self._moved = True
        elif self._drag_offset is not None and (buttons & Qt.LeftButton):
            raw = e.globalPosition().toPoint() - self._drag_offset
            snap_on, step = self._snap_settings()
            if snap_on:
                nx, ny, vg, hg = layout.snap_move(
                    raw.x(), raw.y(), self.width(), self.height(),
                    self._snap_others(), self.screen_areas(), step=step)
                self.move(nx, ny)
                self._apply_snap_guides(vg, hg)
            else:
                self.move(raw)
                clear_guides()
            self._moved = True
        else:
            in_grip = self._grip_rect().contains(pos)
            if in_grip != self._hover_grip:
                self._hover_grip = in_grip
                self.update()
            if in_grip:
                self.setCursor(Qt.SizeFDiagCursor)
            else:
                cur = self.hover_cursor(pos)
                self.setCursor(cur if cur is not None else Qt.ArrowCursor)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e) -> None:
        clear_guides()
        if self._moved:
            self.ensure_on_screen()
            self.persist()
        self._drag_offset = None
        self._resize_mode = False
        self._moved = False
        if self._active:
            self._active = False
            self.update()
        super().mouseReleaseEvent(e)

    def leaveEvent(self, e) -> None:
        if self._hover_grip:
            self._hover_grip = False
            self.update()
        super().leaveEvent(e)

    def wheelEvent(self, e) -> None:
        if e.modifiers() & Qt.ControlModifier:
            step = 1.07 if e.angleDelta().y() > 0 else 1.0 / 1.07
            self.apply_zoom(step)
            e.accept()
        else:
            super().wheelEvent(e)

    def closeEvent(self, e) -> None:
        clear_guides()
        self.persist()
        super().closeEvent(e)

    # ------------------------------------------------------------------ #
    #  Контекстное меню
    # ------------------------------------------------------------------ #
    def refresh(self) -> None:  # переопределяется в подклассах
        pass

    def extra_menu(self, menu: QMenu) -> None:  # переопределяется в подклассах
        pass

    def handle_menu_data(self, data) -> bool:
        """Подклассы обрабатывают свои пункты меню. True — пункт обработан."""
        return False

    def build_context_menu(self) -> QMenu:
        """Собирает меню (без показа) — так его можно дополнить в
        подклассах и проверить тестами."""
        menu = QMenu(self)
        # Заголовок с версией: мгновенно видно, какая сборка запущена.
        a_ver = menu.addAction(f"{config.APP_NAME} {config.APP_VERSION}")
        a_ver.setEnabled(False)
        menu.addSeparator()

        a_top = menu.addAction(i18n.t("on_top"))
        a_top.setCheckable(True)
        a_top.setChecked(bool(self.cfg.get("on_top", True)))
        a_top.setData("top")

        m_op = menu.addMenu(i18n.t("opacity"))
        for pct in OPACITY_PRESETS:
            on = abs(float(self.cfg.get("opacity", 0.96)) * 100 - pct) < 3
            act = m_op.addAction(f"{pct}%")
            act.setCheckable(True)
            act.setChecked(on)
            act.setData(("op", pct))

        m_sc = menu.addMenu(i18n.t("zoom"))
        for pct in SCALE_PRESETS:
            on = abs(self.s * 100 - pct) < 4
            act = m_sc.addAction(f"{pct}%")
            act.setCheckable(True)
            act.setChecked(on)
            act.setData(("sc", pct))

        # Пункт появляется только если карточка почти улетела за экран —
        # тогда его видно и можно нажать на оставшийся край.
        if not self.can_be_reached():
            a_back = menu.addAction(i18n.t("menu_bring_back"))
            a_back.setData("bring_back")

        if self.HAS_REFRESH:
            a_ref = menu.addAction(i18n.t("refresh"))
            a_ref.setData("refresh")

        self.extra_menu(menu)
        menu.addSeparator()
        a_hide = menu.addAction(i18n.t("hide_widget"))
        a_hide.setData("hide")
        return polish_menu(menu)

    def contextMenuEvent(self, e) -> None:
        menu = self.build_context_menu()
        chosen = menu.exec(e.globalPos())
        if chosen is None:
            return
        data = chosen.data()
        if data == "top":
            self.set_on_top(not self.cfg.get("on_top", True))
        elif data == "refresh":
            self.refresh()
        elif data == "hide":
            self.hide_me()
        elif data == "bring_back":
            self.ensure_on_screen()
            self.persist()
        elif isinstance(data, tuple):
            kind, val = data
            if kind == "op":
                self.cfg["opacity"] = val / 100.0
                # прозрачность стала индивидуальной — общая больше не «общая»
                self.app_cfg["opacity_all"] = None
                self.update()
                self.persist()
            elif kind == "sc":
                self.apply_zoom((val / 100.0) / self.s)
        else:
            self.handle_menu_data(data)

    # ------------------------------------------------------------------ #
    #  Отрисовка карточки
    # ------------------------------------------------------------------ #
    def card_alpha(self) -> float:
        """Прозрачность карточки 0.15..1.0 из настроек виджета."""
        return max(0.15, min(1.0, float(self.cfg.get("opacity", 0.96))))

    def _paint_aurora_bg(self, p: QPainter, rect: QRectF,
                         radius: float) -> None:
        """Стиль Aurora glass: цветные размытые пятна-«сияние» темы,
        лёгкий блик стекла и светящаяся обводка."""
        dark = theme.is_dark()
        w, h = rect.width(), rect.height()
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        p.save()
        p.setClipPath(path)
        p.setOpacity(self.card_alpha())

        # полупрозрачная основа
        base = QLinearGradient(rect.left(), rect.top(),
                               rect.right(), rect.bottom())
        base.setColorAt(0.0, theme.mix("surface", "on_surface",
                                       0.03 if dark else 0.015))
        base.setColorAt(1.0, QColor(theme.C("surface")))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(base))
        p.drawRect(rect)

        # «сияние»: три мягких цветовых облака из палитры темы.
        # В тёмной теме они компактнее и ярче (уголки светятся, середина
        # остаётся глубокой), в светлой — шире и пастельнее.
        if dark:
            blobs = (
                ("primary",   0.00, 0.00, max(w * 0.58, h * 0.80), 0.54),
                ("secondary", 1.00, 0.04, max(w * 0.44, h * 0.62), 0.38),
                ("tertiary",  0.84, 1.02, max(w * 0.44, h * 0.62), 0.32),
            )
        else:
            blobs = (
                ("primary",   0.04, 0.00, max(w * 0.68, h * 1.05), 0.34),
                ("secondary", 1.02, 0.10, max(w * 0.52, h * 0.85), 0.24),
                ("tertiary",  0.74, 1.06, max(w * 0.55, h * 0.85), 0.19),
            )
        for key, fx, fy, rad, a0 in blobs:
            cx = rect.left() + w * fx
            cy = rect.top() + h * fy
            col = QColor(theme.C(key))
            g = QRadialGradient(cx, cy, max(1.0, rad))
            c0 = QColor(col)
            c0.setAlphaF(a0)
            cm = QColor(col)
            cm.setAlphaF(a0 * 0.42)
            c1 = QColor(col)
            c1.setAlphaF(0.0)
            g.setColorAt(0.0, c0)
            g.setColorAt(0.5, cm)
            g.setColorAt(1.0, c1)
            p.setBrush(QBrush(g))
            p.drawRect(rect)

        # блик стекла в верхней части карточки
        sheen = QLinearGradient(rect.left(), rect.top(),
                                rect.left() + w * 0.55,
                                rect.top() + h * 0.75)
        hi = QColor(255, 255, 255, int(255 * (0.075 if dark else 0.34)))
        lo = QColor(255, 255, 255, 0)
        sheen.setColorAt(0.0, hi)
        sheen.setColorAt(1.0, lo)
        p.setBrush(QBrush(sheen))
        p.drawRect(rect)
        p.restore()

        # светящаяся обводка-стекло
        if self._active:
            pen = QPen(theme.rgba("primary", 0.85), 1.8)
        else:
            bg = QLinearGradient(rect.left(), rect.top(),
                                 rect.right(), rect.bottom())
            if dark:
                c1 = theme.mix("on_surface", "primary", 0.40)
                c1.setAlphaF(0.34)
                c2 = theme.rgba("on_surface", 0.05)
            else:
                c1 = theme.rgba("primary", 0.45)
                c2 = theme.rgba("on_surface", 0.07)
            bg.setColorAt(0.0, c1)
            bg.setColorAt(0.45, theme.rgba("on_surface", 0.09 if dark else 0.08))
            bg.setColorAt(1.0, c2)
            pen = QPen(QBrush(bg), 1.0)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, radius, radius)

    def paint_card_bg(self, p: QPainter, rect: QRectF, radius: float) -> None:
        """Фон карточки в выбранном стиле темы (Aurora glass / Material).

        Пока карточку тащат или растягивают — обводка подсвечивается.
        """
        if theme.style() == "aurora":
            self._paint_aurora_bg(p, rect, radius)
            return
        dark = theme.is_dark()
        alpha = self.card_alpha()
        top = theme.mix("surface", "primary", 0.11 if dark else 0.06)
        mid = QColor(theme.C("surface"))
        top.setAlphaF(alpha)
        mid.setAlphaF(alpha)
        grad = QLinearGradient(rect.left(), rect.top(),
                               rect.left() + rect.width() * 0.25, rect.bottom())
        grad.setColorAt(0.0, top)
        grad.setColorAt(0.55, mid)
        grad.setColorAt(1.0, mid)
        if self._active:
            pen = QPen(theme.rgba("primary", 0.65), 1.6)
        else:
            pen = QPen(theme.rgba("on_surface", 0.09 if dark else 0.08), 1.0)
        p.setPen(pen)
        p.setBrush(QBrush(grad))
        p.drawRoundedRect(rect, radius, radius)

    def _paint_grip(self, p: QPainter) -> None:
        """Неброская ручка изменения размера в правом нижнем углу."""
        if not self._hover_grip or self._active:
            return
        s = self.s
        w, h = self.width(), self.height()
        pen = QPen(theme.rgba("on_surface_variant", 0.55), max(1.3, 1.5 * s))
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(w - 20 * s, h - 11 * s), QPointF(w - 11 * s, h - 20 * s))
        p.drawLine(QPointF(w - 14 * s, h - 10 * s), QPointF(w - 10 * s, h - 14 * s))

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        self.paint_card_bg(p, rect, self.radius())
        self.paint_content(p)
        self._paint_grip(p)

    def paint_content(self, p: QPainter) -> None:
        """Переопределяется в подклассах — рисует содержимое карточки."""
        pass

    # вспомогательная функция отрисовки текста
    def _text(self, p: QPainter, rect: QRectF, flags, text: str,
              color: str, font: QFont) -> None:
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(rect, int(flags), text)

    def _elide(self, text: str, font: QFont, width: float) -> str:
        return QFontMetrics(font).elidedText(text, Qt.ElideRight, int(width))
