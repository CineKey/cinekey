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
"""Fechas y horas: se guardan en UTC y se enseñan en hora local.

La base mezcla dos formatos según quién escriba la fila:

  · `logs.ts` y `deliveries.attempted_at` son UTC **sin zona**
    (`datetime('now')` de SQLite);
  · la validez de las KDM y `delivered_at` llevan zona (`+00:00`);
  · `received_at` ya se guarda en hora local.

`to_local()` deja cada uno en la hora del equipo y, si el texto no es una
fecha, lo devuelve tal cual para no romper la tabla.
"""

from __future__ import annotations

from datetime import datetime, timezone


def _parse(value: object) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def to_local(value: object, *, naive_utc: bool = False,
             seconds: bool = False) -> str:
    """Fecha y hora local del equipo.

    `naive_utc=True` para lo que SQLite escribe en UTC sin zona (Registro e
    intentos). Con `naive_utc=False`, una fecha sin zona se deja igual: ya
    está en hora local (p. ej. `received_at`).
    """
    dt = _parse(value)
    if dt is None:
        return str(value or "")
    fmt = "%Y-%m-%d %H:%M:%S" if seconds else "%Y-%m-%d %H:%M"
    if dt.tzinfo is None:
        if not naive_utc:
            return dt.strftime(fmt)      # ya está en hora local
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().strftime(fmt)
