"""Importación manual: un ZIP sintético produce un XML listo para ingestar."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from app.core.manual_import import collect


def _zip_with(name: str, payload: bytes) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(name, payload)
    return buffer.getvalue()


def test_collect_reads_xml_inside_zip(tmp_path: Path, kdm_xml: bytes) -> None:
    path = tmp_path / "kdm.zip"
    path.write_bytes(_zip_with("carpeta/kdm.xml", kdm_xml))

    pending, read, errors = collect([path])

    assert read == 1
    assert errors == []
    assert [item.filename for item in pending] == ["kdm.xml"]
    assert pending[0].payload == kdm_xml


def test_collect_reports_unsupported_extension(tmp_path: Path) -> None:
    path = tmp_path / "nota.txt"
    path.write_text("no es un KDM", encoding="utf-8")

    pending, read, errors = collect([path])

    assert pending == []
    assert read == 0
    assert errors and "extensión" in errors[0]
