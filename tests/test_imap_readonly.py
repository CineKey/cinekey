"""T1: el correo se lee en modo solo lectura (no marca los mensajes leídos)."""

from __future__ import annotations

import email.message

import app.core.imap_client as imap_client


class FakeIMAP:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.raw = _mail_bytes()

    def select(self, folder: str, readonly: bool = False):
        self.calls.append(("select", folder, readonly))
        return "OK", [b"1"]

    def search(self, *args):
        return "OK", [b"1"]

    def fetch(self, num, spec):
        self.calls.append(("fetch", num, spec))
        return "OK", [(b"1", self.raw)]

    def logout(self) -> None:
        self.calls.append(("logout",))


def _mail_bytes() -> bytes:
    msg = email.message.EmailMessage()
    msg["Subject"] = "KDM de prueba"
    msg["From"] = "test@example.com"
    msg.set_content("Adjunto de prueba")
    return msg.as_bytes()


def test_fetch_latest_selects_readonly_and_uses_peek(monkeypatch) -> None:
    fake = FakeIMAP()
    monkeypatch.setattr(imap_client, "connect", lambda *a, **k: fake)

    imap_client.fetch_latest(
        "imap.example.com", 993, "user", "pass",
        folder="INBOX", scan_latest=5,
    )

    assert ("select", "INBOX", True) in fake.calls
    fetch_specs = [call[2] for call in fake.calls if call[0] == "fetch"]
    assert fetch_specs == ["(BODY.PEEK[])"]


def test_connection_probe_is_readonly(monkeypatch) -> None:
    fake = FakeIMAP()
    monkeypatch.setattr(imap_client, "connect", lambda *a, **k: fake)

    assert imap_client.test_connection(
        "imap.example.com", 993, "user", "pass", folder="INBOX"
    ) == ""
    assert ("select", "INBOX", True) in fake.calls
