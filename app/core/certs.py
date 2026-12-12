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
import zipfile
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


#: Topes al leer un .zip de certificados del fabricante: antes de descomprimir
#: se comprueban las entradas y el tamaño total declarado.
MAX_ZIP_ENTRIES = 200
MAX_ZIP_BYTES = 5 * 1024 * 1024
_CERT_SUFFIXES = (".pem", ".crt", ".cer", ".der")
#: Patrones de CN/nombre de los certificados de MediaBlock que nos interesan.
_MANUFACTURER_HINTS = (
    "MD FM SM SPB.", "DOLBY-", ".SR1000.", "SX", "SA-2100",
)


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


def _certificate_cn(cert) -> str:
    """CN del certificado, sin decidir todavía si es hoja o CA."""
    from cryptography.x509.oid import NameOID

    attrs = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    if not attrs:
        return ""
    value = attrs[0].value
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    return str(value).strip()


def _is_ca(cert) -> bool:
    from cryptography import x509

    try:
        return bool(
            cert.extensions.get_extension_for_class(
                x509.BasicConstraints
            ).value.ca
        )
    except x509.ExtensionNotFound:
        return False


def _sha_rank(cert) -> int:
    """0 = SHA-256, 1 = otro, 2 = SHA-1 (el fabricante ya no lo usa)."""
    from cryptography.hazmat.primitives import hashes

    try:
        algorithm = cert.signature_hash_algorithm
    except Exception:  # noqa: BLE001 - algoritmo no soportado
        return 1
    if isinstance(algorithm, hashes.SHA256):
        return 0
    if isinstance(algorithm, hashes.SHA1):
        return 2
    return 1


def _has_manufacturer_hint(cn: str, filename: str) -> bool:
    text = f"{cn} {filename}".upper()
    return any(hint in text for hint in _MANUFACTURER_HINTS)


def _certificate_from_zip(path: Path) -> tuple[str, str]:
    """Elige el certificado del MediaBlock dentro de un .zip de fabricante.

    Descarta raíces/intermedias (CA), certificados de gestión (SMS) y prefiere
    la hoja firmada con SHA-256. Si quedan varias, usa los patrones de
    fabricante; si aun así hay duda, no adivina: pide al operador que elija.
    """
    from cryptography.hazmat.primitives import serialization

    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_ZIP_ENTRIES:
                raise CertError(
                    f"El ZIP tiene demasiadas entradas ({len(infos)}; "
                    f"el máximo es {MAX_ZIP_ENTRIES})."
                )
            total = sum(info.file_size for info in infos if not info.is_dir())
            if total > MAX_ZIP_BYTES:
                raise CertError(
                    f"El ZIP descomprimido ocupa {total // (1024 * 1024)} MB; "
                    f"el máximo es {MAX_ZIP_BYTES // (1024 * 1024)} MB."
                )

            candidates: list[tuple[object, str, str]] = []
            for info in infos:
                if info.is_dir():
                    continue
                name = info.filename.replace("\\", "/")
                if "__MACOSX" in name.split("/"):
                    continue
                if not name.lower().endswith(_CERT_SUFFIXES):
                    continue
                with archive.open(info) as handle:
                    raw = handle.read(MAX_ZIP_BYTES + 1)
                if len(raw) > MAX_ZIP_BYTES:
                    raise CertError(
                        "Un certificado del ZIP supera el tamaño máximo."
                    )
                try:
                    certs = _load_certs(raw)
                except Exception:  # noqa: BLE001 - se ignora el fichero roto
                    continue
                for cert in certs:
                    cn = _certificate_cn(cert)
                    if not cn or _is_ca(cert):
                        continue
                    if "SMS" in cn.upper() or "SMS" in name.upper():
                        continue
                    candidates.append((cert, cn, name))
    except zipfile.BadZipFile as exc:
        raise CertError(f"El ZIP no es válido: {exc}") from exc

    if not candidates:
        raise CertError("El ZIP no contiene ningún certificado de sala válido.")

    best_rank = min(_sha_rank(cert) for cert, _, _ in candidates)
    pool = [item for item in candidates if _sha_rank(item[0]) == best_rank]
    hinted = [item for item in pool if _has_manufacturer_hint(item[1], item[2])]
    if hinted:
        pool = hinted

    unique: dict[str, tuple[object, str, str]] = {}
    for item in pool:
        unique.setdefault(item[1], item)
    if len(unique) == 1:
        cn, (cert, _, _) = next(iter(unique.items()))
        pem = cert.public_bytes(serialization.Encoding.PEM).decode(
            "ascii", errors="replace"
        )
        return cn, pem

    raise CertError(
        "El ZIP contiene varios certificados de sala ("
        + ", ".join(sorted(unique))
        + "): elija el del MediaBlock."
    )


def _cn_with_cryptography(raw: bytes) -> tuple[str, str]:
    from cryptography.hazmat.primitives import serialization

    certs = _load_certs(raw)
    if not certs:
        raise CertError("El fichero no contiene ningún certificado")
    cert = _pick_leaf(certs)

    cn = _certificate_cn(cert)
    if not cn:
        raise CertError("El certificado no contiene el campo CN (Common Name)")
    pem = cert.public_bytes(serialization.Encoding.PEM).decode("ascii", errors="replace")
    return cn, pem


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
    """Devuelve (cn, texto_pem) desde un .pem/.crt/.cer/.der o un .zip."""
    p = Path(path)
    if not p.exists():
        raise CertError(f"No existe el fichero: {p}")
    try:
        if p.suffix.lower() == ".zip":
            return _certificate_from_zip(p)
        return _cn_with_cryptography(p.read_bytes())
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
