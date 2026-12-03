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
"""Ordenación de tablas al pulsar la cabecera.

Dos detalles que ahorran dolores de cabeza:

  · `SortItem` compara por su propia clave: las fechas van en orden
    cronológico y «Sala 2» sale antes que «Sala 18» (orden natural), en
    lugar del orden puramente alfabético del texto.
  · El id del registro viaja en la primera celda (`ID_ROLE`), así que
    ordenar la tabla no rompe la correspondencia fila → registro que
    usan «Editar», «Entregar» o el menú contextual.
"""

from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTableWidgetItem

ID_ROLE = int(Qt.ItemDataRole.UserRole) + 90
_SPLIT_RE = re.compile(r"(\d+)")


def natural_key(text) -> tuple:
    """Clave de orden natural: `Sala 2` < `Sala 18`, `2026-11-03` < `2026-12-01`.

    Cada trozo va con su bandera (0 = texto, 1 = número) para que la
    comparación nunca mezcle `int` con `str` (eso lanzaría TypeError).
    """
    key: list[tuple[int, object]] = []
    for part in _SPLIT_RE.split(str(text if text is not None else "")):
        if not part:
            continue
        if part.isdigit():
            key.append((1, int(part)))
        else:
            key.append((0, part.lower()))
    return tuple(key)


def as_key(value) -> object:
    """Convierte el valor de una columna en algo comparable."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return value
    return natural_key(value)


class SortItem(QTableWidgetItem):
    """Celda ordenable por una clave propia (texto natural o número)."""

    def __init__(self, text="", key=None) -> None:
        super().__init__(str(text))
        self._key = as_key(text if key is None else key)
        # Texto largo: se ve con puntos suspensivos y el completo al pasar
        # el ratón, sin tener que ensanchar la columna.
        if len(str(text)) > 24:
            self.setToolTip(str(text))

    def __lt__(self, other) -> bool:
        theirs = getattr(other, "_key", None)
        if theirs is None:
            theirs = as_key(other.text() if hasattr(other, "text") else other)
        a, b = self._key, theirs
        a_num = isinstance(a, (int, float))
        b_num = isinstance(b, (int, float))
        if a_num and b_num:
            return a < b
        if a_num != b_num:
            # Números y textos nunca se mezclan en la misma columna: si
            # ocurre, los números van primero (y nada de TypeError).
            return a_num
        return a < b


def enable_sort(table, section: int = 0, descending: bool = False) -> None:
    """Activa el orden al pulsar la cabecera con un orden por defecto.

    El orden por defecto debe coincidir con el que traía la consulta (p. ej.
    los KDM llegan del más reciente al más antiguo) para que no se mueva nada
    la primera vez que se pinta.
    """
    header = table.horizontalHeader()
    header.setSectionsClickable(True)
    header.setSortIndicatorShown(True)
    header.setSortIndicator(
        section,
        Qt.SortOrder.DescendingOrder if descending else Qt.SortOrder.AscendingOrder,
    )
    table.setSortingEnabled(True)


def begin_refill(table) -> bool:
    """Pausa el orden mientras se rellena la tabla. Devolvía si estaba activo."""
    was = table.isSortingEnabled()
    table.setSortingEnabled(False)
    return was


def end_refill(table, was: bool) -> None:
    """Vuelve a activar el orden (reordena según el indicador actual)."""
    if was:
        table.setSortingEnabled(True)


#: Columna donde viaja el id cuando la 0 es una casilla de verificación.
ID_COLUMN = 1


def row_id(table, fallback: list | None = None,
           column: int | None = None) -> int | None:
    """Id del registro de la fila seleccionada (leído de la propia celda).

    Con `column` se mira esa columna; sin él, la 0 y, si esa celda no lleva
    id (la casilla de marcar), la `ID_COLUMN`.
    """
    row = table.currentRow()
    if row < 0:
        return None
    columns = [column] if column is not None else [0, ID_COLUMN]
    value = None
    for col in columns:
        item = table.item(row, col)
        value = item.data(ID_ROLE) if item is not None else None
        if value is not None:
            break
    if value is not None:
        return int(value)
    if fallback is not None and 0 <= row < len(fallback):
        return int(fallback[row])
    return None
