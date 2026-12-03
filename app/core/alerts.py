# CineKey - gestión de KDM para cines digitales.
# Copyright (C) 2026  CineKey authors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Aviso diario de KDM que caducan (equivalente a `kdmalert_*` del Catcher).

Cinema Catcher programa `kdmalert_run_at = "09:01"` con
`days_in_advance = 2`: cada mañana manda un correo con las claves que van a
caducar en los próximos días. Aquí lo mismo:

  · la hora y la antelación son ajustables (por defecto 09:01 / 2 días),
  · se envía **una vez al día** (fecha guardada en `alert_last_sent`),
  · si el envío falla se reintenta a los 10 minutos (`alert_last_attempt`),
  · si la aplicación se abre por la tarde, el aviso del día se manda igual
    (al arrancar se comprueba si toca),
  · si no hay nada por caducar no se manda correo: se marca el día y punto.

Todo es de solo lectura de la base + un correo: nunca toca los KDM.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from app.config import Settings
from app.core import notify
from app.core.maintenance import _parse_dt
from app.db import Database

#: Minutos que deben pasar entre intentos de envío fallidos.
RETRY_MINUTES = 10

DEFAULT_TIME = "09:01"


def normalize_time(value: str) -> str:
    """Cualquier texto → `HH:MM` válido (si no, la hora por defecto)."""
    text = str(value or "").strip()
    match = re.match(r"^(\d{1,2}):(\d{1,2})$", text)
    if not match:
        return DEFAULT_TIME
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        return DEFAULT_TIME
    return f"{hour:02d}:{minute:02d}"


def _alert_time(settings: Settings):
    text = normalize_time(str(settings.get("alert_email_time", DEFAULT_TIME)))
    hour, minute = int(text[:2]), int(text[3:])
    return hour, minute


def due(settings: Settings, now: datetime | None = None) -> bool:
    """¿Toca enviar el aviso de hoy? (sin enviar nada todavía)."""
    if not settings.get("alert_email_enabled", False):
        return False
    if not notify.smtp_configured(settings):
        return False

    now = now or datetime.now()  # hora local, ingenua
    if str(settings.get("alert_last_sent", "")) == now.date().isoformat():
        return False  # ya se mandó hoy

    hour, minute = _alert_time(settings)
    if (now.hour, now.minute) < (hour, minute):
        return False  # aún no ha llegado la hora

    last_attempt = str(settings.get("alert_last_attempt", "") or "")
    if last_attempt:
        try:
            attempted = datetime.fromisoformat(last_attempt)
        except ValueError:
            attempted = None
        if attempted is not None and now < attempted + timedelta(
            minutes=RETRY_MINUTES
        ):
            return False  # reintento reciente: se espera
    return True


def expiring_soon(db: Database, days: int,
                  now: datetime | None = None) -> list[dict]:
    """KDM en vigor cuya validez termina dentro de `days` días.

    Las fechas de la base están en UTC; `now` es hora local (como `due`).
    """
    now_utc = (now or datetime.now()).astimezone(timezone.utc)
    limit = now_utc + timedelta(days=max(1, int(days)))
    rows: list[dict] = []
    for row in db.query(
        "SELECT k.title, k.valid_to, s.name AS screen "
        "FROM kdms k LEFT JOIN screens s ON s.id = k.screen_id"
    ):
        end = _parse_dt(row["valid_to"])
        if end is None or not (now_utc < end <= limit):
            continue
        rows.append(
            {
                "title": str(row["title"] or "sin título"),
                "valid_to": end,
                "screen": str(row["screen"] or ""),
            }
        )
    rows.sort(key=lambda r: (r["screen"], r["valid_to"]))
    return rows


def _days_phrase(end_local: datetime, now_local: datetime) -> str:
    left = (end_local.date() - now_local.date()).days
    if left <= 0:
        return "hoy"
    if left == 1:
        return "mañana"
    return f"en {left} días"


def build_report(db: Database, days: int,
                 now: datetime | None = None) -> tuple[str, str]:
    """(asunto, cuerpo) del aviso. Vacío si no hay nada por caducar."""
    now = now or datetime.now()
    rows = expiring_soon(db, days, now)
    if not rows:
        return "", ""

    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row["screen"] or "Sin sala", []).append(row)

    n = len(rows)
    plural = "caducan" if n != 1 else "caduca"
    subject = f"CineKey: {n} KDM {plural} en los próximos {days} días"

    lines = [
        f"{n} clave(s) caducan en los próximos {days} días:",
        "",
    ]
    for screen in sorted(groups, key=lambda s: (s == "Sin sala", s)):
        lines.append(screen)
        for row in groups[screen]:
            end_local = row["valid_to"].astimezone()
            until = _days_phrase(end_local, now)
            lines.append(
                f"  · {row['title']} — hasta "
                f"{end_local.strftime('%d/%m/%Y %H:%M')} ({until})"
            )
        lines.append("")
    lines.append(
        "Renueve la clave antes de la fecha indicada: si caduca, la sala "
        "no podrá proyectar esa película."
    )
    return subject, "\n".join(lines)


def run_daily(db: Database, settings: Settings,
              now: datetime | None = None,
              send_fn=None) -> str:
    """Envía el aviso si toca. Devuelve el asunto enviado o ''.

    `send_fn` permite sustituir el envío en las pruebas; por defecto es
    `notify.send` (que devuelve '' si va bien o el error).
    """
    if not due(settings, now):
        return ""

    now = now or datetime.now()
    settings.set("alert_last_attempt", now.isoformat(timespec="seconds"))

    subject, body = build_report(
        db, int(settings.get("alert_email_days", 2)), now
    )
    if not subject:
        # Nada por caducar: no se manda correo, pero no se vuelve a mirar hoy.
        settings.set("alert_last_sent", now.date().isoformat())
        settings.save()
        return ""

    send = send_fn or notify.send
    to_address = str(settings.get("alert_email_to", "") or "").strip()
    error = send(settings, subject, body, to_address)
    if error:
        settings.save()
        db.log(f"Aviso diario fallido (reintento en {RETRY_MINUTES} min): "
               f"{error}", "error")
        return ""

    settings.set("alert_last_sent", now.date().isoformat())
    settings.save()
    db.log(f"Aviso diario enviado: {subject}", "info")
    return subject
