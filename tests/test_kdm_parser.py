"""Parser de KDM: datos sintéticos, sin depender de muestras del cine."""

from __future__ import annotations

from app.core.kdm_parser import looks_like_kdm, parse_kdm


def test_synthetic_kdm_is_detected(kdm_xml: bytes) -> None:
    assert looks_like_kdm(kdm_xml)


def test_synthetic_kdm_parses_expected_fields(kdm_xml: bytes) -> None:
    info = parse_kdm(kdm_xml)
    assert info.parse_ok, info.error
    assert info.kdm_uuid == "11111111-1111-4111-8111-111111111111"
    assert info.cpl_uuid == "22222222-2222-4222-8222-222222222222"
    assert info.title == "Pelicula de prueba"
    assert info.target_cn == "SALA-TEST"
    assert info.valid_from.startswith("2026-01-01")
    assert info.valid_to.startswith("2026-12-31")


def test_invalid_xml_is_rejected() -> None:
    info = parse_kdm(b"<not-a-kdm>")
    assert not info.parse_ok
    assert "CPL" in info.error or "XML" in info.error
