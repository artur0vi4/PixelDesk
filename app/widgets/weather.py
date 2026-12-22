"""Виджет «Погода» — подробная: текущая, детали, по часам и на 5 дней."""
from __future__ import annotations

import os
import threading
from datetime import datetime

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetrics,
                           QLinearGradient, QPainter, QPainterPath, QPen)
from PySide6.QtWidgets import QInputDialog

from . import icons
from .base import PixelWidget
from .. import config, theme
from .. import i18n
from .. import weather_api


class _Sig(QObject):
    got = Signal(object)


class WeatherWidget(PixelWidget):
    TITLE = "w_weather"
    HAS_REFRESH = True

    def __init__(self, app_cfg: dict):
        super().__init__(app_cfg, "weather")
        self.setMinimumSize(280, 430)
        self.data: dict | None = None
        self.status = i18n.t("wx_locating")
        self._online = True
        self._last_ok: str | None = None   # время последних удачных данных
        self._sig = _Sig()
        self._sig.got.connect(self._on_data)
        mins = max(5, int(self.app_cfg["weather"].get("refresh_min", 15)))
        # У Яндекса бесплатный ключ — всего 50 запросов/день:
        # поднимаем интервал до 30 минут (48 запросов/день)
        if (self.app_cfg["weather"].get("source") or "auto") == "yandex":
            mins = max(mins, 30)
        self._timer = QTimer(self)
        self._timer.setInterval(mins * 60 * 1000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        QTimer.singleShot(400, self.refresh)

    # ------------------------------------------------------------------ #
    #  Загрузка данных в фоновом потоке
    # ------------------------------------------------------------------ #
    def refresh(self) -> None:
        self.status = i18n.t("wx_updating")
        self.update()
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self) -> None:
        try:
            if os.environ.get("PW_FAKE_WEATHER"):
                data = weather_api.fake_forecast()
                wc = self.app_cfg["weather"]
                data["geo"] = {"city": wc.get("city") or "Тестград",
                               "lat": wc.get("lat") or 55.75,
                               "lon": wc.get("lon") or 37.61}
                self._sig.got.emit({"ok": True, "data": data})
                return
            wc = self.app_cfg["weather"]
            if wc.get("lat") is None or wc.get("lon") is None:
                geo = weather_api.ip_geo()
                if geo is None:
                    geo = {"city": i18n.t("city_moscow"), "lat": 55.7558,
                           "lon": 37.6173, "fallback": True}
            else:
                geo = {"city": wc.get("city") or "—",
                       "lat": wc["lat"], "lon": wc["lon"]}
            data = weather_api.fetch_forecast(
                geo["lat"], geo["lon"],
                source=wc.get("source") or "auto",
                yandex_key=wc.get("yandex_key") or "")
            data["geo"] = geo
            self._sig.got.emit({"ok": True, "data": data})
        except Exception as ex:  # noqa: BLE001
            self._sig.got.emit({"ok": False, "error": str(ex)})

    def _on_data(self, payload: dict) -> None:
        wc = self.app_cfg["weather"]
        if payload.get("manual"):
            geo = payload.get("geo")
            if geo:
                wc.update(city=geo["city"], lat=geo["lat"], lon=geo["lon"],
                          manual=True)
                config.save(self.app_cfg)
                self.status = i18n.t("wx_city_updating", city=geo["city"])
                self.update()
                self.refresh()
            else:
                self.status = i18n.t("wx_city_not_found", q=payload.get("query", ""))
                self.update()
            return
        if payload.get("ok"):
            self.data = payload["data"]
            self._online = True
            geo = self.data["geo"]
            if not (wc.get("manual") and wc.get("lat") is not None):
                wc["city"], wc["lat"], wc["lon"] = geo["city"], geo["lat"], geo["lon"]
            note = i18n.t("wx_default_city") if geo.get("fallback") else ""
            src = self.data.get("source")
            self._last_ok = datetime.now().strftime("%H:%M")
            self.status = i18n.t("wx_updated", time=self._last_ok, src=src) + note
        else:
            self._online = False
            self.status = i18n.t("wx_offline")
            if self._last_ok:
                self.status += " — " + i18n.t("wx_data_from", time=self._last_ok)
            elif self.data:
                self.status += " — " + i18n.t(
                    "wx_data_from", time=self.data.get("now_local", "?"))
        self.update()
        config.save(self.app_cfg)

    def change_city(self) -> None:
        cur = self.app_cfg["weather"].get("city") or ""
        text, ok = QInputDialog.getText(self, i18n.t("wx_change_city_title"),
                                        i18n.t("wx_city_prompt"), text=cur)
        if not ok:
            return
        q = text.strip()
        if not q:
            return
        self.status = i18n.t("wx_searching", q=q)
        self.update()

        def job():
            geo = weather_api.geocode(q)
            self._sig.got.emit({"ok": True, "data": None,
                                "manual": True, "geo": geo, "query": q})

        threading.Thread(target=job, daemon=True).start()

    def set_yandex_key(self) -> None:
        cur = self.app_cfg["weather"].get("yandex_key") or ""
        text, ok = QInputDialog.getText(
            self, i18n.t("wx_key_title"),
            i18n.t("wx_key_prompt"),
            text=cur)
        if not ok:
            return
        self.app_cfg["weather"]["yandex_key"] = text.strip() or None
        config.save(self.app_cfg)
        self.status = (i18n.t("wx_key_saved")
                       if text.strip() else i18n.t("wx_key_removed"))
        self.update()
        self.refresh()

    # ------------------------------------------------------------------ #
    def extra_menu(self, menu) -> None:
        a_city = menu.addAction(i18n.t("wx_change_city"))
        a_city.setData("city")

        m_src = menu.addMenu(i18n.t("wx_source"))
        cur_src = self.app_cfg["weather"].get("source") or "auto"
        for val, name in (("auto", i18n.t("wx_src_auto")),
                          ("open-meteo", "Open-Meteo"),
                          ("yandex", i18n.t("wx_src_yandex"))):
            act = m_src.addAction(name)
            act.setCheckable(True)
            act.setChecked(cur_src == val)
            act.setData(("src", val))

        a_key = menu.addAction(i18n.t("wx_key_menu"))
        a_key.setData("ykey")

    def handle_menu_data(self, data) -> bool:
        if data == "city":
            self.change_city()
            return True
        if data == "ykey":
            self.set_yandex_key()
            return True
        if isinstance(data, tuple) and data and data[0] == "src":
            self.app_cfg["weather"]["source"] = data[1]
            config.save(self.app_cfg)
            self.status = i18n.t("wx_src_changed")
            self.update()
            self.refresh()
            return True
        return False

    # ------------------------------------------------------------------ #
    #  Отрисовка
    # ------------------------------------------------------------------ #
    @staticmethod
    def _hour_is_day(d: dict, time_str: str) -> bool:
        """День ли это по времени часа (для иконок почасового прогноза)."""
        def minutes(val):
            try:
                parts = str(val).split(":")
                return int(parts[0]) * 60 + int(parts[1])
            except Exception:
                return None
        cur = minutes(time_str)
        sr = minutes(d.get("sunrise"))
        ss = minutes(d.get("sunset"))
        if cur is None or sr is None or ss is None or sr == ss:
            return True
        if sr < ss:
            return sr <= cur < ss
        return cur >= sr or cur < ss   # белые ночи / полярный день

    @staticmethod
    def _divider(p: QPainter, y: float, x1: float, x2: float) -> None:
        """Тонкая линия-разделитель, растворяющаяся к краям."""
        g = QLinearGradient(x1, 0, x2, 0)
        g.setColorAt(0.0, theme.rgba("outline", 0.0))
        g.setColorAt(0.5, theme.rgba("outline", 0.26))
        g.setColorAt(1.0, theme.rgba("outline", 0.0))
        p.setPen(QPen(QBrush(g), 1.0))
        p.drawLine(QPointF(x1, y), QPointF(x2, y))

    def paint_content(self, p: QPainter) -> None:
        area = QRectF(self.rect()).adjusted(
            self.pad(), self.pad() * 0.8, -self.pad(), -self.pad() * 0.8)
        s = self.s
        # если карточку сжали по высоте, аккуратно ужимаем весь макет,
        # чтобы почасовой и дневной прогнозы не обрезались
        if area.height() < 535.0 * s:
            s = max(0.5 * self.s, area.height() / 535.0)
        L, R, T, B = area.left(), area.right(), area.top(), area.bottom()
        W = area.width()

        if not self.data:
            ico_s = min(64 * s, W * 0.3)
            icons.draw_weather(p, QRectF(area.center().x() - ico_s / 2,
                                         area.center().y() - ico_s - 8 * s,
                                         ico_s, ico_s), 3, True)
            self._text(p, QRectF(L, area.center().y() + 4 * s, W, 24 * s),
                       Qt.AlignCenter, self.status or i18n.t("wx_loading"),
                       theme.C("on_surface_variant"), self.f(15 * s))
            return

        d = self.data
        cur = d["cur"]
        hours = (d.get("hours") or [])[:8]
        days = d.get("days") or []
        primary = QColor(theme.C("primary"))
        dark = theme.is_dark()
        cool = QColor("#74B9FF" if dark else "#3F8FE0")
        warm = QColor("#FFB86B" if dark else "#E8932B")

        # ---- город с меткой -------------------------------------------- #
        pin_w = 14 * s
        icons.draw_pin(p, QRectF(L, T + (20 * s - pin_w) / 2, pin_w, pin_w),
                       theme.rgba("primary", 0.95), theme.qc("surface"))
        city = (self.app_cfg["weather"].get("city")
                or (d.get("geo") or {}).get("city") or "—")
        f_city = self.f(15 * s, QFont.DemiBold)
        city_x = L + pin_w + 6 * s
        self._text(p, QRectF(city_x, T, R - city_x, 20 * s),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   self._elide(city, f_city, R - city_x),
                   theme.C("on_surface_variant"), f_city)

        # ---- главный блок: крупная температура + иконка ---------------- #
        hero_top = T + 26 * s
        hero_h = 116 * s
        ico_side = 112 * s
        icons.draw_weather(p, QRectF(R - ico_side, hero_top + 2 * s,
                                     ico_side, ico_side),
                           cur["code"], bool(cur.get("is_day", True)))
        temp_txt = f"{cur['temp']}°"
        size = hero_h * 1.0
        f_temp = self.f(size, QFont.Light)
        while size > 12 and (
                QFontMetrics(f_temp).horizontalAdvance(temp_txt) > W * 0.60
                or QFontMetrics(f_temp).height() > hero_h * 1.15):
            size *= 0.94
            f_temp = self.f(size, QFont.Light)
        self._text(p, QRectF(L, hero_top, W * 0.62, hero_h),
                   Qt.AlignLeft | Qt.AlignVCenter, temp_txt,
                   theme.C("on_surface"), f_temp)

        # ---- по часам: время, иконки, линейный график температуры, осадки -- #
        WeatherWidget._divider(p, T + 152 * s, L, R)
        hy = T + 160 * s
        n = max(1, len(hours))
        hcol_w = W / n
        time_px = max(9.5, min(13.0 * s, hcol_w * 0.34))
        f_time = self.f(time_px, QFont.DemiBold)
        for i, h in enumerate(hours):
            cx0 = L + i * hcol_w
            self._text(p, QRectF(cx0, hy, hcol_w, 20 * s), Qt.AlignCenter,
                       str(h["time"])[:2], theme.C("on_surface"), f_time)
            ico_s = 32 * s
            icons.draw_weather(
                p, QRectF(cx0 + (hcol_w - ico_s) / 2, hy + 24 * s,
                          ico_s, ico_s),
                h["code"], self._hour_is_day(d, h["time"]))

        if hours:
            temps = [int(h["temp"]) for h in hours]
            t_lo, t_hi = min(temps), max(temps)
            span_t = max(1, t_hi - t_lo)
            chart_top = hy + 62 * s
            chart_bot = hy + 127 * s
            plot_top = chart_top + 17 * s
            pts = []
            for i, t in enumerate(temps):
                frac = 0.5 if t_hi == t_lo else (t - t_lo) / span_t
                pts.append(QPointF(L + (i + 0.5) * hcol_w,
                                   chart_bot - frac * (chart_bot - plot_top)))
            path = QPainterPath(pts[0])
            for i in range(1, n):
                p0, p1 = pts[i - 1], pts[i]
                dx = (p1.x() - p0.x()) * 0.5
                path.cubicTo(QPointF(p0.x() + dx, p0.y()),
                             QPointF(p1.x() - dx, p1.y()), p1)
            if n > 1:
                fill = QPainterPath(path)
                fill.lineTo(pts[-1].x(), chart_bot)
                fill.lineTo(pts[0].x(), chart_bot)
                fill.closeSubpath()
                g = QLinearGradient(0, plot_top - 17 * s, 0, chart_bot)
                c1 = QColor(primary)
                c1.setAlphaF(0.26 if dark else 0.20)
                c2 = QColor(primary)
                c2.setAlphaF(0.02)
                g.setColorAt(0.0, c1)
                g.setColorAt(1.0, c2)
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(g))
                p.drawPath(fill)
            # пунктирная базовая линия
            grid_pen = QPen(theme.rgba("outline", 0.24), 1.0)
            grid_pen.setDashPattern([2.0, 4.0])
            p.setPen(grid_pen)
            p.drawLine(QPointF(L + 4 * s, chart_bot),
                       QPointF(R - 4 * s, chart_bot))
            # линия температуры
            if n > 1:
                line_pen = QPen(primary, max(1.8, 2.2 * s))
                line_pen.setCapStyle(Qt.RoundCap)
                line_pen.setJoinStyle(Qt.RoundJoin)
                p.setPen(line_pen)
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
            # точки и подписи температур (без выделения текущего часа)
            f_pt = self.f(max(9.5, min(12.0 * s, hcol_w * 0.31)),
                          QFont.DemiBold)
            r_dot = max(2.2, 2.8 * s)
            for i, pt in enumerate(pts):
                p.setPen(Qt.NoPen)
                p.setBrush(primary)
                p.drawEllipse(pt, r_dot, r_dot)
                self._text(p, QRectF(pt.x() - hcol_w / 2, pt.y() - 17 * s,
                                     hcol_w, 14 * s),
                           Qt.AlignHCenter | Qt.AlignBottom, f"{temps[i]}°",
                           theme.C("on_surface"), f_pt)
            # осадки под графиком
            f_pop = self.f(max(9.0, min(11.0 * s, hcol_w * 0.28)),
                           QFont.DemiBold)
            for i, h in enumerate(hours):
                if h.get("pop") and h["pop"] >= 5:
                    self._text(p, QRectF(L + i * hcol_w, hy + 131 * s,
                                         hcol_w, 13 * s),
                               Qt.AlignCenter, f"{h['pop']}%",
                               theme.rgba("primary", 0.92), f_pop)

        # ---- на 5 дней: те же колонки, что и по часам ------------------- #
        WeatherWidget._divider(p, T + 316 * s, L, R)
        dy = T + 323 * s
        if days:
            dn = len(days)
            dcol_w = W / dn
            avail = max(10.0, (B - 16 * s) - dy)
            day_px = max(9.5, min(12.5 * s, dcol_w * 0.27))
            f_day = self.f(day_px, QFont.DemiBold)
            for i, day in enumerate(days):
                cx0 = L + i * dcol_w
                self._text(p, QRectF(cx0, dy, dcol_w, 20 * s), Qt.AlignCenter,
                           str(day["label"]), theme.C("on_surface"), f_day)
                ico_s = 32 * s
                icons.draw_weather(
                    p, QRectF(cx0 + (dcol_w - ico_s) / 2, dy + 24 * s,
                              ico_s, ico_s),
                    day["code"], True)

            # график: линии максимума (тёплая) и минимума (холодная)
            highs = [int(x["max"]) for x in days]
            lows = [int(x["min"]) for x in days]
            all_lo = min(lows)
            all_hi = max(highs)
            span = max(1, all_hi - all_lo)
            chart_top = dy + 62 * s
            plot_top = chart_top + 17 * s
            plot_bot = dy + max(40 * s, min(170 * s, avail - 38 * s))
            xs_d = [L + (i + 0.5) * dcol_w for i in range(dn)]

            def y_of(val: float) -> float:
                if all_hi == all_lo:
                    return (plot_top + plot_bot) / 2.0
                return plot_bot - (val - all_lo) / span * (plot_bot - plot_top)

            hi_pts = [QPointF(xs_d[i], y_of(highs[i])) for i in range(dn)]
            lo_pts = [QPointF(xs_d[i], y_of(lows[i])) for i in range(dn)]

            def smooth(pts_list) -> QPainterPath:
                path_ = QPainterPath(pts_list[0])
                for k in range(1, len(pts_list)):
                    a, b = pts_list[k - 1], pts_list[k]
                    dx = (b.x() - a.x()) * 0.5
                    path_.cubicTo(QPointF(a.x() + dx, a.y()),
                                  QPointF(b.x() - dx, b.y()), b)
                return path_

            hi_path = smooth(hi_pts)
            lo_path = smooth(lo_pts)
            if dn > 1:
                # полупрозрачная «лента» между максимумом и минимумом
                band = QPainterPath(hi_path)
                band.lineTo(lo_pts[-1])
                rev = list(reversed(lo_pts))
                for k in range(1, len(rev)):
                    a, b = rev[k - 1], rev[k]
                    dx = (b.x() - a.x()) * 0.5
                    band.cubicTo(QPointF(a.x() + dx, a.y()),
                                 QPointF(b.x() - dx, b.y()), b)
                band.closeSubpath()
                g = QLinearGradient(0, plot_top, 0, plot_bot)
                g.setColorAt(0.0, theme.rgba("primary", 0.16 if dark else 0.12))
                g.setColorAt(1.0, theme.rgba("primary", 0.05 if dark else 0.04))
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(g))
                p.drawPath(band)
            # пунктирная базовая линия
            grid_pen = QPen(theme.rgba("outline", 0.24), 1.0)
            grid_pen.setDashPattern([2.0, 4.0])
            p.setPen(grid_pen)
            p.drawLine(QPointF(L + 4 * s, plot_bot),
                       QPointF(R - 4 * s, plot_bot))
            # линии максимума и минимума
            if dn > 1:
                for path_, col in ((lo_path, cool), (hi_path, warm)):
                    pen = QPen(col, max(1.6, 2.0 * s))
                    pen.setCapStyle(Qt.RoundCap)
                    pen.setJoinStyle(Qt.RoundJoin)
                    p.setPen(pen)
                    p.setBrush(Qt.NoBrush)
                    p.drawPath(path_)
            f_max = self.f(max(10.0, min(13.0 * s, dcol_w * 0.28)),
                           QFont.DemiBold)
            f_min = self.f(max(9.5, min(12.0 * s, dcol_w * 0.26)),
                           QFont.Medium)
            r_dot = max(2.2, 2.8 * s)
            for i in range(dn):
                hp, lp = hi_pts[i], lo_pts[i]
                p.setPen(Qt.NoPen)
                p.setBrush(warm)
                p.drawEllipse(hp, r_dot, r_dot)
                p.setBrush(cool)
                p.drawEllipse(lp, r_dot * 0.9, r_dot * 0.9)
                self._text(p, QRectF(hp.x() - dcol_w / 2, hp.y() - 17 * s,
                                     dcol_w, 14 * s),
                           Qt.AlignHCenter | Qt.AlignBottom,
                           f"{highs[i]}°", theme.C("on_surface"), f_max)
                self._text(p, QRectF(lp.x() - dcol_w / 2, lp.y() + 2 * s,
                                     dcol_w, 15 * s),
                           Qt.AlignHCenter | Qt.AlignTop,
                           f"{lows[i]}°",
                           theme.rgba("on_surface_variant", 0.95), f_min)
            # осадки под графиком
            f_pop = self.f(max(9.0, min(11.0 * s, dcol_w * 0.26)),
                           QFont.DemiBold)
            for i, day in enumerate(days):
                if day.get("pop") and day["pop"] >= 5:
                    self._text(p, QRectF(L + i * dcol_w, plot_bot + 22 * s,
                                         dcol_w, 14 * s),
                               Qt.AlignCenter, f"{day['pop']}%",
                               theme.rgba("primary", 0.92), f_pop)

        # ---- статус ------------------------------------------------------ #
        f_st = self.f(9.5 * s, QFont.Normal)
        st_y = B - 13 * s
        dot = 5.0 * s
        p.setPen(Qt.NoPen)
        p.setBrush(primary if self._online else QColor(theme.C("error")))
        p.drawEllipse(QPointF(L + dot / 2, st_y + 6.5 * s), dot / 2, dot / 2)
        st_col = theme.rgba("on_surface_variant", 0.72)
        self._text(p, QRectF(L + dot + 6 * s, st_y, W - dot - 6 * s, 13 * s),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   self._elide(self.status, f_st, W - dot - 6 * s),
                   st_col, f_st)
