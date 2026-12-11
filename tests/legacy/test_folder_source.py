"""Prueba de la fuente de carpeta vigilada sin tocar la BD de producción.

Crea una BD temporal, monta una carpeta con KDM reales de data/inbox y
comprueba: 1ª pasada ingiere, 2ª pasada no repite, y un fichero nuevo sí.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from app.core import fetcher
from app.core.folder_source import scan_folder
from app.db import Database

HERE = Path(__file__).resolve().parent
INBOX = HERE / "data" / "inbox"


def sample_files(limit: int = 6) -> list[Path]:
    return sorted(INBOX.rglob("*.xml"))[:limit]


def main() -> int:
    if not INBOX.exists():
        print("NO_INBOX: no hay data/inbox con qué probar")
        return 2

    samples = sample_files()
    if not samples:
        print("NO_SAMPLES: no hay XML en data/inbox")
        return 2

    tmp = Path(tempfile.mkdtemp(prefix="asturkdm_watch_"))
    watch = tmp / "watched"
    watch.mkdir(parents=True)
    # El ingestor guarda una copia en data/inbox: lo redirijo a la carpeta
    # temporal para no ensuciar los datos reales.
    import app.core.ingest as ingest_mod
    ingest_mod.INBOX_DIR = tmp / "inbox"
    try:
        db = Database(tmp / "test.db")
        db.init_schema()
        sid = db.save_source(
            {"name": "Carpeta de prueba", "kind": "folder", "watch_path": str(watch),
             "enabled": 1}
        )

        # -- 1ª pasada: carpeta con N ficheros --------------------------------
        for path in samples:
            shutil.copy2(path, watch / path.name)

        s1 = scan_folder(db, sid, str(watch))
        n1 = db.scalar("SELECT COUNT(*) FROM kdms")
        print(f"p1: ok={s1.ok} files={s1.files} skipped={s1.skipped} "
              f"stored={s1.stats.stored if s1.stats else None} kdms={n1}")
        if not s1.ok:
            print(f"  ERROR: {s1.error}")
            return 1

        # -- 2ª pasada: nada nuevo, no debe repetir ---------------------------
        s2 = scan_folder(db, sid, str(watch))
        n2 = db.scalar("SELECT COUNT(*) FROM kdms")
        print(f"p2: ok={s2.ok} files={s2.files} skipped={s2.skipped} kdms={n2}")
        if not s2.ok:
            print(f"  ERROR: {s2.error}")
            return 1
        if s2.files != 0:
            print("  FALLO: la 2ª pasada releyó ficheros ya vistos")
            return 1
        if n2 != n1:
            print(f"  FALLO: kdms cambió {n1} → {n2}")
            return 1

        # -- 3ª pasada: un fichero nuevo --------------------------------------
        extra = samples[0]
        target = watch / f"nuevo_{extra.name}"
        shutil.copy2(extra, target)
        import time
        time.sleep(2.1)  # supera STABLE_SECONDS
        s3 = scan_folder(db, sid, str(watch))
        n3 = db.scalar("SELECT COUNT(*) FROM kdms")
        print(f"p3: ok={s3.ok} files={s3.files} skipped={s3.skipped} kdms={n3}")
        if not s3.ok:
            print(f"  ERROR: {s3.error}")
            return 1
        if s3.files != 1:
            print(f"  FALLO: se esperaba 1 fichero nuevo, hubo {s3.files}")
            return 1

        # -- 4ª pasada: carpeta inexistente -----------------------------------
        bad = scan_folder(db, sid, str(tmp / "no_existe"))
        print(f"p4: ok={bad.ok} error={bad.error}")
        if bad.ok:
            print("  FALLO: una carpeta inexistente no debe dar ok")
            return 1

        # -- integración con el buscador de fuentes --------------------------
        from app.config import Settings
        summaries = fetcher.fetch_sources(db, Settings(tmp / "settings.json"),
                                          source_ids=[sid])
        if not summaries:
            print("  FALLO: fetch_sources no devolvió resumen")
            return 1
        sm = summaries[0]
        print(f"fetch: kind={sm.kind} ok={sm.ok} desc={sm.describe()}")

        # -- migración: fuente antigua sin kind -------------------------------
        db.conn.execute(
            "UPDATE sources SET kind = 'imap' WHERE id = ?", (sid,)
        )
        db.conn.commit()
        row = db.get_source(sid)
        print(f"row: kind={row['kind']!r} watch_path={bool(row['watch_path'])}")

        print("RESULTADO: OK")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
