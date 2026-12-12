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
"""Ingesta: recibe ficheros KDM, los parsea, los casa con salas y los guarda."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from app.config import store_path
from app.core.kdm_parser import looks_like_kdm, parse_kdm
from app.core.matching import match_screen
from app.db import Database

from app.config import DATA_DIR

INBOX_DIR = DATA_DIR / "inbox"


@dataclass
class IngestStats:
    total: int = 0
    stored: int = 0
    duplicated: int = 0
    rejected: int = 0
    expired: int = 0
    matched: int = 0
    unmatched: int = 0
    errors: list[str] = field(default_factory=list)


def _store_raw(data: bytes, filename: str, when: str) -> Path:
    day = datetime.now().strftime("%Y%m%d")
    target_dir = INBOX_DIR / day
    target_dir.mkdir(parents=True, exist_ok=True)
    safe = "".join(c for c in filename if c not in '\\/:*?"<>|').strip() or "kdm.xml"
    path = target_dir / f"{when.replace(':', '')}_{safe}"
    counter = 1
    while path.exists():
        path = target_dir / f"{when.replace(':', '')}_{counter}_{safe}"
        counter += 1
    path.write_bytes(data)
    return path


def _already_expired(valid_to: str) -> bool:
    """¿La clave ya estaba vencida cuando llegó?

    Una fecha que no se pueda leer no se descarta: mejor dejarla pasar y
    que la purga la quite después.
    """
    text = str(valid_to or "").strip().replace("Z", "+00:00")
    if not text:
        return False
    try:
        end = datetime.fromisoformat(text)
    except ValueError:
        return False
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    return end.astimezone(timezone.utc) <= datetime.now(timezone.utc)


def ingest_files(db: Database, files, source_id: int | None = None,
                 progress=None) -> IngestStats:
    """files: iterable de FoundFile (filename, payload, sender, subject, date).

    `progress(texto)` es opcional: recibe un mensaje cada pocos ficheros.
    """

    def report(text: str) -> None:
        if progress:
            try:
                progress(text)
            except Exception:
                pass

    stats = IngestStats()
    when = datetime.now().isoformat(timespec="seconds")
    files = list(files)

    for index, item in enumerate(files, start=1):
        if index % 25 == 0 or index == len(files):
            report(f"Procesando KDM {index}/{len(files)}…")
        stats.total += 1
        payload = getattr(item, "payload", b"") or b""
        filename = getattr(item, "filename", "") or "kdm.xml"

        if not looks_like_kdm(payload):
            stats.rejected += 1
            continue

        info = parse_kdm(payload, fallback_filename=filename)
        if not info.parse_ok:
            stats.rejected += 1
            stats.errors.append(f"{filename}: {info.error}")
            continue

        # Ya caducado: no entra ni a la base ni al disco (mejora A).
        # Es el comportamiento del servidor: una clave vencida no existe.
        if _already_expired(info.valid_to):
            stats.expired += 1
            continue

        if db.kdm_exists(info.kdm_uuid, info.cpl_uuid, info.target_cn, filename):
            stats.duplicated += 1
            continue

        # Casado: primero por CN del certificado, después por serie/sala
        # mencionadas en el asunto o el cuerpo del correo.
        mail_text = "\n".join(
            [
                str(getattr(item, "subject", "") or ""),
                str(getattr(item, "body", "") or ""),
            ]
        )
        screen, method = match_screen(
            db, info.target_cn, mail_text, info.target_dnq
        )
        if screen is None:
            status = "new"
            stats.unmatched += 1
        else:
            status = "matched"
            stats.matched += 1
            if method == "text":
                db.log(
                    f"KDM «{info.title or filename}» casado con la sala "
                    f"«{screen['name']}» por número de serie del correo",
                    "warn",
                )

        path = _store_raw(payload, filename, when)

        db.save_kdm(
            {
                "kdm_uuid": info.kdm_uuid,
                "cpl_uuid": info.cpl_uuid,
                "title": info.title,
                "filename": filename,
                "sender": getattr(item, "sender", "") or "",
                "subject": getattr(item, "subject", "") or "",
                "received_at": when,
                "valid_from": info.valid_from,
                "valid_to": info.valid_to,
                "target_cn": info.target_cn,
                "target_dnq": info.target_dnq,
                "screen_id": screen["id"] if screen else None,
                "source_id": source_id,
                "status": status,
                "delivered_at": None,
                "delivery_detail": store_path(path),
            }
        )
        stats.stored += 1

    return stats
