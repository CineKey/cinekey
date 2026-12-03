# CineKey - gestión de KDM para cines digitales.
# Copyright (C) 2026  CineKey authors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Panel de inicio: contadores y últimos eventos."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.core import maintenance
from app.i18n import tr
from app.ui import timefmt


class DashboardPage(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(10)

        # --- banda de alertas ---
        self.banner = QLabel("")
        self.banner.setWordWrap(True)
        self.banner.setVisible(False)
        self.banner.setCursor(Qt.CursorShape.PointingHandCursor)
        self.banner.mousePressEvent = lambda _e: self.window.goto("logs")
        outer.addWidget(self.banner)

        # --- acciones rápidas ---
        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.btn_fetch = QPushButton(tr("✉  Buscar KDMs ahora"))
        self.btn_fetch.setObjectName("primary")
        self.btn_new_screen = QPushButton(tr("＋ Nueva sala"))
        self.btn_goto_kdms = QPushButton(tr("Ver KDMs"))
        actions.addWidget(self.btn_fetch)
        actions.addWidget(self.btn_new_screen)
        actions.addWidget(self.btn_goto_kdms)
        actions.addStretch(1)
        outer.addLayout(actions)

        self.btn_fetch.clicked.connect(self._fetch_now)
        self.btn_new_screen.clicked.connect(self._new_screen)
        self.btn_goto_kdms.clicked.connect(lambda: self.window.goto("kdms"))

        # --- tarjetas ---
        cards_wrap = QWidget()
        cards = QGridLayout(cards_wrap)
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setSpacing(10)

        self.card_defs = [
            ("kdms_today", tr("KDM recibidos hoy"), "#0969da"),
            ("kdms_new", tr("Pendientes de entregar"), "#9a6700"),
            ("kdms_delivered", tr("Entregados"), "#1a7f37"),
            ("kdms_failed", tr("Con error"), "#cf222e"),
            ("screens", tr("Salas activas"), "#8250df"),
            ("sources", tr("Fuentes"), "#0e7490"),
        ]
        self.cards: dict[str, QLabel] = {}
        for i, (key, label, color) in enumerate(self.card_defs):
            card = QFrame()
            card.setObjectName("card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)
            value = QLabel(tr("0"))
            value.setObjectName("cardValue")
            value.setStyleSheet(f"color: {color};")
            caption = QLabel(label)
            caption.setObjectName("cardLabel")
            cl.addWidget(value)
            cl.addWidget(caption)
            cl.addStretch(1)
            self.cards[key] = value
            cards.addWidget(card, i // 3, i % 3)

        outer.addWidget(cards_wrap)

        # --- últimos eventos ---
        events_box = QFrame()
        events_box.setObjectName("card")
        ev = QVBoxLayout(events_box)
        ev.setContentsMargins(12, 10, 12, 10)
        ev.setSpacing(8)
        head = QLabel(tr("Últimos eventos"))
        head.setStyleSheet("font-weight: 700; font-size: 14px; color: #1f2328;")
        ev.addWidget(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.events = QWidget()
        self.events_layout = QVBoxLayout(self.events)
        self.events_layout.setContentsMargins(0, 0, 0, 0)
        self.events_layout.setSpacing(4)
        self.events_layout.addStretch(1)
        scroll.setWidget(self.events)
        ev.addWidget(scroll, 1)

        outer.addWidget(events_box, 1)

    # -- acciones -----------------------------------------------------------
    def _fetch_now(self) -> None:
        self.window.goto("sources")
        page = self.window.pages["sources"]
        fetch = getattr(page, "fetch_all", None)
        if callable(fetch):
            fetch()

    def _new_screen(self) -> None:
        self.window.goto("screens")
        page = self.window.pages["screens"]
        add = getattr(page, "add_screen", None)
        if callable(add):
            add()

    # -- refresco -----------------------------------------------------------
    def refresh(self) -> None:
        db = self.window.db
        try:
            counts = db.counts()
        except Exception as exc:  # noqa: BLE001
            self.window.say(tr("Error leyendo contadores: {v0}").format(v0=exc))
            return

        for key in self.cards:
            self.cards[key].setText(str(counts.get(key, 0)))

        # --- alertas activas ---
        try:
            alerts = maintenance.collect_alerts(db)
        except Exception:  # noqa: BLE001 - el panel no debe romperse
            alerts = []
        if alerts:
            lines = [tr("⚠  {v0} aviso(s) que requieren atención:").format(v0=len(alerts))]
            lines += [tr("     • {v0}").format(v0=msg) for _level, msg in alerts[:3]]
            if len(alerts) > 3:
                lines.append(tr("     … y {v0} más (clic para abrir el Registro)").format(v0=len(alerts) - 3))
            self.banner.setText("\n".join(lines))
            self.banner.setStyleSheet(
                "background: #fff8c5; border: 1px solid #9a6700; border-radius: 4px; "
                "color: #7d4e00; padding: 10px 14px; font-size: 12px;"
            )
            self.banner.setVisible(True)
        else:
            self.banner.setVisible(False)

        # últimos eventos
        while self.events_layout.count() > 1:
            item = self.events_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        rows = db.list_logs(limit=12)
        if not rows:
            empty = QLabel(tr("Todavía no hay eventos. Configure una fuente de KDM en «Fuentes»."))
            empty.setObjectName("muted")
            empty.setWordWrap(True)
            self.events_layout.insertWidget(0, empty)
            return

        colors = {"error": "#cf222e", "warn": "#9a6700", "info": "#57606a"}
        for row in rows:
            line = QLabel(tr("[{v0}]  {v1}").format(
                v0=timefmt.to_local(row['ts'], naive_utc=True, seconds=True),
                v1=row['message'],
            ))
            line.setWordWrap(True)
            line.setStyleSheet(
                f"color: {colors.get(row['level'], '#57606a')}; font-size: 12px;"
            )
            self.events_layout.insertWidget(0, line)
