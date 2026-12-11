"""Comprueba si las 15k de hoy son realmente claves distintas o reenvíos."""

from __future__ import annotations

from app.config import Settings
from app.db import Database


def main() -> int:
    db = Database(Settings().db_path)
    hoy = "substr(received_at,1,10) = date('now','localtime')"

    print("-- validez vacía --")
    for r in db.conn.execute(
        f"SELECT CASE WHEN valid_to='' OR valid_to IS NULL THEN 'vacía' "
        f"ELSE 'con fecha' END v, COUNT(*) n FROM kdms WHERE {hoy} GROUP BY v"
    ):
        print(f"  {r['v']}: {r['n']}")

    print("\n-- ¿el mismo uuid con filenames distintos? --")
    for r in db.conn.execute(
        f"SELECT kdm_uuid, COUNT(*) n, COUNT(DISTINCT filename) f, "
        f"COUNT(DISTINCT sender) s FROM kdms WHERE {hoy} "
        f"GROUP BY kdm_uuid ORDER BY n DESC LIMIT 3"
    ):
        print(f"  {r['kdm_uuid'][:16]}… filas={r['n']} filenames={r['f']} "
              f"senders={r['s']}")

    print("\n-- hoy: filas por uuid (distribución) --")
    for r in db.conn.execute(
        f"SELECT n, COUNT(*) FROM (SELECT kdm_uuid, COUNT(*) n FROM kdms "
        f"WHERE {hoy} GROUP BY kdm_uuid) GROUP BY n ORDER BY n DESC LIMIT 8"
    ):
        print(f"  {r['n']} filas por uuid: {r['COUNT(*)']} uuids")

    print("\n-- ¿emails duplicados? subject+sender+hora --")
    for r in db.conn.execute(
        f"SELECT COUNT(*) total, COUNT(DISTINCT sender||'|'||subject||'|'"
        f"||substr(received_at,1,13)) distintos FROM kdms WHERE {hoy}"
    ):
        print(f"  filas={r['total']} grupos email={r['distintos']}")

    print("\n-- cuántos emails por hora hoy --")
    for r in db.conn.execute(
        f"SELECT substr(received_at,12,2) h, COUNT(DISTINCT sender||subject||"
        f"substr(received_at,1,14)) emails, COUNT(*) kdms FROM kdms WHERE {hoy} "
        f"GROUP BY h ORDER BY h"
    ):
        print(f"  {r['h']}h: {r['emails']} emails -> {r['kdms']} KDM")

    print("\n-- tablas de logs: columnas --")
    cols = [c[1] for c in db.conn.execute("PRAGMA table_info(logs)")]
    print(f"  {cols}")
    for r in db.conn.execute("SELECT * FROM logs ORDER BY rowid DESC LIMIT 8"):
        print(f"  {tuple(r)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
