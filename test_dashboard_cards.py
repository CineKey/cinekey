"""Inicio: tarjetas clicables, indicador de revisión y título único."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.config import Settings  # noqa: E402
from app.db import Database  # noqa: E402
from app.ui.main_window import MainWindow, NAV  # noqa: E402
from app.ui.theme import apply_theme  # noqa: E402
from app.ui.widgets import KpiCard  # noqa: E402


def main() -> int:
    app = QApplication([])
    apply_theme(app, "light")
    MainWindow.onboarding_auto = False

    tmp = Path(tempfile.mkdtemp(prefix="cinekey_dash_"))
    problems: list[str] = []
    try:
        db = Database(tmp / "t.db")
        db.init_schema()
        settings = Settings(tmp / "s.json")
        settings.set("imap_auto_fetch_on_start", False)
        settings.set("imap_interval_minutes", 60)
        settings.save()

        win = MainWindow(db=db, settings=settings)
        win.show()
        app.processEvents()
        page = win.pages["dashboard"]

        # Título único (sin el sufijo que añadía el display name).
        title = win.windowTitle()
        if title != "CineKey — Gestor de KDM para cines":
            problems.append(f"título inesperado: {title!r}")
        if title.count("CineKey") != 1:
            problems.append(f"CineKey aparece {title.count('CineKey')} veces")

        # Menú: etiquetas limpias e iconos presentes.
        for key, label, _hint in NAV:
            if any(ch in label for ch in "●✉▤🔑⚙☰ⓘ?"):
                problems.append(f"glifo en el menú: {label!r}")
            if win.nav_buttons[key].icon().isNull():
                problems.append(f"sin icono: {key}")

        # Tarjetas KPI clicables.
        for key in ("kdms_today", "kdms_pending", "kdms_delivered",
                    "kdms_failed", "screens", "sources"):
            if not isinstance(page.cards.get(key), KpiCard):
                problems.append(f"tarjeta {key} no es KpiCard")

        def current() -> str:
            return list(win.pages.keys())[win.stack.currentIndex()]

        page._open_card("failed")
        app.processEvents()
        if current() != "kdms":
            problems.append("«Con error» no llevó a KDMs")
        kdms = win.pages["kdms"]
        if kdms.filter_status.currentData() != "failed":
            problems.append("«Con error» no aplicó el filtro failed")

        page._open_card("pending")
        app.processEvents()
        if kdms.filter_status.currentData() != "pending":
            problems.append("«Pendientes» no aplicó el filtro pending")

        page._open_card("screens")
        app.processEvents()
        if current() != "screens":
            problems.append("«Salas activas» no llevó a Salas")

        page._open_card("sources")
        app.processEvents()
        if current() != "sources":
            problems.append("«Fuentes» no llevó a Fuentes")

        # Indicador de revisión en la cabecera de Inicio.
        win.goto("dashboard")
        app.processEvents()
        if not win.review_status.isVisible():
            problems.append("el indicador de revisión no se ve en Inicio")
        if "Activa" not in win.review_status.text():
            problems.append(f"indicador inesperado: {win.review_status.text()!r}")
        win.goto("kdms")
        app.processEvents()
        if win.review_status.isVisible():
            problems.append("el indicador sigue visible fuera de Inicio")

        # Controles del panel de eventos.
        if page.only_errors is None or page.btn_copy is None:
            problems.append("faltan los controles de eventos")

        # La tarjeta «Pendientes» cuenta new + matched.
        counts = db.counts()
        if "kdms_pending" not in counts:
            problems.append("counts() no expone kdms_pending")

        if problems:
            for problem in problems:
                print(f"FALLO: {problem}")
            return 1
        print("RESULTADO: OK")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
