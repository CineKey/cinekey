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
"""Lectura del certificado de un servidor GDC por su protocolo de red.

Los servidores GDC (SR-1000, DSR…) escuchan en el **puerto TCP 49153** un
protocolo de comandos XML con este marco:

    cabecera 16 bytes  `06 0E 2B 34 02 05 01 01 0F 15 01 10 00 00 00 00`
    longitud  4 bytes  `83 xx xx xx`  (BER, 3 bytes big-endian)
    datos   variable    XML UTF-8

La respuesta lleva la misma cabecera pero con `0x11` en el byte 15.

Comandos de certificado (v2.2, sección 4.9):

    GET_CERTIFICATES       → <certificate>PEM</certificate>
    GET_CERTIFICATE_CHAIN  → <chain>PEM con varios bloques</chain>

Referencia: «GDC DSR Server Network Control Protocol v2.2» y la implementación
pública de CineTMS (github.com/1105821037/CineTMS, módulo `gdc`).

Todo aquí es de **solo lectura**: se descarga un certificado, nunca se envía
nada al equipo (nada de escribir, borrar o mandar KDM).
"""

from __future__ import annotations

import socket
import xml.etree.ElementTree as ET

DEFAULT_PORT = 49153
PROTOCOL_VERSION = "2.2"

_COMMAND_HEADER = bytes(
    [0x06, 0x0E, 0x2B, 0x34, 0x02, 0x05, 0x01, 0x01,
     0x0F, 0x15, 0x01, 0x10, 0x00, 0x00, 0x00, 0x00]
)
_RESPONSE_HEADER = bytes(
    [0x06, 0x0E, 0x2B, 0x34, 0x02, 0x05, 0x01, 0x01,
     0x0F, 0x15, 0x01, 0x11, 0x00, 0x00, 0x00, 0x00]
)
_HEADER_LEN = len(_COMMAND_HEADER)
_BER_PREFIX = 0x83
_MAX_PAYLOAD = 0xFFFFFF
#: Un certificado PEM no pasa de unos pocos KB; la cadena, de decenas.
_MAX_BUFFER = 4 * 1024 * 1024


class GdcSmsError(Exception):
    """Error comunicando con el servidor GDC (apto para el operador)."""


# --------------------------------------------------------------------------- #
# Marco: codificación y descodificación
# --------------------------------------------------------------------------- #
def encode_length(length: int) -> bytes:
    """Longitud en BER «long form»: `83` + 3 bytes en big-endian."""
    if length < 0 or length > _MAX_PAYLOAD:
        raise GdcSmsError(f"Longitud de payload no soportada: {length}")
    return bytes([_BER_PREFIX, (length >> 16) & 0xFF, (length >> 8) & 0xFF,
                  length & 0xFF])


def decode_length(buf: bytes) -> int:
    if len(buf) < 4:
        raise GdcSmsError("Longitud BER incompleta")
    if buf[0] != _BER_PREFIX:
        raise GdcSmsError(f"Prefijo BER inesperado: 0x{buf[0]:02x}")
    return (buf[1] << 16) | (buf[2] << 8) | buf[3]


def encode_command(xml: str) -> bytes:
    """XML → bytes listos para escribir en el socket."""
    payload = xml.encode("utf-8")
    return _COMMAND_HEADER + encode_length(len(payload)) + payload


def decode_frames(buf: bytes, header: bytes = _RESPONSE_HEADER) -> tuple[list[str], bytes]:
    """Separa los frames completos de `buf`; devuelve (xml, resto pendiente).

    `header` = cabecera esperada: la de respuesta (`0x11`) para el cliente y
    la de comando (`0x10`) si se emula un equipo que recibe.
    """
    frames: list[str] = []
    while len(buf) >= _HEADER_LEN + 4:
        if buf[:_HEADER_LEN] != header:
            head = buf[:_HEADER_LEN].hex(" ")
            raise GdcSmsError(
                "Cabecera de frame desconocida "
                f"({head}): ¿habla por el puerto {DEFAULT_PORT}?"
            )
        length = decode_length(buf[_HEADER_LEN:_HEADER_LEN + 4])
        total = _HEADER_LEN + 4 + length
        if len(buf) < total:
            break
        frames.append(buf[_HEADER_LEN + 4:total].decode("utf-8", "replace"))
        buf = buf[total:]
    return frames, buf


