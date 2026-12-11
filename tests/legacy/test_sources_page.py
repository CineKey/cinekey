"""Comprueba la página Correo/Fuentes en la app real (sin BD de producción).

Captura un PNG de la página para revisarla en el panel de vista previa.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.config import Settings
from app.db import Database
from app.ui.main_window import MainWindow
from app.ui.theme import apply_theme


def main() -> int:
    app = QApplication(sys.argv)
    apply_theme(app)

    tmp = Path(tempfile.mkdtemp(prefix="asturkdm_page_"))
    settings = Settings(tmp / "settings.json")
    # Ojo: Settings.db_path apunta siempre a la BD real; hay que crear la
    # temporal a mano para no ensuciar datos de producción.
    db = Database(tmp / "asturkdm_test.db")
    db.init_schema()
    # Fuente de carpeta + fuente IMAP de ejemplo, para ver ambas en la tabla.
    db.save_source({
        "name": "CINE", "kind": "imap", "imap_host": "imap.ejemplo.com",
        "imap_port": 993, "username": "x@y.z", "enabled": 1,
    })
    db.save_source({
        "name": "TMS local", "kind": "folder",
        "watch_path": r"C:\kdm\entrante", "enabled": 1,
    })

    win = MainWindow(db=db, settings=settings)
    win.resize(1100, 720)
    win.show()

    problems: list[str] = []

    # Ir a la página de fuentes (la navegación real es win.goto("sources")).
    page = win.pages["sources"]
    win.goto("sources")

    app.processEvents()
    app.processEvents()

    rows = page.table.rowCount()
    print(f"filas en la tabla: {rows}")
    if rows != 2:
        problems.append(f"se esperaban 2 filas, hay {rows}")
    for i in range(rows):
        vals = [page.table.item(i, c).text() if page.table.item(i, c) else ""
                for c in range(page.table.columnCount())]
        print(f"  [{i}] {vals}")

    # El botón de añadir existe y el diálogo se abre en modo correcto.
    if not hasattr(page, "dialog_source") and not hasattr(page, "btn_add"):
        problems.append("no hay botón de alta de fuente")

    png = tmp / "fuentes.png"
    win.grab().save(str(png))
    print(f"png={png}")

    # Captura también el diálogo en modo «carpeta vigilada».
    from app.ui.page_sources import SourceDialog
    dlg = SourceDialog(win, {
        "name": "TMS local", "kind": "folder", "watch_path": r"C:\kdm\entrante",
        "imap_host": "", "imap_port": 993, "imap_ssl": 1, "username": "",
        "password": "", "folder": "INBOX", "enabled": 1,
    })
    dlg.show()
    app.processEvents()
    png2 = tmp / "dialogo.png"
    dlg.grab().save(str(png2))
    print(f"png2={png2}")
    dlg.close()

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
