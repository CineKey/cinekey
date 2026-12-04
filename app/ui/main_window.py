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
"""Ventana principal con navegación lateral."""

from __future__ import annotations

import threading
from datetime import datetime

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import Settings
from app.core import alerts, delivery, fetcher, maintenance
from app.db import Database
from app.ui import icons, worker
from app.ui.page_about import VERSION, AboutPage
from app.ui.page_dashboard import DashboardPage
from app.ui.page_kdms import KdmsPage
from app.ui.page_logs import LogsPage
from app.ui.page_screens import ScreensPage
from app.ui.page_settings import SettingsPage
from app.ui.page_sources import SourcesPage
from app.ui.theme import app_icon, apply_theme
from app.ui.widgets import ElidedLabel
from app.i18n import tr

NAV = [
    # En Inicio el hueco de la derecha lo ocupa el indicador de la revisión
    # automática (ver `update_review_status`), no un texto fijo.
    ("dashboard", tr("Inicio"), ""),
    ("sources", tr("Fuentes"), tr("Correo y carpetas que reciben los KDM")),
    ("screens", tr("Salas"), tr("Salas, equipos y certificados")),
    ("kdms", tr("KDMs"), tr("Mensajes de clave recibidos y entregados")),
    ("settings", tr("Ajustes"), tr("Avisos, retención y notificaciones")),
    ("logs", tr("Registro"), tr("Historial de eventos y errores")),
    ("about", tr("Acerca de"), tr("Qué es CineKey, licencia y cómo colaborar")),
]


