"""Regresión: una base temporal NUNCA puede borrar el inbox real.

El bug: `purge_orphan_files` usaba el `INBOX_DIR` global (`data/inbox`)
calculando «lo referenciado» con la base de datos que lo llamara. Cualquier
base distinta de la de producción (pruebas, copias) vaciaba el inbox real.

Comprueba:
  · `inbox_dir(db)` se deriva de la ubicación de la base,
  · `purge_orphan_files` con una base temporal borra 0 ficheros del inbox real,
  · `_delete_kdm_files` con una base temporal no borra nada fuera de la suya.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from app.core import maintenance
from app.db import Database

HERE = Path(__file__).resolve().parent
REAL_INBOX = HERE / "data" / "inbox"


def main() -> int:
    problems: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="asturkdm_isolation_"))
    try:
        # --- base temporal -------------------------------------------------
        db = Database(tmp / "t.db")
        db.init_schema()

        # 1) inbox_dir se deriva de la base, no del global
        derived = maintenance.inbox_dir(db)
        print(f"inbox_dir(base temporal) = {derived}")
        if derived != (tmp / "inbox").resolve():
            problems.append(f"esperaba {tmp / 'inbox'}, llegó {derived}")
        if derived == REAL_INBOX.resolve():
            problems.append("la base temporal apunta al inbox real")

        real_before = sorted(p for p in REAL_INBOX.rglob("*.xml"))
        print(f"XML en el inbox real antes: {len(real_before)}")
        if not real_before:
            print("AVISO: no hay XML en el inbox real; el test no puede "
                  "demostrar el aislamiento con muestras.")
            return 2

        # 2) purge_orphan_files con la base temporal → 0 borrados en el real
        #    (la base temporal no referencia nada: antes esto borraba todo)
        removed = maintenance.purge_orphan_files(db)
        print(f"purge_orphan_files(base temporal) borró: {removed}")
        if removed != 0:
            problems.append(f"borró {removed} ficheros de la carpeta equivocada")

        real_after = sorted(p for p in REAL_INBOX.rglob("*.xml"))
        if len(real_after) != len(real_before):
            problems.append(
                f"el inbox real cambió: {len(real_before)} → {len(real_after)}"
            )

        # 3) _delete_kdm_files con la base temporal que apunta a un XML real
        #    → no debe poder borrarlo (no es suyo)
        victim = real_before[0]
        rel = str(victim.relative_to(HERE)).replace("\\", "/")
        db.execute(
            "INSERT INTO kdms (kdm_uuid, cpl_uuid, title, filename, "
            "delivery_detail, status, valid_to) VALUES (?,?,?,?,?,?,?)",
            ("u", "c", "t", "f.xml", rel, "pending",
             "2099-01-01T00:00:00+00:00"),
        )
        kid = int(db.scalar("SELECT id FROM kdms LIMIT 1"))
        n = maintenance._delete_kdm_files(db, [kid])
        print(f"_delete_kdm_files(base temporal) borró: {n}")
        if n != 0:
            problems.append("la base temporal borró un XML ajeno")
        if not victim.is_file():
            problems.append(f"desapareció el XML real: {victim.name}")

        # 4) la dueña sí puede borrar el suyo (dentro de su propio inbox)
        own_inbox = tmp / "inbox"
        own_file = own_inbox / "20200101" / "prueba.xml"
        own_file.parent.mkdir(parents=True, exist_ok=True)
        own_file.write_text("<kdm/>", encoding="utf-8")
        db.execute(
            "INSERT INTO kdms (kdm_uuid, cpl_uuid, title, filename, "
            "delivery_detail, status, valid_to) VALUES (?,?,?,?,?,?,?)",
            ("u2", "c2", "t2", "f2.xml",
             str(own_file), "pending", "2099-01-01T00:00:00+00:00"),
        )
        kid2 = int(db.scalar("SELECT id FROM kdms ORDER BY id DESC LIMIT 1"))
        n2 = maintenance._delete_kdm_files(db, [kid2])
        print(f"_delete_kdm_files(base dueña) borró: {n2}")
        if n2 != 1 or own_file.exists():
            problems.append("la dueña no pudo borrar su propio XML")

        db.close()

        if problems:
            for p in problems:
                print(f"FALLO: {p}")
            return 1
        print("RESULTADO: OK")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
