"""¿Por qué llegan 15k KDM al día y todas caducadas?"""

from __future__ import annotations

from app.config import Settings
from app.db import Database


def main() -> int:
    db = Database(Settings().db_path)

    print("-- hoy: origen de los ficheros (sender/subject top) --")
    for r in db.conn.execute(
        "SELECT sender, COUNT(*) n FROM kdms "
        "WHERE substr(received_at,1,10) = date('now','localtime') "
        "GROUP BY sender ORDER BY n DESC LIMIT 5"
    ):
        print(f"  {r['sender']}: {r['n']}")

    print("\n-- hoy: asuntos top --")
    for r in db.conn.execute(
        "SELECT subject, COUNT(*) n FROM kdms "
        "WHERE substr(received_at,1,10) = date('now','localtime') "
        "GROUP BY subject ORDER BY n DESC LIMIT 5"
    ):
        print(f"  {r['n']:5d}  {(r['subject'] or '')[:90]}")

    print("\n-- hoy: filenames distintos vs repetidos --")
    for r in db.conn.execute(
        "SELECT COUNT(*) total, COUNT(DISTINCT filename) distintos, "
        "COUNT(DISTINCT kdm_uuid) uuids, COUNT(DISTINCT cpl_uuid) cpls, "
        "COUNT(DISTINCT target_cn) cns FROM kdms "
        "WHERE substr(received_at,1,10) = date('now','localtime')"
    ):
        print(f"  total={r['total']} filenames={r['distintos']} "
              f"uuids={r['uuids']} cpls={r['cpls']} target_cn={r['cns']}")

    print("\n-- hoy: reparto por target_cn (top) --")
    for r in db.conn.execute(
        "SELECT target_cn, COUNT(*) n FROM kdms "
        "WHERE substr(received_at,1,10) = date('now','localtime') "
        "GROUP BY target_cn ORDER BY n DESC LIMIT 5"
    ):
        print(f"  {r['target_cn']}: {r['n']}")

    print("\n-- hoy: validez (min/max) --")
    for r in db.conn.execute(
        "SELECT MIN(valid_from) a, MAX(valid_to) b, "
        "MIN(received_at) r1, MAX(received_at) r2 FROM kdms "
        "WHERE substr(received_at,1,10) = date('now','localtime')"
    ):
        print(f"  valid_from min={r['a']}  valid_to max={r['b']}")
        print(f"  received_at {r['r1']} .. {r['r2']}")

    print("\n-- emails distintos hoy (por subject+fecha) --")
    n = db.scalar(
        "SELECT COUNT(DISTINCT subject || '|' || substr(received_at,1,13)) FROM kdms "
        "WHERE substr(received_at,1,10) = date('now','localtime')"
    )
    print(f"  horas-asunto distintos = {n}")

    print("\n-- cómo va el casado: cuántos 'new' tienen pantalla --")
    for r in db.conn.execute(
        "SELECT status, COUNT(*) n, SUM(screen_id IS NOT NULL) con_sala FROM kdms "
        "GROUP BY status"
    ):
        print(f"  {r['status']}: {r['n']} (con sala: {r['con_sala']})")

    print("\n-- logs de hoy (últimos 15) --")
    for r in db.conn.execute(
        "SELECT ts, level, message FROM logs "
        "ORDER BY id DESC LIMIT 15"
    ):
        print(f"  {r['ts']} [{r['level']}] {r['message'][:110]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
