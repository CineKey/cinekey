"""Radiografía de los KDM recibidos: por día, por fuente y posibles duplicados."""

from __future__ import annotations

from app.config import Settings
from app.db import Database


def main() -> int:
    db = Database(Settings().db_path)
    db.init_schema()

    total = db.scalar("SELECT COUNT(*) FROM kdms")
    print(f"total kdms = {total}")

    print("\n-- por día (fecha de ingreso) --")
    for r in db.conn.execute(
        "SELECT substr(received_at, 1, 10) d, COUNT(*) n FROM kdms "
        "GROUP BY d ORDER BY d DESC LIMIT 10"
    ):
        print(f"  {r['d']}: {r['n']}")

    print("\n-- hoy por fuente --")
    for r in db.conn.execute(
        "SELECT s.name, COUNT(*) n FROM kdms k "
        "LEFT JOIN sources s ON s.id = k.source_id "
        "WHERE substr(k.received_at, 1, 10) = date('now', 'localtime') "
        "GROUP BY s.name ORDER BY n DESC"
    ):
        print(f"  {r['name']}: {r['n']}")

    print("\n-- duplicados por KDM-UUID --")
    for r in db.conn.execute(
        "SELECT kdm_uuid, COUNT(*) n FROM kdms WHERE kdm_uuid != '' "
        "GROUP BY kdm_uuid HAVING n > 1 ORDER BY n DESC LIMIT 5"
    ):
        print(f"  {r['kdm_uuid']}: {r['n']}")
    dup = db.scalar(
        "SELECT COUNT(*) FROM (SELECT kdm_uuid FROM kdms WHERE kdm_uuid != '' "
        "GROUP BY kdm_uuid HAVING COUNT(*) > 1)"
    )
    print(f"  uuids repetidos = {dup}")

    print("\n-- hoy: por CPL (si se repite mucho, es la misma clave) --")
    for r in db.conn.execute(
        "SELECT cpl_uuid, COUNT(*) n FROM kdms "
        "WHERE substr(received_at, 1, 10) = date('now', 'localtime') "
        "GROUP BY cpl_uuid ORDER BY n DESC LIMIT 5"
    ):
        print(f"  {r['cpl_uuid']}: {r['n']}")

    print("\n-- hoy: válidos hoy / caducados --")
    for r in db.conn.execute(
        "SELECT CASE "
        " WHEN valid_to < datetime('now') THEN 'caducado' "
        " WHEN valid_from > datetime('now') THEN 'futuro' "
        " ELSE 'vigente' END estado, COUNT(*) n FROM kdms "
        "WHERE substr(received_at, 1, 10) = date('now', 'localtime') "
        "GROUP BY estado"
    ):
        print(f"  {r['estado']}: {r['n']}")

    print("\n-- estado de entrega --")
    for r in db.conn.execute(
        "SELECT status, COUNT(*) n FROM kdms GROUP BY status ORDER BY n DESC"
    ):
        print(f"  {r['status']}: {r['n']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
