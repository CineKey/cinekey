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
"""Importación manual de KDM: un .zip (o una carpeta) cuando el correo falla.

Mismo camino que cualquier otra fuente: los XML se descomprimen, se parsean,
se casan con las salas y se guardan vía `ingest.ingest_files`, de modo que la
deduplicación y la purga por caducidad actúan igual que con el correo.

Plan B pensado para cuando el IMAP no responde o el distribuidor manda los
KDM por otra vía (USB, mensajería, carpeta compartida).
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path

from app.core.imap_client import (
    MAX_XML_BYTES,
    MAX_ZIP_ENTRIES,
    FoundFile,
)
from app.core.ingest import IngestStats, ingest_files
from app.db import Database

EXTENSIONS = (".xml", ".zip")


@dataclass
class ImportResult:
    """Resultado de una importación manual."""
    read: int = 0                 # ficheros (.xml o .zip) que se intentaron leer
    pending: int = 0              # XML que salieron de ahí (antes de ingestar)
    stats: IngestStats = field(default_factory=IngestStats)
    errors: list[str] = field(default_factory=list)


def _is_junk(path: Path) -> bool:
    name = path.name
    return name.startswith(".") or name.startswith("~$")


def collect(paths) -> tuple[list[FoundFile], int, list[str]]:
    """Pasa ficheros/carpetas a XML listos para ingestar.

    Devuelve (ficheros, nº de ficheros leídos, errores). Solo lectura: no
    borra ni mueve nada de donde vinieron los KDM.
    """
    pending: list[FoundFile] = []
    errors: list[str] = []
    read = 0

    # Los directorios primero a planos: un .zip dentro de una carpeta cuenta
    # como fichero, y su interior se expande abajo igual que un .zip suelto.
    files: list[Path] = []
    for raw in paths:
        p = Path(str(raw)).expanduser()
        if p.is_dir():
            try:
                found = sorted(c for c in p.rglob("*")
                               if c.is_file() and not _is_junk(c))
            except OSError as exc:
                errors.append(f"{p}: no se pudo leer la carpeta ({exc})")
                continue
            files.extend(found)
        elif p.is_file():
            files.append(p)
        else:
            errors.append(f"{p}: no existe")

    for path in files:
        if path.suffix.lower() not in EXTENSIONS:
            errors.append(f"{path.name}: extensión no admitida (solo .zip / .xml)")
            continue
        try:
            payload = path.read_bytes()
        except OSError as exc:
            errors.append(f"{path.name}: no se pudo leer ({exc})")
            continue
        read += 1

        if path.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(BytesIO(payload)) as zf:
                    names = zf.namelist()
                    if len(names) > MAX_ZIP_ENTRIES:
                        errors.append(
                            f"{path.name}: el ZIP tiene más de "
                            f"{MAX_ZIP_ENTRIES} entradas y se omite"
                        )
                        continue
                    inner = [n for n in names
                             if n.lower().endswith(".xml") and not n.endswith("/")]
                    if not inner:
                        errors.append(f"{path.name}: el ZIP no contiene XML")
                        continue
                    for name in inner:
                        with zf.open(name) as handle:
                            data = handle.read(MAX_XML_BYTES + 1)
                        if len(data) > MAX_XML_BYTES:
                            errors.append(
                                f"{path.name}: «{name}» supera los 20 MB y "
                                "se omite"
                            )
                            continue
                        pending.append(
                            FoundFile(filename=Path(name).name, payload=data)
                        )
            except zipfile.BadZipFile:
                errors.append(f"{path.name}: ZIP ilegible")
        else:
            pending.append(FoundFile(filename=path.name, payload=payload))

    return pending, read, errors


def import_paths(db: Database, paths, progress=None) -> ImportResult:
    """Ingesta los KDM de `paths` (ficheros .zip/.xml o carpetas)."""

    def report(text: str) -> None:
        if progress:
            try:
                progress(text)
            except Exception:
                pass

    result = ImportResult()
    pending, read, errors = collect(paths)
    result.read = read
    result.pending = len(pending)
    result.errors = errors

    if not pending:
        if not errors:
            result.errors.append("No se encontraron ficheros KDM")
        return result

    report(f"Procesando {len(pending)} KDM…")
    result.stats = ingest_files(db, pending, source_id=None, progress=progress)
    return result
