"""Prueba: un solo campo de sala en la ficha y «Duplicar sala»."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QDialog

from app.config import Settings
from app.db import Database
from app.ui.main_window import MainWindow
from app.ui.page_screens import ScreenDialog
from app.ui.theme import apply_theme


def main() -> int:
    problems: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="cinekey_dup_"))
    app = QApplication([])
    apply_theme(app)

    db = Database(tmp / "t.db")
    db.init_schema()
    sid = db.save_screen({
        "name": "Sala 3", "auditorium": "3", "vendor": "Dolby/Doremi",
        "model": "cat745", "ip": "192.168.1.31", "serial": "H0000000",
        "cert_cn": "SM ...Dolby-CAT745-0000XXXX", "delivery_method": "ftp",
        "ftp_host": "tms.local", "ftp_path": "/kdm", "enabled": 1,
    })

    # --- 1. un solo campo: el número basta --------------------------------
    dlg = ScreenDialog(None, dict(db.get_screen(sid)))
    if hasattr(dlg, "auditorium"):
        problems.append("sigue habiendo un campo «auditorium» aparte")

    dlg.name.setText("3")
    v = dlg.values()
    print(f"escribe «3»     → name={v['name']!r} auditorium={v['auditorium']!r}")
    if v["name"] != "Sala 3" or v["auditorium"] != "3":
        problems.append(f"con «3»: {v['name']!r} / {v['auditorium']!r}")

    dlg.name.setText("Sala 3")
    v = dlg.values()
    print(f"escribe «Sala 3» → name={v['name']!r} auditorium={v['auditorium']!r}")
    if v["name"] != "Sala 3" or v["auditorium"] != "3":
        problems.append(f"con «Sala 3»: {v['name']!r} / {v['auditorium']!r}")

    dlg.name.setText("SALA 2")
    v = dlg.values()
    if v["name"] != "SALA 2" or v["auditorium"] != "2":
        problems.append(f"con «SALA 2»: {v['name']!r} / {v['auditorium']!r}")

    dlg.name.setText("Techo")
    v = dlg.values()
    if v["name"] != "Techo" or v["auditorium"] != "Techo":
        problems.append(f"con «Techo»: {v['name']!r} / {v['auditorium']!r}")
    dlg.close()

    # --- 2. duplicar sala --------------------------------------------------
    win = MainWindow(db=db, settings=Settings(tmp / "s.json"))
    win.goto("screens")
    app.processEvents()
    page = win.pages["screens"]

    before = db.scalar("SELECT COUNT(*) FROM screens")
    captured: dict = {}
    original_exec = ScreenDialog.exec

    def fake_exec(self):
        captured["dlg"] = self
        self.name.setText("9")
        return QDialog.DialogCode.Accepted

    ScreenDialog.exec = fake_exec
    try:
        page.duplicate_screen(sid)
    finally:
        ScreenDialog.exec = original_exec
    app.processEvents()

    after = db.scalar("SELECT COUNT(*) FROM screens")
    print(f"salas: {before} → {after}")
    if after != before + 1:
        problems.append(f"no creó la sala duplicada ({before} → {after})")

    new_row = db.one("SELECT * FROM screens WHERE name = 'Sala 9'")
    if new_row is None:
        problems.append("la duplicada no se guardó como «Sala 9»")
    else:
        checks = {
            "auditorium": "9",
            "vendor": "Dolby/Doremi",
            "model": "cat745",
            "delivery_method": "ftp",
            "ftp_host": "tms.local",
            "ip": "",
            "serial": "",
            "cert_cn": "",
            "cert_pem": "",
        }
        for field, expected in checks.items():
            got = str(new_row[field] or "")
            print(f"  {field}={got!r}")
            if got != expected:
                problems.append(
                    f"duplicada.{field}={got!r} (esperaba {expected!r})"
                )

    # El diálogo de la duplicada debe haber arrancado con el nombre vacío
    # (para que el operador escriba el de la sala nueva) y sin IP/serie/cert.
    if "dlg" in captured and captured["dlg"].serial.text():
        problems.append("el diálogo de duplicado arrancó con serie rellenada")

    # --- 3. el menú contextual no revienta sin fila ------------------------
    try:
        page._table_menu(QPoint(-1, -1))
    except Exception as exc:  # noqa: BLE001
        problems.append(f"_table_menu con posición vacía: {exc}")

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
