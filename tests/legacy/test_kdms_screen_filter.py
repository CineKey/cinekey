"""Paso 1: desplegable de salas en la pestaña KDMs."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.config import Settings
from app.db import Database
from app.ui.main_window import MainWindow
from app.ui.theme import apply_theme


def main() -> int:
    app = QApplication([])
    apply_theme(app)

    tmp = Path(tempfile.mkdtemp(prefix="asturkdm_kdms_"))
    try:
        db = Database(tmp / "t.db")
        db.init_schema()
        s1 = db.save_screen({"name": "Sala 1", "enabled": 1,
                             "delivery_method": "ignore"})
        s2 = db.save_screen({"name": "Sala 2", "enabled": 1,
                             "delivery_method": "ignore"})

        base = {
            "kdm_uuid": "", "cpl_uuid": "c1", "title": "Película X",
            "filename": "x.xml", "sender": "", "subject": "",
            "received_at": "2026-11-09T10:00:00", "valid_from": "",
            "valid_to": "", "target_cn": "cn", "status": "new",
            "delivered_at": None, "delivery_detail": "",
        }
        for i, sid in enumerate([s1, s1, s2, None]):
            row = dict(base, cpl_uuid=f"cpl{i}", screen_id=sid)
            db.save_kdm(row)

        settings = Settings(tmp / "settings.json")
        win = MainWindow(db=db, settings=settings)
        win.resize(1200, 760)
        win.show()
        win.goto("kdms")
        app.processEvents()

        page = win.pages["kdms"]
        combo = page.filter_screen
        items = [(combo.itemText(i), combo.itemData(i))
                 for i in range(combo.count())]
        print("desplegable:")
        for text, data in items:
            print(f"  {text!r} -> {data}")

        problems: list[str] = []
        if combo.count() != 4:  # todas + 2 salas + sin sala
            problems.append(f"entradas = {combo.count()} (se esperaban 4)")
        labels = [t for t, _ in items]
        if not any("Sala 1" in t for t in labels):
            problems.append("falta Sala 1")
        if not any("Sin sala" in t for t in labels):
            problems.append("falta «Sin sala»")

        # Filtrado: Todas
        combo.setCurrentIndex(0)
        app.processEvents()
        if page.table.rowCount() != 4:
            problems.append(f"todas: {page.table.rowCount()} filas (4)")

        # Filtrado: Sala 1 (2 KDM)
        idx = combo.findData(f"screen:{s1}")
        combo.setCurrentIndex(idx)
        app.processEvents()
        n = page.table.rowCount()
        print(f"Sala 1 -> {n} filas")
        if n != 2:
            problems.append(f"Sala 1: {n} filas (2)")

        # Filtrado: sin sala (1 KDM)
        idx = combo.findData("none")
        combo.setCurrentIndex(idx)
        app.processEvents()
        n = page.table.rowCount()
        print(f"Sin sala -> {n} filas")
        if n != 1:
            problems.append(f"sin sala: {n} filas (1)")

        png = tmp / "kdms.png"
        win.grab().save(str(png))
        print(f"png={png}")

        if problems:
            for p in problems:
                print(f"FALLO: {p}")
            return 1
        print("RESULTADO: OK")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
