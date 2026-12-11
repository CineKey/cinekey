"""T5: la lectura de certificados exige `cryptography`."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from app.core import certs


def _synthetic_pem(cn: str = "SALA-SINTETICA") -> bytes:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.PEM)


def test_reads_cn_from_synthetic_certificate(tmp_path: Path) -> None:
    path = tmp_path / "sala.pem"
    path.write_bytes(_synthetic_pem())
    cn, pem = certs.load_certificate(path)
    assert cn == "SALA-SINTETICA"
    assert "BEGIN CERTIFICATE" in pem


def test_missing_cryptography_raises_readable_error(monkeypatch, tmp_path: Path) -> None:
    path = tmp_path / "sala.pem"
    path.write_bytes(_synthetic_pem())

    def boom(_raw: bytes):
        raise ImportError("No module named 'cryptography'")

    monkeypatch.setattr(certs, "_cn_with_cryptography", boom)
    with pytest.raises(certs.CertError) as exc:
        certs.load_certificate(path)
    assert "cryptography" in str(exc.value)


def test_no_cn_fallback_left() -> None:
    assert not hasattr(certs, "_cn_fallback")
