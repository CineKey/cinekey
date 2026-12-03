"""Prueba del diálogo de sala: botones de certificado y resultado aplicado."""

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


def main() -> int:
    app = QApplication([])
    apply_theme(app)

    problems: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="asturkdm_certui_"))

    # Cerramos los QMessageBox para que la prueba no se quede colgada.
    QMessageBox.information = staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.Ok
    )
    QMessageBox.warning = staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.Ok
    )
    QMessageBox.critical = staticmethod(
        lambda *a, **k: QMessageBox.StandardButton.Ok
    )

    try:
        db = Database(tmp / "t.db")
        db.init_schema()
        db.save_screen({
            "name": "Sala 2", "auditorium": "2", "vendor": "Dolby/Doremi",
            "model": "cat745", "ip": "192.168.1.21", "serial": "H0000000",
            "cert_cn": "SM SPB MDI MDA MDS FMI FMA.Dolby-CAT745-00000000",
            "delivery_method": "ignore", "enabled": 1,
        })

        win = MainWindow(db=db, settings=Settings(tmp / "s.json"))
        win.show()
        win.goto("screens")
        app.processEvents()

        page = win.pages["screens"]
        page.table.selectRow(0)
        app.processEvents()

        # Abrir el diálogo de edición
        dlg = None
        from app.ui.page_screens import ScreenDialog

        row = dict(db.list_screens()[0])
        dlg = ScreenDialog(page, row)
        dlg.show()
        app.processEvents()

        # --- los tres botones existen y están conectados -------------------
        for attr in ("btn_load_cert", "btn_from_vendor", "btn_from_player",
                     "btn_check_cert", "btn_clear_cert"):
            if not hasattr(dlg, attr):
                problems.append(f"falta {attr}")
            elif not getattr(dlg, attr).isVisible():
                problems.append(f"{attr} no visible")

        # --- el CN cargado se muestra tal cual (sin prefijo) ---------------
        got_cn = dlg.cert_cn.text()
        want_cn = "SM SPB MDI MDA MDS FMI FMA.Dolby-CAT745-00000000"
        print(f"CN en el formulario: {got_cn}")
        if got_cn != want_cn:
            problems.append(f"CN del formulario: {got_cn!r}")

        # --- aplicar un certificado (como lo haría el job) ----------------
        result = cs.propose_cn("Dolby/Doremi", "cat745", "H0000000")
        if not result.ok:
            problems.append(f"propose_cn falló: {result.errors}")
        else:
            dlg._apply_cert(result.cn, "-----BEGIN CERTIFICATE-----\nPRUEBA\n"
                            "-----END CERTIFICATE-----")
            app.processEvents()
            if dlg.cert_cn.text() != want_cn:
                problems.append(
                    f"tras aplicar, CN={dlg.cert_cn.text()!r}"
                )
            if "PRUEBA" not in dlg.cert_preview.toPlainText():
                problems.append("la vista previa no muestra el PEM")

        # --- el diálogo de fabricante no soportado da mensaje claro --------
        r = cs.from_vendor("Qube", "ABC")
        if r.ok:
            problems.append("Qube no debería tener fuente")
        elif "Dolby" not in "\n".join(r.errors):
            problems.append(f"mensaje Qube poco claro: {r.errors}")

        # --- la comparación con el certificado guardado -------------------
        stored = "-----BEGIN CERTIFICATE-----\nIGUAL\n-----END CERTIFICATE-----"
        msg_same = cs.compare(stored, want_cn, stored, stored_cn=want_cn)
        print(f"comparar igual:    {msg_same}")
        if "mismo" not in msg_same and "idéntico" not in msg_same:
            problems.append(f"comparar igual: {msg_same}")

        msg_change = cs.compare(stored, "OTRO-CN-DIFERENTE",
                                stored_cn=want_cn)
        print(f"comparar cambiado: {msg_change.splitlines()[0]}")
        if "CAMBIADO" not in msg_change:
            problems.append("no avisa del cambio de CN")

        # Sin PEM legible pero con CN guardado → también compara
        msg_nopem = cs.compare("", "OTRO-CN", stored_cn=want_cn)
        if "CAMBIADO" not in msg_nopem:
            problems.append("sin PEM no compara por el CN guardado")

        # Primera vez
        msg_first = cs.compare("", "ALGO")
        if "primera vez" not in msg_first:
            problems.append(f"primera vez: {msg_first}")

        # --- valores del formulario siguen intactos ------------------------
        if dlg.serial.text() != "H0000000":
            problems.append(f"serie: {dlg.serial.text()!r}")
        if dlg.vendor.currentText() != "Dolby/Doremi":
            problems.append(f"fabricante: {dlg.vendor.currentText()!r}")

        dlg.close()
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
