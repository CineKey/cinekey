"""Prueba del diálogo de descubrimiento (sin red: datos simulados).

Incluye el filtro «solo equipos de sala»: por defecto solo aparecen los
reproductores (los que sirven para KDM); PCs y demás quedan ocultos.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app.config import Settings
from app.core.discovery import Device, DiscoveryResult
from app.db import Database
from app.ui.main_window import MainWindow
from app.ui.page_screens import default_method
from app.ui.theme import apply_theme


def main() -> int:
    app = QApplication([])
    apply_theme(app)

    tmp = Path(tempfile.mkdtemp(prefix="asturkdm_discover_"))
    problems: list[str] = []
    try:
        # --- ¿es equipo de sala? ------------------------------------------
        if not Device(ip="1.2.3.4", vendor="GDC").is_player:
            problems.append("GDC debería ser equipo de sala")
        if not Device(ip="1.2.3.4", product="CAT745").is_player:
            problems.append("un aparato con producto debería ser de sala")
        if Device(ip="1.2.3.4").is_player:
            problems.append("un aparato sin vendor ni producto NO es de sala")

        db = Database(tmp / "t.db")
        db.init_schema()
        # Sala ya existente: la IP .21 no debe volver a crearse.
        db.save_screen({
            "name": "Sala 1", "auditorium": "1", "vendor": "Dolby/Doremi",
            "ip": "10.0.0.21", "delivery_method": "ignore", "enabled": 1,
        })

        win = MainWindow(db=db, settings=Settings(tmp / "s.json"))
        win.show()
        win.goto("screens")
        app.processEvents()

        from app.ui.page_screens import DiscoverDialog

        dlg = DiscoverDialog(win.pages["screens"], settings=win.settings)
        dlg.show()
        app.processEvents()

        # --- datos simulados (lo que devolvería un escaneo real) ----------
        devices = [
            Device(ip="10.0.0.21", alive=True, vendor="Dolby/Doremi",
                   ports=[21, 22, 80, 5432],
                   fingerprint="PostgreSQL embebido (DSS / CAT745 / IMS)"),
            Device(ip="10.0.0.31", alive=True, vendor="Dolby/Doremi",
                   product="CAT745", ports=[21, 22, 80, 5432]),
            Device(ip="192.168.1.11", alive=True, vendor="GDC",
                   product="SR-1000", software="1.2.3",
                   ports=[21, 22, 80, 2049, 8080]),
            Device(ip="10.0.0.99", alive=True),   # sin identificar
        ]
        result = DiscoveryResult(
            targets=31, alive=4, identified=3, devices=devices,
        )
        dlg._fill(result)
        app.processEvents()

        # --- filtro activo por defecto: solo los 3 de sala ---------------
        if not dlg.chk_only_players.isChecked():
            problems.append("el filtro «solo equipos de sala» debe estar activo")
        if dlg.table.rowCount() != 3:
            problems.append(f"filas con filtro: {dlg.table.rowCount()} (3)")
        text = dlg.chk_only_players.text()
        print(f"filtro: {text}")
        if "3 de 4" not in text:
            problems.append(f"texto del filtro: «{text}» («3 de 4»)")

        # La IP .21 ya existe → su sala sigue numerada, pero se omitirá al crear
        numbers = [dlg.table.item(i, 1).text() for i in range(3)]
        print(f"salas propuestas: {numbers}")
        if numbers != ["2", "3", "4"]:
            problems.append(f"numeración: {numbers} (2,3,4)")

        # Los de sala, marcados por defecto
        unchecked = [
            i for i in range(3)
            if dlg.table.item(i, 0).checkState() != Qt.CheckState.Checked
        ]
        if unchecked:
            problems.append(f"filas de sala sin marcar: {unchecked}")

        # --- se desactiva el filtro: aparece el equipo desconocido --------
        dlg.chk_only_players.setChecked(False)
        app.processEvents()
        if dlg.table.rowCount() != 4:
            problems.append(f"filas sin filtro: {dlg.table.rowCount()} (4)")

        # El desconocido (fila 3) está sin marcar y en gris: no es de sala
        unknown_check = dlg.table.item(3, 0)
        if unknown_check.checkState() == Qt.CheckState.Checked:
            problems.append("el equipo desconocido no debe venir marcado")
        if dlg.table.item(3, 3).text() != "—":
            problems.append(
                f"fabricante desconocado: {dlg.table.item(3, 3).text()}")
        color = dlg.table.item(3, 3).foreground().color().name()
        if color != "#57606a":
            problems.append(f"color del equipo que no es de sala: {color}")
        if dlg.table.item(3, 1).text() != "5":
            problems.append(
                f"numeración del oculto: {dlg.table.item(3, 1).text()} (5)")

        # --- marcarlo a mano → mismas creaciones de antes -----------------
        unknown_check.setCheckState(Qt.CheckState.Checked)
        rows = dlg.screens_to_create()
        print(f"se crearían {len(rows)} salas:")
        for r in rows:
            print(f"   {r['name']:10s} ip={r['ip']:16s} "
                  f"{r['vendor']:12s} {r['model'] or '—':10s} "
                  f"serie={r['serial'] or '—'}")

        if len(rows) != 3:
            problems.append(f"se crearían {len(rows)} salas (3: la .21 ya existe)")
        if any(r["ip"] == "10.0.0.21" for r in rows):
            problems.append("debería omitir la IP ya existente")
        if not any(r["ip"] == "192.168.1.11" and r["model"] == "SR-1000"
                   for r in rows):
            problems.append("falta la sala GDC con su modelo")
        wrong = [f"{r['vendor']}→{r['delivery_method']}" for r in rows
                 if r["delivery_method"] != default_method(r["vendor"])]
        if wrong:
            problems.append(
                "las salas nuevas deben empezar con el método de su marca: "
                + ", ".join(wrong))

        # El GDC no está identificado como Dolby
        gdc = next((r for r in rows if r["ip"] == "192.168.1.11"), None)
        if gdc and gdc["vendor"] != "GDC":
            problems.append(f"vendor del GDC: {gdc['vendor']}")
        unknown = next((r for r in rows if r["ip"] == "10.0.0.99"), None)
        if unknown and unknown["vendor"] != "Otro":
            problems.append(f"vendor sin identificar: {unknown['vendor']}")

        # --- se desmarca una fila ----------------------------------------
        dlg.table.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
        rows2 = dlg.screens_to_create()
        if len(rows2) != 2:
            problems.append(f"desmarcando una fila quedan {len(rows2)} (2)")

        # --- las marcas sobreviven a cambiar el filtro --------------------
        dlg.chk_only_players.setChecked(True)
        app.processEvents()
        if dlg.table.item(1, 0).checkState() == Qt.CheckState.Checked:
            problems.append("al volver al filtro, la fila desmarcada siguió marcada")
        if dlg.table.rowCount() != 3:
            problems.append("al volver al filtro deberían verse 3 filas")
        dlg.chk_only_players.setChecked(False)
        app.processEvents()
        rows3 = dlg.screens_to_create()
        if len(rows3) != 2:
            problems.append(
                f"tras ida y vuelta del filtro quedan {len(rows3)} (2)")

        # --- el botón Aceptar solo se activa con algo marcado -------------
        if not dlg.ok_button.isEnabled():
            problems.append("con filas marcadas el botón debe estar activo")
        for i in range(dlg.table.rowCount()):
            dlg.table.item(i, 0).setCheckState(Qt.CheckState.Unchecked)
        if dlg.ok_button.isEnabled():
            problems.append("sin nada marcado el botón debe estar inactivo")
        dlg.table.item(0, 0).setCheckState(Qt.CheckState.Checked)
        if not dlg.ok_button.isEnabled():
            problems.append("al marcar otra vez el botón debe reactivarse")

        # --- guardado real en la base --------------------------------------
        for data in rows2:
            db.save_screen(data)
        created = db.list_screens()
        if len(created) != 3:
            problems.append(f"en la base hay {len(created)} salas (3)")
        names = sorted(str(r["name"]) for r in created)
        print(f"salas en la base: {names}")

        win.close()
        dlg.close()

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
