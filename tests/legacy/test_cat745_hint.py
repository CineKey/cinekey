"""Prueba: aviso de alimentación del CAT745 (proyector encendido + IMB)."""

from __future__ import annotations

import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.config import Settings
from app.core import cert_sources as cs
from app.core import delivery
from app.db import Database

DOLBY_CN = "SM SPB MDI MDA MDS FMI FMA.Dolby-CAT745-0000XXXX"
GDC_CN = "MD FM SM SPB.SR0000.SR1000.SERVERS.PRODUCTS.CA.GDC-TECH.COM"


def make_kdm(db: Database, screen_id: int, xml: Path, title: str) -> int:
    now = datetime.now(timezone.utc)
    return db.save_kdm({
        "kdm_uuid": f"u-{title}", "cpl_uuid": f"c-{title}", "title": title,
        "filename": f"{title}.xml", "sender": "", "subject": "",
        "received_at": now.isoformat(timespec="seconds"),
        "valid_from": (now - timedelta(days=1)).isoformat(timespec="seconds"),
        "valid_to": (now + timedelta(days=7)).isoformat(timespec="seconds"),
        "target_cn": DOLBY_CN, "screen_id": screen_id, "source_id": None,
        "status": "matched", "delivered_at": None,
        "delivery_detail": str(xml), "delivery_msg": "",
    })


def main() -> int:
    problems: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="cinekey_cat745_"))
    app = QApplication([])

    # --- 1. ¿es un CAT745? ------------------------------------------------
    if not cs.is_cat745("Dolby/Doremi", "", DOLBY_CN):
        problems.append("Dolby sin tipo y con CN de CAT745 no reconocido")
    if not cs.is_cat745("Dolby", "cat745"):
        problems.append("Dolby con tipo cat745 no reconocido")
    if cs.is_cat745("Dolby/Doremi", "DSS-220", ""):
        problems.append("un DSS-220 no debe recibir el aviso de CAT745")
    if cs.is_cat745("GDC", "SR-1000", GDC_CN):
        problems.append("un GDC no debe recibir el aviso de CAT745")

    # --- 2. la entrega fallida a un CAT745 arrastra el aviso ---------------
    xml = tmp / "kdm.xml"
    xml.write_text("<KDM/>", encoding="utf-8")
    db = Database(tmp / "t.db")
    db.init_schema()
    settings = Settings(tmp / "s.json")

    s_cat = db.save_screen({
        "name": "Sala CAT", "enabled": 1, "delivery_method": "direct",
        "vendor": "Dolby/Doremi", "model": "cat745", "ip": "10.0.0.8",
        "cert_cn": DOLBY_CN,
    })
    s_gdc = db.save_screen({
        "name": "Sala GDC", "enabled": 1, "delivery_method": "direct",
        "vendor": "GDC", "model": "SR-1000", "ip": "10.0.0.1",
        "cert_cn": GDC_CN,
    })

    def boom(_screen, _xml):
        raise RuntimeError("HTTP Error 500: Error Interno del Servidor")

    delivery._dolby_send_license = boom   # sin tocar la red

    kdm_cat = make_kdm(db, s_cat, xml, "PelCat")
    out = delivery.deliver_kdm(db, settings, kdm_cat)
    print(f"CAT745 → {out.status}: {out.detail}")
    if out.status != "failed":
        problems.append(f"CAT745: estado {out.status}")
    if "Aviso CAT745" not in out.detail:
        problems.append("CAT745: falta el aviso de proyector/IMB en el detalle")

    kdm_gdc = make_kdm(db, s_gdc, xml, "PelGdc")
    out = delivery.deliver_kdm(db, settings, kdm_gdc)
    print(f"GDC     → {out.status}: {out.detail}")
    if "Aviso CAT745" in out.detail:
        problems.append("GDC: no debe llevar el aviso de CAT745")

    # El aviso queda en el log de la BD (lo que ve el operador)
    logged = db.one(
        "SELECT message FROM logs WHERE message LIKE '%Aviso CAT745%' "
        "ORDER BY id DESC"
    )
    if logged is None:
        problems.append("el aviso no se guardó en el registro")

    # --- 3. el aviso en la ficha de la sala -------------------------------
    from app.ui.main_window import MainWindow
    from app.ui.theme import apply_theme

    apply_theme(app)
    win = MainWindow(db=db, settings=settings)
    from app.ui.page_screens import ScreenDialog

    dlg = ScreenDialog(win)
    dlg.method.setCurrentIndex(0)          # directo
    dlg.vendor.setCurrentText("Dolby/Doremi")
    dlg.model.setText("cat745")
    visible_cat = not dlg.cat745_hint.isHidden()
    print(f"aviso en ficha (Dolby directo): {visible_cat}")
    if not visible_cat:
        problems.append("no se muestra el aviso para Dolby en «directo»")

    dlg.method.setCurrentIndex(2)          # ignorar
    if not dlg.cat745_hint.isHidden():
        problems.append("se muestra el aviso con entrega «Ignorar»")

    dlg.method.setCurrentIndex(0)
    dlg.vendor.setCurrentText("GDC")
    dlg.model.setText("SR-1000")
    if not dlg.cat745_hint.isHidden():
        problems.append("se muestra el aviso para un GDC")

    dlg.close()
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
