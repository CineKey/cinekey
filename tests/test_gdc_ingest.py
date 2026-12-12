"""R9.2: el estado de ingesta conserva tamaño, errores y avisos."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from app.core import delivery, gdc_sms

INGEST_OK = """
<response status="OK">
  <ingest_uuid>uuid-1</ingest_uuid>
</response>
"""


class FakeSms:
    """gdc_sms falso: responde con los XML indicados, sin red."""

    def __init__(self, status: list[str]) -> None:
        self._status = list(status)
        self.calls: list[str] = []

    def _local_name(self, tag: str) -> str:
        return gdc_sms._local_name(tag)

    def send_command(self, ip, cmd, params=None, timeout=10.0):
        self.calls.append(cmd)
        if cmd == "INGEST_FILE":
            return ET.fromstring(INGEST_OK)
        return ET.fromstring(self._status.pop(0))


@pytest.fixture(autouse=True)
def _sin_espera(monkeypatch):
    monkeypatch.setattr(delivery, "GDC_POLL_SECONDS", 0.0)


def test_success_detail_includes_size_and_warnings() -> None:
    sms = FakeSms(["""
        <response status="OK">
          <status>completed</status>
          <description>KDM ingested successfully</description>
          <size transferred="47815065" total="47815065"/>
          <warning code="W1" description="aviso de prueba"/>
        </response>
    """])

    detail = delivery._gdc_ingest(sms, "10.0.0.1", "ftp://host/", "kdm.xml")

    assert "45,6/45,6 MB" in detail
    assert "1 aviso(s)" in detail


def test_error_element_raises_with_code() -> None:
    sms = FakeSms(["""
        <response status="ERROR">
          <status>failed</status>
          <description>The task failed</description>
          <error code="E1" description="clave no valida"/>
        </response>
    """])

    with pytest.raises(RuntimeError) as exc:
        delivery._gdc_ingest(sms, "10.0.0.1", "ftp://host/", "kdm.xml")

    assert "E1" in str(exc.value)
    assert "clave no valida" in str(exc.value)


def test_credentials_are_redacted_from_messages() -> None:
    sms = FakeSms(["""
        <response status="ERROR">
          <status>failed</status>
          <description>failed to fetch ftp://user:secret@host/file</description>
        </response>
    """])

    with pytest.raises(RuntimeError) as exc:
        delivery._gdc_ingest(sms, "10.0.0.1", "ftp://host/", "kdm.xml")

    assert "secret" not in str(exc.value)
    assert "***@" in str(exc.value)


def test_in_progress_keeps_waiting_until_success() -> None:
    sms = FakeSms([
        """
        <response status="OK">
          <status>in_progress</status>
          <description>Task is in progress</description>
        </response>
        """,
        """
        <response status="OK">
          <status>completed</status>
          <description>KDM ingested successfully</description>
        </response>
        """,
    ])

    detail = delivery._gdc_ingest(sms, "10.0.0.1", "ftp://host/", "kdm.xml")

    assert "ingested successfully" in detail
    assert sms.calls.count("GET_INGEST_STATUS") == 2
