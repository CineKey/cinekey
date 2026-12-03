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
"""Lectura del certificado directamente desde el reproductor de sala.

Dolby (Doremi / IMS3000) publica su certificado por SOAP:

    POST http://<IP>:8080/dcinema/ws/smi/v1/SystemManagementService
    SOAPAction: http://www.dolby.com/dcinema/ws/smi/v1/getSecurityManagerCertificate

    → getSecurityManagerCertificateRequest  { auditoriumNumber? }
    → getSecurityManagerCertificateResponse {
          securityManagerCertificateInfo[] { auditoriumNumber,
                                             securityManagerCertificate } }

`securityManagerCertificate` viene como texto PEM (a veces con \\n escapados o
en base64); se devuelve el certificado hoja (el de la propia sala) para casar
los KDM por CN.

(Fuente: SystemManagement.wsdl / SystemManagement.xsd locales.)
"""

from __future__ import annotations

import re
import urllib.error
import urllib.request

DEFAULT_PORT = 8080
ENDPOINT_PATH = "/dcinema/ws/smi/v1/SystemManagementService"
SOAP_ACTION = "http://www.dolby.com/dcinema/ws/smi/v1/getSecurityManagerCertificate"

_PEM_BLOCK = re.compile(
    r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", re.S
)


class PlayerError(Exception):
    pass


def _envelope(auditorium: str) -> str:
    aud = ""
    if auditorium:
        safe = auditorium.replace("&", "&amp;").replace("<", "&lt;")
        aud = f"<v1:auditoriumNumber>{safe}</v1:auditoriumNumber>"
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"'
        ' xmlns:v1="http://www.dolby.com/dcinema/ws/smi/v1_1">'
        "<soap:Header/><soap:Body>"
        "<v1:getSecurityManagerCertificateRequest>"
        f"{aud}"
        "</v1:getSecurityManagerCertificateRequest>"
        "</soap:Body></soap:Envelope>"
    )


def _post(ip: str, port: int, auditorium: str, timeout: int = 15) -> str:
    url = f"http://{ip}:{port}{ENDPOINT_PATH}"
    request = urllib.request.Request(
        url,
        data=_envelope(auditorium).encode("utf-8"),
        headers={
            "Content-Type": 'text/xml; charset="utf-8"',
            "SOAPAction": f'"{SOAP_ACTION}"',
            "User-Agent": "KDM-Manager/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        raise PlayerError(f"El equipo respondió HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise PlayerError(
            f"No se pudo conectar con {ip}:{port} ({exc.reason})"
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise PlayerError(f"Error de comunicación con {ip}: {exc}") from exc


def _extract_pem_texts(xml: str) -> list[str]:
    """Todos los bloques PEM/posibles certificados del cuerpo de la respuesta."""
    xml = xml.replace("\\n", "\n").replace("\\r", "")
    blocks = _PEM_BLOCK.findall(xml)
    if blocks:
        return blocks

    # ¿Viene en base64?
    for tag in ("securityManagerCertificate", "certificate"):
        match = re.search(
            rf"<[^>]*{tag}[^>]*>([^<]+)</", xml, re.I | re.S
        )
        if match:
            import base64

            raw = match.group(1).strip()
            try:
                decoded = base64.b64decode(raw, validate=False)
                text = decoded.decode("utf-8", errors="replace")
                found = _PEM_BLOCK.findall(text)
                if found:
                    return found
                if "BEGIN" in text:
                    return [text]
            except Exception:
                if "BEGIN" in raw:
                    return [raw]
    return []


def _leaf_pem(blocks: list[str]) -> tuple[str, str]:
    """Elige el certificado hoja (el de la sala, no la cadena de firmantes)."""
    try:
        from cryptography import x509
        from cryptography.x509.oid import NameOID
    except ImportError:
        return blocks[0], blocks[0]

    parsed = []
    for block in blocks:
        try:
            cert = x509.load_pem_x509_certificate(block.encode("ascii", errors="ignore"))
        except Exception:
            continue
        is_ca = False
        try:
            from cryptography.x509 import BasicConstraints

            ext = cert.extensions.get_extension_for_class(BasicConstraints)
            is_ca = bool(ext.value.ca)
        except Exception:
            pass
        parsed.append((cert, is_ca, block))

    if not parsed:
        return blocks[0], blocks[0]

    leaves = [b for _c, ca, b in parsed if not ca]
    chosen = leaves[0] if leaves else parsed[0][2]

    attrs = parsed[[i for i, (_c, _ca, b) in enumerate(parsed) if b is chosen][0]][
        0
    ].subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    return chosen, (attrs[0].value if attrs else "")


def _all_leaf_cns(blocks: list[str]) -> list[str]:
    """CN de todos los certificados hoja que devolvió el equipo.

    Un Dolby CAT745 declara **dos**: el del Security Manager y el del Show
    Store. Un KDM puede venir firmado para cualquiera de los dos, así que
    quedarse con el primero da falsos negativos al casar la sala.
    """
    try:
        from cryptography import x509
        from cryptography.x509.oid import NameOID
        from cryptography.x509 import BasicConstraints
    except ImportError:
        return []
    cns: list[str] = []
    for block in blocks:
        try:
            cert = x509.load_pem_x509_certificate(
                block.encode("ascii", errors="ignore")
            )
            try:
                if cert.extensions.get_extension_for_class(
                    BasicConstraints
                ).value.ca:
                    continue
            except Exception:  # noqa: BLE001 - sin la extensión: no es CA
                pass
            names = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
        except Exception:  # noqa: BLE001 - bloque ilegible: se ignora
            continue
        if names and names[0].value not in cns:
            cns.append(names[0].value)
    return cns


def all_certificate_cns(ip: str, port: int = DEFAULT_PORT,
                        auditorium: str = "") -> list[str]:
    """Todos los CN del equipo (solo lectura). Vacío si no contesta."""
    try:
        xml = _post(ip, port or DEFAULT_PORT, auditorium)
    except Exception:  # noqa: BLE001
        return []
    return _all_leaf_cns(_extract_pem_texts(xml))


def get_certificate_from_player(ip: str, port: int = DEFAULT_PORT,
                                auditorium: str = "") -> tuple[str, str]:
    """Devuelve (cn, pem) leyéndolo del propio reproductor por SOAP.

    Lanza `PlayerError` con un mensaje apto para el usuario si algo falla.
    """
    ip = (ip or "").strip()
    if not ip:
        raise PlayerError("La sala no tiene IP configurada")

    xml = _post(ip, port or DEFAULT_PORT, auditorium)
    if "Fault" in xml and "faultstring" in xml:
        fault = re.search(r"<faultstring[^>]*>([^<]+)</", xml)
        raise PlayerError(f"El equipo devolvió un error: "
                          f"{fault.group(1) if fault else 'Fault SOAP'}")

    blocks = _extract_pem_texts(xml)
    if not blocks:
        snippet = re.sub(r"\s+", " ", xml)[:200]
        raise PlayerError(
            f"El equipo no devolvió certificado (respuesta: {snippet})"
        )

    pem, cn = _leaf_pem(blocks)
    if not cn:
        raise PlayerError("El certificado no contiene CN (Common Name)")
    return cn, pem
