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
"""Guía paso a paso para dar de alta el correo (dentro de la propia app).

Dos formas de entrar en el buzón, explicadas para quien no es técnico:

  * **Plan A (Gmail)**: contraseña de aplicación, en dos minutos.
  * **OAuth2 (Google / Microsoft)**: crear un Client ID propio y autorizar
    con el navegador. Obligatorio en Microsoft 365 (sin auth básica).

La guía vive en la aplicación porque es el producto: si hay que buscar una
página de Google o de Azure en internet, el cine se atasca y no termina.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
    QDialog,
    QDialogButtonBox,
)

from app.i18n import tr

_INTRO = tr(
    "CineKey nunca ve tu contraseña: solo pide permiso para leer el buzón "
    "que trae los KDM. Los permisos (tokens) se guardan cifrados en este "
    "PC (DPAPI) y se renuevan solos."
)

_GMAIL = tr(
    "<p>Si solo hace falta Gmail y la cuenta del cine tiene verificación en "
    "dos pasos, esta es la vía más rápida: no hay que crear nada en Google.</p>"
    "<ol>"
    "<li>Abre <b>myaccount.google.com</b> con la cuenta del cine.</li>"
    "<li>Ve a <b>Seguridad → Verificación en dos pasos</b> y actívala si "
    "está apagada.</li>"
    "<li>Busca <b>Contraseñas de aplicación</b> (o abre "
    "<b>google.com/apppasswords</b>), pon el nombre «CineKey» y pulsa "
    "<b>Crear</b>.</li>"
    "<li>Copia la contraseña de 16 caracteres y pégala en el campo "
    "<b>Contraseña</b> de la fuente (servidor <b>imap.gmail.com</b>, puerto "
    "<b>993</b>).</li>"
    "<li>Pulsa <b>Probar</b>: si dice OK, ya está.</li>"
    "</ol>"
    "<p>Si la cuenta no tiene verificación en dos pasos, esa página no "
    "aparece: usa OAuth2 en la pestaña siguiente.</p>"
)

_GOOGLE = tr(
    "<p>Crea tu propio Client ID en Google Cloud (gratis, unos 5 minutos). "
    "Después CineKey lo usa para pedir permiso en el navegador.</p>"
    "<ol>"
    "<li>Abre <b>console.cloud.google.com</b> → arriba, <b>Seleccionar "
    "proyecto → Nuevo proyecto</b> → nombre «CineKey» → <b>Crear</b>.</li>"
    "<li><b>APIs y servicios → Pantalla de consentimiento de OAuth</b> → "
    "tipo <b>Externo</b> → <b>Crear</b>. Rellena nombre y correo de "
    "contacto; en «Alcances» y «Dominios» puedes <b>Guardar y continuar</b> "
    "sin nada.</li>"
    "<li>En <b>Usuarios de prueba</b> → <b>Añadir usuarios</b> → el correo "
    "del cine. (La app quedará «sin verificar»: como solo entrarás tú, no "
    "importa.)</li>"
    "<li><b>Credenciales → Crear credenciales → ID de cliente OAuth</b> → "
    "tipo <b>Aplicación de escritorio</b> → <b>Crear</b> → <b>Copiar</b> el "
    "Client ID.</li>"
    "<li>En CineKey: pega el Client ID en la fuente, elige <b>Google "
    "(Gmail)</b> y pulsa <b>▶ Conectar…</b> → se abre el navegador.</li>"
    "<li>Aviso «Google no ha verificado esta aplicación» → <b>Avanzado → Ir "
    "a CineKey (no seguro) → Permitir</b>. Vuelve a CineKey: verás "
    "«Conectado».</li>"
    "</ol>"
    "<p>Servidor <b>imap.gmail.com</b>, puerto <b>993</b>. El correo se "
    "rellena solo con el que uses para autorizar.</p>"
)

_MICROSOFT = tr(
    "<p>Microsoft 365 ya no admite contraseñas normales para IMAP: aquí hace "
    "falta OAuth2. Se registra la aplicación en Azure (gratis con cualquier "
    "cuenta Microsoft).</p>"
    "<ol>"
    "<li>Abre <b>portal.azure.com</b> → <b>Registros de aplicaciones</b> → "
    "<b>Nuevo registro</b>.</li>"
    "<li>Nombre «CineKey». En <b>Cuentas admitidas</b>: <b>Cuentas "
    "personales de Microsoft</b> (outlook.com) o <b>Cuentas en cualquier "
    "directorio de organizaciones y cuentas personales de Microsoft</b> "
    "(Microsoft 365 del cine).</li>"
    "<li>En <b>URI de redirección</b>: tipo <b>Aplicaciones móviles y de "
    "escritorio</b> → <b>Añadir</b> → escribe <b>http://localhost</b> → "
    "<b>Registrar</b>.</li>"
    "<li>Copia el <b>ID de cliente (o aplicación)</b>.</li>"
    "<li>En CineKey: pega el ID, elige <b>Microsoft (Outlook / Microsoft "
    "365)</b> y pulsa <b>▶ Conectar…</b> → inicia sesión con la cuenta del "
    "cine y pulsa <b>Aceptar</b>.</li>"
    "</ol>"
    "<p>Servidor <b>outlook.office365.com</b>, puerto <b>993</b>. Si es una "
    "cuenta de empresa, puede que el administrador tenga que aprobar la "
    "aplicación antes («concesión de administrador»).</p>"
)


def _page(html: str) -> QWidget:
    """Pestaña con texto enriquecido y barra de desplazamiento."""
    label = QLabel(html)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setContentsMargins(12, 12, 12, 12)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidget(label)
    return scroll


class GuideDialog(QDialog):
    """Tres pestañas: Gmail con contraseña, Google OAuth2 y Microsoft."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Guía paso a paso: correo del cine"))
        self.resize(760, 640)

        layout = QVBoxLayout(self)
        intro = QLabel(_INTRO)
        intro.setWordWrap(True)
        layout.addWidget(intro)

        tabs = QTabWidget()
        tabs.addTab(_page(_GMAIL), tr("Gmail · contraseña de aplicación"))
        tabs.addTab(_page(_GOOGLE), tr("Google · OAuth2"))
        tabs.addTab(_page(_MICROSOFT), tr("Microsoft 365 · OAuth2"))
        layout.addWidget(tabs, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


def open_guide(parent=None) -> None:
    """Abre la guía (modal) desde cualquier pantalla."""
    GuideDialog(parent).exec()
