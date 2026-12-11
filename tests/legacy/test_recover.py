"""Mejora D: «Recuperar buzón» + estado del escaneo (TMS recover_kdms…).

El TMS tiene `recover_kdms_from_mailboxes` (volver a bajar del correo lo
que falte) y `retrieve_current_mail_scan_status` (qué hace el escaneo).
Comprobamos, sin red:

  · XML referenciado en la base que ya no está en disco → vuelve a su sitio,
  · KDM del buzón que no está en la base → se inger de nuevo,
  · repetidos y caducados → no ensucian (mejora A),
  · escrituras SOLO dentro del inbox de esta base (nunca fuera),
  · resumen legible + registro en el log,
  · el botón existe en la página Fuentes y se inhabilita al trabajar.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import app.core.ingest as ingest_mod
import app.core.recover as recover_mod
from app.config import Settings
from app.core import imap_client
from app.core.recover import recover
from app.db import Database

HERE = Path(__file__).resolve().parent

CN = "SM SPB MDI MDA MDS FMI FMA.Dolby-CAT745-0000XXXX"


def kdm_xml(kdm_id: str, cpl: str, title: str, valid_to: str,
            cn: str = CN) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<KeyDeliveryMessage>\n"
        f"  <Id>urn:uuid:{kdm_id}</Id>\n"
        f"  <CompositionPlaylistId>urn:uuid:{cpl}</CompositionPlaylistId>\n"
        f"  <CompositionPlaylistTitleText>{title}</CompositionPlaylistTitleText>\n"
        "  <NotValidBefore>2026-01-01T00:00:00+00:00</NotValidBefore>\n"
        f"  <NotValidAfter>{valid_to}</NotValidAfter>\n"
        f"  <X509SubjectName>CN={cn}</X509SubjectName>\n"
        "</KeyDeliveryMessage>\n"
    ).encode("utf-8")


def check(problems: list[str], name: str, got, want) -> None:
    ok = got == want
    print(f"  {'ok ' if ok else 'FALLO'} {name}: {got!r}")
    if not ok:
        problems.append(f"{name}: {got!r} != {want!r}")


def main() -> int:
    problems: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="asturkdm_recover_"))
    original_fetch = recover_mod.imap_client.fetch_latest
    original_inbox = ingest_mod.INBOX_DIR
    try:
        ingest_mod.INBOX_DIR = tmp / "inbox"      # la ingerida, en su sitio
        db = Database(tmp / "t.db")
        db.init_schema()

        # --- la base: 1 KDM con el XML perdido + 1 con XML fuera de casa --
        # (los ids tienen que ser UUIDs de verdad: si no, el parser deriva
        # otro kdm_uuid y no casaría con la fila guardada)
        K_EXISTING = "11111111-1111-1111-1111-111111111111"
        K_OUTSIDE = "22222222-2222-2222-2222-222222222222"
        K_NEW = "33333333-3333-3333-3333-333333333333"
        K_EXPIRED = "44444444-4444-4444-4444-444444444444"
        CPL_1 = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        CPL_2 = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
        CPL_3 = "cccccccc-cccc-cccc-cccc-cccccccccccc"
        CPL_4 = "dddddddd-dddd-dddd-dddd-dddddddddddd"

        missing = tmp / "inbox" / "20260101" / "existe.xml"
        outside = tmp / "fuera" / "no-tocar.xml"
        db.execute(
            "INSERT INTO kdms (kdm_uuid, cpl_uuid, title, target_cn, "
            "valid_to, status, delivery_detail) VALUES (?, ?, ?, ?, ?, "
            "'matched', ?)",
            (K_EXISTING, CPL_1, "Ya estaba", CN,
             "2027-05-01T00:00:00+00:00", str(missing)),
        )
        db.execute(
            "INSERT INTO kdms (kdm_uuid, cpl_uuid, title, target_cn, "
            "valid_to, status, delivery_detail) VALUES (?, ?, ?, ?, ?, "
            "'matched', ?)",
            (K_OUTSIDE, CPL_2, "Fuera de casa", CN,
             "2027-05-01T00:00:00+00:00", str(outside)),
        )
        db.save_source({
            "name": "Buzón de prueba", "kind": "imap",
            "imap_host": "imap.test", "imap_port": 993, "imap_ssl": 1,
            "username": "u@test", "password": "p", "folder": "INBOX",
            "enabled": 1,
        })

        # --- el buzón falso: existente + nuevo + caducado + basura --------
        existing_payload = kdm_xml(
            K_EXISTING, CPL_1, "Ya estaba", "2027-05-01T00:00:00+00:00")
        new_payload = kdm_xml(
            K_NEW, CPL_3, "Recuperada", "2027-08-01T00:00:00+00:00")
        expired_payload = kdm_xml(
            K_EXPIRED, CPL_4, "Vencida", "2020-01-01T00:00:00+00:00")

        calls: list[dict] = []

        def fake_fetch(host, port, user, pwd, ssl, folder, scan_latest=0,
                       since_days=0, progress=None, auth="password"):
            calls.append({"scan_latest": scan_latest,
                          "since_days": since_days})
            if progress:
                progress("3 correos con adjuntos")
            return imap_client.FetchResult(
                ok=True, scanned=3,
                files=[
                    imap_client.FoundFile("existe.xml", existing_payload),
                    imap_client.FoundFile("nueva.xml", new_payload),
                    imap_client.FoundFile("caducada.xml", expired_payload),
                    imap_client.FoundFile("basura.xml", b"<no-es-kdm/>"),
                ],
            )

        recover_mod.imap_client.fetch_latest = fake_fetch

        settings = Settings(tmp / "settings.json")
        messages: list[str] = []
        stats = recover(db, settings, progress=messages.append)

        # --- resultados ----------------------------------------------------
        print("recuperación:")
        check(problems, "sin errores", stats.ok, True)
        check(problems, "correos mirados", stats.scanned, 3)
        check(problems, "KDM vistos", stats.seen, 3)     # la basura no cuenta
        check(problems, "ventana ancha",
              (calls[0]["scan_latest"], calls[0]["since_days"]), (3000, 90))
        check(problems, "XML restaurado", stats.restored, 1)
        check(problems, "KDM reingerido", stats.stored, 1)
        check(problems, "el existente se deduplicó", stats.duplicated, 1)
        check(problems, "la caducada no entra", stats.expired, 1)
        check(problems, "nada pendiente", stats.still_missing, 0)

        check(problems, "el XML volvió a su sitio",
              missing.is_file(), True)
        check(problems, "y con el contenido correcto",
              missing.read_bytes() == existing_payload, True)
        check(problems, "NO escribió fuera del inbox", outside.exists(), False)

        total = int(db.scalar("SELECT COUNT(*) FROM kdms"))
        check(problems, "filas: 2 previas + 1 recuperada", total, 3)
        check(problems, "la caducada no está",
              int(db.scalar("SELECT COUNT(*) FROM kdms WHERE kdm_uuid = ?",
                             (K_EXPIRED,))), 0)
        check(problems, "la nueva sí está",
              int(db.scalar("SELECT COUNT(*) FROM kdms WHERE kdm_uuid = ?",
                             (K_NEW,))), 1)

        desc = stats.describe()
        print(f"  resumen: {desc}")
        check(problems, "describe con restaurados", "1 XML restaurados" in desc,
              True)
        check(problems, "describe con recuperados", "1 KDM recuperados" in desc,
              True)
        check(problems, "describe con caducados", "1 ya caducados" in desc, True)

        log = [r["message"] for r in db.query(
            "SELECT message FROM logs ORDER BY id DESC LIMIT 1")]
        check(problems, "registrado en el log",
              bool(log) and "Recuperación del buzón" in log[0], True)
        check(problems, "hubo progreso para la UI", bool(messages), True)

        # --- sin fuentes IMAP ---------------------------------------------
        db.execute("DELETE FROM sources")
        stats2 = recover(db, settings)
        check(problems, "sin fuentes → avisa", stats2.ok, False)
        check(problems, "mensaje claro",
              "sin fuentes IMAP" in (stats2.errors[0] if stats2.errors else ""),
              True)
        db.close()

        # --- el botón en la página Fuentes ---------------------------------
        print("\nUI:")
        from PySide6.QtWidgets import QApplication, QMessageBox

        app = QApplication.instance() or QApplication([])
        QMessageBox.information = staticmethod(
            lambda *a, **k: QMessageBox.StandardButton.Ok)
        from app.ui.main_window import MainWindow

        db2 = Database(tmp / "ui.db")
        db2.init_schema()
        s2 = Settings(tmp / "ui-settings.json")
        s2.set("imap_auto_fetch_on_start", False)
        win = MainWindow(db=db2, settings=s2)
        win.show()
        win.goto("sources")
        app.processEvents()
        page = win.pages["sources"]

        check(problems, "existe btn_recover", hasattr(page, "btn_recover"), True)
        check(problems, "botón activo", page.btn_recover.isEnabled(), True)
        check(problems, "explica qué hace",
              "buzón" in page.btn_recover.toolTip().lower(), True)
        check(problems, "sin escaneo en curso", page._recovering, False)

        # Click sin fuentes: debe mostrar el aviso y NO lanzar ningún hilo.
        page.recover_mailbox()
        app.processEvents()
        check(problems, "click sin fuentes no arranca",
              page._recovering, False)
        check(problems, "botón sigue activo", page.btn_recover.isEnabled(), True)
        win.close()
        db2.close()

        if problems:
            for p in problems:
                print(f"FALLO: {p}")
            return 1
        print("RESULTADO: OK")
        return 0
    finally:
        recover_mod.imap_client.fetch_latest = original_fetch
        ingest_mod.INBOX_DIR = original_inbox
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
