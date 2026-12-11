# CineKey - gestión de KDM para cines digitales.
#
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
"""CineKey - punto de entrada."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

from app.config import (
    DATA_DIR,
    Settings,
    adopt_legacy_files,
    migrate_legacy_data,
)
from app.db import Database
from app.i18n import apply as apply_language
from app.ui.theme import apply_theme, app_icon


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("CineKey")
    app.setOrganizationName("CineKey")
    # Sin `setApplicationDisplayName`: en Windows algunas versiones de Qt lo
    # añaden a la barra de título («… - CineKey») y el nombre salía dos veces.
    app.setWindowIcon(app_icon())

    # Una sola instancia: dos CineKey escribiendo la misma base SQLite es lo
    # que provoca bloqueos y datos a medias. El candado vive en `data/` y se
    # libera solo al cerrar el proceso.
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(DATA_DIR / "cinekey.lock"))
    if not lock.tryLock(100):
        QMessageBox.warning(
            None,
            "CineKey",
            "CineKey ya está abierto. Cierre la otra ventana y vuelva a "
            "intentarlo.\n\nSi está seguro de que no hay ninguna abierta, "
            f"borre este fichero y arranque de nuevo:\n"
            f"{DATA_DIR / 'cinekey.lock'}",
        )
        return 1
    # La referencia tiene que seguir viva durante toda la sesión.
    app._instance_lock = lock

    # Versiones <= 0.3 guardaban `data/` junto al .exe; ahora va a %APPDATA%.
    try:
        migrate_legacy_data()
    except Exception as exc:  # no impedir el arranque; se avisa abajo
        migration_error = exc
    else:
        migration_error = None
    if migration_error is not None:
        QMessageBox.critical(
            None,
            "CineKey",
            "No se pudieron copiar los datos de la versión anterior "
            f"(carpeta «data» junto al programa) a:\n{DATA_DIR}\n\n"
            f"{migration_error}\n\nNo se ha borrado nada. Cierra cualquier "
            "otro CineKey abierto y vuelve a intentarlo.",
        )
        return 1

    # La migración copia la base y las carpetas, pero un `inbox/` que ya
    # existía en el destino se quedaba sin sus ficheros: se completan aquí.
    try:
        adopt_legacy_files()
    except Exception:  # noqa: BLE001 - nunca impedir el arranque por esto
        pass

    settings = Settings()
    # Tema: «dark» era el valor por defecto de versiones anteriores pero no
    # se aplicaba nunca. Si el usuario no lo eligió, se queda en claro.
    theme_mode = str(settings.get("theme", "light") or "light")
    if theme_mode == "dark" and not settings.get("theme_choice_made", False):
        theme_mode = "light"
        settings.set("theme", "light")
        try:
            settings.save()
        except OSError:
            pass
    # Idioma antes que nada: los `tr()` de módulo (etiquetas, constantes de
    # pantalla) se evalúan al importar las páginas, así que el traductor
    # tiene que estar ya instalado cuando se importen.
    apply_language(app, settings)

    from app.ui.main_window import MainWindow

    db = Database(settings.db_path)
    db.init_schema()

    apply_theme(app, theme_mode)

    window = MainWindow(db, settings)
    window.show()

    # «Auto» sigue el modo de Windows: si el operador lo cambia con la app
    # abierta, se repinta sin reiniciar.
    if theme_mode == "auto" and hasattr(app.styleHints(), "colorSchemeChanged"):
        app.styleHints().colorSchemeChanged.connect(
            lambda _scheme=None: window.apply_theme_change()
        )

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
