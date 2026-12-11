"""T3: el GDC descarga una sola KDM, con token, y el servidor se cierra."""

from __future__ import annotations

import urllib.error
import urllib.request
from pathlib import Path

from app.core.delivery import _gdc_stage_http


def _get(url: str) -> tuple[int, bytes]:
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, response.read()


def test_serves_only_the_tokenised_file_and_closes(tmp_path: Path) -> None:
    src = tmp_path / "kdm.xml"
    src.write_bytes(b"<KDM/>")
    base, cleanup = _gdc_stage_http(src, "127.0.0.1")
    try:
        assert "/" in base and base.endswith("/")
        status, body = _get(base + "kdm.xml")
        assert status == 200
        assert body == b"<KDM/>"

        for bad in (base, base + "otro.xml", base + "?list=1"):
            try:
                _get(bad)
            except urllib.error.HTTPError as exc:
                assert exc.code == 404
            else:
                raise AssertionError(f"se sirvió una ruta no autorizada: {bad}")
    finally:
        cleanup()

    try:
        _get(base + "kdm.xml")
    except (urllib.error.URLError, ConnectionError):
        pass
    else:
        raise AssertionError("el servidor HTTP sigue escuchando tras cleanup()")
