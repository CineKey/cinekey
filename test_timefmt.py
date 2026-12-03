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
"""`app.ui.timefmt`: las fechas guardadas se enseñan en hora local.

Lo que se comprueba:
  · un sello UTC con zona y uno sin zona (los del Registro) se convierten
    a la hora del equipo;
  · `received_at`, que ya es local, no se toca;
  · el texto vacío o que no es una fecha se devuelve tal cual;
  · la opción `seconds` cambia el formato, no la hora.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.ui import timefmt  # noqa: E402


def check(problems: list[str], name: str, got: object, want: object) -> None:
    if got != want:
        problems.append(f"{name}: esperaba {want!r}, llegó {got!r}")
    else:
        print(f"  ok  {name}: {got!r}")


def local_text(value: datetime, seconds: bool = False) -> str:
    """Lo que debe salir, calculado con la zona del equipo (no fija)."""
    fmt = "%Y-%m-%d %H:%M:%S" if seconds else "%Y-%m-%d %H:%M"
    return value.astimezone().strftime(fmt)


def main() -> int:
    problems: list[str] = []

    print("UTC con zona (validez de KDM, delivered_at):")
    aware = datetime(2026, 12, 4, 7, 0, tzinfo=timezone.utc)
    check(problems, "convierte a local", timefmt.to_local(aware.isoformat()),
          local_text(aware))
    check(problems, "con segundos", timefmt.to_local("2026-12-04T07:00:00+00:00",
                                                     seconds=True),
          local_text(aware, seconds=True))

    print("UTC sin zona (logs.ts, attempted_at):")
    naive_utc = datetime(2026, 12, 2, 9, 43, 33)
    check(problems, "se toma como UTC",
          timefmt.to_local("2026-12-02 09:43:33", naive_utc=True, seconds=True),
          local_text(naive_utc.replace(tzinfo=timezone.utc), seconds=True))
    check(problems, "sin segundos",
          timefmt.to_local("2026-12-02 09:43:33", naive_utc=True),
          local_text(naive_utc.replace(tzinfo=timezone.utc)))

    print("hora local ya guardada (received_at):")
    check(problems, "no se desplaza", timefmt.to_local("2026-12-02T10:00:00"),
          "2026-12-02 10:00")
    check(problems, "con segundos",
          timefmt.to_local("2026-12-02T10:00:07", seconds=True),
          "2026-12-02 10:00:07")

    print("textos que no son fecha:")
    check(problems, "vacío", timefmt.to_local(""), "")
    check(problems, "None", timefmt.to_local(None), "")
    check(problems, "texto suelto", timefmt.to_local("—"), "—")

    if problems:
        print("\nFALLOS:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("\nTEST timefmt: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
