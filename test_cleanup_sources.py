"""Limpia las filas falsas que test_sources_page.py insertó en la BD real."""

from app.config import Settings
from app.db import Database


def main() -> int:
    db = Database(Settings().db_path)
    db.init_schema()
    before = [dict(r) for r in db.conn.execute(
        "SELECT id, name, imap_host, username, watch_path FROM sources ORDER BY id"
    )]
    print("antes:")
    for r in before:
        print(f"  {r}")

    cur = db.conn.execute(
        "DELETE FROM sources WHERE (username = 'x@y.z' AND imap_host = 'imap.gmx.es')"
        " OR watch_path = 'C:\\kdm\\entrante'"
    )
    db.conn.commit()
    print(f"borradas: {cur.rowcount}")

    after = [dict(r) for r in db.conn.execute(
        "SELECT id, name, imap_host, username, watch_path, kind FROM sources ORDER BY id"
    )]
    print("después:")
    for r in after:
        print(f"  {r}")
    print("kdms =", db.scalar("SELECT COUNT(*) FROM kdms"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
