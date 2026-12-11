"""Mejora C: aviso diario de caducidad programado (kdmalert del Catcher).

Cinema Catcher manda un correo a las 09:01 con los KDM que caducan en
`days_in_advance = 2` días. Comprobamos aquí la lógica completa sin red:

  · `normalize_time` / `due`: hora, una vez al día, reintento a los 10 min,
  · `expiring_soon`: ventana de días sobre la base (pasado/futuro/lejano),
  · `build_report`: agrupado por sala + «Sin sala» y frases de caducidad,
  · `run_daily`: envía una vez, no repite, marca el día, reintenta si falla
    y no manda correo si no hay nada por caducar.
"""

from __future__ import annotations

import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import Settings
from app.core import alerts
from app.db import Database


def check(problems: list[str], name: str, got, want) -> None:
    ok = got == want
    print(f"  {'ok ' if ok else 'FALLO'} {name}: {got!r}")
    if not ok:
        problems.append(f"{name}: {got!r} != {want!r}")


def make_settings(tmp: Path) -> Settings:
    s = Settings(tmp / "settings.json")
    s.set("smtp_host", "smtp.test")
    s.set("smtp_from", "kdm@cine.test")
    s.set("alert_email_enabled", True)
    s.set("alert_email_time", "09:01")
    s.set("alert_email_days", 2)
    s.set("alert_last_sent", "")
    s.set("alert_last_attempt", "")
    return s


def add_kdm(db: Database, uuid: str, title: str, valid_to: str,
            screen_id: int | None = None) -> None:
    db.execute(
        "INSERT INTO kdms (kdm_uuid, cpl_uuid, title, valid_to, screen_id, "
        "status) VALUES (?, ?, ?, ?, ?, 'matched')",
        (uuid, uuid, title, valid_to, screen_id),
    )


