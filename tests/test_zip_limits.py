"""T8: topes al expandir ZIP (entradas y tamaño de cada XML)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from app.core.imap_client import MAX_XML_BYTES, MAX_ZIP_ENTRIES, _expand_zip
from app.core.manual_import import collect


def _zip(entries: list[tuple[str, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as zf:
        for name, data in entries:
            zf.writestr(name, data)
    return buffer.getvalue()


def test_normal_zip_is_expanded() -> None:
    result = _expand_zip("kdm.zip", _zip([("kdm.xml", b"<KDM/>")]))
    assert result == [("kdm.xml", b"<KDM/>")]


def test_zip_with_too_many_entries_is_ignored() -> None:
    entries = [(f"f{i}.xml", b"<KDM/>") for i in range(MAX_ZIP_ENTRIES + 1)]
    assert _expand_zip("kdm.zip", _zip(entries)) == []


def test_oversized_xml_is_skipped() -> None:
    too_big = b"<KDM>" + b"x" * MAX_XML_BYTES + b"</KDM>"
    result = _expand_zip("kdm.zip", _zip([("big.xml", too_big),
                                         ("ok.xml", b"<KDM/>")]))
    assert result == [("ok.xml", b"<KDM/>")]


def test_manual_import_reports_too_many_entries(tmp_path: Path) -> None:
    path = tmp_path / "muchos.zip"
    path.write_bytes(_zip([
        (f"f{i}.xml", b"<KDM/>") for i in range(MAX_ZIP_ENTRIES + 1)
    ]))
    pending, read, errors = collect([path])
    assert read == 1
    assert pending == []
    assert any("entradas" in message for message in errors)
