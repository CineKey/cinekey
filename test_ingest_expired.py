"""Mejora A: un KDM que llega ya caducado no se ingiere.

Comprueba:
  · `_already_expired` con fechas reales (futuro / pasado / zona / basura),
  · la ingest no guarda la fila ni escribe el XML si la clave ya venció,
  · una clave en vigor sí entra normalmente (no rompe lo demás),
  · el contador sale en el resumen (`SourceSummary.describe`).
"""

from __future__ import annotations

import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import app.core.ingest as ingest_mod
from app.core.fetcher import SourceSummary
from app.core.ingest import _already_expired, ingest_files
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


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _set_after(payload: bytes, when: datetime) -> tuple[bytes, int]:
    """Fija `NotValidAfter` del XML a `when`. Devuelve (payload, nº cambios)."""
    import re

    text = payload.decode("utf-8", errors="replace")
    new_text, n = re.subn(
        r"(<[^<]*NotValidAfter[^>]*>)[^<]*(</)",
        rf"\g<1>{_iso(when)}\g<2>", text, count=1,
    )
    return new_text.encode("utf-8"), n


def main() -> int:
    problems: list[str] = []
    now = datetime.now(timezone.utc)

    # --- 1) el filtro de fechas -----------------------------------------
    cases = [
        ("futuro", _iso(now + timedelta(days=5)), False),
        ("pasado", _iso(now - timedelta(days=5)), True),
        ("ahora", _iso(now - timedelta(seconds=5)), True),
        ("z Z", (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"), True),
        ("sin zona", (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S"), True),
        ("vacío", "", False),
        ("basura", "no-fecha", False),
    ]
    for name, value, want in cases:
        got = _already_expired(value)
        mark = "ok " if got == want else "FALLO"
        print(f"  {mark} {name}: {value!r} → {got}")
        if got != want:
            problems.append(f"_already_expired({name}) = {got}, esperaba {want}")

    # --- 2) la ingest real ----------------------------------------------
    files = sorted(INBOX.rglob("*.xml"))[:6]
    if not files:
        print("sin muestras en data/inbox")
        return 2

    tmp = Path(tempfile.mkdtemp(prefix="asturkdm_expired_"))
    ingest_mod.INBOX_DIR = tmp / "inbox"
    try:
        db = Database(tmp / "t.db")
        db.init_schema()

        # a) una clave en vigor (NotValidAfter en el futuro, sea cual sea
        #    el fichero de muestra: el del buzón puede caducar hoy mismo)
        ok_payload = files[0].read_bytes()
        ok_payload, n_ok = _set_after(ok_payload, now + timedelta(days=30))
        if n_ok != 1:
            print(f"AVISO: no encontré NotValidAfter para fijar (n={n_ok})")
        st_ok = ingest_files(db, [Item(files[0].name, ok_payload)])
        print(f"\nen vigor: stored={st_ok.stored} expired={st_ok.expired} "
              f"dup={st_ok.duplicated} rej={st_ok.rejected}")
        if st_ok.stored != 1:
            problems.append(f"la clave en vigor no se guardó ({st_ok.stored})")

        # b) la misma clave con NotValidAfter en el pasado → caducada
        expired_payload, n = _set_after(ok_payload, now - timedelta(days=30))
        if n != 1:
            print(f"AVISO: no encontré NotValidAfter para manipular (n={n})")
        else:
            st_exp = ingest_files(db, [Item("caducado_kdm.xml", expired_payload)])
            print(f"caducada: stored={st_exp.stored} expired={st_exp.expired}")
            if st_exp.expired != 1:
                problems.append(
                    f"la caducada no se contó (expired={st_exp.expired})"
                )
            if st_exp.stored != 0:
                problems.append("la caducada SÍ se guardó en la base")

        # la base: solo la clave en vigor
        total = int(db.scalar("SELECT COUNT(*) FROM kdms"))
        print(f"filas en la base: {total}")
        if total != st_ok.stored:
            problems.append(f"debería haber {st_ok.stored} filas, hay {total}")

        # el disco: solo el XML de la clave en vigor (la caducada ni se escribe)
        xmls = list((tmp / "inbox").rglob("*.xml"))
        print(f"XML escritos: {len(xmls)}")
        if len(xmls) != st_ok.stored:
            problems.append(
                f"se escribieron {len(xmls)} XML, esperaba {st_ok.stored}"
            )
        if any("caducado" in p.name for p in xmls):
            problems.append("el KDM caducado dejó su XML en disco")

        # --- 3) el contador en el resumen --------------------------------
        s = SourceSummary(source_id=1, scanned=10, stored=1, expired=3)
        desc = s.describe()
        print(f"resumen: {desc}")
        if "3 ya caducados" not in desc:
            problems.append(f"el resumen no muestra los caducados: {desc}")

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
