"""R9.5: elegir el certificado del MediaBlock dentro de un .zip."""

from __future__ import annotations

import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from app.core import certs


def _pem(cn: str, ca: bool = False) -> bytes:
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
        .add_extension(
            x509.BasicConstraints(ca=ca, path_length=None), critical=True
        )
        .sign(key, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.PEM)


def _zip(tmp_path: Path, files: dict[str, bytes]) -> Path:
    path = tmp_path / "certificados.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return path


def test_zip_with_root_and_leaf_returns_the_leaf(tmp_path: Path) -> None:
    path = _zip(tmp_path, {
        "cadena.pem": _pem("RAIZ-DEL-FABRICANTE", ca=True) + _pem("SALA-1"),
    })

    cn, pem = certs.load_certificate(path)

    assert cn == "SALA-1"
    assert "BEGIN CERTIFICATE" in pem


def test_zip_discards_sms_certificate(tmp_path: Path) -> None:
    path = _zip(tmp_path, {
        "control.pem": _pem("SMS-CONTROL"),
        "sala.pem": _pem("SALA-1"),
    })

    cn, _pem_text = certs.load_certificate(path)

    assert cn == "SALA-1"


def test_two_valid_leaves_are_ambiguous_and_list_their_cns(
    tmp_path: Path,
) -> None:
    path = _zip(tmp_path, {
        "a.pem": _pem(
            "MD FM SM SPB.AAA.SR1000.SERVERS.PRODUCTS.CA.GDC-TECH.COM"
        ),
        "b.pem": _pem(
            "MD FM SM SPB.BBB.SR1000.SERVERS.PRODUCTS.CA.GDC-TECH.COM"
        ),
    })

    with pytest.raises(certs.CertError) as exc:
        certs.load_certificate(path)

    message = str(exc.value)
    assert "AAA" in message
    assert "BBB" in message


def test_zip_over_the_entry_limit_is_rejected(tmp_path: Path) -> None:
    path = _zip(tmp_path, {
        f"fichero-{index}.txt": b"x" for index in range(201)
    })

    with pytest.raises(certs.CertError) as exc:
        certs.load_certificate(path)

    assert "200" in str(exc.value)
