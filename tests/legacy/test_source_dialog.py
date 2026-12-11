"""Comprueba el diálogo de fuente (correo / carpeta vigilada) en sinergia."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app.ui.page_sources import SourceDialog


def main() -> int:
    app = QApplication(sys.argv)

    problems: list[str] = []

    # --- fuente IMAP por defecto ---
    dlg = SourceDialog()
    if dlg.kind.currentData() != "imap":
        problems.append(f"tipo por defecto = {dlg.kind.currentData()}")
    if not dlg.host.isVisibleTo(dlg):
        problems.append("IMAP: el campo servidor debería estar visible")
    if dlg.watch_wrap.isVisibleTo(dlg):
        problems.append("IMAP: el campo carpeta NO debería estar visible")
    v = dlg.values()
    if v["kind"] != "imap" or v["folder"] != "INBOX":
        problems.append(f"IMAP values inesperado: {v}")
    dlg.close()

    # --- cambiar a carpeta vigilada ---
    dlg = SourceDialog()
    dlg.kind.setCurrentIndex(1)
    app.processEvents()
    if not dlg.watch_wrap.isVisibleTo(dlg):
        problems.append("carpeta: el campo debería estar visible")
    if dlg.host.isVisibleTo(dlg):
        problems.append("carpeta: el campo servidor NO debería estar visible")
    if dlg.password.isVisibleTo(dlg):
        problems.append("carpeta: la contraseña NO debería estar visible")
    dlg.name.setText("Prueba")
    dlg.watch_path.setText(r"C:\kdm\entrante")
    v = dlg.values()
    if v["kind"] != "folder" or v["watch_path"] != r"C:\kdm\entrante":
        problems.append(f"carpeta values inesperado: {v}")
    dlg.close()

    # --- editar una fuente de carpeta existente ---
    row = {
        "name": "TMS", "kind": "folder", "watch_path": r"\\serv\kdm",
        "imap_host": "", "imap_port": 993, "imap_ssl": 1, "username": "",
        "password": "", "folder": "INBOX", "enabled": 1,
    }
    dlg = SourceDialog(None, row)
    app.processEvents()
    if dlg.kind.currentData() != "folder":
        problems.append("edición: no arrancó en modo carpeta")
    if dlg.watch_path.text() != r"\\serv\kdm":
        problems.append(f"edición: watch_path = {dlg.watch_path.text()!r}")
    if dlg.host.isVisibleTo(dlg):
        problems.append("edición: servidor visible en modo carpeta")
    dlg.close()

    # --- editar una fuente IMAP existente ---
    row2 = dict(row, kind="imap", imap_host="imap.x.com", username="a@b.c",
                password="dpapi:zzz")
    dlg = SourceDialog(None, row2)
    app.processEvents()
    if dlg.kind.currentData() != "imap":
        problems.append("edición imap: no arrancó en modo correo")
    if not dlg.host.isVisibleTo(dlg):
        problems.append("edición imap: servidor oculto")
    if dlg.values()["password"] != "dpapi:zzz":
        problems.append("edición imap: se perdió el token de contraseña")
    dlg.close()

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        print(f"RESULTADO: {len(problems)} problema(s)")
        return 1
    print("RESULTADO: OK (diálogo de fuentes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
