"""¿Extrae el parser las fechas de validez de los KDM reales?"""

from __future__ import annotations

import glob

from app.core.kdm_parser import parse_kdm


def main() -> int:
    files = sorted(glob.glob("data/inbox/*/*.xml"))[:6]
    if not files:
        print("sin ficheros")
        return 1
    ok_dates = 0
    for f in files:
        data = open(f, "rb").read()
        info = parse_kdm(data, fallback_filename=f.replace("\\", "/").split("/")[-1])
        print(f"{f.replace(chr(92), '/')[-55:]:55s} ok={info.parse_ok} "
              f"from={info.valid_from!r} to={info.valid_to!r} "
              f"uuid={info.kdm_uuid[:8]!r} cn={info.target_cn[:26]!r}")
        if info.valid_to:
            ok_dates += 1
    print(f"con fechas: {ok_dates}/{len(files)}")

    # ¿Hay algún KDM con fechas en la BD?
    from app.config import Settings
    from app.db import Database
    db = Database(Settings().db_path)
    r = db.conn.execute(
        "SELECT COUNT(*) n, SUM(CASE WHEN valid_to != '' THEN 1 ELSE 0 END) con "
        "FROM kdms"
    ).fetchone()
    print(f"BD: total={r['n']} con valid_to={r['con']}")
    for row in db.conn.execute(
        "SELECT filename, valid_from, valid_to FROM kdms WHERE valid_to != '' "
        "ORDER BY id DESC LIMIT 3"
    ):
        print(f"  ejemplo: {row['filename'][:50]!r} {row['valid_from']} .. "
              f"{row['valid_to']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
