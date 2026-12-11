"""Prueba: el aviso de «entrega desactivada» no deja parecer rota la app."""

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

DOLBY_CN = "SM SPB MDI MDA MDS FMI FMA.Dolby-CAT745-0000XXXX"


def make_kdm(db: Database, screen_id: int, title: str) -> int:
    now = datetime.now(timezone.utc)
    return db.save_kdm({
        "kdm_uuid": f"u-{title}", "cpl_uuid": f"c-{title}", "title": title,
        "filename": f"{title}.xml", "sender": "", "subject": "",
        "received_at": now.isoformat(timespec="seconds"),
        "valid_from": (now - timedelta(days=1)).isoformat(timespec="seconds"),
        "valid_to": (now + timedelta(days=7)).isoformat(timespec="seconds"),
        "target_cn": DOLBY_CN, "screen_id": screen_id, "source_id": None,
        "status": "matched", "delivered_at": None,
        "delivery_detail": "", "delivery_msg": "",
    })


def main() -> int:
    problems: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="cinekey_notice_"))
    app = QApplication([])
    apply_theme(app)

    db = Database(tmp / "t.db")
    db.init_schema()
    settings = Settings(tmp / "s.json")
    MainWindow.onboarding_auto = False

    win = MainWindow(db=db, settings=settings)
    win.show()
    win.goto("kdms")
    app.processEvents()
    page = win.pages["kdms"]

    # --- 1. sin KDM casados no hay aviso -----------------------------------
    page.refresh()
    if page.notice.isVisible():
        problems.append("sin KDM casados no debe verse ningún aviso")

    # --- 2. KDM casado + entrega apagada → aviso con botón «Activar entrega»
    sala = db.save_screen({
        "name": "Sala 8", "enabled": 1, "delivery_method": "ignore",
        "vendor": "Dolby/Doremi", "model": "cat745", "ip": "192.168.1.81",
        "cert_cn": DOLBY_CN,
    })
    make_kdm(db, sala, "Película")
    page.refresh()
    if not page.notice.isVisible():
        problems.append("con entrega apagada y KDM casado debe verse el aviso")
    if "desactivada" not in page.notice_text.text():
        problems.append(f"texto inesperado: {page.notice_text.text()!r}")
    if page.btn_notice.text() != "Activar entrega":
        problems.append(f"botón inesperado: {page.btn_notice.text()!r}")

    # --- 3. el botón activa la entrega y guarda el ajuste -------------------
    page.btn_notice.click()
    if not settings.get("auto_deliver_matched", False):
        problems.append("el botón debe activar auto_deliver_matched")

    # --- 4. auto activa + sala en «Ignorar» → «Ver salas» ------------------
    # (la auto-entrega ya está activa; la sala sigue en «Ignorar»)
    if not page.notice.isVisible():
        problems.append("con la sala en «Ignorar» debe seguir el aviso")
    if page.btn_notice.text() != "Ver salas":
        problems.append(f"botón inesperado: {page.btn_notice.text()!r}")
    if "Ignorar" not in page.notice_text.text():
        problems.append(f"texto inesperado: {page.notice_text.text()!r}")

    # --- 5. sala con método directo → el aviso desaparece ------------------
    db.save_screen({
        "name": "Sala 8", "enabled": 1, "delivery_method": "direct",
        "vendor": "Dolby/Doremi", "model": "cat745", "ip": "192.168.1.81",
        "cert_cn": DOLBY_CN,
    }, sala)
    page.refresh()
    if page.notice.isVisible():
        problems.append(
            f"con entrega activa y método directo no debe haber aviso: "
            f"{page.notice_text.text()!r}"
        )

    # --- 6. entregar de golpe limpia el aviso ------------------------------
    # (el KDM sigue «matched» con método directo: sin aviso porque nada está
    # apagado; el aviso no debe volver a aparecer en ningún caso normal)
    if page.notice.isVisible():
        problems.append("el aviso no debe reaparecer")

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
