"""R9.1: sin modelo de GDC no se inventa el token SR1000."""

from __future__ import annotations

from app.core import cert_sources


def test_player_type_gdc_without_model_is_empty() -> None:
    assert cert_sources.player_type("GDC", "") == ""


def test_propose_cn_gdc_without_model_is_rejected() -> None:
    result = cert_sources.propose_cn("GDC", "", "SR0000")

    assert result.ok is False
    assert any("modelo" in error.lower() for error in result.errors)


def test_propose_cn_gdc_with_model_uses_its_token() -> None:
    result = cert_sources.propose_cn("GDC", "SX-3000", "1234")

    assert result.ok is True
    assert ".SX3000." in result.cn


def test_propose_cn_dolby_without_model_keeps_cat745() -> None:
    result = cert_sources.propose_cn("Dolby/Doremi", "CAT745", "H0000000")

    assert result.ok is True
    assert "CAT745" in result.cn
