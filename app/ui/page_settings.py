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
"""Página de ajustes: sondeo, avisos SMTP y retención."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage

from PySide6.QtCore import QProcess, Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.config import APP_DIR, encrypt, decrypt
from app.core import alerts
from app import VERSION
from app.i18n import restart_args
from app.ui import worker
from app.ui.theme import color as theme_color
from app.i18n import tr


class SettingsPage(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        self.settings = window.settings
        # La página es larga: dentro de un scroll para que nada se encime
        # cuando la ventana es baja.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        scroll.setWidget(body)
        outer.addWidget(scroll)

        # --- idioma (lo primero: es lo más básico para quien no habla español) ---
        g0 = QGroupBox(tr("Idioma"))
        f0 = QFormLayout(g0)
        self.language = QComboBox()
        self.language.addItem(tr("Auto (idioma del sistema)"), "auto")
        self.language.addItem(tr("Español"), "es")
        self.language.addItem(tr("English"), "en")
        self.language.setToolTip(
            tr("El idioma de la interfaz. «Auto» usa el del sistema operativo.")
        )
        self.language.setMaximumWidth(240)
        f0.addRow(tr("Idioma de la aplicación"), self.language)
        layout.addWidget(g0)

        # --- aspecto (se aplica al momento, sin reiniciar) ---
        g0b = QGroupBox(tr("Aspecto"))
        f0b = QFormLayout(g0b)
        self.theme = QComboBox()
        self.theme.addItem(tr("Claro"), "light")
        self.theme.addItem(tr("Oscuro"), "dark")
        self.theme.addItem(tr("Auto (sistema)"), "auto")
        self.theme.setToolTip(
            tr("«Claro» para oficina; «Oscuro», para cabina con poca luz. "
            "«Auto» sigue el modo de Windows.")
        )
        self.theme.currentIndexChanged.connect(self._theme_changed)
        self.theme.setMaximumWidth(180)
        f0b.addRow(tr("Tema de la interfaz"), self.theme)
        note_theme = QLabel(tr("El cambio se aplica al momento."))
        note_theme.setObjectName("muted")
        f0b.addRow("", note_theme)
        layout.addWidget(g0b)

        # --- sondeo ---
        g1 = QGroupBox(tr("Revisión del correo"))
        f1 = QFormLayout(g1)
        self.interval = QSpinBox()
        self.interval.setRange(5, 1440)
        self.interval.setSuffix(tr(" min"))
        self.scan_latest = QSpinBox()
        self.scan_latest.setRange(50, 5000)
        self.scan_latest.setSingleStep(50)
        self.lookback = QSpinBox()
        self.lookback.setRange(1, 180)
        self.lookback.setSuffix(tr(" días"))
        self.lookback.setToolTip(
            tr("El servidor solo devuelve los correos de este periodo: es el filtro "
            "que hace que la revisión sea rápida.")
        )
        self.auto_start = QCheckBox(tr("Buscar KDM al arrancar la aplicación"))
        self.auto_deliver = QCheckBox(
            tr("Entregar automáticamente los KDM casados (FTP / SOAP Dolby)")
        )
        self.auto_deliver.setToolTip(
            tr("Tras cada revisión se entregan solos los KDM que ya están casados "
            "con su sala. Si está apagado, se entregan con «Entregar pendientes».")
        )
        self.auto_retry = QCheckBox(
            tr("Reintentar solas las entregas fallidas (espera creciente)")
        )
        self.auto_retry.setToolTip(
            tr("Si una entrega falla porque el proyector estaba apagado o la IMB "
            "sin alimentar, se vuelve a intentar a los 30 min, 1 h, 2 h y 4 h "
            "(máximo 5 intentos). No manda un correo por cada intento.")
        )
        self.retry_per_run = QSpinBox()
        self.retry_per_run.setRange(10, 2000)
        self.retry_per_run.setSingleStep(10)
        self.retry_per_run.setToolTip(
            tr("Cuántas entregas fallidas se reintentan en cada revisión. Con "
            "muchas de golpe, un número alto las recupera de una vez; si el "
            "cine va justo de red, bájelo.")
        )
        f1.addRow(tr("Cada"), self.interval)
        f1.addRow(tr("Buscar correos de los últimos"), self.lookback)
        f1.addRow(tr("Tope máximo de correos por revisión"), self.scan_latest)
        f1.addRow("", self.auto_start)
        f1.addRow("", self.auto_deliver)
        f1.addRow("", self.auto_retry)
        f1.addRow(tr("Reintentos por revisión"), self.retry_per_run)
        # Campos cortos: no se estiran hasta el borde derecho de la ventana.
        for field, width in (
            (self.interval, 130),
            (self.lookback, 130),
            (self.scan_latest, 150),
            (self.retry_per_run, 150),
        ):
            field.setMaximumWidth(width)
            field.setMinimumWidth(min(width, 100))
        layout.addWidget(g1)

        # --- avisos ---
        g2 = QGroupBox(tr("Avisos por correo (SMTP)"))
        f2 = QFormLayout(g2)
        self.smtp_host = QLineEdit()
        self.smtp_host.setPlaceholderText(tr("smtp.ejemplo.com"))
        self.smtp_port = QSpinBox()
        self.smtp_port.setRange(1, 65535)
        self.smtp_port.setMaximumWidth(110)
        self.smtp_ssl = QCheckBox(tr("Usar TLS explícito (STARTTLS)"))
        self.smtp_user = QLineEdit()
        self.smtp_pass = QLineEdit()
        self.smtp_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.smtp_from = QLineEdit()
        self.smtp_from.setPlaceholderText(tr("kdm@miCine.com (por defecto = usuario)"))
        self.notify_ok = QCheckBox(tr("Avisar cuando un KDM se entregue correctamente"))
        self.notify_err = QCheckBox(tr("Avisar cuando falle una entrega"))
        f2.addRow(tr("Servidor SMTP"), self.smtp_host)
        f2.addRow(tr("Puerto"), self.smtp_port)
        f2.addRow("", self.smtp_ssl)
        f2.addRow(tr("Usuario"), self.smtp_user)
        f2.addRow(tr("Contraseña"), self.smtp_pass)
        f2.addRow(tr("Remitente"), self.smtp_from)
        f2.addRow("", self.notify_ok)
        f2.addRow("", self.notify_err)
        layout.addWidget(g2)

        # --- aviso diario de caducidad (kdmalert de Cinema Catcher) ---
        g2b = QGroupBox(tr("Aviso diario de caducidad"))
        f2b = QFormLayout(g2b)
        self.alert_enabled = QCheckBox(
            tr("Enviar un correo cada mañana con los KDM que van a caducar")
        )
        self.alert_time = QLineEdit()
        self.alert_time.setPlaceholderText(tr("09:01"))
        self.alert_time.setMaximumWidth(110)
        self.alert_days = QSpinBox()
        self.alert_days.setRange(1, 14)
        self.alert_days.setSuffix(tr(" días"))
        self.alert_days.setMaximumWidth(130)
        self.alert_days.setToolTip(
            tr("Con cuánta antelación avisa de la caducidad "
            "(Cinema Catcher usa 2 días).")
        )
        self.alert_to = QLineEdit()
        self.alert_to.setPlaceholderText(
            tr("vacio@ejemplo.com, otro@ejemplo.com  (vacío = remitente)")
        )
        f2b.addRow("", self.alert_enabled)
        f2b.addRow(tr("Hora del aviso"), self.alert_time)
        f2b.addRow(tr("Avisar con"), self.alert_days)
        f2b.addRow(tr("Destinatarios"), self.alert_to)
        note_alert = QLabel(
            tr("Funciona con el SMTP de arriba. Si la aplicación está cerrada a "
            "esa hora, el aviso se manda al abrirla (una vez al día).")
        )
        note_alert.setObjectName("muted")
        note_alert.setWordWrap(True)
        f2b.addRow("", note_alert)
        layout.addWidget(g2b)

        smtp_btns = QHBoxLayout()
        self.btn_test_smtp = QPushButton(tr("Probar envío"))
        self.btn_save = QPushButton(tr("Guardar ajustes"))
        self.btn_save.setObjectName("primary")
        smtp_btns.addWidget(self.btn_test_smtp)
        smtp_btns.addStretch(1)
        smtp_btns.addWidget(self.btn_save)
        layout.addLayout(smtp_btns)

        self.smtp_status = QLabel("")
        layout.addWidget(self.smtp_status)

        # --- retención ---
        g3 = QGroupBox(tr("Retención de datos"))
        f3 = QFormLayout(g3)
        note0 = QLabel(
            tr("Los KDM se eliminan solos en cuanto llega su fecha de fin: fila, "
            "entregas y XML guardado, igual que en el servidor.")
        )
        note0.setObjectName("muted")
        note0.setWordWrap(True)
        f3.addRow("", note0)
        self.purge_days = QSpinBox()
        self.purge_days.setRange(7, 3650)
        self.purge_days.setSuffix(tr(" días"))
        self.purge_days.setMaximumWidth(150)
        f3.addRow(tr("Conservar el registro de actividad durante"), self.purge_days)
        note = QLabel(
            tr("La purga se ejecuta automáticamente en cada revisión: borra los avisos "
            "del registro más antiguos que este plazo.")
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        f3.addRow("", note)
        layout.addWidget(g3)

        # --- acerca de ---
        g4 = QGroupBox(tr("Acerca de"))
        f4 = QVBoxLayout(g4)
        f4.setContentsMargins(12, 14, 12, 12)
        f4.setSpacing(4)
        about = QLabel(
            tr("<b>CineKey</b> — Gestor de KDM para cines · v{v0}<br>"
            "Software libre publicado bajo licencia <b>GPL-3.0</b>: puedes "
            "usarlo, copiarlo y modificarlo; cualquier versión derivada debe "
            "seguir siendo GPL-3.0. No se permite distribuirlo cerrado ni en "
            "versión comercial propietaria.<br>"
            "Sin límite de salas, sin servidores ni nube: los datos viven en "
            "<code>data/</code> de esta carpeta.").format(v0=VERSION)
        )
        about.setWordWrap(True)
        about.setObjectName("muted")
        f4.addWidget(about)
        license_btn = QPushButton(tr("Ver licencia completa (LICENSE)"))
        license_btn.clicked.connect(self._show_license)
        f4.addWidget(license_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(g4)

        layout.addStretch(1)

        self.btn_save.clicked.connect(self._save)
        self.btn_test_smtp.clicked.connect(self._test_smtp)
        self.load_values()

    def load_values(self) -> None:
        s = self.settings
        self.interval.setValue(int(s.get("imap_interval_minutes", 60)))
        self.scan_latest.setValue(int(s.get("imap_scan_latest", 500)))
        self.lookback.setValue(int(s.get("imap_lookback_days", 15)))
        self.auto_start.setChecked(bool(s.get("imap_auto_fetch_on_start", True)))
        self.auto_deliver.setChecked(bool(s.get("auto_deliver_matched", False)))
        self.auto_retry.setChecked(bool(s.get("auto_retry_failed", True)))
        self.retry_per_run.setValue(
            int(s.get("retry_failed_per_run", 300) or 300))
        self.smtp_host.setText(str(s.get("smtp_host", "")))
        self.smtp_port.setValue(int(s.get("smtp_port", 587)))
        self.smtp_ssl.setChecked(bool(s.get("smtp_ssl", True)))
        self.smtp_user.setText(str(s.get("smtp_username", "")))
        self.smtp_pass.setText(s.get_secret("smtp_password"))
        self.smtp_from.setText(str(s.get("smtp_from", "")))
        self.notify_ok.setChecked(bool(s.get("notify_on_delivered", False)))
        self.notify_err.setChecked(bool(s.get("notify_on_error", True)))
        self.alert_enabled.setChecked(bool(s.get("alert_email_enabled", False)))
        self.alert_time.setText(str(s.get("alert_email_time", "09:01")))
        self.alert_days.setValue(int(s.get("alert_email_days", 2)))
        self.alert_to.setText(str(s.get("alert_email_to", "")))
        self.purge_days.setValue(int(s.get("purge_days", 90)))
        lang = str(s.get("language", "auto") or "auto")
        idx = self.language.findData(lang)
        self.language.setCurrentIndex(idx if idx >= 0 else 0)
        mode = str(s.get("theme", "light") or "light")
        self.theme.blockSignals(True)
        try:
            idx = self.theme.findData(mode)
            self.theme.setCurrentIndex(idx if idx >= 0 else 0)
        finally:
            self.theme.blockSignals(False)

    def refresh(self) -> None:
        self.load_values()

    def _save(self) -> None:
        s = self.settings
        s.set("imap_interval_minutes", int(self.interval.value()))
        s.set("imap_scan_latest", int(self.scan_latest.value()))
        s.set("imap_lookback_days", int(self.lookback.value()))
        s.set("imap_auto_fetch_on_start", self.auto_start.isChecked())
        s.set("auto_deliver_matched", self.auto_deliver.isChecked())
        s.set("auto_retry_failed", self.auto_retry.isChecked())
        s.set("retry_failed_per_run", int(self.retry_per_run.value()))
        s.set("smtp_host", self.smtp_host.text().strip())
        s.set("smtp_port", int(self.smtp_port.value()))
        s.set("smtp_ssl", self.smtp_ssl.isChecked())
        s.set("smtp_username", self.smtp_user.text().strip())
        s.set_secret("smtp_password", self.smtp_pass.text())
        s.set("smtp_from", self.smtp_from.text().strip())
        s.set("notify_on_delivered", self.notify_ok.isChecked())
        s.set("notify_on_error", self.notify_err.isChecked())
        s.set("alert_email_enabled", self.alert_enabled.isChecked())
        s.set("alert_email_time", alerts.normalize_time(self.alert_time.text()))
        s.set("alert_email_days", int(self.alert_days.value()))
        s.set("alert_email_to", self.alert_to.text().strip())
        s.set("purge_days", int(self.purge_days.value()))
        new_lang = str(self.language.currentData())
        old_lang = str(s.get("language", "auto") or "auto")
        s.set("language", new_lang)
        s.set("theme", str(self.theme.currentData() or "light"))
        s.set("theme_choice_made", True)
        s.save()
        self.window.apply_schedule()
        self.window.db.log(tr("Ajustes guardados"))
        self.window.say(tr("Ajustes guardados"))
        if new_lang != old_lang:
            self._restart_for_language()

    def _theme_changed(self, _index: int = 0) -> None:
        """Guarda y aplica el tema en el acto (sin reiniciar)."""
        mode = str(self.theme.currentData() or "light")
        s = self.settings
        if str(s.get("theme", "light")) == mode and s.get("theme_choice_made", False):
            return
        s.set("theme", mode)
        s.set("theme_choice_made", True)
        try:
            s.save()
        except OSError:
            pass
        self.window.apply_theme_change()
        self.window.refresh_current()
        self.window.say(tr("Tema de la interfaz cambiado"))

    def _restart_for_language(self) -> None:
        """El idioma se aplica al arrancar (los widgets ya están construidos):
        se reinicia CineKey con el nuevo idioma si el usuario quiere."""
        answer = QMessageBox.question(
            self,
            tr("Cambiar idioma"),
            tr("Para aplicar el idioma, CineKey se tiene que reiniciar.\n\n"
            "¿Reiniciar ahora?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        args = restart_args()
        QProcess.startDetached(args[0], args[1:])
        QApplication.quit()

    def _show_license(self) -> None:
        """Muestra `LICENSE` (GPL-3.0) en una ventana de solo lectura."""
        from pathlib import Path

        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextEdit

        path = Path(APP_DIR) / "LICENSE"
        if not path.exists():
            self._set_status(
                tr("No se encontró el fichero LICENSE junto a la aplicación."),
                error=True,
            )
            return

        dialog = QDialog(self)
        dialog.setWindowTitle(tr("CineKey — Licencia GPL-3.0"))
        dialog.resize(760, 560)
        layout = QVBoxLayout(dialog)
        text = QTextEdit()
        text.setReadOnly(True)
        font = QFont("Consolas")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSize(9)
        text.setFont(font)
        try:
            text.setPlainText(path.read_text(encoding="utf-8", errors="replace"))
        except OSError as exc:
            text.setPlainText(tr("No se pudo leer LICENSE: {v0}").format(v0=exc))
        layout.addWidget(text)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)
        dialog.exec()

    def _test_smtp(self) -> None:
        host = self.smtp_host.text().strip()
        if not host:
            self._set_status(tr("Escriba primero el servidor SMTP."), error=True)
            return
        port = int(self.smtp_port.value())
        user = self.smtp_user.text().strip()
        pwd = decrypt(self.settings.get("smtp_password", "")) or self.smtp_pass.text()
        use_ssl = self.smtp_ssl.isChecked()
        sender = self.smtp_from.text().strip() or user
        recipient = user

        self.btn_test_smtp.setEnabled(False)
        self._set_status(tr("Enviando correo de prueba…"))

        def job() -> str:
            msg = EmailMessage()
            msg["From"] = sender
            msg["To"] = recipient
            msg["Subject"] = tr("CineKey - prueba de envío")
            msg.set_content(
                tr("Si recibes este correo, las notificaciones de KDM "
                   "funcionan correctamente.")
            )
            if port == 465:
                with smtplib.SMTP_SSL(host, port, timeout=20) as smtp:
                    if user:
                        smtp.login(user, pwd)
                    smtp.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=20) as smtp:
                    if use_ssl:
                        smtp.starttls()
                    if user:
                        smtp.login(user, pwd)
                    smtp.send_message(msg)
            return ""

        def done(_result) -> None:
            self.btn_test_smtp.setEnabled(True)
            self._set_status(tr("Correo de prueba enviado correctamente."), ok=True)
            self.window.db.log(tr("Prueba SMTP correcta"))

        def failed(message: str) -> None:
            self.btn_test_smtp.setEnabled(True)
            self._set_status(tr("Error: {v0}").format(v0=message), error=True)
            self.window.db.log(tr("Prueba SMTP fallida: {v0}").format(v0=message), "error")

        worker.launch(self, job, done, failed)

    def _set_status(self, text: str, ok: bool = False, error: bool = False) -> None:
        self.smtp_status.setText(text)
        color = (
            theme_color("ok") if ok
            else theme_color("err") if error
            else theme_color("textDim")
        )
        self.smtp_status.setStyleSheet(f"color: {color}; font-weight: 600;")
