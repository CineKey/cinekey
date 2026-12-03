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
"""Descarga de KDM desde las fuentes configuradas (correo IMAP o carpeta)."""

from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings, decrypt
from app.core import folder_source, imap_client, oauth2
from app.core.ingest import ingest_files
from app.db import Database


@dataclass
class SourceSummary:
    source_id: int
    name: str = ""
    kind: str = "imap"
    scanned: int = 0
    stored: int = 0
    duplicated: int = 0
    rejected: int = 0
    expired: int = 0
    skipped: int = 0
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error

    def describe(self) -> str:
        if self.error:
            return f"error: {self.error[:80]}"
        tail = ""
        if self.expired:
            tail = f", {self.expired} ya caducados"
        if self.kind == "folder":
            head = f"{self.scanned} fichero(s) nuevos"
            if self.skipped:
                head += f", {self.skipped} ya vistos"
            return (
                f"{head}, {self.stored} KDM nuevos, "
                f"{self.duplicated} repetidos, {self.rejected} descartados"
                f"{tail}"
            )
        return (
            f"{self.scanned} correos, {self.stored} KDM nuevos, "
            f"{self.duplicated} repetidos, {self.rejected} descartados"
            f"{tail}"
        )


def _col(row, key: str, default: str = "") -> str:
    """Valor de la fila como texto (falta la columna → defecto)."""
    try:
        value = row[key]
    except (IndexError, KeyError):
        return default
    return default if value is None else str(value)


def credentials(db: Database, row) -> tuple[str, int, str, str, bool, str, str]:
    """`(host, port, usuario, secreto, ssl, carpeta, auth)` de una fuente IMAP.

    `auth` es `password` (secreto = contraseña DPAPI) o `xoauth2` (secreto =
    access token vigente, que se renueva solo si caducó).
    """
    auth = _col(row, "auth_method", "password") or "password"
    if auth == "xoauth2":
        secret = oauth2.get_access_token(db, row)
    else:
        secret = decrypt(_col(row, "password"))
    return (
        row["imap_host"],
        int(row["imap_port"]),
        row["username"],
        secret,
        bool(row["imap_ssl"]),
        row["folder"],
        auth,
    )


def _credentials(db: Database, source_id: int) -> tuple:
    row = db.get_source(source_id)
    if row is None:
        raise ValueError("La fuente ya no existe")
    return credentials(db, row)


def fetch_sources(db: Database, settings: Settings,
                  source_ids: list[int] | None = None,
                  progress=None) -> list[SourceSummary]:
    """Revisa las fuentes indicadas (o todas las activas) y guarda los KDM.

    `progress(texto)` es opcional: recibe mensajes de avance para la UI.
    """

    def report(text: str) -> None:
        if progress:
            try:
                progress(text)
            except Exception:
                pass

    rows = db.list_sources()
    if source_ids is not None:
        wanted = set(source_ids)
        rows = [r for r in rows if r["id"] in wanted]
    else:
        rows = [r for r in rows if r["enabled"]]

    scan_latest = int(settings.get("imap_scan_latest", 500))
    lookback_days = int(settings.get("imap_lookback_days", 15))
    summaries: list[SourceSummary] = []

    for row in rows:
        kind = str(row["kind"] or "imap")
        summary = SourceSummary(source_id=row["id"], name=row["name"], kind=kind)
        report(f"Revisando «{row['name']}»…")
        try:
            if kind == "folder":
                scan = folder_source.scan_folder(
                    db, row["id"], row["watch_path"], progress=progress
                )
                if not scan.ok:
                    summary.error = scan.error
                    db.touch_source(row["id"], summary.describe())
                    db.log(f"Fuente «{row['name']}»: {summary.error}", "error")
                    summaries.append(summary)
                    continue
                stats = scan.stats
                summary.scanned = scan.files
                summary.skipped = scan.skipped
                if stats is not None:
                    summary.stored = stats.stored
                    summary.duplicated = stats.duplicated
                    summary.rejected = stats.rejected
                    summary.expired = stats.expired
                    for err in stats.errors[:5]:
                        db.log(f"KDM no procesado ({row['name']}): {err}", "warn")
                db.touch_source(row["id"], summary.describe())
                db.log(f"Fuente «{row['name']}»: {summary.describe()}")
                summaries.append(summary)
                report(f"«{row['name']}»: {summary.describe()}")
                continue

            host, port, user, pwd, ssl, folder, auth = _credentials(db, row["id"])
            result = imap_client.fetch_latest(
                host, port, user, pwd, ssl, folder, scan_latest=scan_latest,
                since_days=lookback_days, progress=progress, auth=auth,
            )
            if not result.ok:
                summary.error = result.error
                db.touch_source(row["id"], summary.describe())
                db.log(f"Fuentes «{row['name']}»: {summary.error}", "error")
                summaries.append(summary)
                continue

            report(f"«{row['name']}»: {len(result.files)} fichero(s) con posibles KDM…")
            stats = ingest_files(db, result.files, source_id=row["id"],
                                 progress=progress)
            summary.scanned = result.scanned
            summary.stored = stats.stored
            summary.duplicated = stats.duplicated
            summary.rejected = stats.rejected
            summary.expired = stats.expired
            for err in stats.errors[:5]:
                db.log(f"KDM no procesado ({row['name']}): {err}", "warn")

            db.touch_source(row["id"], summary.describe())
            db.log(f"Fuentes «{row['name']}»: {summary.describe()}")
        except Exception as exc:  # noqa: BLE001 - se convierte en resumen
            summary.error = str(exc)
            db.touch_source(row["id"], summary.describe())
            db.log(f"Fuentes «{row['name']}»: {summary.error}", "error")

        summaries.append(summary)
        report(f"«{row['name']}»: {summary.describe()}")

    return summaries
