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
"""Multiidioma (ES/EN) con Qt Linguist.

El español es el **idioma fuente**: las cadenas del código son español y
`tr()` devuelve esa cadena si no hay traducción. El inglés vive en
`i18n/cinekey_en.qm`, que se genera con `lupdate` + `lrelease` (ver
`traducir.py`).

Así quien solo hable español ve todo en español pase lo que pase, y el
idioma se cambia en Ajustes.

Uso::

    from app.i18n import tr
    saludo = tr("Hola")          # «Hola» en ES, «Hello» en EN
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLocale, QTranslator
from PySide6.QtWidgets import QApplication

#: Idiomas disponibles (el fuente, español, no necesita `.qm`).
LANGS: dict[str, str] = {"es": "Español", "en": "English"}

#: Idioma elegido por el usuario; `None` hasta el primer `apply()`.
_current = "es"
_translator: QTranslator | None = None


def tr(text: str) -> str:
    """Traduce `text` al idioma activo (vacío = se queda el original).

    Ojo: `lupdate` extrae estas cadenas con **contexto vacío**, así que la
    búsqueda en runtime también tiene que ser con contexto vacío (por eso
    `translate("")` y no `translate("CineKey", …)`).
    """
    return QCoreApplication.translate("", text)


def _qm_dir() -> Path:
    """Carpeta con los `.qm` (desarrollo o `.exe` congelado)."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "i18n"   # noqa: SLF001 - ruta de PyInstaller
    return Path(__file__).resolve().parent.parent / "i18n"


def detect() -> str:
    """Idioma del sistema: inglés → `en`, cualquier otro → `es`."""
    lang = QLocale.system().language()
    return "en" if lang == QLocale.Language.English else "es"


def resolve(settings) -> str:
    """Idioma a usar: el guardado en Ajustes, o el del sistema si es «auto»."""
    raw = str(settings.get("language", "auto") or "auto")
    if raw == "auto":
        return detect()
    return raw if raw in LANGS else "es"


def apply(app: QApplication, settings) -> str:
    """Instala (o quita) el traductor según los ajustes. Devuelve el idioma.

    Se llama una sola vez al arrancar, antes de crear la ventana: los widgets
    se construyen ya traducidos.
    """
    global _current, _translator  # noqa: PLW0603 - estado del módulo

    if _translator is not None:
        app.removeTranslator(_translator)
        _translator = None

    _current = resolve(settings)
    if _current != "es":                       # español = fuente, sin .qm
        translator = QTranslator()
        if translator.load(f"cinekey_{_current}", str(_qm_dir())):
            app.installTranslator(translator)
            _translator = translator
    return _current


def current() -> str:
    """Idioma activo ahora mismo (`es` si nadie llamó a `apply()`)."""
    return _current


def restart_args() -> list[str]:
    """Argumentos para relanzar el proceso con el nuevo idioma.

    - `.exe` congelado: `[CineKey.exe, …argumentos]`
    - desarrollo: `[python, main.py, …argumentos]`
    """
    if getattr(sys, "frozen", False):
        return [sys.executable, *sys.argv[1:]]
    return [sys.executable, *sys.argv]
