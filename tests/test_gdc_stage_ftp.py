"""R1: la URL que se da al GDC codifica las credenciales FTP."""

from __future__ import annotations

from app.core import delivery


class _FakeFTP:
    def connect(self, *args, **kwargs):
        return None

    def login(self, *args, **kwargs):
        return None

    def cwd(self, *args, **kwargs):
        return None

    def mkd(self, *args, **kwargs):
        return None

    def storbinary(self, *args, **kwargs):
        return None

    def quit(self):
        return None


def test_gdc_stage_ftp_encodes_credentials(monkeypatch, tmp_path):
    screen = {
        "ftp_host": "10.0.0.5",
        "ftp_port": 21,
        "ftp_user": "cine@local",
        "ftp_password": "p@ss:word/1",
        "ftp_path": "kdm",
        "ftp_tls": 0,
    }
    src = tmp_path / "sala.xml"
    src.write_text("<kdm/>", encoding="utf-8")

    monkeypatch.setattr(delivery, "_ftp_class", lambda port, tls: _FakeFTP)

    url, _cleanup = delivery._gdc_stage_ftp(screen, src)

    assert "%40" in url
    assert "%3A" in url
    assert "%2F" in url
    assert "p@ss" not in url
