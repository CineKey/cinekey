# CineKey - gestión de KDM para cines digitales.
# Copyright (C) 2026  CineKey authors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Lectura de certificados X.509 de sala (PEM/DER) y extracción del CN.

El CN (Common Name) es la identidad que usan los KDM para apuntar a una sala
concreta: casamos el certificado del KDM con el certificado guardado en la sala.
"""

from __future__ import annotations

import re
from pathlib import Path


class CertError(Exception):
    pass


# Los ficheros de los fabricantes (p. ej. Barco `*_chain.pem`) traen la cadena
# completa: raíz + intermedio + hoja. Ver DCP-o-matic forum t=2057.
_PEM_BLOCK_RE = re.compile(
    rb"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----",
    re.DOTALL,
)


def _load_certs(raw: bytes) -> list:
    """Carga todos los certificados de un PEM (acepta cadena) o un DER.

    Antes solo se cargaba el primer certificado: en un `chain.pem` eso puede
    ser la RAÍZ, y el CN de la raíz no es el de la sala → los KDM no casarían.
    """
    from cryptography import x509

    blocks = _PEM_BLOCK_RE.findall(raw)
    certs = []
    for block in blocks:
        try:
            certs.append(x509.load_pem_x509_certificate(block))
        except ValueError:
            continue
    if certs:
        return certs
    # Sin marcadores PEM: DER (o basura → ValueError que sube a CertError).
    try:
        return [x509.load_der_x509_certificate(raw)]
    except ValueError:
        return [x509.load_pem_x509_certificate(raw)]


def _pick_leaf(certs: list):
    """De una cadena elige el certificado del EQUIPO (la hoja), no la raíz.

    · El que no es CA es el del dispositivo (los KDM apuntan a su CN).
    · Si hay varios que no son CA, el primero (misma decisión que
      `player_certs._leaf_pem`, el camino Dolby ya probado en vivo).
    · Si todos son CA (cadena sin hoja), el primero como último recurso.
    """
    from cryptography import x509

    if len(certs) == 1:
        return certs[0]
    leaves = []
    for cert in certs:
        is_ca = False
        try:
            is_ca = cert.extensions.get_extension_for_class(
                x509.BasicConstraints
            ).value.ca
        except x509.ExtensionNotFound:
            pass  # Sin BasicConstraints → se trata como hoja.
        if not is_ca:
            leaves.append(cert)
    return leaves[0] if leaves else certs[0]


def dn_qualifier_from_pem(pem: str) -> str:
    """dnQualifier (OID 2.5.4.46) del certificado hoja; vacío si no lo trae."""
    from cryptography.x509.oid import NameOID

    try:
        certs = _load_certs((pem or "").encode("ascii", "ignore"))
        if not certs:
            return ""
        attrs = _pick_leaf(certs).subject.get_attributes_for_oid(
            NameOID.DN_QUALIFIER
        )
    except Exception:  # noqa: BLE001 - un PEM roto no debe romper el casado
        return ""
    for attr in attrs:
        value = attr.value
        if isinstance(value, bytes):
            value = value.decode("utf-8", errors="replace")
        text = str(value).strip()
        if text:
            return text
    return ""


def dn_qualifier_from_subject(subject: str) -> str:
    """Extrae `dnQualifier=…` del X509SubjectName de una KDM."""
    match = re.search(r"\bdnQualifier\s*=\s*([^,]+)", subject or "", re.I)
    return match.group(1).strip().strip('"') if match else ""


def _cn_with_cryptography(raw: bytes) -> tuple[str, str]:
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization

    certs = _load_certs(raw)
    if not certs:
        raise CertError("El fichero no contiene ningún certificado")
    cert = _pick_leaf(certs)

    from cryptography.x509.oid import NameOID

    attrs = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    if not attrs:
        raise CertError("El certificado no contiene el campo CN (Common Name)")
    pem = cert.public_bytes(serialization.Encoding.PEM).decode("ascii", errors="replace")
    return attrs[0].value if isinstance(attrs[0].value, str) else attrs[0].value.decode(), pem


def certificate_from_bytes(raw: bytes) -> tuple[str, str]:
    """Devuelve (cn, texto_pem) a partir de los bytes de un certificado."""
    if not raw or not raw.strip():
        raise CertError("El certificado está vacío")
    try:
        return _cn_with_cryptography(raw)
    except ImportError as exc:
        raise CertError(
            "Falta la librería 'cryptography', necesaria para leer "
            "certificados. Instálela con: pip install cryptography"
        ) from exc
    except CertError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise CertError(f"No se pudo leer el certificado: {exc}") from exc


def load_certificate(path: str | Path) -> tuple[str, str]:
    """Devuelve (cn, texto_pem) desde un fichero .pem/.crt/.cer/.der."""
    p = Path(path)
    if not p.exists():
        raise CertError(f"No existe el fichero: {p}")
    raw = p.read_bytes()
    try:
        return _cn_with_cryptography(raw)
    except ImportError as exc:
        raise CertError(
            "Falta la librería 'cryptography', necesaria para leer "
            "certificados. Instálela con: pip install cryptography"
        ) from exc
    except CertError:
        raise
    except Exception as exc:  # noqa: BLE001 - mensaje amigable
        raise CertError(f"No se pudo leer el certificado: {exc}") from exc


def load_certificate_text(text: str) -> str:
    """Extrae el CN del texto PEM/DER pegado en la interfaz."""
    text = text.strip()
    if not text:
        raise CertError("El certificado está vacío")
    try:
        cn, _ = _cn_with_cryptography(text.encode("ascii", errors="ignore"))
        return cn
    except ImportError as exc:
        raise CertError(
            "Falta la librería 'cryptography', necesaria para leer "
            "certificados. Instálela con: pip install cryptography"
        ) from exc
    except CertError:
        raise
    except Exception as exc:  # noqa: BLE001 - mensaje amigable
        raise CertError(f"No se pudo leer el certificado: {exc}") from exc


def summarize_pem(pem: str) -> str:
    """Resumen corto del certificado para mostrarlo en la tabla."""
    lines = [ln for ln in pem.splitlines() if ln and not ln.startswith("-----")]
    if not lines:
        return ""
    body = "".join(lines)
    return f"{body[:20]}… ({len(body)} bytes)"
