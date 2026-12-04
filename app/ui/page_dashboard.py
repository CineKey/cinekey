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
"""Panel de inicio: contadores y últimos eventos.

Las tarjetas son clicables y llevan a la vista (y al filtro) que explican el
número. Los eventos se leen de un vistazo: hora, punto de nivel y mensaje.
"""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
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
from app.ui.theme import color
from app.ui.widgets import KpiCard


class DashboardPage(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        self._events_data: list[tuple[str, str, str]] = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(10)

        # --- banda de alertas ---
        self.banner = QLabel("")
        self.banner.setObjectName("expiryBanner")
        self.banner.setWordWrap(True)
        self.banner.setVisible(False)
        self.banner.setCursor(Qt.CursorShape.PointingHandCursor)
        self.banner.mousePressEvent = lambda _e: self.window.goto("logs")
        outer.addWidget(self.banner)

        # --- acciones rápidas ---
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.btn_fetch = QPushButton(tr("Buscar KDMs ahora"))
        self.btn_fetch.setObjectName("primary")
        self.btn_new_screen = QPushButton(tr("Nueva sala"))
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

        #: (clave de contador, etiqueta, tono, destino)
        self.card_defs = [
            ("kdms_today", tr("KDM recibidos hoy"), "accent", "today"),
            ("kdms_pending", tr("Pendientes de entregar"), "warn", "pending"),
            ("kdms_delivered", tr("Entregados"), "ok", "delivered"),
            ("kdms_failed", tr("Con error"), "err", "failed"),
            ("screens", tr("Salas activas"), "purple", "screens"),
            ("sources", tr("Fuentes"), "teal", "sources"),
        ]
        self.cards: dict[str, KpiCard] = {}
        for i, (key, label, tone, target) in enumerate(self.card_defs):
            card = KpiCard(key, label, tone=tone)
            card.clicked.connect(
                lambda _key, dest=target: self._open_card(dest)
            )
            self.cards[key] = card
            cards.addWidget(card, i // 3, i % 3)

        outer.addWidget(cards_wrap)

        # --- últimos eventos ---
        events_box = QFrame()
        events_box.setObjectName("card")
        ev = QVBoxLayout(events_box)
        ev.setContentsMargins(12, 10, 12, 10)
        ev.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel(tr("Últimos eventos"))
        title.setObjectName("sectionTitle")
        head.addWidget(title)
        head.addStretch(1)
        self.only_errors = QCheckBox(tr("Solo errores"))
        self.only_errors.setToolTip(
            tr("Muestra únicamente los eventos de nivel error")
        )
        self.only_errors.toggled.connect(self._render_events)
        self.btn_copy = QPushButton(tr("Copiar"))
        self.btn_copy.setObjectName("ghost")
        self.btn_copy.setToolTip(tr("Copia los eventos visibles al portapapeles"))
        self.btn_copy.clicked.connect(self._copy_events)
        head.addWidget(self.only_errors)
        head.addWidget(self.btn_copy)
        ev.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.events = QWidget()
        self.events_layout = QVBoxLayout(self.events)
        self.events_layout.setContentsMargins(0, 0, 0, 0)
        self.events_layout.setSpacing(0)
        self.events_layout.addStretch(1)
        scroll.setWidget(self.events)
        ev.addWidget(scroll, 1)

        outer.addWidget(events_box, 1)

    # -- tarjetas -----------------------------------------------------------
    def _open_card(self, target: str) -> None:
        """Clic en una tarjeta: a la vista y filtro que corresponden."""
        if target in ("screens", "sources"):
            self.window.goto(target)
            return
        # hoy / pendientes / entregados / con error → KDMs.
        status = "" if target == "today" else target
        goto_kdms = getattr(self.window, "goto_kdms", None)
        if callable(goto_kdms):
            goto_kdms(status)
        else:  # pragma: no cover - ventana de pruebas sin el método
            self.window.goto("kdms")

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

    # -- eventos ------------------------------------------------------------
    def _visible_rows(self) -> list[tuple[str, str, str]]:
        if self.only_errors.isChecked():
            return [row for row in self._events_data if row[1] == "error"]
        return list(self._events_data)

    def _copy_events(self) -> None:
        rows = self._visible_rows()
        if not rows:
            self.window.say(tr("No hay eventos que copiar"))
            return
        text = "\n".join(f"{hora}\t{nivel}\t{mensaje}" for hora, nivel, mensaje in rows)
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
            self.window.say(tr("{v0} evento(s) copiados al portapapeles").format(v0=len(rows)))

    def _clear_events(self) -> None:
        while self.events_layout.count() > 1:
            item = self.events_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _render_events(self) -> None:
        self._clear_events()
        rows = self._visible_rows()
        if not rows:
            text = (
                tr("No hay errores en los últimos eventos.")
                if self.only_errors.isChecked()
                else tr("Todavía no hay eventos. Configure una fuente de KDM en «Fuentes».")
            )
            empty = QLabel(text)
            empty.setObjectName("muted")
            empty.setWordWrap(True)
            self.events_layout.insertWidget(0, empty)
            return

        for hora, nivel, mensaje in rows:
            self.events_layout.insertWidget(
                self.events_layout.count() - 1, self._event_row(hora, nivel, mensaje)
            )

    def _event_row(self, hora: str, nivel: str, mensaje: str) -> QWidget:
        row = QFrame()
        row.setObjectName("eventRow")
        line = QHBoxLayout(row)
        line.setContentsMargins(2, 5, 2, 5)
        line.setSpacing(8)

        time_label = QLabel(hora)
        time_label.setObjectName("eventTime")
        time_label.setFixedWidth(70)
        line.addWidget(time_label, 0, Qt.AlignmentFlag.AlignTop)

        dot = QLabel("●")
        dot.setObjectName("eventLevel")
        dot.setProperty("level", nivel)
        dot.setFixedWidth(12)
        line.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)

        msg = QLabel(mensaje)
        msg.setObjectName("eventMsg")
        msg.setWordWrap(True)
        msg.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        msg.setToolTip(mensaje)
        # Dos líneas visibles; el resto, al pasar el ratón.
        msg.setMaximumHeight(msg.fontMetrics().lineSpacing() * 2 + 6)
        line.addWidget(msg, 1)
        return row

    @staticmethod
    def _event_time(value: object) -> str:
        """Hora local: solo HH:MM:SS si es de hoy; si no, dd/mm HH:MM."""
        full = timefmt.to_local(value, naive_utc=True, seconds=True)
        today = datetime.now().strftime("%Y-%m-%d")
        if full.startswith(today):
            return full[11:]
        return full[5:16] if len(full) >= 16 else full

    # -- refresco -----------------------------------------------------------
    def refresh(self) -> None:
        db = self.window.db
        try:
            counts = db.counts()
        except Exception as exc:  # noqa: BLE001
            self.window.say(tr("Error leyendo contadores: {v0}").format(v0=exc))
            return

        for key, card in self.cards.items():
            card.set_value(counts.get(key, 0))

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
            self.banner.setVisible(True)
        else:
            self.banner.setVisible(False)

        # últimos eventos (datos); el filtro «Solo errores» los pinta
        try:
            rows = db.list_logs(limit=12)
        except Exception:  # noqa: BLE001
            rows = []
        self._events_data = [
            (self._event_time(row["ts"]), str(row["level"]), str(row["message"]))
            for row in rows
        ]
        self._render_events()

    # -- compatibilidad -----------------------------------------------------
    def event_colors(self) -> dict[str, str]:
        """Colores de nivel del tema activo (los usa la vista de Registro)."""
        return {
            "error": color("err"),
            "warn": color("warn"),
            "info": color("textMuted"),
        }