# --------------------------------------------------------------------------- #
# Comandos
# --------------------------------------------------------------------------- #
def build_command(cmd: str, params: dict[str, str] | None = None) -> str:
    """`<command version="2.2" cmd="GET_CERTIFICATES"/>` (+ hijos si los hay)."""
    attrs = f'version="{PROTOCOL_VERSION}" cmd="{cmd}"'
    if not params:
        return f'<?xml version="1.0" encoding="UTF-8" ?>\n<command {attrs}/>'
    body = "".join(
        f"  <{key}>{value}</{key}>\n" for key, value in params.items()
    )
    return (
        f'<?xml version="1.0" encoding="UTF-8" ?>\n'
        f"<command {attrs}>\n{body}</command>"
    )


def _local_name(tag: str) -> str:
    """Quita el espacio de nombres de un tag XML, si lo trae."""
    return tag.rsplit("}", 1)[-1]


def parse_response(xml_text: str) -> ET.Element:
    """Valida que sea una respuesta y devuelve su elemento raíz."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise GdcSmsError(f"Respuesta ilegible del equipo: {exc}") from exc

    if _local_name(root.tag) != "response":
        raise GdcSmsError(f"Respuesta inesperada: <{_local_name(root.tag)}>")
    if root.get("status", "").upper() == "ERROR":
        message = ""
        for child in root:
            message = (child.text or "").strip() or message
        raise GdcSmsError(f"El equipo rechazó el comando: {message or 'sin detalle'}")
    return root


def pem_from_response(root: ET.Element) -> str:
    """Extrae el PEM del XML: del <certificate>, o del <chain> si trae cadena."""
    blocks: list[str] = []
    for node in root.iter():
        name = _local_name(node.tag).lower()
        if name not in ("certificate", "chain"):
            continue
        text = (node.text or "").strip()
        if "BEGIN CERTIFICATE" in text:
            blocks.append(text)
    if not blocks:
        raise GdcSmsError("El equipo respondió sin certificado.")
    return "\n".join(blocks) + "\n"


def server_info(ip: str, port: int = DEFAULT_PORT,
                timeout: float = 3.0) -> dict[str, str]:
    """Serie y versiones del GDC (`GET_SERVER_INFO`), para diagnóstico.

    Devuelve las claves `serial`, `os`, `software` y `firmware`; las que el
    equipo no publique quedan vacías.
    """
    root = send_command(ip, "GET_SERVER_INFO", port=port, timeout=timeout)
    info = {"serial": "", "os": "", "software": "", "firmware": ""}
    for node in root.iter():
        name = _local_name(node.tag)
        if name in ("serial", "serial_number") and not info["serial"]:
            info["serial"] = (node.text or "").strip()
        elif name == "version":
            for key in ("os", "software", "firmware"):
                if not info[key]:
                    info[key] = (node.get(key) or "").strip()
    return info


# --------------------------------------------------------------------------- #
# Red
# --------------------------------------------------------------------------- #
def send_command(ip: str, cmd: str, params: dict[str, str] | None = None,
                 port: int = DEFAULT_PORT, timeout: float = 10.0) -> ET.Element:
    """Envía un comando y devuelve la respuesta ya validada.

    Un comando por conexión (así lo pide el protocolo: «un solo comando
    pendiente por conexión»); se cierra el socket al terminar.
    """
    payload = encode_command(build_command(cmd, params))
    buf = b""

    try:
        with socket.create_connection((ip, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(payload)
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    raise GdcSmsError(
                        f"{ip} cerró la conexión sin respuesta al comando {cmd}."
                    )
                buf += chunk
                if len(buf) > _MAX_BUFFER:
                    raise GdcSmsError("Respuesta demasiado grande del equipo.")
                frames, buf = decode_frames(buf)
                if frames:
                    return parse_response(frames[0])
    except GdcSmsError:
        raise
    except (OSError, socket.timeout) as exc:
        raise GdcSmsError(
            f"No se pudo hablar con {ip}:{port} ({cmd}): {exc}"
        ) from exc


def get_certificate_pem(ip: str, port: int = DEFAULT_PORT,
                        timeout: float = 10.0) -> tuple[str, str]:
    """Certificado del servidor GDC. Devuelve (pem, comando usado).

    Prueba `GET_CERTIFICATES`; si el equipo no lo soporta, `GET_CERTIFICATE_CHAIN`.
    """
    errors: list[str] = []
    for cmd in ("GET_CERTIFICATES", "GET_CERTIFICATE_CHAIN"):
        try:
            root = send_command(ip, cmd, port=port, timeout=timeout)
            return pem_from_response(root), cmd
        except GdcSmsError as exc:
            errors.append(str(exc))
    raise GdcSmsError(" · ".join(errors) or "Sin certificado del equipo.")
