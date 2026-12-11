"""Paso 3: aviso de KDM que caducan en menos de 2 días."""

from __future__ import annotations

import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.config import Settings
from app.db import Database
from app.ui.main_window import MainWindow
from app.ui.theme import apply_theme


def iso(days: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat(
        timespec="seconds"
    )


def main() -> int:
    app = QApplication([])
    apply_theme(app)

    tmp = Path(tempfile.mkdtemp(prefix="asturkdm_banner_"))
    problems: list[str] = []
    try:
        db = Database(tmp / "t.db")
        db.init_schema()
        sid = db.save_screen({"name": "Sala 1", "enabled": 1,
                              "delivery_method": "ignore"})

        base = dict(kdm_uuid="", title="Película Rápida", filename="a.xml",
                    sender="", subject="", received_at="2026-11-09T10:00:00",
                    target_cn="cn", status="matched", delivered_at=None,
                    delivery_detail="", screen_id=sid)

        # 1) Todo en vigor → sin aviso
        db.save_kdm(dict(base, cpl_uuid="c1", valid_from=iso(-1),
                         valid_to=iso(30)))
        # 2) Caduca mañana → aviso
        db.save_kdm(dict(base, cpl_uuid="c2", valid_from=iso(-5),
                         valid_to=iso(0.9)))
        # 3) Caduca en 4 días → amarillo pero SIN aviso
        db.save_kdm(dict(base, cpl_uuid="c3", valid_from=iso(-5),
                         valid_to=iso(4)))

        win = MainWindow(db=db, settings=Settings(tmp / "s.json"))
        win.resize(1360, 800)
        win.show()
        win.goto("kdms")
        app.processEvents()

        page = win.pages["kdms"]
        if not page.banner.isVisible():
            problems.append("el aviso no se mostró con un KDM caducando mañana")
        else:
            text = page.banner.text()
            print(f"aviso: {text.replace(chr(10), ' | ')}")
            if "1 KDM" not in text:
                problems.append(f"conteo incorrecto: {text[:60]!r}")
            if "Película Rápida" not in text and "Sala 1" not in text:
                problems.append(f"no cita la sala: {text[:80]!r}")
            if "renovación" not in text:
                problems.append("no sugiere pedir renovación")

        png = tmp / "banner.png"
        win.grab().save(str(png))
        print(f"png={png}")

        # Quitamos el que caduca pronto → el aviso debe desaparecer
        db.execute(
            "UPDATE kdms SET valid_to = ? WHERE cpl_uuid = 'c2'", (iso(30),)
        )
        db.conn.commit()
        page.refresh()
        app.processEvents()
        if page.banner.isVisible():
            problems.append("el aviso sigue visible sin KDM próximos a caducar")
        else:
            print("aviso oculto al renovar: ok")

        # Filtrado por sala: el aviso solo mira las filas visibles
        db.execute(
            "UPDATE kdms SET valid_to = ?, screen_id = NULL "
            "WHERE cpl_uuid = 'c2'", (iso(0.5),)
        )
        db.conn.commit()
        page.refresh()
        app.processEvents()
        idx = page.filter_screen.findData(f"screen:{sid}")
        page.filter_screen.setCurrentIndex(idx)
        app.processEvents()
        if page.banner.isVisible():
            problems.append("avisa de un KDM que está fuera del filtro")
        else:
            print("no avisa fuera del filtro: ok")
        idx = page.filter_screen.findData("none")
        page.filter_screen.setCurrentIndex(idx)
        app.processEvents()
        if not page.banner.isVisible():
            problems.append("debería avisar al filtrar por «Sin sala»")
        else:
            print("avisa en «Sin sala»: ok")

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
