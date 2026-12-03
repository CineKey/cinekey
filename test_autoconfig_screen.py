"""Prueba del autoconfigurado al crear salas desde el escaneo (paso 4).

Comprueba que `_autoconfig_screens`:
  · pide el certificado a cada sala en segundo plano,
  · guarda el CN en la base,
  · clasifica en descargado / propuesto / sin CN,
  · no se cuelga ni lanza excepciones con una sala sin datos.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from app.config import Settings
from app.core import cert_sources as cs
from app.db import Database
from app.ui.main_window import MainWindow
from app.ui.theme import apply_theme


def wait_workers(widget, app, timeout_s: float = 60.0) -> None:
    """Espera a que terminen los hilos lanzados sobre `widget`."""
    import time

    deadline = time.time() + timeout_s
    while getattr(widget, "_workers", None):
        if time.time() > deadline:
            raise TimeoutError("los hilos no terminaron")
        app.processEvents()
        time.sleep(0.02)
    # deja que las señales pendientes se procesen
    for _ in range(10):
        app.processEvents()
        time.sleep(0.01)


def main() -> int:
    app = QApplication([])
    apply_theme(app)

    problems: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="asturkdm_auto_"))

    captured: dict[str, str] = {}
    QMessageBox.information = staticmethod(
        lambda *a, **k: captured.update(
            text=str(a[2]) if len(a) > 2 else ""
        ) or QMessageBox.StandardButton.Ok
    )
    QMessageBox.warning = staticmethod(
        lambda *a, **k: captured.update(
            warn=str(a[2]) if len(a) > 2 else ""
        ) or QMessageBox.StandardButton.Ok
    )

    try:
        db = Database(tmp / "t.db")
        db.init_schema()
        win = MainWindow(db=db, settings=Settings(tmp / "s.json"))
        win.show()
        win.goto("screens")
        app.processEvents()
        page = win.pages["screens"]

        # Sala Dolby con serie real → certificado descargado del portal.
        # Sala GDC sin IP alcanzable → CN propuesto (el equipo manda el PEM
        #   cuando contesta; aquí usamos un puerto cerrado para no tocar salas).
        # Sala sin serie → sin CN (aviso).
        created = [
            (db.save_screen({
                "name": "Sala 2", "auditorium": "2",
                "vendor": "Dolby/Doremi", "model": "cat745",
                "ip": "192.168.1.21", "serial": "H0000000",
                "delivery_method": "ignore", "enabled": 1,
            }), {"name": "Sala 2", "vendor": "Dolby/Doremi",
                 "model": "cat745", "ip": "192.168.1.21",
                 "serial": "H0000000"}),
            (db.save_screen({
                "name": "Sala 1", "auditorium": "1",
                "vendor": "GDC", "model": "SR-1000",
                "ip": "127.0.0.1", "serial": "SR0000",
                "delivery_method": "ignore", "enabled": 1,
            }), {"name": "Sala 1", "vendor": "GDC",
                 "model": "SR-1000", "ip": "127.0.0.1",
                 "serial": "SR0000"}),
            (db.save_screen({
                "name": "Sala 7", "auditorium": "7",
                "vendor": "Qube", "model": "",
                "ip": "", "serial": "",
                "delivery_method": "ignore", "enabled": 1,
            }), {"name": "Sala 7", "vendor": "Qube",
                 "model": "", "ip": "", "serial": ""}),
        ]

        # El portal de Dolby no se toca en la suite: se simula su respuesta.
        real_from_vendor = cs.from_vendor

        def fake_from_vendor(vendor, serial, cn_hint=""):
            if cs.is_dolby(vendor):
                return cs.CertResult(
                    cn="SM SPB MDI MDA MDS FMI FMA.Dolby-CAT745-00000000",
                    pem="-----BEGIN CERTIFICATE-----\nPRUEBA\n"
                        "-----END CERTIFICATE-----",
                    source="portal Dolby",
                    detail=f"certificado de prueba · serie {serial}",
                )
            return real_from_vendor(vendor, serial, cn_hint)

        cs.from_vendor = fake_from_vendor
        try:
            page._autoconfig_screens(created)
            wait_workers(page, app, timeout_s=120)
        finally:
            cs.from_vendor = real_from_vendor
        # --- la base quedó con los CN -------------------------------------
        screens = {str(r["name"]): r for r in db.list_screens()}

        got_dolby = str(screens["Sala 2"]["cert_cn"] or "")
        print(f"Sala 2 CN: {got_dolby}")
        if got_dolby != "SM SPB MDI MDA MDS FMI FMA.Dolby-CAT745-00000000":
            problems.append(f"CN de la sala 2: {got_dolby!r}")
        if not str(screens["Sala 2"]["cert_pem"] or "").startswith(
            "-----BEGIN"
        ):
            problems.append("la sala 2 no guardó el PEM")

        got_gdc = str(screens["Sala 1"]["cert_cn"] or "")
        print(f"Sala 1 CN: {got_gdc}")
        want_gdc = ("MD FM SM SPB.SR0000.SR1000.SERVERS.PRODUCTS."
                    "CA.GDC-TECH.COM")
        if got_gdc != want_gdc:
            problems.append(f"CN propuesto de la sala 1: {got_gdc!r}")

        got_qube = str(screens["Sala 7"]["cert_cn"] or "")
        print(f"Sala 7 CN: {got_qube!r} (esperado vacío)")
        if got_qube:
            problems.append(f"la sala 7 no debería tener CN: {got_qube!r}")

        # --- el resumen se mostró y clasifica bien ------------------------
        text = captured.get("text", "")
        print(f"\n--- diálogo ---\n{text}\n")
        if "certificado descargado" not in text:
            problems.append("el resumen no menciona el certificado descargado")
        if "CN propuesto" not in text:
            problems.append("el resumen no menciona el CN propuesto")
        if "sin CN" not in text:
            problems.append("el resumen no menciona la sala sin CN")
        if "Sala 2" not in text or "Sala 1" not in text:
            problems.append("el resumen no lista las salas")
        if captured.get("warn"):
            problems.append(f"no debería haber warning: {captured['warn']}")

        # --- la página se refrescó sin errores ----------------------------
        if page.table.rowCount() != 3:
            problems.append(f"filas en la tabla: {page.table.rowCount()}")

        # --- registro en el log ------------------------------------------
        rows = db.query("SELECT message FROM logs ORDER BY id DESC LIMIT 3")
        messages = [str(r["message"]) for r in rows]
        print("logs:", messages)
        if not any("Autoconfiguración" in m for m in messages):
            problems.append("no se registró la autoconfiguración en el log")

        win.close()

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
