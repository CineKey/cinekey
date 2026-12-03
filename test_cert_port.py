"""Puerto correcto al leer el certificado del equipo (regresión GDC).

Un fallo real: el diálogo forzaba el puerto **8080** (SOAP de Dolby) para
todos los fabricantes, así que con una sala **GDC** se le hablaba el
protocolo GDC por el puerto equivocado y la lectura fallaba siempre
(«Obtener del equipo» no extraía nada).

Aquí se comprueba, sin red:
  1. `cert_sources.default_port()` devuelve 49153 para GDC y 8080 para Dolby.
  2. El diálogo no fuerza ningún puerto si el usuario no lo escribe.
  3. Si el usuario escribe `ip:puerto`, se respeta.
  4. El mensaje de progreso muestra el puerto que se va a usar.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.config import Settings
from app.db import Database


def check(problems: list[str], name: str, got, want) -> None:
    ok = got == want
    print(f"  {'ok ' if ok else 'FALLO'} {name}: {got!r}")
    if not ok:
        problems.append(f"{name}: {got!r} (esperado {want!r})")


def main() -> int:
    problems: list[str] = []
    from app.core import cert_sources as cs

    print("puerto por defecto según fabricante:")
    check(problems, "GDC", cs.default_port("GDC"), 49153)
    check(problems, "gdc (minúsculas)", cs.default_port("gdc"), 49153)
    check(problems, "Dolby/Doremi", cs.default_port("Dolby/Doremi"), 8080)
    check(problems, "sin fabricante", cs.default_port(""), 8080)

    # --- diálogo de sala ---------------------------------------------------
    app = QApplication.instance() or QApplication(sys.argv)
    tmp = Path(tempfile.mkdtemp(prefix="cinekey_certport_"))
    db = Database(tmp / "t.db")
    db.init_schema()
    settings = Settings(tmp / "s.json")

    from app.ui.main_window import MainWindow
    from app.ui.page_screens import ScreenDialog
    from app.ui.theme import apply_theme

    apply_theme(app)
    MainWindow.onboarding_auto = False
    win = MainWindow(db=db, settings=settings)

    calls: list[tuple] = []
    messages: list[str] = []
    real_from_player = cs.from_player

    def fake_from_player(vendor, ip, port=None, auditorium=""):
        calls.append((vendor, ip, port))
        result = cs.CertResult()
        result.errors.append("sin red en la prueba")
        return result

    def fake_run_job(btn, waiting, job, title, hint=""):
        # Sin hilos ni QMessageBox: el job se ejecuta aquí mismo.
        job(messages.append)

    cs.from_player = fake_from_player
    try:
        dlg = ScreenDialog(win)
        dlg._run_cert_job = fake_run_job

        print("el diálogo no fuerza el puerto:")
        dlg.vendor.setCurrentText("GDC")
        dlg.ip.setText("192.168.1.11")
        dlg._fetch_from_player()
        check(problems, "GDC sin puerto escrito", calls[-1],
              ("GDC", "192.168.1.11", None))
        check(problems, "mensaje GDC con 49153",
              "192.168.1.11:49153" in messages[-1], True)

        dlg.ip.setText("192.168.1.11:49153")
        dlg._fetch_from_player()
        check(problems, "GDC con ip:puerto", calls[-1],
              ("GDC", "192.168.1.11", 49153))

        dlg.vendor.setCurrentText("Dolby/Doremi")
        dlg.ip.setText("192.168.1.81")
        dlg._fetch_from_player()
        check(problems, "Dolby sin puerto escrito", calls[-1],
              ("Dolby/Doremi", "192.168.1.81", None))
        check(problems, "mensaje Dolby con 8080",
              "192.168.1.81:8080" in messages[-1], True)

        dlg.close()
    finally:
        cs.from_player = real_from_player
        win.close()
        db.close()

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