class MainWindow(QMainWindow):
    #: Los tests lo apagan para que no se abra el asistente solo.
    onboarding_auto = True

    def __init__(self, db: Database, settings: Settings) -> None:
        super().__init__()
        self.db = db
        self.settings = settings
        self.setWindowTitle(tr("CineKey — Gestor de KDM para cines"))
        self.setWindowIcon(app_icon())
        # Los tooltips de los botones deshabilitados (p. ej. «Entregar» sin
        # selección) también se ven: son los que explican qué falta.
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
        self.resize(1240, 780)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # --- barra lateral ---
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(0, 16, 0, 16)
        side_layout.setSpacing(2)

        title = QLabel(tr("CineKey"))
        title.setObjectName("appTitle")
        subtitle = QLabel(tr("Gestor de KDM para cines"))
        subtitle.setObjectName("appSubtitle")
        side_layout.addWidget(title)
        side_layout.addWidget(subtitle)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: dict[str, QPushButton] = {}

        for key, label, _hint in NAV:
            btn = QPushButton(label)
            btn.setObjectName("nav")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setMinimumHeight(34)
            btn.setIcon(icons.nav_icon(key))
            btn.setIconSize(QSize(18, 18))
            self.nav_group.addButton(btn)
            self.nav_buttons[key] = btn
            side_layout.addWidget(btn)

        sep = QFrame()
        sep.setObjectName("navSep")
        sep.setFixedHeight(1)
        side_layout.addSpacing(6)
        side_layout.addWidget(sep)
        side_layout.addSpacing(4)

        # --- asistente de primeros pasos ---
        self.btn_onboarding = QPushButton(tr("Primeros pasos"))
        self.btn_onboarding.setObjectName("nav")
        self.btn_onboarding.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_onboarding.setMinimumHeight(34)
        self.btn_onboarding.setIcon(icons.nav_icon("onboarding"))
        self.btn_onboarding.setIconSize(QSize(18, 18))
        self.btn_onboarding.setToolTip(
            tr("Asistente: fuente, sala, certificado y entrega, paso a paso.")
        )
        self.btn_onboarding.clicked.connect(self.show_onboarding)
        side_layout.addWidget(self.btn_onboarding)

        side_layout.addStretch(1)

        version = QLabel(tr("v{v0} · GPL-3.0").format(v0=VERSION))
        version.setObjectName("appSubtitle")
        side_layout.addWidget(version)

        # --- contenido ---
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(20, 14, 20, 14)
        content_layout.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(10)
        self.page_title = QLabel(tr("Inicio"))
        self.page_title.setObjectName("pageTitle")
        # El subtítulo se recorta con «…» y guarda el texto entero en el
        # tooltip: así nunca empuja el borde derecho ni se sale de la ventana.
        self.page_hint = ElidedLabel("")
        self.page_hint.setObjectName("pageHint")
        self.review_status = QLabel("")
        self.review_status.setObjectName("reviewStatus")
        self.review_status.setToolTip(
            tr("Estado de la revisión automática del correo")
        )
        header.addWidget(self.page_title)
        header.addWidget(self.page_hint, 1)
        header.addWidget(self.review_status)
        content_layout.addLayout(header)

        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {}
        self.page_meta: dict[str, tuple[str, str]] = {}

        self.pages["dashboard"] = DashboardPage(self)
        self.pages["sources"] = SourcesPage(self)
        self.pages["screens"] = ScreensPage(self)
        self.pages["kdms"] = KdmsPage(self)
        self.pages["settings"] = SettingsPage(self)
        self.pages["logs"] = LogsPage(self)
        self.pages["about"] = AboutPage(self)

        for key, _label, hint in NAV:
            page = self.pages[key]
            title_text = _label.split("  ", 1)[-1]
            self.page_meta[key] = (title_text, hint)
            self.stack.addWidget(page)

        content_layout.addWidget(self.stack, 1)
        layout.addWidget(sidebar)
        layout.addWidget(content, 1)

        for key, btn in self.nav_buttons.items():
            btn.clicked.connect(lambda _checked=False, k=key: self.goto(k))

        self.statusBar().showMessage(tr("Listo"))
        # Reloj con la hora del equipo, a la derecha de la barra de estado.
        # Se actualiza cada segundo y se ancla al cambio de minuto para no
        # quedarse medio segundo desfasado.
        self.clock = QLabel()
        self.clock.setObjectName("clock")
        self.clock.setToolTip(tr("Hora de este equipo"))
        self.statusBar().addPermanentWidget(self.clock)
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._tick_clock)
        self._clock_timer.start()
        self._tick_clock()
        self.goto("dashboard")
        self.refresh_current()

        # --- revisión automática cada N minutos ---
        self._maintenance_running = False
        # Una sola entrega en marcha a la vez (la automática y la manual del
        # botón «Entregar pendientes» se solapaban y repetían envíos al mismo
        # equipo en segundos).
        self._delivery_lock = threading.Lock()
        self.timer = QTimer(self)
        self.timer.setInterval(self._schedule_ms())
        self.timer.timeout.connect(self.run_maintenance)
        self.timer.start()
        if self.settings.get("imap_auto_fetch_on_start", True):
            QTimer.singleShot(2000, self.run_maintenance)

        # --- primeros pasos: solo con la base recién instalada ---
        # Igual que la revisión automática: se abre solo si al cabo de unos
        # segundos sigue sin haber ni fuentes ni salas (así no molesta en
        # pruebas ni en un cine que ya está montado).
        self.onboarding_dialog = None
        if self.onboarding_auto:
            QTimer.singleShot(1500, self._maybe_show_onboarding)

        # --- aviso diario de caducidad (kdmalert a las 09:01) ---
        # Comprobación barata cada minuto: si toca, se manda en un hilo.
        self._alert_running = False
        self.alert_timer = QTimer(self)
        self.alert_timer.setInterval(60 * 1000)
        self.alert_timer.timeout.connect(self._check_daily_alert)
        self.alert_timer.start()
        # Arranque con retraso: si se abre por la tarde, manda el del día.
        QTimer.singleShot(8000, self._check_daily_alert)

    # -- primeros pasos -----------------------------------------------------
    def _maybe_show_onboarding(self) -> None:
        """Abre el asistente solo si la base está vacía (instalación nueva)."""
        counts = self.db.counts()
        if counts["screens"] == 0 and counts["sources"] == 0:
            self.show_onboarding()

    def show_onboarding(self) -> None:
        """Abre el asistente de primeros pasos (sin modal: se puede navegar)."""
        if self.onboarding_dialog is not None and self.onboarding_dialog.isVisible():
            self.onboarding_dialog.raise_()
            return
        from app.ui.onboarding import OnboardingDialog  # noqa: PLC0415

        self.onboarding_dialog = OnboardingDialog(self, self)
        self.onboarding_dialog.show()

    # -- revisión automática ------------------------------------------------
    def _schedule_ms(self) -> int:
        minutes = max(5, int(self.settings.get("imap_interval_minutes", 60)))
        return minutes * 60 * 1000

    def apply_schedule(self) -> None:
        """Vuelve a programar el temporizador (se llama al guardar ajustes)."""
        self.timer.setInterval(self._schedule_ms())
        self.timer.start()
        self.say(tr("Revisión automática cada {v0} min").format(v0=self._schedule_ms() // 60000))
        # Acaba de guardar ajustes: por si activó el aviso diario, se mira ya.
        QTimer.singleShot(1500, self._check_daily_alert)

    # -- aviso diario de caducidad ----------------------------------------
    def _check_daily_alert(self) -> None:
        """Manda el correo de caducidad si es la hora y aún no se mandó hoy."""
        if self._alert_running or not alerts.due(self.settings):
            return
        self._alert_running = True

        def job() -> str:
            return alerts.run_daily(self.db, self.settings)

        def done(subject: str) -> None:
            self._alert_running = False
            if subject:
                self.say(tr("Aviso diario enviado: {v0}").format(v0=subject))

        def failed(message: str) -> None:
            self._alert_running = False
            self.db.log(tr("Aviso diario fallido: {v0}").format(v0=message), "error")

        worker.launch(self, job, done, failed)

    # -- entrega de KDM (una sola a la vez) ---------------------------------
    def start_delivery(self) -> bool:
        """Reserva la entrega. False si ya hay otra en marcha (manual o auto)."""
        return self._delivery_lock.acquire(blocking=False)

    def end_delivery(self) -> None:
        """Suelta la reserva de entrega (si esta ventana la tenía)."""
        try:
            self._delivery_lock.release()
        except RuntimeError:
            pass

    def run_maintenance(self) -> None:
        """Busca KDM en todas las fuentes y ejecuta caducidad/purga/alertas."""
        if self._maintenance_running:
            return
        self._maintenance_running = True
        self._refresh_review_status()
        db, settings = self.db, self.settings

        def job(progress):
            summaries = fetcher.fetch_sources(db, settings, progress=progress)
            progress(tr("Revisando caducidad, purga y alertas…"))
            stats = maintenance.run(db, settings)
            auto_deliver = bool(settings.get("auto_deliver_matched", False))
            auto_retry = bool(settings.get("auto_retry_failed", True))
            if auto_deliver or auto_retry:
                if self._delivery_lock.acquire(blocking=False):
                    try:
                        if auto_deliver:
                            progress(tr("Entregando KDM casados…"))
                            stats["delivery"] = delivery.deliver_pending(
                                db, settings, progress=progress
                            )
                        if auto_retry:
                            progress(tr("Reintentando entregas fallidas…"))
                            stats["retry"] = delivery.retry_failed(
                                db, settings, progress=progress
                            )
                    finally:
                        self._delivery_lock.release()
                else:
                    # Hay una entrega manual en marcha: que no se pisen.
                    stats["delivery"] = None
                    stats["retry"] = None
                    db.log(
                        tr("Revisión automática: entrega omitida, ya hay una "
                           "entrega en marcha"),
                        "info",
                    )
            return summaries, stats

        def progress(message: str) -> None:
            self.statusBar().showMessage(message)

        def done(result) -> None:
            self._maintenance_running = False
            # Se recuerda la última revisión completada para el indicador de
            # Inicio (se muestra en hora local, sin segundos).
            self.settings.set(
                "last_check_at", datetime.now().isoformat(timespec="seconds")
            )
            try:
                self.settings.save()
            except OSError:
                pass
            self._refresh_review_status()
            summaries, stats = result
            stored = sum(s.stored for s in summaries)
            source_errors = [s for s in summaries if not s.ok]
            parts = [tr("{v0} KDM nuevos").format(v0=stored)]
            if stats["expired"]:
                parts.append(tr("{v0} caducados").format(v0=stats["expired"]))
            if stats["purged"]:
                parts.append(tr("{v0} caducados purgados").format(v0=stats["purged"]))
            if stats.get("purged_files"):
                parts.append(tr("{v0} XML borrados de disco").format(v0=stats["purged_files"]))
            if stats.get("rematched"):
                parts.append(tr("{v0} casados").format(v0=stats["rematched"]))
            if stats.get("reactivated"):
                parts.append(tr("{v0} reactivados").format(v0=stats["reactivated"]))
            if stats.get("future_delivered"):
                parts.append(tr("{v0} ya estaban en el equipo").format(
                    v0=stats["future_delivered"]))
            delivery_errors = 0
            delivery_stats = stats.get("delivery")
            if delivery_stats:
                sent = delivery_stats.get("delivered", 0)
                delivery_errors = delivery_stats.get("failed", 0)
                if sent:
                    parts.append(tr("{v0} entregados").format(v0=sent))
                if delivery_errors:
                    parts.append(tr("{v0} con error de entrega").format(v0=delivery_errors))
            retry_stats = stats.get("retry")
            if retry_stats and retry_stats.get("retried"):
                parts.append(tr("{v0} reintentados").format(v0=retry_stats["retried"]))
                if retry_stats.get("delivered"):
                    parts.append(tr("{v0} recuperados").format(v0=retry_stats["delivered"]))
            parts.append(tr("{v0} alerta(s)").format(v0=stats["alerts"]))
            self.say(tr("Revisión automática · {v0}").format(v0=" · ".join(parts)))
            self.refresh_current()
            if source_errors:
                self.db.log(
                    tr("{v0} fuente(s) no respondieron en la revisión automática").format(v0=len(source_errors)),
                    "error",
                )

        def failed(message: str) -> None:
            self._maintenance_running = False
            self._refresh_review_status()
            self.db.log(tr("Revisión automática fallida: {v0}").format(v0=message), "error")
            self.say(tr("Revisión automática fallida: {v0}").format(v0=message))

        worker.launch(self, job, done, failed, on_progress=progress)

    # -- navegación ---------------------------------------------------------
    def goto(self, key: str) -> None:
        btn = self.nav_buttons.get(key)
        if btn:
            btn.setChecked(True)
        idx = list(self.pages.keys()).index(key)
        self.stack.setCurrentIndex(idx)
        title, hint = self.page_meta.get(key, ("", ""))
        self.page_title.setText(title)
        self.page_hint.setText(hint)
        # Solo en Inicio: el hueco derecho pasa a ser el estado del ciclo.
        self.review_status.setVisible(key == "dashboard")
        self._refresh_review_status()
        self.refresh_current()

    def goto_kdms(self, status: str = "") -> None:
        """Va a KDMs aplicando un filtro de estado (tarjetas de Inicio)."""
        self.goto("kdms")
        page = self.pages.get("kdms")
        setter = getattr(page, "set_status_filter", None)
        if callable(setter):
            setter(status)

    def _refresh_review_status(self) -> None:
        """Pinta el indicador de la revisión automática en la cabecera.

        Es informativo: dice si hay una revisión en marcha, cada cuánto se
        repite y cuándo terminó la última. No hay pausa (el temporizador
        siempre está activo), así que no se inventa un estado «pausado».
        """
        label = getattr(self, "review_status", None)
        if label is None:
            return
        minutes = max(5, int(self.settings.get("imap_interval_minutes", 60)))
        if getattr(self, "_maintenance_running", False):
            text, state = tr("Revisando…"), "busy"
        else:
            last = ""
            raw = str(self.settings.get("last_check_at", "") or "")
            if raw:
                try:
                    when = datetime.fromisoformat(raw)
                    if when.date() == datetime.now().date():
                        last = when.strftime("%H:%M")
                    else:
                        last = when.strftime("%d/%m %H:%M")
                except ValueError:
                    last = ""
            if last:
                text = tr("Activa · cada {v0} min · última {v1}").format(
                    v0=minutes, v1=last
                )
                state = "ok"
            else:
                text = tr("Activa · cada {v0} min").format(v0=minutes)
                state = "idle"
        label.setText(text)
        if label.property("state") != state:
            label.setProperty("state", state)
            label.style().unpolish(label)
            label.style().polish(label)

    def apply_theme_change(self) -> None:
        """Repinta la ventana con el tema guardado, sin reiniciar."""
        app = QApplication.instance()
        if app is not None:
            apply_theme(app, str(self.settings.get("theme", "light") or "light"))
        for key, btn in self.nav_buttons.items():
            btn.setIcon(icons.nav_icon(key))
        self.btn_onboarding.setIcon(icons.nav_icon("onboarding"))
        self.setWindowIcon(app_icon())
        self._refresh_review_status()

    def refresh_current(self) -> None:
        key = list(self.pages.keys())[self.stack.currentIndex()]
        page = self.pages[key]
        refresh = getattr(page, "refresh", None)
        if callable(refresh):
            refresh()

    def _tick_clock(self) -> None:
        """Pone la hora actual en la barra de estado (hora local del PC)."""
        ahora = datetime.now()
        texto = ahora.strftime("%H:%M:%S")
        if self.clock.text() != texto:
            self.clock.setText(texto)
        # Alineado al segundo siguiente: el reloj no se retrasa con el tiempo.
        self._clock_timer.setInterval(max(200, 1000 - ahora.microsecond // 1000))

    def say(self, message: str) -> None:
        self.statusBar().showMessage(message, 8000)

    def closeEvent(self, event) -> None:  # noqa: N802 - nombre de Qt
        """Al cerrar, guarda el ancho de columna que dejó el usuario.

        Es lo único de la vista que se recuerda: si mañana quiere la columna
        «Sala» más ancha, la arrastra una vez y se queda así.
        """
        page = self.pages.get("kdms")
        saver = getattr(page, "save_column_widths", None)
        if callable(saver):
            try:
                saver()
            except Exception:  # noqa: BLE001 - nunca impedir cerrar
                pass
        super().closeEvent(event)
