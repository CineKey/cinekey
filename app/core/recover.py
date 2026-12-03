# CineKey - gestión de KDM para cines digitales.
# Copyright (C) 2026  CineKey authors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Recuperación profunda del buzón (`recover_kdms_from_mailboxes` del TMS).

Dos cosas, igual que en el servidor:

  1. **XML perdidos**: la base referencia un XML (`delivery_detail`) que ya
     no está en disco → se vuelve a bajar del buzón y se escribe en su
     ruta. Es lo que hacía `recover_inbox.py`, ahora con botón.
  2. **KDM ausentes**: hay KDM en el buzón que ya no están en la base
     (borrados, base nueva, otro equipo) → se ingeren de nuevo. Los que
     llegan caducados no entran (mejora A) y los repetidos se descartan.

A propósito es una ventana **ancha** (3000 correos / 90 días), a diferencia
de la revisión automática (500 / 15 días): es una acción manual. Solo se
escribe dentro del inbox de esta base; nunca fuera.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from app.config import Settings, resolve_data_path
from app.core import fetcher, imap_client, ingest
from app.core.kdm_parser import looks_like_kdm, parse_kdm
from app.core.maintenance import inbox_dir
from app.db import Database

SCAN_LATEST = 3000
SINCE_DAYS = 90


@dataclass
class RecoverStats:
    scanned: int = 0          # correos mirados
    seen: int = 0             # ficheros KDM vistos en el buzón
    restored: int = 0         # XML devueltos a su sitio en disco
    stored: int = 0           # KDM reingeridos (no estaban en la base)
    duplicated: int = 0
    expired: int = 0          # caducados: ni entran
    still_missing: int = 0    # XML que siguen sin aparecer
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def describe(self) -> str:
        if self.errors:
            head = f"recuperación con errores: {self.errors[0][:70]}"
        else:
            head = f"{self.scanned} correos, {self.seen} KDM en el buzón"
        parts = [head]
        if self.restored:
            parts.append(f"{self.restored} XML restaurados")
        if self.stored:
            parts.append(f"{self.stored} KDM recuperados")
        if self.duplicated:
            parts.append(f"{self.duplicated} repetidos")
        if self.expired:
            parts.append(f"{self.expired} ya caducados")
        if self.still_missing:
            parts.append(f"{self.still_missing} XML aún sin encontrar")
        return ", ".join(parts)


def _missing_xmls(db: Database) -> dict[tuple[str, str, str], list[Path]]:
    """{(kdm_uuid, cpl_uuid, cn): [rutas cuyo fichero ya no existe]}."""
    own = inbox_dir(db)
    missing: dict[tuple[str, str, str], list[Path]] = {}
    for row in db.query(
        "SELECT kdm_uuid, cpl_uuid, target_cn, delivery_detail "
        "FROM kdms WHERE delivery_detail != ''"
    ):
        raw = str(row["delivery_detail"] or "")
        if not raw:
            continue
        resolved = resolve_data_path(raw)
        if resolved is None or resolved.is_file():
            continue
        # Escritura solo dentro del inbox de esta base (misma regla que
        # tiene el borrado: fuera de casa, no se toca).
        try:
            if not resolved.resolve().is_relative_to(own):
                continue
        except OSError:
            continue
        key = (
            str(row["kdm_uuid"] or ""),
            str(row["cpl_uuid"] or ""),
            str(row["target_cn"] or ""),
        )
        missing.setdefault(key, []).append(resolved)
    return missing


def recover(db: Database, settings: Settings, progress=None) -> RecoverStats:
    """Recupera del buzón los XML perdidos y los KDM ausentes."""
    stats = RecoverStats()
    report = progress or (lambda _m: None)

    missing = _missing_xmls(db)
    n_missing = sum(len(v) for v in missing.values())
    if n_missing:
        report(f"{n_missing} XML referenciados que no están en disco")

    sources = [
        r for r in db.list_sources()
        if r["enabled"] and str(r["kind"] or "imap") == "imap"
    ]
    if not sources:
        stats.errors.append("sin fuentes IMAP activas")
        return stats

    for src in sources:
        name = str(src["name"])
        report(f"«{name}»: descargando el buzón (hasta {SCAN_LATEST} correos)…")
        try:
            host, port, user, pwd, ssl, folder, auth = fetcher.credentials(db, src)
            result = imap_client.fetch_latest(
                host,
                port,
                user,
                pwd,
                ssl,
                folder,
                scan_latest=SCAN_LATEST,
                since_days=SINCE_DAYS,
                progress=report,
                auth=auth,
            )
        except Exception as exc:  # noqa: BLE001 - una fuente no tumbar la otra
            stats.errors.append(f"{name}: {exc}")
            continue
        if not result.ok:
            stats.errors.append(f"{name}: {result.error}")
            continue

        stats.scanned += result.scanned
        kdms = [f for f in result.files if looks_like_kdm(f.payload or b"")]
        stats.seen += len(kdms)
        report(f"«{name}»: {len(kdms)} KDM encontrados")

        # 1) devolver a su sitio los XML que faltan
        for item in kdms:
            info = parse_kdm(item.payload, fallback_filename=item.filename)
            if not info.parse_ok:
                continue
            key = (info.kdm_uuid, info.cpl_uuid, info.target_cn)
            for path in missing.pop(key, []):
                try:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(item.payload)
                    stats.restored += 1
                except OSError as exc:
                    stats.errors.append(f"{path.name}: {exc}")

        # 2) ingerir lo que no esté en la base (caducados no entran)
        if kdms:
            st = ingest.ingest_files(db, kdms, source_id=int(src["id"]))
            stats.stored += st.stored
            stats.duplicated += st.duplicated
            stats.expired += st.expired
            for err in st.errors[:5]:
                stats.errors.append(err)

        db.touch_source(int(src["id"]), stats.describe())

    # lo que sigue sin aparecer (puede ser más antiguo que la ventana)
    stats.still_missing = sum(len(v) for v in missing.values())
    db.log(f"Recuperación del buzón: {stats.describe()}",
           "info" if stats.ok else "warn")
    return stats
