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
"""Mantenimiento: caducidad, purga automática y alertas operativas."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import Settings
from app.db import Database

# Últimas alertas registradas, para no repetir el mismo aviso en cada pasada
_last_alerts: set[str] = set()


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def mark_expired(db: Database) -> int:
    """Marca como caducados los KDM cuya validez ya pasó.

    Solo queda como red de seguridad para filas sin `valid_to`; lo normal es
    que `purge_expired` las haya borrado ya.
    """
    now = datetime.now(timezone.utc)
    changed = 0
    for row in db.query(
        "SELECT id, valid_to, title FROM kdms WHERE status IN ('new', 'matched')"
    ):
        end = _parse_dt(row["valid_to"])
        if end is not None and end < now:
            db.execute("UPDATE kdms SET status = 'expired' WHERE id = ?", (row["id"],))
            changed += 1
    if changed:
        db.log(f"{changed} KDM marcados como caducados", "warn")
    return changed


def inbox_dir(db: Database) -> Path:
    """Carpeta de KDM guardados que corresponde a **esta** base de datos.

    Se deriva de la ubicación de la base (`data/asturkdm.db` → `data/inbox`),
    no de la variable global de `ingest`: así una base temporal (pruebas,
    copias, otro equipo) nunca puede vaciar el inbox real de la aplicación.
    """
    return Path(db.path).resolve().parent / "inbox"


def _delete_kdm_files(db: Database, ids: list[int]) -> int:
    """Borra de disco los XML de esos KDM (devuelve cuántos se borraron).

    Solo toca ficheros que estén dentro del inbox de **esta** base: es la
    protección frente a una base de datos que no es la dueña de esos ficheros.
    """
    from app.config import resolve_data_path

    own = inbox_dir(db)
    removed = 0
    for kid in ids:
        row = db.get_kdm(kid)
        if row is None:
            continue
        rel = str(row["delivery_detail"] or "")
        if not rel:
            continue
        path = Path(resolve_data_path(rel))
        try:
            if not path.resolve().is_relative_to(own):
                continue  # no es suyo: no lo borramos
            if path.is_file():
                path.unlink()
                removed += 1
        except OSError:
            pass
    return removed


def purge_expired(db: Database, settings: Settings) -> tuple[int, int]:
    """Elimina los KDM en cuanto caducan: fila + XML guardado.

    Es el comportamiento del servidor: cuando la validez llega a su fecha de
    fin, la clave deja de existir. Devuelve (filas borradas, ficheros borrados).
    """
    now = datetime.now(timezone.utc)
    ids: list[int] = []
    for row in db.query("SELECT id, valid_to FROM kdms"):
        end = _parse_dt(row["valid_to"])
        if end is not None and end < now:
            ids.append(row["id"])

    files = _delete_kdm_files(db, ids)
    for kid in ids:
        # deliveries se borra en cascada (ON DELETE CASCADE)
        db.execute("DELETE FROM kdms WHERE id = ?", (kid,))

    if ids:
        db.log(
            f"Purga automática: {len(ids)} KDM caducados eliminados "
            f"({files} XML borrados de disco)",
            "warn",
        )
    return len(ids), files


def purge_orphan_files(db: Database) -> int:
    """Borra del inbox de esta base los XML que ya no referencia ningún KDM.

    El directorio se deriva de la base (`inbox_dir`), nunca de la variable
    global: si la base no es la dueña de la carpeta, no se borra nada.
    """
    from pathlib import Path

    from app.config import resolve_data_path

    own = inbox_dir(db)
    if not own.exists():
        return 0

    referenced: set[str] = set()
    for row in db.query("SELECT delivery_detail FROM kdms WHERE delivery_detail != ''"):
        path = Path(resolve_data_path(row["delivery_detail"]))
        try:
            referenced.add(str(path.resolve()).lower())
        except OSError:
            pass

    removed = 0
    for path in own.rglob("*"):
        if not path.is_file():
            continue
        if str(path.resolve()).lower() in referenced:
            continue
        try:
            path.unlink()
            removed += 1
        except OSError:
            pass
    if removed:
        db.log(f"Purga de disco: {removed} XML sin referencia eliminados", "info")
    return removed


def purge_old(db: Database, settings: Settings) -> int:
    """Borra registros antiguos (retención configurable).

    Los KDM caducados ya se eliminan solos en `purge_expired`; aquí se
    limpian los registros de entrega y el log según `purge_days`.
    """
    days = int(settings.get("purge_days", 90))

    db.execute(
        "DELETE FROM logs WHERE ts < datetime('now', ?)",
        (f"-{days} days",),
    )
    return 0


def rematch_unmatched(db: Database) -> int:
    """Vuelve a intentar casar los KDM que están sin sala.

    Mira **todos** los `screen_id IS NULL`, no solo los `status = 'new'`:
    al eliminar una sala, el `DELETE` deja sus KDM con la sala a NULL
    (FK `ON DELETE SET NULL`) pero conserva el estado antiguo («Casado»,
    «Ignorado»…), y con eso no volvían a casar ni a saltar la alerta de
    «sin sala asignada». Esos huérfanos eran el «muchas KDMs sin asignar».
    """
    from app.core.matching import match_screen

    changed = 0
    for row in db.query(
        "SELECT id, status, target_cn, target_dnq, subject, title, filename "
        "FROM kdms WHERE screen_id IS NULL"
    ):
        text = f"{row['subject'] or ''}\n{row['filename'] or ''}"
        screen, _method = match_screen(
            db, row["target_cn"], text, row["target_dnq"]
        )
        if screen is None:
            continue
        if row["status"] == "new":
            db.execute(
                "UPDATE kdms SET screen_id = ?, status = 'matched' WHERE id = ?",
                (screen["id"], row["id"]),
            )
        else:
            # Entregados, fallidos, caducados o ignorados conservan su
            # historia: solo se les devuelve la sala para que la lista no
            # los muestre «sin sala» (y no se reentreguen por su cuenta).
            db.execute(
                "UPDATE kdms SET screen_id = ? WHERE id = ?",
                (screen["id"], row["id"]),
            )
        changed += 1
    if changed:
        db.log(f"{changed} KDM sin sala casados con su sala", "info")
    return changed


def reactivate_ignored(db: Database) -> int:
    """Devuelve a «Casado» los KDM ignorados de salas que ya entregan.

    Se ignoraron cuando su sala tenía la entrega desactivada (o no existía el
    método). Si ahora la sala está activa y entrega, la KDM vuelve a la cola
    pendiente sin esperar a que nadie se acuerde de ella.
    """
    rows = db.query(
        "SELECT k.id FROM kdms k JOIN screens s ON s.id = k.screen_id "
        "WHERE k.status = 'ignored' AND s.enabled = 1 "
        "AND s.delivery_method != '' AND s.delivery_method != 'ignore'"
    )
    for row in rows:
        db.execute(
            "UPDATE kdms SET status = 'matched', delivery_msg = '' WHERE id = ?",
            (row["id"],),
        )
    if rows:
        db.log(
            f"{len(rows)} KDM ignorados vuelven a pendientes: su sala ya entrega",
            "info",
        )
    return len(rows)


def mark_future_delivered(db: Database) -> int:
    """Devuelve a «Entregado» las KDM que ya estaban en el equipo.

    Antes del 22/11/2026, cuando el equipo contestaba `licenseStatus FUTURE`
    (la KDM está cargada pero su vigencia empieza más adelante) se guardaba
    como «Error de entrega», así que se reintentaba una y otra vez sin
    necesidad. La entrega ya era correcta: se marcan como entregadas.
    """
    rows = db.query(
        "SELECT id, delivery_msg FROM kdms WHERE status = 'failed'"
    )
    fixed = 0
    for row in rows:
        text = str(row["delivery_msg"] or "")
        if "FUTURE" not in text.upper() and "todavía no es válida" not in text:
            continue
        if "confirmada en el equipo" not in text and "en estado «FUTURE»" not in text:
            continue
        db.execute(
            "UPDATE kdms SET status = 'delivered', delivered_at = COALESCE("
            "delivered_at, ?) WHERE id = ?",
            (_now(), row["id"]),
        )
        fixed += 1
    if fixed:
        db.log(
            f"{fixed} KDM ya estaban en el equipo (vigencia futura): pasan a "
            "entregadas y dejan de reintentarse",
            "info",
        )
    return fixed


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def collect_alerts(db: Database) -> list[tuple[str, str]]:
    """Devuelve [(nivel, mensaje)] con lo que necesita atención del operador."""
    alerts: list[tuple[str, str]] = []

    # 1) Salas activas sin certificado: no se podrán casar sus KDM
    for row in db.query("SELECT name FROM screens WHERE enabled = 1 AND cert_cn = ''"):
        alerts.append(("warn", f"La sala «{row['name']}» no tiene certificado X.509"))

    # 2) KDM sin sala asignada: los recién llegados y también los que
    #    quedaron huérfanos al borrar una sala (estado antiguo, sala a NULL)
    for row in db.query(
        "SELECT title, target_cn, cpl_uuid FROM kdms "
        "WHERE screen_id IS NULL AND status IN ('new', 'matched') LIMIT 50"
    ):
        title = row["title"] or (row["cpl_uuid"] or "")[:13] or "sin título"
        alerts.append(
            ("warn", f"KDM de «{title}» sin sala asignada (CN: {row['target_cn'] or '—'})")
        )

    # 3) KDM que caducan en menos de 24 horas
    now = datetime.now(timezone.utc)
    soon = now + timedelta(hours=24)
    for row in db.query(
        "SELECT k.title, k.valid_to, s.name FROM kdms k "
        "LEFT JOIN screens s ON s.id = k.screen_id "
        "WHERE k.status IN ('new', 'matched')"
    ):
        end = _parse_dt(row["valid_to"])
        if end is None:
            continue
        if now < end <= soon:
            title = row["title"] or "sin título"
            where = row["name"] or "sin sala"
            alerts.append(
                ("warn", f"KDM de «{title}» caduca pronto ({row['valid_to']}) · {where}")
            )

    return alerts


def log_new_alerts(db: Database, alerts: list[tuple[str, str]]) -> int:
    """Registra solo las alertas que no se hubieran anotado ya en la pasada anterior."""
    global _last_alerts
    current = {f"{level}|{message}" for level, message in alerts}
    fresh = current - _last_alerts
    count = 0
    for level, message in alerts:
        if f"{level}|{message}" in fresh:
            db.log(message, level)
            count += 1
    _last_alerts = current
    return count


def run(db: Database, settings: Settings) -> dict:
    """Ejecuta el ciclo completo de mantenimiento y devuelve un resumen."""
    expired = mark_expired(db)
    purged, purged_files = purge_expired(db, settings)
    orphan_files = purge_orphan_files(db)
    purge_old(db, settings)
    rematched = rematch_unmatched(db)
    reactivated = reactivate_ignored(db)
    future = mark_future_delivered(db)
    alerts = collect_alerts(db)
    logged = log_new_alerts(db, alerts)
    return {
        "expired": expired,
        "purged": purged,
        "purged_files": purged_files + orphan_files,
        "rematched": rematched,
        "reactivated": reactivated,
        "future_delivered": future,
        "alerts": len(alerts),
        "new_alerts": logged,
    }
