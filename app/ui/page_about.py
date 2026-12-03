"""Pestaña «Acerca de»: qué es CineKey, qué marcas funcionan, cómo tratar el
correo, licencia y cómo colaborar.

Está escrita para que la lea un operador de cabina, no un programador: lo
mismo que dice el README del proyecto, pero dentro de la aplicación, sin
necesidad de internet.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app import VERSION
from app.i18n import tr

WEB = "https://github.com/CineKey/cinekey"


def _seccion(titulo: str) -> QLabel:
    label = QLabel(titulo)
    label.setStyleSheet(
        "font-weight: 700; font-size: 13pt; color: #1f2328; margin-top: 10px;")
    label.setWordWrap(True)
    return label


def _parrafo(texto: str) -> QLabel:
    label = QLabel(texto)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setOpenExternalLinks(True)
    label.setStyleSheet("color: #3d444d;")
    return label


class AboutPage(QWidget):
    """«Acerca de»: lo que hay que saber antes de confiar en la app."""

    def __init__(self, window) -> None:
        super().__init__()
        self.window = window

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        inner = QWidget()
        box = QVBoxLayout(inner)
        box.setContentsMargins(4, 4, 16, 16)
        box.setSpacing(6)

        # --- qué es -------------------------------------------------------
        cabecera = QLabel(tr("CineKey {v0} · Gestor de KDM para cines").format(v0=VERSION))
        cabecera.setStyleSheet(
            "font-weight: 700; font-size: 17pt; color: #1f2328;")
        cabecera.setWordWrap(True)
        box.addWidget(cabecera)
        box.addWidget(_parrafo(tr(
            "Lee los correos que traen las claves (KDM), sabe a qué sala va cada "
            "una por su certificado X.509 y la entrega al equipo. Sin nube, sin "
            "cuota y sin límite de salas. No sustituye al TMS ni gestiona el "
            "contenido: solo las claves.")))

        # --- marcas -------------------------------------------------------
        box.addWidget(_seccion(tr("Qué marcas funcionan, y por qué vía")))
        box.addWidget(_parrafo(tr(
            "<b>Dolby (CAT745)</b> — directo al equipo (SOAP <i>sendLicense</i>) "
            "con confirmación leyendo el equipo. <b>Probado en sala real.</b><br>"
            "<b>GDC (SR-1000)</b> — directo por su protocolo (49153) con un FTP "
            "intermedio y confirmación. <b>Probado en sala real.</b><br>"
            "<b>Barco, Qube, Sony, Christie</b> — configurados y documentados "
            "según sus manuales, pero <b>sin probar en equipo real</b>. Si tienes "
            "uno, el botón «Informar de un equipo que no funciona…» de la ficha "
            "de la sala permite añadirlo.")))

        # --- correo -------------------------------------------------------
        box.addWidget(_seccion(tr("El correo: sin miedo")))
        box.addWidget(_parrafo(tr(
            "CineKey <b>no necesita tu contraseña personal</b> ni la cuenta que "
            "usas para todo. La forma más segura: el distribuidor sigue mandando "
            "las KDM a tu correo de siempre, y ese correo tiene una <b>regla que "
            "reenvía a una cuenta aparte</b> lo que lleve la palabra KDM o un "
            "adjunto .xml. CineKey entra solo en esa cuenta nueva.<br><br>"
            "Con OAuth2 no se guarda ninguna contraseña: se pide permiso al "
            "servidor y se puede revocar cuando quieras. Y también se puede usar "
            "<b>sin correo</b>, con «Importar manualmente».")))
        box.addWidget(_parrafo(tr(
            "<b>Lo que CineKey NO hace con tu correo:</b> no borra ni mueve nada, "
            "no marca los correos como leídos, no lee más de lo necesario para "
            "buscar KDM y no manda tu correo ni tu contraseña a ningún sitio. No "
            "hay servidor intermedio: todo pasa entre este PC y tu servidor de "
            "correo.")))

        # --- antivirus ----------------------------------------------------
        box.addWidget(_seccion(tr("¿Y el antivirus?")))
        box.addWidget(_parrafo(tr(
            "CineKey es Python empaquetado con PyInstaller, y algunos antivirus "
            "dan <b>falsos positivos</b> con ese formato. Se puede comprobar la "
            "suma SHA-256 del fichero, que se publica junto a la descarga.<br>"
            "No se instala nada, no se registra nada, no se abre ningún puerto y "
            "no queda nada corriendo al cerrar la ventana. Solo se conecta a tu "
            "servidor de correo y a los equipos de tu red de sala: sin telemetría "
            "y sin servidor del autor.")))

        # --- datos --------------------------------------------------------
        box.addWidget(_seccion(tr("Dónde están los datos")))
        box.addWidget(_parrafo(tr(
            "En <b>%APPDATA%\\CineKey\\data</b>, no junto al .exe. Copiar o "
            "comprimir la carpeta del programa no se lleva la base del cine. "
            "Para una copia de seguridad: cerrar CineKey y copiar esa carpeta "
            "entera.")))

        # --- licencia y autoría -------------------------------------------
        box.addWidget(_seccion(tr("Licencia y autoría")))
        box.addWidget(_parrafo(tr(
            "<b>GPL-3.0</b>: software libre; se puede usar, copiar y modificar, "
            "y cualquier versión derivada debe seguir siendo GPL-3.0 y mantener "
            "la autoría. No se permite distribuirlo cerrado ni en versión "
            "comercial propietaria.<br><br>"
            "Autor: <b>CineKey authors</b>. <b>Sin ánimo de lucro</b>: no "
            "se cobra licencia, no hay versión «premium» y no se recogen datos "
            "de nadie. La idea es que un cine que no puede pagar esta "
            "herramienta la tenga igual.")))

        box.addWidget(_seccion(tr("Si te sirve y quieres que siga creciendo")))
        box.addWidget(_parrafo(tr(
            "El desarrollo se hace en tiempo libre. Lo que más ayuda, y es "
            "gratis: <b>contar qué falla</b> (un informe de diagnóstico de un "
            "equipo que no responde permite añadir una marca nueva) y "
            "<b>probar en tu cine</b> si tienes Barco, Qube, Sony o Christie. "
            "Lo que <b>no</b> va a pasar: que CineKey se vuelva de pago, que se "
            "cierre el código o que lo que ya existe pase a una versión de pago.")))

        box.addWidget(_seccion(tr("Créditos")))
        box.addWidget(_parrafo(tr(
            "Gracias a <b>Cinema Catcher</b>, que publicó su trabajo antes y "
            "ahorró semanas: su forma de recorrer el flujo completo es la que "
            "sigue CineKey.")))

        # --- botones ------------------------------------------------------
        botones = QHBoxLayout()
        self.btn_web = QPushButton(tr("Abrir la página del proyecto"))
        self.btn_web.setToolTip(tr("Repositorio, descargas y cómo informar de "
                                   "un fallo"))
        self.btn_web.clicked.connect(lambda: self._abrir(WEB))
        self.btn_issues = QPushButton(tr("Informar de un problema"))
        self.btn_issues.setToolTip(tr(
            "Abre las incidencias del repositorio en GitHub"))
        self.btn_issues.clicked.connect(lambda: self._abrir(f"{WEB}/issues"))
        botones.addWidget(self.btn_web)
        botones.addWidget(self.btn_issues)
        botones.addStretch(1)
        box.addLayout(botones)

        box.addStretch(1)
        area.setWidget(inner)
        outer.addWidget(area)

    def _abrir(self, url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))
