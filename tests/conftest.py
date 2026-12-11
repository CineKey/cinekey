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
"""Fixtures de la suite: solo KDMs sintéticos, nunca datos de un cine real."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Los scripts históricos se guardan en `legacy/` como referencia, pero no se
# ejecutan: dependen de equipos y datos reales que no están en el repositorio.
collect_ignore = ["legacy"]

#: KDM mínimo pero válido para el parser: UUID conocidos, CN de ejemplo y
#: fechas futuras. No procede de ninguna sala real.
SAMPLE = Path(__file__).resolve().parent / "samples" / "kdm_synthetic.xml"


@pytest.fixture
def kdm_xml() -> bytes:
    """Bytes de un KDM sintético."""
    return SAMPLE.read_bytes()


@pytest.fixture
def kdm_file(tmp_path: Path, kdm_xml: bytes) -> Path:
    """KDM sintético guardado en un fichero temporal."""
    path = tmp_path / "kdm_synthetic.xml"
    path.write_bytes(kdm_xml)
    return path
