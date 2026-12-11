"""Prueba de carga de certificados en cadena (Barco `*_chain.pem` y cia.).

Los fabricantes envían la cadena completa (raíz + intermedio + hoja); el CN
que buscan los KDM es el de la HOJA (el equipo). Ver foro DCP-o-matic t=2057.
"""

from __future__ import annotations

import tempfile
from datetime import datetime, timezone
from pathlib import Path

from app.core import certs as cc


def check(problems: list[str], name: str, got, want) -> None:
    ok = got == want
    print(f"  {'ok ' if ok else 'FALLO'} {name}: {got!r}")
    if not ok:
        problems.append(f"{name}: {got!r} (esperado {want!r})")


def _key():
    from cryptography.hazmat.primitives.asymmetric import rsa

    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _cert(cn: str, key, issuer_cn: str | None = None, issuer_key=None,
          is_ca: bool = False, serial: int = 1):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.x509.oid import NameOID

    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    if issuer_key is None:
        issuer, signer = subject, key          # autofirmado (raíz)
    else:
        issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, issuer_cn)])
        signer = issuer_key
    return (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(serial)
        .not_valid_before(datetime(2025, 1, 1, tzinfo=timezone.utc))
        .not_valid_after(datetime(2035, 1, 1, tzinfo=timezone.utc))
        .add_extension(
            x509.BasicConstraints(ca=is_ca, path_length=1 if is_ca else None),
            critical=True,
        )
        .sign(signer, hashes.SHA256())
    )


def _pem(cert) -> bytes:
    from cryptography.hazmat.primitives import serialization

    return cert.public_bytes(serialization.Encoding.PEM)


def main() -> int:
    problems: list[str] = []

    ca_key, leaf_key = _key(), _key()
    leaf_cn = ("MD FM SM SPB.SR0000.SR1000.SERVERS.PRODUCTS."
               "CA.GDC-TECH.COM")
    root = _cert("GDC-TECH.COM", ca_key, is_ca=True, serial=1)
    inter = _cert(".SR1000.SERVERS.PRODUCTS.CA.GDC-TECH.COM", ca_key,
                  issuer_cn="GDC-TECH.COM", issuer_key=ca_key,
                  is_ca=True, serial=2)
    leaf = _cert(leaf_cn, leaf_key,
                 issuer_cn=".SR1000.SERVERS.PRODUCTS.CA.GDC-TECH.COM",
                 issuer_key=ca_key, is_ca=False, serial=3)

    print("cadena raíz→intermedio→hoja:")
    chain_rih = _pem(root) + _pem(inter) + _pem(leaf)
    cn, pem = cc.certificate_from_bytes(chain_rih)
    check(problems, "elige la hoja (orden raíz primero)", cn, leaf_cn)
    check(problems, "devuelve un único PEM",
          pem.count("BEGIN CERTIFICATE"), 1)

    print("cadena hoja→raíz:")
    chain_hri = _pem(leaf) + _pem(inter) + _pem(root)
    cn, _ = cc.certificate_from_bytes(chain_hri)
    check(problems, "elige la hoja (orden hoja primero)", cn, leaf_cn)

    print("certificado suelto:")
    cn, _ = cc.certificate_from_bytes(_pem(leaf))
    check(problems, "cert individual sigue funcionando", cn, leaf_cn)

    print("DER:")
    from cryptography.hazmat.primitives import serialization

    der = leaf.public_bytes(serialization.Encoding.DER)
    cn, _ = cc.certificate_from_bytes(der)
    check(problems, "DER sigue funcionando", cn, leaf_cn)

    print("fichero con cadena (como el de Barco):")
    with tempfile.TemporaryDirectory(prefix="cinekey_chain_") as tmp:
        path = Path(tmp) / "barco_apx-1199460308_chain.pem"
        path.write_bytes(chain_rih)
        cn, _ = cc.load_certificate(path)
        check(problems, "load_certificate con chain.pem", cn, leaf_cn)

        cn = cc.load_certificate_text(chain_hri.decode("ascii"))
        check(problems, "load_certificate_text con cadena", cn, leaf_cn)

    print("cadena sin hoja (solo CAs):")
    try:
        cn, _ = cc.certificate_from_bytes(_pem(root) + _pem(inter))
        check(problems, "cadena solo-CA no revienta", bool(cn), True)
    except cc.CertError as exc:
        check(problems, "cadena solo-CA no revienta", f"CertError: {exc}", "ok")

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
