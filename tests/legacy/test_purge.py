"""Prueba la purga automática: caducado → borrado (fila + XML) y huérfanos."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import app.core.ingest as ingest_mod
from app.config import Settings
from app.core import maintenance
from app.core.ingest import ingest_files
from app.db import Database


class Item:
    def __init__(self, filename, payload):
        self.filename = filename
        self.payload = payload
        self.sender = "a@b.c"
        self.subject = "s"
        self.body = ""
        self.date = ""


def main() -> int:
    here = Path(__file__).resolve().parent
    inbox = here / "data" / "inbox"
    files = sorted(inbox.rglob("*.xml"))[:4]
    if not files:
        print("sin muestras")
        return 2

    tmp = Path(tempfile.mkdtemp(prefix="asturkdm_purge_"))
    ingest_mod.INBOX_DIR = tmp / "inbox"
    try:
        db = Database(tmp / "t.db")
        db.init_schema()
        settings = Settings(tmp / "settings.json")

        items = [Item(f.name, f.read_bytes()) for f in files]
        ingest_files(db, items, source_id=None)
        n0 = db.scalar("SELECT COUNT(*) FROM kdms")
        xmls0 = list((tmp / "inbox").rglob("*.xml"))
        print(f"ingresados: {n0} filas, {len(xmls0)} XML")

        # Forzamos todas las fechas al futuro: así partimos de cero KDM
        # vigentes (las muestras reales traen fechas pasadas).
        db.execute(
            "UPDATE kdms SET valid_from = '2030-01-01T00:00:00+00:00', "
            "valid_to = '2030-12-31T00:00:00+00:00'"
        )
        db.conn.commit()

        # 1) Nada caducado → la purga no toca nada
        purged, removed = maintenance.purge_expired(db, settings)
        print(f"purga (nada caducado): filas={purged} xml={removed}")
        if purged or removed:
            print("FALLO: borró algo sin estar caducado")
            return 1

        # 2) Caducamos la mitad
        ids = [r["id"] for r in db.query("SELECT id FROM kdms ORDER BY id")]
        half = ids[: len(ids) // 2]
        for kid in half:
            db.execute(
                "UPDATE kdms SET valid_to = '2020-01-01T00:00:00+00:00' WHERE id = ?",
                (kid,),
            )
        db.conn.commit()

        purged, removed = maintenance.purge_expired(db, settings)
        n1 = db.scalar("SELECT COUNT(*) FROM kdms")
        xmls1 = list((tmp / "inbox").rglob("*.xml"))
        print(f"purga (caducados): filas={purged} xml={removed} "
              f"restan={n1} xml={len(xmls1)}")
        if purged != len(half):
            print(f"FALLO: esperaba borrar {len(half)}, borró {purged}")
            return 1
        if removed != len(half):
            print(f"FALLO: esperaba {len(half)} XML, borró {removed}")
            return 1
        if n1 != n0 - len(half) or len(xmls1) != len(xmls0) - len(half):
            print("FALLO: recuentos incoherentes")
            return 1

        # 3) Fichero huérfano (sin fila en la BD)
        orphan = tmp / "inbox" / "20200101" / "huerfano.xml"
        orphan.parent.mkdir(parents=True, exist_ok=True)
        orphan.write_bytes(files[0].read_bytes())
        orphans = maintenance.purge_orphan_files(db)
        print(f"huérfanos borrados: {orphans}")
        if orphan.exists():
            print("FALLO: el huérfano sigue ahí")
            return 1
        if orphans != 1:
            print(f"FALLO: esperaba 1 huérfano, borró {orphans}")
            return 1

        # 4) Un huérfano NO debe borrar los referenciados
        restantes = list((tmp / "inbox").rglob("*.xml"))
        stats = maintenance.run(db, settings)
        tras = list((tmp / "inbox").rglob("*.xml"))
        print(f"run(): {stats}  xml {len(restantes)} -> {len(tras)}")
        if len(tras) != len(restantes):
            print("FALLO: run() borró referenciados")
            return 1

        print("RESULTADO: OK")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
