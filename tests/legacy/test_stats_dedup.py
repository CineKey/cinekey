"""Confirma las dos sospechas: dedup roto por el nombre y validez vacía."""

from __future__ import annotations

from app.config import Settings
from app.db import Database


def main() -> int:
    db = Database(Settings().db_path)
    hoy = "substr(received_at,1,10) = date('now','localtime')"

    print("-- ¿cuántas combinaciones únicas (uuid, cpl, cn) hay hoy? --")
    for r in db.conn.execute(
        f"SELECT COUNT(*) filas, COUNT(DISTINCT kdm_uuid||'|'||cpl_uuid||'|'"
        f"||target_cn) comb, COUNT(DISTINCT filename) filenames FROM kdms WHERE {hoy}"
    ):
        print(f"  filas={r['filas']} combinaciones={r['comb']} "
              f"filenames={r['filenames']}")

    print("\n-- muestra: 3 filas del mismo uuid (a ver los filenames) --")
    for r in db.conn.execute(
        f"SELECT id, kdm_uuid, filename, received_at, valid_from, valid_to "
        f"FROM kdms WHERE {hoy} ORDER BY kdm_uuid, id LIMIT 4"
    ):
        print(f"  id={r['id']} uuid={r['kdm_uuid'][:12]}… "
              f"file={r['filename'][:60]!r} rec={r['received_at']} "
              f"val={r['valid_from']!r}..{r['valid_to']!r}")

    print("\n-- validez: hoy vs ayer vs todo --")
    for label, where in [
        ("hoy", hoy),
        ("ayer", "substr(received_at,1,10) = date('now','localtime','-1 day')"),
        ("todo", "1=1"),
    ]:
        r = db.conn.execute(
            f"SELECT COUNT(*) n, SUM(CASE WHEN valid_to='' OR valid_to IS NULL "
            f"THEN 1 ELSE 0 END) vacias, SUM(CASE WHEN kdm_uuid<>'' "
            f"AND kdm_uuid IS NOT NULL THEN 1 ELSE 0 END) ok "
            f"FROM kdms WHERE {where}"
        ).fetchone()
        print(f"  {label}: n={r['n']} valid_to vacío={r['vacias']} "
              f"parse_ok={r.get('ok') if hasattr(r, 'get') else r['ok']}")

    print("\n-- ¿el parser extrae fechas? prueba con un fichero real --")
    import glob
    from app.core.kdm_parser import parse_kdm
    files = sorted(glob.glob("data/inbox/*/*.xml"))[:3]
    for f in files:
        data = open(f, "rb").read()
        info = parse_kdm(data, fallback_filename=f.split("\\")[-1])
        print(f"  {f.split(chr(92))[-1][:45]!r}: ok={info.parse_ok} "
              f"from={info.valid_from!r} to={info.valid_to!r} "
              f"uuid={info.kdm_uuid[:10]!r} cn={info.target_cn[:30]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
