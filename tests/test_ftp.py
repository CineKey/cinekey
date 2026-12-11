"""T2: FTPS explícito y orden correcto (login antes de prot_p)."""

from __future__ import annotations

import ftplib
from pathlib import Path

import pytest

from app.core import delivery


class FakeTLS(ftplib.FTP_TLS):
    """Sustituye la red por un registro de llamadas."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[str] = []

    def connect(self, *args, **kwargs):
        self.calls.append("connect")
        return "220 fake"

    def getwelcome(self) -> str:
        return "220 fake"

    def login(self, *args, **kwargs):
        self.calls.append("login")
        return "230 ok"

    def prot_p(self):
        self.calls.append("prot_p")

    def cwd(self, path: str):
        self.calls.append("cwd")

    def nlst(self, *args):
        self.calls.append("nlst")
        return []

    def storbinary(self, cmd, handle, *args, **kwargs):
        self.calls.append("storbinary")
        return "226 ok"

    def size(self, name: str):
        self.calls.append("size")
        return None

    def quit(self):
        self.calls.append("quit")


def test_ftp_class_uses_explicit_tls() -> None:
    assert delivery._ftp_class(21, False) is ftplib.FTP
    assert delivery._ftp_class(21, True) is ftplib.FTP_TLS


def test_port_990_is_rejected_with_a_clear_message() -> None:
    with pytest.raises(RuntimeError) as exc:
        delivery._ftp_class(990, False)
    assert "990" in str(exc.value)
    assert "implícito" in str(exc.value)


def test_test_ftp_connection_logs_in_before_prot_p(monkeypatch) -> None:
    fake = FakeTLS()
    monkeypatch.setattr(delivery, "_ftp_class", lambda port, tls: lambda: fake)

    detail = delivery.test_ftp_connection("ftp.example.com", 21, "user", "")

    assert "FTP OK" in detail
    assert fake.calls.index("login") < fake.calls.index("prot_p")


def test_ftp_upload_logs_in_before_prot_p(monkeypatch, tmp_path: Path) -> None:
    fake = FakeTLS()
    monkeypatch.setattr(delivery, "_ftp_class", lambda port, tls: lambda: fake)
    src = tmp_path / "kdm.xml"
    src.write_text("<KDM/>", encoding="utf-8")
    screen = {
        "ftp_host": "ftp.example.com",
        "ftp_port": 21,
        "ftp_user": "user",
        "ftp_password": "",
        "ftp_path": "",
        "ftp_tls": 1,
    }

    detail = delivery._ftp_upload(screen, src)

    assert "kdm.xml" in detail
    assert fake.calls.index("login") < fake.calls.index("prot_p")
    assert "storbinary" in fake.calls