def main() -> int:
    problems: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="asturkdm_alert_"))
    try:
        s = make_settings(tmp)
        db = Database(tmp / "t.db")
        db.init_schema()

        now = datetime(2026, 11, 13, 9, 1)          # local, ingenua
        now_utc = now.astimezone(timezone.utc)

        # --- 1) hora -----------------------------------------------------
        print("normalize_time:")
        check(problems, "09:01", alerts.normalize_time("09:01"), "09:01")
        check(problems, "9:5", alerts.normalize_time("9:5"), "09:05")
        check(problems, "basura", alerts.normalize_time("mañana"), "09:01")
        check(problems, "hora 25", alerts.normalize_time("25:00"), "09:01")
        check(problems, "minuto 99", alerts.normalize_time("10:99"), "09:01")

        # --- 2) ¿toca hoy? ----------------------------------------------
        print("\ndue:")
        check(problems, "configurado base → toca", alerts.due(s, now), True)
        s.set("alert_email_enabled", False)
        check(problems, "deshabilitado", alerts.due(s, now), False)
        s.set("alert_email_enabled", True)

        s.set("smtp_host", "")
        check(problems, "sin SMTP", alerts.due(s, now), False)
        s.set("smtp_host", "smtp.test")

        check(problems, "antes de la hora",
              alerts.due(s, datetime(2026, 11, 13, 9, 0)), False)
        check(problems, "a la hora", alerts.due(s, now), True)
        check(problems, "por la tarde", alerts.due(
            s, datetime(2026, 11, 13, 18, 30)), True)

        s.set("alert_last_sent", "2026-11-13")
        check(problems, "ya enviado hoy", alerts.due(s, now), False)
        s.set("alert_last_sent", "2026-11-12")
        check(problems, "ayer enviado → hoy toca", alerts.due(s, now), True)

        s.set("alert_last_sent", "")
        s.set("alert_last_attempt", now.isoformat(timespec="seconds"))
        check(problems, "intento hace 0 min", alerts.due(s, now), False)
        check(problems, "intento hace 5 min", alerts.due(
            s, now + timedelta(minutes=5)), False)
        check(problems, "intento hace 11 min", alerts.due(
            s, now + timedelta(minutes=11)), True)
        s.set("alert_last_attempt", "")

        # --- 3) qué caduca ----------------------------------------------
        print("\nexpiring_soon (ventana de 2 días):")
        sid = db.save_screen({"name": "Sala 2", "vendor": "Dolby/Doremi",
                              "model": "cat745", "enabled": 1})
        add_kdm(db, "u-mañana", "Sensibilidad",
                (now_utc + timedelta(days=1)).isoformat(), sid)
        add_kdm(db, "u-hoy", "Clayface", (now_utc + timedelta(hours=3)).isoformat())
        add_kdm(db, "u-lejos", "Estreno en mes",
                (now_utc + timedelta(days=10)).isoformat(), sid)
        add_kdm(db, "u-pasado", "Ya caducada",
                (now_utc - timedelta(days=1)).isoformat(), sid)
        add_kdm(db, "u-sin-fecha", "Sin fecha", "")

        rows = alerts.expiring_soon(db, 2, now)
        titles = sorted(r["title"] for r in rows)
        check(problems, "solo las de la ventana", titles,
              ["Clayface", "Sensibilidad"])

        # --- 4) el informe ------------------------------------------------
        print("\nbuild_report:")
        subject, body = alerts.build_report(db, 2, now)
        check(problems, "asunto", subject,
              "CineKey: 2 KDM caducan en los próximos 2 días")
        check(problems, "agrupa por sala", "Sala 2" in body, True)
        check(problems, "sin sala aparte", "Sin sala" in body, True)
        check(problems, "frase mañana", "mañana" in body, True)
        check(problems, "frase hoy", "(hoy)" in body, True)
        check(problems, "no incluye la lejana", "Estreno en mes" in body, False)
        print("  --- cuerpo ---")
        for line in body.splitlines():
            print(f"  | {line}")

        # --- 5) envío único ------------------------------------------------
        print("\nrun_daily:")
        sent: list[tuple[str, str, str]] = []

        def fake_send(_settings, subject_, body_, to=""):
            sent.append((subject_, body_, to))
            return ""

        got = alerts.run_daily(db, s, now, send_fn=fake_send)
        check(problems, "devuelve el asunto", bool(got), True)
        check(problems, "envió 1", len(sent), 1)
        check(problems, "destinatario por defecto", sent[0][2], "")
        check(problems, "marcado como enviado", s.get("alert_last_sent"),
              "2026-11-13")

        got = alerts.run_daily(db, s, now, send_fn=fake_send)
        check(problems, "segunda vez no repite", got, "")
        check(problems, "sigue sin enviar", len(sent), 1)

        # --- 6) fallo de envío → reintento --------------------------------
        s.set("alert_last_sent", "")
        s.set("alert_last_attempt", "")

        def failing_send(_settings, _subject, _body, to=""):
            return "connection refused"

        got = alerts.run_daily(db, s, now, send_fn=failing_send)
        check(problems, "fallo no devuelve asunto", got, "")
        check(problems, "fallo no marca el día", s.get("alert_last_sent"), "")
        check(problems, "fallo anota el intento",
              s.get("alert_last_attempt") != "", True)
        check(problems, "tras el fallo no toca aún", alerts.due(
            s, now + timedelta(minutes=5)), False)
        check(problems, "a los 11 min sí toca", alerts.due(
            s, now + timedelta(minutes=11)), True)
        logs = [r["message"] for r in db.query(
            "SELECT message FROM logs ORDER BY id DESC LIMIT 3")]
        check(problems, "error registrado",
              any("fallido" in m for m in logs), True)

        # --- 7) sin nada por caducar → no se manda correo ------------------
        s.set("alert_last_sent", "")
        s.set("alert_last_attempt", "")
        db.execute("DELETE FROM kdms")
        sent.clear()
        got = alerts.run_daily(db, s, now, send_fn=fake_send)
        check(problems, "nada que enviar", got, "")
        check(problems, "no mandó correo", len(sent), 0)
        check(problems, "pero marca el día", s.get("alert_last_sent"),
              "2026-11-13")

        # --- 8) la página de ajustes guarda y normaliza --------------------
        print("\nUI de ajustes:")
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance() or QApplication([])
        from app.ui.main_window import MainWindow

        s.set("imap_auto_fetch_on_start", False)   # nada de mantenimiento
        win = MainWindow(db=db, settings=s)
        win.show()
        win.goto("settings")
        app.processEvents()
        page = win.pages["settings"]

        for attr in ("alert_enabled", "alert_time", "alert_days",
                     "alert_to"):
            check(problems, f"existe {attr}", hasattr(page, attr), True)

        check(problems, "carga hora", page.alert_time.text(), "09:01")
        check(problems, "carga días", page.alert_days.value(), 2)

        page.alert_enabled.setChecked(True)
        page.alert_time.setText("8:5")     # se normaliza al guardar
        page.alert_days.setValue(3)
        page.alert_to.setText("jefe@cine.test")
        page._save()
        app.processEvents()

        check(problems, "guarda habilitado", s.get("alert_email_enabled"), True)
        check(problems, "normaliza la hora", s.get("alert_email_time"), "08:05")
        check(problems, "guarda días", s.get("alert_email_days"), 3)
        check(problems, "guarda destinatarios", s.get("alert_email_to"),
              "jefe@cine.test")

        # Se desactiva al terminar: así ninguna comprobación posterior
        # intenta un envío real de correo.
        page.alert_enabled.setChecked(False)
        page._save()
        check(problems, "se puede desactivar", s.get("alert_email_enabled"),
              False)
        win.close()

        db.close()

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
