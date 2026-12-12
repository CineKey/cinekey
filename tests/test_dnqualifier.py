"""R9.4: casar por dnQualifier cuando el CN del KDM no coincide."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from app.core import certs, matching
from app.core.kdm_parser import parse_kdm
from app.db import Database


def _cert_pem(cn: str = "CN-VIEJO", dnq: str = "ABC123") -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    attrs = [x509.NameAttribute(NameOID.COMMON_NAME, cn)]
    if dnq:
        attrs.append(x509.NameAttribute(NameOID.DN_QUALIFIER, dnq))
    name = x509.Name(attrs)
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
    return cert.public_bytes(serialization.Encoding.PEM).decode("ascii")


def _kdm(subject: str) -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<KeyDeliveryMessage>
  <CompositionPlaylistId>urn:uuid:11111111-1111-4111-8111-111111111111</CompositionPlaylistId>
  <Recipient><X509SubjectName>{subject}</X509SubjectName></Recipient>
</KeyDeliveryMessage>
""".encode("utf-8")


def _db(tmp_path: Path) -> Database:
    db = Database(tmp_path / "cinekey.db")
    db.init_schema()
    return db


def _screen(db: Database, pem: str, cn: str = "CN-VIEJO") -> int:
    return db.save_screen({
        "name": "Sala 1",
        "vendor": "GDC",
        "delivery_method": "direct",
        "cert_pem": pem,
        "cert_cn": cn,
        "enabled": 1,
    })


def test_dn_qualifier_is_read_from_certificate() -> None:
    assert certs.dn_qualifier_from_pem(_cert_pem()) == "ABC123"


def test_match_screen_finds_room_by_dnq_with_other_cn(tmp_path: Path) -> None:
    db = _db(tmp_path)
    screen_id = _screen(db, _cert_pem(cn="CN-VIEJO", dnq="ABC123"))

    info = parse_kdm(_kdm("CN=CN-NUEVO,dnQualifier=ABC123"))
    assert info.target_cn == "CN-NUEVO"
    assert info.target_dnq == "ABC123"

    screen, method = matching.match_screen(
        db, info.target_cn, "", info.target_dnq
    )

    assert method == "dnq"
    assert screen["id"] == screen_id


def test_without_dnq_keeps_previous_behaviour(tmp_path: Path) -> None:
    db = _db(tmp_path)
    _screen(db, _cert_pem())

    screen, method = matching.match_screen(db, "CN-DESCONOCIDO", "", "")

    assert screen is None
    assert method is None


def test_delivery_screen_accepts_same_dnq_without_warning(
    tmp_path: Path, monkeypatch
) -> None:
    db = _db(tmp_path)
    screen_id = _screen(db, _cert_pem(cn="CN-VIEJO", dnq="ABC123"))
    screen = db.get_screen(screen_id)
    monkeypatch.setattr(
        matching, "_certificados_que_tiene_el_equipo",
        lambda _screen: ["CN-DEL-EQUIPO"],
    )

    delivered, warning = matching.delivery_screen(
        db,
        {"target_cn": "CN-NUEVO", "target_dnq": "ABC123",
         "target_screen_id": ""},
        screen,
    )

    assert delivered["id"] == screen_id
    assert warning == ""


def test_save_kdm_stores_target_dnq(tmp_path: Path) -> None:
    db = _db(tmp_path)
    kdm_id = db.save_kdm({
        "kdm_uuid": "u1",
        "cpl_uuid": "c1",
        "target_cn": "CN-NUEVO",
        "target_dnq": "ABC123",
        "filename": "kdm.xml",
        "status": "new",
    })

    assert db.get_kdm(kdm_id)["target_dnq"] == "ABC123"
