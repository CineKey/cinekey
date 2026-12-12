"""R9.3: GET_SERVER_INFO aporta serie y firmware sin romper la lectura."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from app.core import cert_sources, gdc_sms

CN_GDC = "MD FM SM SPB.ABC123.SR1000.SERVERS.PRODUCTS.CA.GDC-TECH.COM"


def test_server_info_parses_serial_and_versions(monkeypatch) -> None:
    xml = (
        '<response><serial>ABC123</serial>'
        '<version os="1" software="2" firmware="3"/></response>'
    )
    monkeypatch.setattr(gdc_sms, "send_command",
                        lambda *args, **kwargs: ET.fromstring(xml))

    info = gdc_sms.server_info("10.0.0.1")

    assert info == {
        "serial": "ABC123",
        "os": "1",
        "software": "2",
        "firmware": "3",
    }


def _fake_gdc_player(monkeypatch, cn: str) -> None:
    monkeypatch.setattr(cert_sources, "_protocol_order",
                        lambda *args, **kwargs: ["gdc"])
    monkeypatch.setattr(cert_sources.gdc_sms, "get_certificate_pem",
                        lambda ip, port: ("PEM", "GET_CERTIFICATES"))
    monkeypatch.setattr(cert_sources, "certificate_from_bytes",
                        lambda raw: (cn, "PEM"))


def test_server_info_failure_does_not_break_from_player(monkeypatch) -> None:
    _fake_gdc_player(monkeypatch, CN_GDC)

    def boom(*args, **kwargs):
        raise RuntimeError("sin información")

    monkeypatch.setattr(cert_sources.gdc_sms, "server_info", boom)

    result = cert_sources.from_player("GDC", "10.0.0.1")

    assert result.ok is True
    assert result.cn == CN_GDC
    assert result.serial == "ABC123"
    assert "firmware" not in result.detail


def test_device_serial_is_used_when_cn_has_none(monkeypatch) -> None:
    _fake_gdc_player(monkeypatch, "CN-SIN-SERIE")
    monkeypatch.setattr(
        cert_sources.gdc_sms, "server_info",
        lambda ip, port: {"serial": "DEV123", "os": "", "software": "",
                          "firmware": "9.9"},
    )

    result = cert_sources.from_player("GDC", "10.0.0.1")

    assert result.ok is True
    assert result.serial == "DEV123"
    assert "firmware 9.9" in result.detail
