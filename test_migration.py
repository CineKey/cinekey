"""Comprobación de la migración de fuentes sobre la BD real (solo lectura)."""

from app.config import Settings
from app.db import Database


def main() -> int:
    s = Settings()
    db = Database(s.db_path)
    db.init_schema()

    rows = db.list_sources()
    print(f"fuentes={len(rows)}")
    for r in rows:
        print(f"  id={r['id']} name={r['name']!r} kind={r['kind']!r} "
              f"host={r['imap_host']!r} watch={r['watch_path']!r} "
              f"enabled={r['enabled']}")

    cols = {x[1] for x in db.conn.execute("PRAGMA table_info(sources)")}
    print("columnas ok:", {"kind", "watch_path", "folder", "imap_host"} <= cols)
    has = db.conn.execute(
        "SELECT name FROM sqlite_master WHERE name='source_files'"
    ).fetchone()
    print("tabla source_files:", has is not None)
    print("kdms =", db.scalar("SELECT COUNT(*) FROM kdms"))
    print("pantallas =", db.scalar("SELECT COUNT(*) FROM screens"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
