"""Prueba: asistente de primeros pasos (red → fuente → sala → cert → entrega)."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.config import Settings
from app.db import Database
from app.ui.main_window import MainWindow
from app.ui.onboarding import STEP_TITLES, OnboardingDialog, network_adapters
from app.ui.theme import apply_theme

DOLBY_CN = "SM SPB MDI MDA MDS FMI FMA.Dolby-CAT745-0000XXXX"


def main() -> int:
    problems: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="cinekey_onboarding_"))
    app = QApplication([])
    apply_theme(app)

    db = Database(tmp / "t.db")
    db.init_schema()
    settings = Settings(tmp / "s.json")

    # El asistente no debe abrirse solo mientras probamos.
    MainWindow.onboarding_auto = False

    win = MainWindow(db=db, settings=settings)
    dlg = OnboardingDialog(win, win)

    # La máquina de pruebas puede estar sin red: el paso 1 es un ✓ solo si
    # hay al menos una tarjeta con IP, así que el recuento esperado se calcula.
    net_ok = 1 if network_adapters() else 0

    # --- 1. base vacía: los cinco pasos con su estado ----------------------
    if len(STEP_TITLES) != 5:
        problems.append(f"se esperaban 5 pasos, hay {len(STEP_TITLES)}")
    if dlg.stack.count() != 5:
        problems.append(f"el asistente tiene {dlg.stack.count()} páginas")
    if (dlg.dots.text().count("✓") != net_ok
            or dlg.dots.text().count("○") != 5 - net_ok):
        problems.append(
            f"con la base vacía el recuento de la barra no cuadra: "
            f"{dlg.dots.text()!r}"
        )
    if net_ok and "tarjeta" not in dlg.net_status.text():
        problems.append(f"paso 1 sin estado de red: {dlg.net_status.text()!r}")
    if "Falta" not in dlg.src_status.text():
        problems.append(f"paso 2 sin indicación pendiente: {dlg.src_status.text()!r}")
    if "Falta" not in dlg.scr_status.text():
        problems.append(f"paso 3 sin indicación pendiente: {dlg.scr_status.text()!r}")
    if dlg.btn_fetch.isEnabled():
        problems.append("«Buscar ahora» no debe estar activo sin fuentes")

    # --- 2. navegación atrás/adelante -------------------------------------
    if dlg.btn_back.isEnabled():
        problems.append("en el paso 1 «Atrás» debe estar desactivado")
    dlg._next()
    if dlg.stack.currentIndex() != 1:
        problems.append(f"«Siguiente» no avanzó al paso {dlg.stack.currentIndex()}")
    dlg._go(-1)
    if dlg.stack.currentIndex() != 0 or dlg.btn_back.isEnabled():
        problems.append("«Atrás» en el paso 1 debe volver a 0 y desactivarse")
    dlg._go(4)
    if dlg.btn_next.text() != "Terminar ✓":
        problems.append(f"en el último paso el botón dice {dlg.btn_next.text()!r}")
    dlg._go(-4)

    # --- 3. añadir fuente → paso 2 en ✓ ------------------------------------
    db.save_source({
        "name": "Correo del cine", "kind": "imap", "enabled": 1,
        "imap_host": "imap.example.com", "imap_port": 993, "imap_ssl": 1,
        "username": "u", "folder": "INBOX",
    })
    dlg._reload()
    if dlg.dots.text().count("✓") != net_ok + 1:
        problems.append(
            f"con una fuente el paso 2 debe estar en ✓: {dlg.dots.text()!r}"
        )
    if "1 fuente" not in dlg.src_status.text():
        problems.append(f"estado del paso 2 inesperado: {dlg.src_status.text()!r}")
    if not dlg.btn_fetch.isEnabled():
        problems.append("con fuentes «Buscar ahora» debe estar activo")

    # --- 4. añadir sala sin certificado → paso 3 ✓, paso 4 pendiente -------
    sala = db.save_screen({
        "name": "Sala 8", "enabled": 1, "delivery_method": "ignore",
        "vendor": "Dolby/Doremi", "model": "cat745", "ip": "192.168.1.81",
        "cert_cn": "",
    })
    dlg._reload()
    if (dlg.dots.text().count("✓") != net_ok + 2
            or dlg.dots.text().count("○") != 3 - net_ok):
        problems.append(
            f"sin certificado el recuento no cuadra: {dlg.dots.text()!r}"
        )
    if "Sin certificado" not in dlg.cert_status.text():
        problems.append(f"estado del paso 4 inesperado: {dlg.cert_status.text()!r}")
    if "Sala 8" not in dlg.scr_list.text():
        problems.append("la sala no aparece en el paso 3")
    if not dlg.power_hint.isHidden():
        problems.append("sin CN de CAT745 no debe verse el aviso de alimentación")

    # --- 5. certificado → paso 4 ✓ -----------------------------------------
    db.save_screen({
        "name": "Sala 8", "enabled": 1, "delivery_method": "direct",
        "vendor": "Dolby/Doremi", "model": "cat745", "ip": "192.168.1.81",
        "cert_cn": DOLBY_CN,
    }, sala)
    dlg._reload()
    if (dlg.dots.text().count("✓") != net_ok + 3
            or dlg.dots.text().count("○") != 2 - net_ok):
        problems.append(
            f"con certificado el recuento no cuadra: {dlg.dots.text()!r}"
        )
    if dlg.power_hint.isHidden():
        problems.append("con un CN de CAT745 debe verse el aviso de alimentación")
    if "Directo" not in dlg.del_list.text():
        problems.append(f"el paso 5 no muestra el método: {dlg.del_list.text()!r}")

    # --- 6. entrega: apagada → aviso; activada → ✓ -------------------------
    if "Entrega apagada" not in dlg.del_status.text():
        problems.append(
            f"sin auto-entrega debe avisar: {dlg.del_status.text()!r}"
        )
    dlg.auto.setChecked(True)
    if not settings.get("auto_deliver_matched", False):
        problems.append("la casilla debe guardar auto_deliver_matched")
    dlg._reload()
    if dlg.auto.isChecked() is not True:
        problems.append("la casilla debe seguir marcada tras recargar")
    if dlg.dots.text().count("✓") != net_ok + 4:
        problems.append(
            f"con auto-entrega el paso 5 debe estar en ✓: {dlg.dots.text()!r}"
        )

    # --- 7. «Terminar» cierra y lleva a los KDMs ---------------------------
    destino: list[str] = []
    win.goto = lambda key: destino.append(key)   # sin refrescar ventanas
    dlg._finish()
    if destino != ["kdms"]:
        problems.append(f"«Terminar» debe llevar a KDMs, fue a {destino}")
    if dlg.isVisible():
        problems.append("«Terminar» debe cerrar el asistente")

    # --- 8. el botón de la barra lateral abre el asistente -----------------
    win.show_onboarding()
    if win.onboarding_dialog is None or not win.onboarding_dialog.isVisible():
        problems.append("el botón «Primeros pasos» no abre el asistente")
    win.onboarding_dialog.close()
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
