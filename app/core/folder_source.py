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
"""Fuente de carpeta vigilada: lee los KDM que se dejan en una carpeta local.

Útil cuando el distribuidor o el TMS deja los XML en una carpeta compartida
en lugar de enviarlos por correo. Se revisa en la misma pasada que las fuentes
IMAP (cada N minutos y con «Buscar ahora»).

Los ficheros ya procesados no se vuelven a leer: se guardan en la tabla
`source_files` (ruta + tamaño + mtime). Si un fichero cambia, se relee; la
duplicidad real la sigue resolviendo `ingest` por UUID de KDM.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from app.core.imap_client import FoundFile, _expand_zip
from app.core.ingest import IngestStats, ingest_files
from app.db import Database

WATCH_EXTENSIONS = (".xml", ".zip")
# Margen para no coger un fichero que todavía se está copiando.
STABLE_SECONDS = 2.0


@dataclass
class FolderScan:
    files: int = 0          # ficheros leídos en esta pasada
    skipped: int = 0        # ficheros ya vistos (sin cambios)
    stats: IngestStats | None = None
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error


def _candidates(root: Path):
    """Ficheros .xml/.zip nuevos, ignorando temporales y ocultos."""
    try:
        entries = sorted(root.rglob("*"))
    except OSError as exc:
        raise ValueError(f"No se pudo leer la carpeta «{root}»: {exc}") from exc

    now = time.time()
    for path in entries:
        try:
            if not path.is_file():
                continue
            name = path.name
            if name.startswith(".") or name.startswith("~$"):
                continue
            if path.suffix.lower() not in WATCH_EXTENSIONS:
                continue
            st = path.stat()
        except OSError:
            continue
        if now - st.st_mtime < STABLE_SECONDS:
            continue  # recién tocado: se recoge en la próxima pasada
        yield path, st.st_size, st.st_mtime


def scan_folder(db: Database, source_id: int, folder_path: str,
                progress=None) -> FolderScan:
    """Lee una carpeta y entrega a `ingest` los XML que aún no se han visto."""

    def report(text: str) -> None:
        if progress:
            try:
                progress(text)
            except Exception:
                pass

    scan = FolderScan()
    raw = str(folder_path or "").strip()
    if not raw:
        scan.error = "La fuente no tiene carpeta configurada"
        return scan
    root = Path(raw).expanduser()
    if not root.is_dir():
        scan.error = f"No existe la carpeta «{root}»"
        return scan

    pending: list[FoundFile] = []
    processed: list[tuple[str, int, float]] = []

    for path, size, mtime in _candidates(root):
        key = str(path)
        if db.file_seen(source_id, key, size, mtime):
            scan.skipped += 1
            continue
        try:
            payload = path.read_bytes()
        except OSError:
            continue
        if path.suffix.lower() == ".zip":
            for inner, data in _expand_zip(path.name, payload):
                pending.append(FoundFile(filename=inner, payload=data))
        else:
            pending.append(FoundFile(filename=path.name, payload=payload))
        processed.append((key, size, mtime))

    scan.files = len(processed)
    if not pending:
        report(f"Carpeta: sin ficheros nuevos ({scan.skipped} ya vistos)")
        return scan

    report(f"Carpeta: procesando {scan.files} fichero(s)…")
    try:
        scan.stats = ingest_files(db, pending, source_id=source_id, progress=progress)
    except Exception as exc:  # noqa: BLE001 - se convierte en error de fuente
        scan.error = str(exc)
        return scan

    # Solo se marca como visto lo que se llegó a procesar entero.
    for key, size, mtime in processed:
        db.mark_file(source_id, key, size, mtime)
    return scan
