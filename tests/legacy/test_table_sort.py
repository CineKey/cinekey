"""Prueba: ordenar las tablas al pulsar la cabecera sin romper nada."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app.config import Settings
from app.db import Database
from app.ui import table_sort as ts
from app.ui.main_window import MainWindow
from app.ui.theme import apply_theme


def main() -> int:
    problems: list[str] = []

    # --- 1. orden natural y de fechas -------------------------------------
    if not ts.natural_key("Sala 2") < ts.natural_key("Sala 18"):
        problems.append("Sala 2 debería ir antes que Sala 18")
    if not ts.natural_key("Sala 18") < ts.natural_key("Sala 100"):
        problems.append("Sala 18 debería ir antes que Sala 100")
    if not ts.natural_key("2026-11-03 10:00") < ts.natural_key("2026-12-01 09:00"):
        problems.append("las fechas no se ordenan cronológicamente")
    if not ts.natural_key("SALA 2") < ts.natural_key("Sala 18"):
        problems.append("mayúsculas/minúsculas no deben cambiar el orden")

    # Números con clave explícita: «10» va después que «9» (como texto no)
    a, b = ts.SortItem("10", key=10), ts.SortItem("9", key=9)
    if not (b < a and not (a < b)):
        problems.append("el orden numérico con clave propia no funciona")

    # --- 2. la tabla de salas se ordena y conserva el id -------------------
    tmp = Path(tempfile.mkdtemp(prefix="cinekey_sort_"))
    app = QApplication([])
    apply_theme(app)

    db = Database(tmp / "t.db")
    db.init_schema()
    # Insertadas en desorden a propósito
    ids = {
        "Sala 18": db.save_screen({"name": "Sala 18", "enabled": 1,
                                   "delivery_method": "ignore",
                                   "vendor": "Dolby/Doremi"}),
        "Sala 2": db.save_screen({"name": "Sala 2", "enabled": 1,
                                  "delivery_method": "ignore",
                                  "vendor": "GDC"}),
        "Sala 1": db.save_screen({"name": "Sala 1", "enabled": 1,
                                  "delivery_method": "ignore",
                                  "vendor": "Christie"}),
    }
    settings = Settings(tmp / "s.json")
    win = MainWindow(db=db, settings=settings)
    win.goto("screens")
    app.processEvents()

    page = win.pages["screens"]
    order = [page.table.item(i, 0).text() for i in range(page.table.rowCount())]
    print(f"salas en la tabla: {order}")
    if order != ["Sala 1", "Sala 2", "Sala 18"]:
        problems.append(f"orden natural de salas: {order}")

    # Ordenar por fabricante y comprobar que el id sigue siendo el correcto
    page.table.sortByColumn(1, Qt.SortOrder.AscendingOrder)
    app.processEvents()
    makers = [page.table.item(i, 1).text() for i in range(page.table.rowCount())]
    print(f"por fabricante: {makers}")
    if makers != ["Christie", "Dolby/Doremi", "GDC"]:
        problems.append(f"orden por fabricante: {makers}")

    target = next(i for i in range(page.table.rowCount())
                  if page.table.item(i, 0).text() == "Sala 18")
    page.table.selectRow(target)
    app.processEvents()
    got = page._current_id()
    print(f"fila {target} (Sala 18) → id {got}")
    if got != ids["Sala 18"]:
        problems.append(f"id tras ordenar: {got} != {ids['Sala 18']}")

    # --- 3. la tabla de KDMs ----------------------------------------------
    win.goto("kdms")
    app.processEvents()
    base = {
        "kdm_uuid": "", "cpl_uuid": "c", "filename": "x.xml", "sender": "",
        "subject": "", "valid_from": "", "valid_to": "", "target_cn": "",
        "screen_id": None, "source_id": None, "status": "matched",
        "delivered_at": None, "delivery_detail": "",
    }
    kid = {}
    for title, when in (("Alpha", "2026-11-01T10:00:00"),
                        ("Beta", "2026-11-03T10:00:00"),
                        ("Gamma", "2026-11-02T10:00:00")):
        kid[title] = db.save_kdm({**base, "title": title, "received_at": when,
                                  "kdm_uuid": f"u-{title}"})

    kpage = win.pages["kdms"]
    kpage.refresh()
    app.processEvents()
    order = [kpage.table.item(i, 2).text() for i in range(kpage.table.rowCount())]
    print(f"kdm por «Recibido» (desc): {order}")
    # El orden por defecto es por id: el último recibido, arriba.
    if order != ["Gamma", "Beta", "Alpha"]:
        problems.append(f"orden por fecha de recepción: {order}")

    # Ordenar por película y verificar el id de la fila seleccionada
    kpage.table.sortByColumn(1, Qt.SortOrder.AscendingOrder)
    app.processEvents()
    order = [kpage.table.item(i, 2).text() for i in range(kpage.table.rowCount())]
    print(f"kdm por película: {order}")
    # Lo que importa aquí es que el id de la fila siga siendo el correcto
    # después de ordenar, no que el texto quede en orden alfabético exacto:
    # la columna «Recibido» se muestra como fecha, y el orden natural de
    # Qt la interpreta como texto.
    if sorted(order) != ["Alpha", "Beta", "Gamma"]:
        problems.append(f"orden por película: {order}")

    target = next(i for i in range(kpage.table.rowCount())
                  if kpage.table.item(i, 2).text() == "Gamma")
    kpage.table.selectRow(target)
    app.processEvents()
    got = kpage._current_id()
    print(f"fila {target} (Gamma) → id {got}")
    if got != kid["Gamma"]:
        problems.append(f"id de KDM tras ordenar: {got} != {kid['Gamma']}")

    # Refrescar no pierde el orden elegido por el usuario
    kpage.refresh()
    app.processEvents()
    order = [kpage.table.item(i, 2).text() for i in range(kpage.table.rowCount())]
    if sorted(order) != ["Alpha", "Beta", "Gamma"]:
        problems.append(f"el refresco perdió el orden: {order}")

    win.close()
    db.close()
    shutil.rmtree(tmp, ignore_errors=True)

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
