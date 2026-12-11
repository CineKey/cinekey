"""Comprueba que el mismo KDM ya no se ingiere dos veces."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import app.core.ingest as ingest_mod
from app.core.ingest import ingest_files
from app.db import Database

HERE = Path(__file__).resolve().parent
INBOX = HERE / "data" / "inbox"


class Item:
    def __init__(self, filename, payload, sender="a@b.c", subject="s", body=""):
        self.filename = filename
        self.payload = payload
        self.sender = sender
        self.subject = subject
        self.body = body
        self.date = ""


def main() -> int:
    files = sorted(INBOX.rglob("*.xml"))[:8]
    if not files:
        print("sin muestras")
        return 2

    tmp = Path(tempfile.mkdtemp(prefix="asturkdm_dedup_"))
    ingest_mod.INBOX_DIR = tmp / "inbox"
    try:
        db = Database(tmp / "t.db")
        db.init_schema()

        # Mismo adjunto llega dos veces (dos pases horarios): solo el nombre
        # original es igual, el guardado llevará horas distintas.
        items = [Item(f.name, f.read_bytes()) for f in files]

        s1 = ingest_files(db, items, source_id=None)
        n1 = db.scalar("SELECT COUNT(*) FROM kdms")
        print(f"pase 1: total={s1.total} stored={s1.stored} "
              f"duplicated={s1.duplicated} filas={n1}")

        import time
        time.sleep(1.1)  # que el nombre guardado cambie de hora/segundo
        s2 = ingest_files(db, items, source_id=None)
        n2 = db.scalar("SELECT COUNT(*) FROM kdms")
        print(f"pase 2: total={s2.total} stored={s2.stored} "
              f"duplicated={s2.duplicated} filas={n2}")

        if s2.stored != 0:
            print(f"FALLO: el 2º pase guardó {s2.stored} (debería ser 0)")
            return 1
        if n2 != n1:
            print(f"FALLO: filas {n1} -> {n2}")
            return 1

        # Mismo KDM con nombre de fichero distinto (otro remitente)
        items2 = [Item(f"otro_nombre_{f.name}", f.read_bytes()) for f in files]
        s3 = ingest_files(db, items2, source_id=None)
        n3 = db.scalar("SELECT COUNT(*) FROM kdms")
        print(f"pase 3 (nombres distintos): stored={s3.stored} "
              f"duplicated={s3.duplicated} filas={n3}")
        if s3.stored != 0:
            print(f"FALLO: con otro nombre se guardaron {s3.stored}")
            return 1

        # Fechas rellenas
        vacias = db.scalar("SELECT COUNT(*) FROM kdms WHERE valid_to = ''")
        print(f"sin valid_to: {vacias}")
        if vacias:
            print("FALLO: hay KDM sin fechas")
            return 1

        print("RESULTADO: OK")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
