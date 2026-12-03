"""Prueba: importación manual de KDM (ZIP o carpeta) — plan B del correo."""

from __future__ import annotations

import shutil
import tempfile
import zipfile
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.config import Settings
from app.core import manual_import as mi
from app.db import Database

HERE = Path(__file__).resolve().parent
INBOX = HERE / "data" / "inbox"


def main() -> int:
    problems: list[str] = []
    samples = sorted(INBOX.rglob("*.xml"))[:4]
    if len(samples) < 3:
        print("NO_SAMPLES: hacen falta XML de data/inbox para la prueba")
        return 2

    tmp = Path(tempfile.mkdtemp(prefix="cinekey_manual_"))
    try:
        # --- 1. un ZIP con 3 KDM reales -----------------------------------
        zpath = tmp / "lotes.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            for i, xml in enumerate(samples[:3]):
                zf.write(xml, f"kdm_{i}.xml")

        pending, read, errors = mi.collect([zpath])
        print(f"ZIP: leídos={read} xml={len(pending)} errores={errors}")
        if read != 1 or len(pending) != 3 or errors:
            problems.append(f"collect(zip): read={read} n={len(pending)} {errors}")

        # --- 2. una carpeta con 2 KDM (y un fichero ajeno) -----------------
        folder = tmp / "carpeta"
        folder.mkdir()
        shutil.copy(samples[3], folder / "a.xml")
        (folder / "nota.txt").write_text("no soy un KDM", encoding="utf-8")

        pending, read, errors = mi.collect([folder])
        print(f"carpeta: leídos={read} xml={len(pending)} errores={errors}")
        if len(pending) != 1:
            problems.append(f"collect(carpeta): {len(pending)} XML (esperaba 1)")
        if not any("no admitida" in e for e in errors):
            problems.append("collect(carpeta): no avisó del .txt ajeno")

        # --- 3. ruta inexistente -------------------------------------------
        _, _, errors = mi.collect([tmp / "no_existe.zip"])
        if not any("no existe" in e for e in errors):
            problems.append("collect: no avisó de la ruta inexistente")

        # --- 4. ingesta real sobre una BD temporal --------------------------
        db = Database(tmp / "t.db")
        db.init_schema()
        result = mi.import_paths(db, [zpath])
        s = result.stats
        print(f"ingesta: total={s.total} nuevos={s.stored} dup={s.duplicated} "
              f"caducos={s.expired} casados={s.matched} sin_sala={s.unmatched} "
              f"rechaz={s.rejected}")
        if s.total != 3:
            problems.append(f"ingesta: total={s.total} (esperaba 3)")
        if s.stored + s.duplicated + s.expired + s.rejected != s.total:
            problems.append("ingesta: los contadores no cuadran con el total")

        # 2ª pasada con el mismo ZIP: no debe repetir
        again = mi.import_paths(db, [zpath])
        if again.stats.stored:
            problems.append(f"2ª pasada repitió {again.stats.stored} KDM")

        n = db.scalar("SELECT COUNT(*) FROM kdms")
        print(f"KDM en la BD: {n}")
        if n != s.stored:
            problems.append(f"en la BD hay {n} y se guardaron {s.stored}")

        # --- 5. el botón está en la página de Fuentes ----------------------
        app = QApplication([])
        from app.ui.main_window import MainWindow
        from app.ui.theme import apply_theme

        apply_theme(app)
        win = MainWindow(db=db, settings=Settings(tmp / "s.json"))
        win.goto("sources")
        app.processEvents()
        page = win.pages["sources"]
        if not hasattr(page, "btn_import"):
            problems.append("la página de Fuentes no tiene el botón de importar")
        else:
            page._set_busy(True)
            if page.btn_import.isEnabled():
                problems.append("el botón sigue activo durante un escaneo")
            page._set_busy(False)
            if not page.btn_import.isEnabled():
                problems.append("el botón no se reactiva al terminar")
            tip = page.btn_import.toolTip().lower()
            if "zip" not in tip or "correo" not in tip:
                problems.append(f"tooltip poco claro: {tip!r}")
        win.close()
        db.close()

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
