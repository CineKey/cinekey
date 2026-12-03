"""Regresión: los KDM huérfanos de una sala borrada vuelven a casar.

El bug que veía el cine: «hay muchas KDMs sin asignar». Al borrar una sala,
el `DELETE` dejaba sus KDM con `screen_id = NULL` (FK `ON DELETE SET NULL`)
pero conservaba el estado antiguo («Casado», «Ignorado»), y tanto
`rematch_unmatched` como `collect_alerts` solo miraban `status = 'new'`.
Resultado: KDM con un CN que sí coincidía con una sala viva se quedaban
«sin sala» para siempre y no avisaban.

Comprueba:
  · `delete_screen` devuelve a «Recibido» los pendientes y conserva la
    historia de entregados/fallidos,
  · `rematch_unmatched` recasa cualquier `screen_id IS NULL`,
  · los entregados recuperan la sala pero NO se reentregan,
  · `collect_alerts` avisa de los que siguen sin sala.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from app.core import maintenance
from app.db import Database


def add_screen(db: Database, name: str, cn: str, serial: str = "") -> int:
    return db.execute(
        "INSERT INTO screens (name, serial, cert_cn, delivery_method, enabled) "
        "VALUES (?, ?, ?, 'direct', 1)",
        (name, serial, cn),
    )


def add_kdm(db: Database, title: str, cn: str, screen_id: int | None,
            status: str) -> int:
    return db.execute(
        "INSERT INTO kdms (kdm_uuid, cpl_uuid, title, filename, subject, "
        "target_cn, screen_id, status, valid_to) "
        "VALUES (?, ?, ?, ?, '', ?, ?, ?, ?)",
        (f"kdm-{title}", f"cpl-{title}", title, f"{title}.xml", cn,
         screen_id, status, "2099-01-01T00:00:00+00:00"),
    )


def main() -> int:
    problems: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="cinekey_rematch_"))
    try:
        db = Database(tmp / "t.db")
        db.init_schema()

        sala1 = add_screen(db, "Sala 1", "CN-SALA1", "CAT745-0001")
        add_screen(db, "Sala 2", "CN-SALA2", "CAT745-0002")

        pendiente = add_kdm(db, "Pendiente", "CN-SALA1", sala1, "matched")
        entregado = add_kdm(db, "Entregado", "CN-SALA1", sala1, "delivered")

        # --- 1) borrar la sala ------------------------------------------
        db.delete_screen(sala1)
        row = db.one("SELECT screen_id, status FROM kdms WHERE id = ?", (pendiente,))
        print(f"pendiente tras borrar sala: screen_id={row['screen_id']} "
              f"status={row['status']}")
        if row["screen_id"] is not None or row["status"] != "new":
            problems.append("el pendiente no volvió a «Recibido» sin sala")

        row = db.one("SELECT screen_id, status FROM kdms WHERE id = ?", (entregado,))
        print(f"entregado tras borrar sala: screen_id={row['screen_id']} "
              f"status={row['status']}")
        if row["screen_id"] is not None:
            problems.append("el entregado conservó una sala que ya no existe")
        if row["status"] != "delivered":
            problems.append("el entregado perdió su estado histórico")

        # --- 2) alerta mientras no haya sala que case --------------------
        alerts = [msg for _lvl, msg in maintenance.collect_alerts(db)]
        sin_sala = [a for a in alerts if "sin sala asignada" in a]
        print(f"alertas «sin sala»: {len(sin_sala)}")
        if not any("Pendiente" in a for a in sin_sala):
            problems.append("no avisa del KDM pendiente sin sala")
        if any("Entregado" in a for a in sin_sala):
            problems.append("avisa de un KDM entregado (solo ruido)")

        # --- 3) recasado: sin sala que case → no cambia nada -------------
        changed = maintenance.rematch_unmatched(db)
        print(f"recasado sin sala compatible: {changed}")
        if changed != 0:
            problems.append(f"casó {changed} KDM sin ninguna sala compatible")

        # --- 4) se vuelve a dar de alta la sala con el mismo CN ----------
        sala1b = add_screen(db, "Sala 1 (nueva)", "CN-SALA1", "CAT745-0001")
        changed = maintenance.rematch_unmatched(db)
        print(f"recasado con la sala nueva: {changed}")
        if changed != 2:
            problems.append(f"esperaba recasar 2 KDM, recasó {changed}")

        row = db.one("SELECT screen_id, status FROM kdms WHERE id = ?", (pendiente,))
        if row["screen_id"] != sala1b or row["status"] != "matched":
            problems.append(
                f"el pendiente no quedó casado con la sala nueva "
                f"(screen_id={row['screen_id']} status={row['status']})"
            )
        row = db.one("SELECT screen_id, status FROM kdms WHERE id = ?", (entregado,))
        if row["screen_id"] != sala1b:
            problems.append("el entregado no recuperó la sala por su CN")
        if row["status"] != "delivered":
            problems.append("el recasado reabrió un KDM ya entregado (se reenviaría)")

        # --- 5) estado legado: matched con screen_id NULL -----------------
        # Así quedaron las 30 KDM reales (el DELETE antiguo no tocaba status).
        legacy = add_kdm(db, "Legado", "CN-SALA2", None, "matched")
        changed = maintenance.rematch_unmatched(db)
        print(f"recasado de un «matched» legado: {changed}")
        row = db.one("SELECT screen_id, status FROM kdms WHERE id = ?", (legacy,))
        if row["screen_id"] is None or row["status"] != "matched":
            problems.append("un «matched» legado sin sala no se recasó")

        # --- 6) ya no quedan alertas «sin sala» --------------------------
        alerts = [msg for _lvl, msg in maintenance.collect_alerts(db)]
        sin_sala = [a for a in alerts if "sin sala asignada" in a]
        print(f"alertas «sin sala» al final: {len(sin_sala)}")
        if sin_sala:
            problems.append(f"quedan alertas sin sala: {sin_sala}")

        # --- 7) «Ignorados»: solo vuelven si su sala ya entrega -----------
        sala_ign = db.execute(
            "INSERT INTO screens (name, cert_cn, delivery_method, enabled) "
            "VALUES ('Sala 3', 'CN-SALA3', 'ignore', 1)"
        )
        ignored_off = add_kdm(db, "IgnoradaOff", "CN-SALA3", sala_ign, "ignored")
        ignored_on = add_kdm(db, "IgnoradaOn", "CN-SALA1", sala1b, "ignored")
        reactivated = maintenance.reactivate_ignored(db)
        print(f"reactivados: {reactivated}")
        if reactivated != 1:
            problems.append(f"esperaba reactivar 1 KDM ignorado, reactivó {reactivated}")
        row = db.one("SELECT status FROM kdms WHERE id = ?", (ignored_on,))
        if row["status"] != "matched":
            problems.append(
                "el ignorado de una sala que entrega no volvió a «Casado»"
            )
        row = db.one("SELECT status FROM kdms WHERE id = ?", (ignored_off,))
        if row["status"] != "ignored":
            problems.append(
                "reactivó un ignorado de una sala con entrega desactivada"
            )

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
