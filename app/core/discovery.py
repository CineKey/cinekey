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
"""Descubrimiento de equipos en la red de sala.

Inspirado en el *Device Discovery* de Cinema Catcher (SNMP + escaneo de rango)
y en `jamiegau/cinema-nmap-scripts`.

Flujo:
  1. `parse_target_range()`  → lista de IPs a partir de un rango de texto.
  2. `ping_sweep()`          → qué IPs responden (concurrencia con hilos).
  3. `snmp_probe()`          → vendor / producto / serie / software por SNMP.
  4. `discover()`            → los tres pasos encadenados.

El cliente SNMP es **v2c puro** (UDP + BER), sin dependencias externas, para
que el `.exe` portátil no crezca. Solo hace GET: es lectura, nada más.
"""

from __future__ import annotations

import ipaddress
import re
import shutil
import socket
import ssl
import subprocess
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

# --------------------------------------------------------------------------- #
# OIDs SNMP básicas (MIB-II)
# --------------------------------------------------------------------------- #
OID_SYS_DESCR = "1.3.6.1.2.1.1.1.0"
OID_SYS_OBJECT_ID = "1.3.6.1.2.1.1.2.0"
OID_SYS_NAME = "1.3.6.1.2.1.1.5.0"
OID_SYS_LOCATION = "1.3.6.1.2.1.1.6.0"
OID_SYS_CONTACT = "1.3.6.1.2.1.1.4.0"
OID_IF_NUMBER = "1.3.6.1.2.1.2.1.0"

DEFAULT_COMMUNITY = "public"
DEFAULT_SNMP_PORT = 161
MAX_TARGETS = 2048

# Puertos que suelen identificar a un reproductor de sala.
HTTP_PORTS = (8080, 80, 8443, 443)

# Palabras clave → fabricante de nuestra lista (`page_screens.VENDORS`).
_VENDOR_RULES: list[tuple[str, str]] = [
    ("dolby", "Dolby/Doremi"), ("dss1", "Dolby/Doremi"),
    ("dss2", "Dolby/Doremi"), ("dss-", "Dolby/Doremi"),
    ("ims3000", "Dolby/Doremi"), ("ims2000", "Dolby/Doremi"),
    ("cat745", "Dolby/Doremi"), ("cat 745", "Dolby/Doremi"),
    ("doremi", "Dolby/Doremi"), ("dcp2000", "Dolby/Doremi"),
    ("gdc", "GDC"), ("sr6400", "GDC"), ("sr-6400", "GDC"),
    ("sr1000", "GDC"), ("sr-1000", "GDC"),
    ("qube", "Qube"), ("cineserver", "Qube"), ("cineplayer", "Qube"),
    ("barco", "Barco"), ("icap", "Barco"),
    ("christie", "Christie"), ("cp42", "Christie"), ("cp44", "Christie"),
    ("sony", "Sony"), ("srx-", "Sony"),
]

# El separador es obligatorio: sin él, «SNMP4J-Agent» (agente SNMP de un
# aparato cualquiera) se comería «MP4J-Agent» como si fuera serie.
_SERIAL_RE = re.compile(
    r"\b(?:S/N|SN|Serial(?:\s*(?:No|Number|#))?|Serie)"
    r"(?:\s*[:#=]\s*|\s+)"
    r"([A-Za-z0-9][A-Za-z0-9._/-]{2,})",
    re.IGNORECASE,
)

# Puertos que forman la huella digital de un reproductor de sala.
# No es un escaneo exhaustivo: solo los que distinguen fabricantes.
FINGERPRINT_PORTS = (
    21, 22, 80, 443, 445, 554, 8080, 8443, 5432, 2049, 5900, 6000,
    49152, 49153, 9000,
)
BANNER_PORTS = (21, 22)

# Huella: puertos abiertos + banner → (fabricante, producto, detalle).
# Reglas conservadoras: solo se afirma el fabricante si la señal es típica.
_PORT_RULES: list[tuple[set[int], str, str]] = [
    ({5432}, "Dolby/Doremi", "PostgreSQL embebido (DSS / CAT745 / IMS)"),
    ({2049}, "GDC", "NFS (servidor CINITY / SR1000)"),
    ({49152}, "GDC", "puerto de sesión del reproductor GDC"),
]


# --------------------------------------------------------------------------- #
# Datos
# --------------------------------------------------------------------------- #
@dataclass
class Device:
    """Un equipo encontrado en la red de sala."""

    ip: str
    alive: bool = False
    vendor: str = ""
    product: str = ""
    serial: str = ""
    software: str = ""
    sys_name: str = ""
    sys_location: str = ""
    sys_descr: str = ""
    http_port: int = 0
    http_title: str = ""
    http_text: str = ""
    ports: list[int] = field(default_factory=list)
    banners: dict[str, str] = field(default_factory=dict)
    fingerprint: str = ""
    screen: str = ""           # nº de pantalla que declara el propio equipo
    source_api: bool = False   # True si la serie sale de su web (sin login)
    error: str = ""
    oids: dict[str, str] = field(default_factory=dict)

    @property
    def summary(self) -> str:
        """Texto corto para la tabla: «GDC SR1000 SR0000»."""
        parts = [p for p in (self.vendor, self.product, self.serial) if p]
        return " ".join(parts) or (self.sys_descr[:60] or "sin identificar")

    @property
    def is_player(self) -> bool:
        """¿Es equipo que sirve para KDM (reproductor de sala)?

        Las reglas de clasificación solo devuelven marcas de sala (Dolby,
        GDC, Qube, Barco, Christie, Sony), así que tener fabricante o modelo
        identificado significa que es equipamiento de cine. El resto de lo
        que responde en la red (PCs, impresoras, enrutadores…) queda como
        «otro» y no debe convertirse en sala.
        """
        return bool((self.vendor or "").strip() or (self.product or "").strip())


# --------------------------------------------------------------------------- #
# 1. Rangos
# --------------------------------------------------------------------------- #
def _expand_token(token: str) -> list[str]:
    """Expande un fragmento de rango a IPs concretas."""
    token = token.strip()
    if not token:
        return []

    # CIDR: 192.168.1.0/24
    if "/" in token:
        try:
            net = ipaddress.ip_network(token, strict=False)
        except ValueError:
            return []
        if net.num_addresses > MAX_TARGETS:
            raise ValueError(
                f"El rango {token} tiene {net.num_addresses} direcciones "
                f"(máximo {MAX_TARGETS})"
            )
        return [str(h) for h in net.hosts()] or [str(net.network_address)]

    # Guion: 192.168.1.1-192.168.1.50  o  192.168.1.1-254
    if "-" in token:
        left, _, right = token.partition("-")
        left, right = left.strip(), right.strip()
        try:
            start = ipaddress.ip_address(left)
        except ValueError:
            return []
        if "." in right and ":" not in right:
            try:
                end = ipaddress.ip_address(right)
            except ValueError:
                return []
        else:
            # Solo la última parte: 192.168.1.1-254
            try:
                end = ipaddress.ip_address(f"{left.rsplit('.', 1)[0]}.{right}")
            except ValueError:
                return []
        if int(end) < int(start):
            start, end = end, start
        count = int(end) - int(start) + 1
        if count > MAX_TARGETS:
            raise ValueError(
                f"El rango {token} tiene {count} direcciones "
                f"(máximo {MAX_TARGETS})"
            )
        return [str(ipaddress.ip_address(int(start) + i)) for i in range(count)]

    # IP suelta
    try:
        return [str(ipaddress.ip_address(token))]
    except ValueError:
        return []


def parse_target_range(text: str) -> list[str]:
    """Interpreta el rango de red escrito por el operador.

    Acepta los formatos que se ven en la práctica:

        192.168.1.1,192.168.1.254     (inicio, fin — estilo Cinema Catcher)
        192.168.1.1-254               (guion con la última parte)
        192.168.1.1-192.168.1.50      (guion completo)
        192.168.1.0/24                (CIDR)
        192.168.1.5, 192.168.1.9      (lista de IPs sueltas)
        192.168.1.7                   (una sola)
    """
    text = (text or "").strip()
    if not text:
        return []

    tokens = [t for t in re.split(r"[,\s;]+", text) if t]

    # Dos IPs sueltas y nada más → se interpretan como inicio y fin.
    if len(tokens) == 2 and all(_is_plain_ip(t) for t in tokens):
        try:
            start = int(ipaddress.ip_address(tokens[0]))
            end = int(ipaddress.ip_address(tokens[1]))
        except ValueError:
            start = end = -1
        if start >= 0 and end >= 0:
            lo, hi = (start, end) if start <= end else (end, start)
            if hi - lo + 1 > MAX_TARGETS:
                raise ValueError(
                    f"El rango tiene {hi - lo + 1} direcciones "
                    f"(máximo {MAX_TARGETS})"
                )
            return [str(ipaddress.ip_address(i)) for i in range(lo, hi + 1)]

    seen: set[str] = set()
    result: list[str] = []
    for token in tokens:
        for ip in _expand_token(token):
            if ip not in seen:
                seen.add(ip)
                result.append(ip)

    if len(result) > MAX_TARGETS:
        raise ValueError(
            f"El rango tiene {len(result)} direcciones (máximo {MAX_TARGETS})"
        )
    return result


def _is_plain_ip(token: str) -> bool:
    try:
        ipaddress.ip_address(token.strip())
        return True
    except ValueError:
        return False


# --------------------------------------------------------------------------- #
# 2. Ping sweep
# --------------------------------------------------------------------------- #
def ping(ip: str, timeout_s: float = 1.2) -> bool:
    """¿Responde esta IP? Usa el `ping` del sistema (sin librerías extra)."""
    if not shutil.which("ping"):
        # Sin ping disponible: sonda TCP al puerto 80 como alternativa.
        return _tcp_probe(ip, 80, timeout_s)

    if _is_windows():
        cmd = ["ping", "-n", "1", "-w", str(int(timeout_s * 1000)), ip]
    else:
        cmd = ["ping", "-c", "1", "-W", str(max(1, int(timeout_s))), ip]

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            cmd, capture_output=True, timeout=timeout_s + 2,
            creationflags=flags, errors="replace",
        )
    except Exception:  # noqa: BLE001
        return False
    return proc.returncode == 0


def _is_windows() -> bool:
    import sys

    return sys.platform == "win32"


def _tcp_probe(ip: str, port: int, timeout_s: float) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def ping_sweep(ips: list[str], workers: int = 64,
               timeout_s: float = 1.2,
               progress: Callable[[str], None] | None = None) -> list[str]:
    """Devuelve las IPs que responden, en el mismo orden de entrada."""
    if not ips:
        return []
    alive: set[str] = set()
    done = 0
    with ThreadPoolExecutor(max_workers=min(workers, len(ips))) as pool:
        futures = {pool.submit(ping, ip, timeout_s): ip for ip in ips}
        for future in as_completed(futures):
            ip = futures[future]
            try:
                if future.result():
                    alive.add(ip)
            except Exception:  # noqa: BLE001
                pass
            done += 1
            if progress and (done % 25 == 0 or done == len(ips)):
                progress(f"Escaneando {done}/{len(ips)} — "
                         f"{len(alive)} en respuesta")
    return [ip for ip in ips if ip in alive]


# --------------------------------------------------------------------------- #
# 3. SNMP v2c (GET puro, sin dependencias)
# --------------------------------------------------------------------------- #
class SnmpError(Exception):
    pass


def _tlv(tag: int, value: bytes) -> bytes:
    length = len(value)
    if length < 0x80:
        return bytes([tag, length]) + value
    n = (length.bit_length() + 7) // 8
    return bytes([tag, 0x80 | n]) + length.to_bytes(n, "big") + value


def _read_tlv(buf: bytes, pos: int) -> tuple[int, bytes, int]:
    if pos + 2 > len(buf):
        raise SnmpError("Respuesta SNMP truncada")
    tag = buf[pos]
    first = buf[pos + 1]
    pos += 2
    if first & 0x80:
        n = first & 0x7F
        if n == 0 or pos + n > len(buf):
            raise SnmpError("Longitud SNMP no válida")
        length = int.from_bytes(buf[pos:pos + n], "big")
        pos += n
    else:
        length = first
    if pos + length > len(buf):
        raise SnmpError("Respuesta SNMP truncada")
    return tag, buf[pos:pos + length], pos + length


def _encode_int(value: int) -> bytes:
    if value >= 0:
        if value == 0:
            body = b"\x00"
        else:
            n = (value.bit_length() + 7) // 8
            body = value.to_bytes(n, "big")
            if body[0] & 0x80:            # bit de signo: se precede de 0x00
                body = b"\x00" + body
    else:
        # Negativo: complemento a dos, con el bit de signo ya puesto.
        n = (value.bit_length() + 8) // 8
        body = value.to_bytes(n, "big", signed=True)
    return _tlv(0x02, body)


def _encode_oid(oid: str) -> bytes:
    parts = [int(p) for p in oid.split(".") if p != ""]
    if len(parts) < 2:
        raise SnmpError(f"OID no válida: {oid}")
    body = bytes([40 * parts[0] + parts[1]])
    for part in parts[2:]:
        chunk = [part & 0x7F]
        part >>= 7
        while part:
            chunk.append(0x80 | (part & 0x7F))
            part >>= 7
        body += bytes(reversed(chunk))
    return _tlv(0x06, body)


def _decode_int(body: bytes) -> int:
    return int.from_bytes(body, "big", signed=True) if body else 0


def _decode_oid(body: bytes) -> str:
    if not body:
        return ""
    first = body[0]
    parts = [str(first // 40), str(first % 40)]
    value = 0
    for byte in body[1:]:
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            parts.append(str(value))
            value = 0
    return ".".join(parts)


def _decode_value(tag: int, body: bytes) -> str:
    if tag == 0x02:                                    # INTEGER
        return str(_decode_int(body))
    if tag in (0x04, 0x48, 0x43, 0x44):                # OCTET STRING / etc.
        return body.decode("utf-8", errors="replace").strip("\x00").strip()
    if tag == 0x06:                                    # OID
        return _decode_oid(body)
    if tag in (0x41, 0x42, 0x46):                      # Counter/Gauge/TimeTicks
        return str(int.from_bytes(body, "big")) if body else ""
    if tag == 0x40 and len(body) == 4:                  # IpAddress
        return ".".join(str(b) for b in body)
    if tag == 0x05:                                    # NULL
        return ""
    return body.decode("utf-8", errors="replace").strip()


def _build_get(oids: list[str], request_id: int, community: str) -> bytes:
    varbinds = b"".join(
        _tlv(0x30, _encode_oid(oid) + b"\x05\x00") for oid in oids
    )
    pdu = _tlv(
        0xA0,
        _encode_int(request_id) + _encode_int(0) + _encode_int(0)
        + _tlv(0x30, varbinds),
    )
    body = _encode_int(1) + _tlv(0x04, community.encode("utf-8")) + pdu
    return _tlv(0x30, body)


def _parse_response(data: bytes) -> tuple[int, list[tuple[str, int, bytes]]]:
    """→ (error_status, [(oid, tag, valor), …])"""
    # La respuesta es una SEQUENCE; hay que parsear SU CONTENIDO, no saltarla.
    _tag, inner, _end = _read_tlv(data, 0)

    _tag, _version, pos = _read_tlv(inner, 0)
    _tag, _community, pos = _read_tlv(inner, pos)
    tag, pdu, pos = _read_tlv(inner, pos)
    if tag != 0xA2:
        raise SnmpError(f"PDU SNMP inesperada (0x{tag:02x})")

    _tag, _rid, p = _read_tlv(pdu, 0)
    _tag, err_raw, p = _read_tlv(pdu, p)
    _tag, _eidx, p = _read_tlv(pdu, p)
    _tag, varbinds, p = _read_tlv(pdu, p)

    results: list[tuple[str, int, bytes]] = []
    q = 0
    while q < len(varbinds):
        _t, vb, q = _read_tlv(varbinds, q)
        _t, oid_raw, r = _read_tlv(vb, 0)
        _t, val, r = _read_tlv(vb, r)
        results.append((_decode_oid(oid_raw), _t, val))
    return _decode_int(err_raw), results


def snmp_get(oids: list[str], ip: str,
             community: str = DEFAULT_COMMUNITY,
             port: int = DEFAULT_SNMP_PORT,
             timeout_s: float = 2.0,
             retries: int = 1) -> dict[str, str]:
    """GET múltiple por SNMPv2c. Devuelve {oid: valor} (vacío si no llega)."""
    if not oids:
        return {}
    request = _build_get(oids, 1, community or DEFAULT_COMMUNITY)
    last_error: Exception | None = None

    for _attempt in range(retries + 1):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(timeout_s)
        try:
            sock.sendto(request, (ip, port))
            data, _addr = sock.recvfrom(65535)
            err_status, values = _parse_response(data)
            if err_status not in (0,):
                raise SnmpError(f"error-status {err_status}")
            return {oid: _decode_value(t, v) for oid, t, v in values}
        except (OSError, SnmpError) as exc:
            last_error = exc
        finally:
            sock.close()

    raise SnmpError(str(last_error) if last_error else "sin respuesta")


# --------------------------------------------------------------------------- #
# 4. Identificación
# --------------------------------------------------------------------------- #
def classify_vendor(text: str) -> str:
    """Fabricante a partir de sysDescr / sysName / sysObjectID."""
    hay = (text or "").lower()
    for needle, vendor in _VENDOR_RULES:
        if needle in hay:
            return vendor
    return ""


def extract_serial(text: str) -> str:
    """Número de serie si aparece en el texto SNMP («S/N SR0000», …)."""
    match = _SERIAL_RE.search(text or "")
    if match:
        return match.group(1).strip(".,;)")
    return ""


def _http_probe(ip: str, timeout_s: float = 1.5) -> tuple[int, str, str]:
    """Busca título y texto en los puertos habituales de un reproductor.

    Devuelve (puerto, título, texto). El texto sirve para identificar equipos
    que **no** hablan SNMP (por ejemplo los Dolby CAT745 de esta sala).
    """
    ctx = ssl._create_unverified_context()  # noqa: S323 - equipos de sala con cert propio
    for port in HTTP_PORTS:
        for use_ssl in (False, True) if port in (443, 8443) else (False,):
            url = f"{'https' if use_ssl else 'http'}://{ip}:{port}/"
            request = urllib.request.Request(
                url, headers={"User-Agent": "CineKey/1.0"}
            )
            try:
                with urllib.request.urlopen(
                    request, timeout=timeout_s, context=ctx if use_ssl else None
                ) as response:
                    body = response.read(8192).decode(
                        "utf-8", errors="replace"
                    )
            except Exception:  # noqa: BLE001
                continue
            title_match = re.search(r"<title[^>]*>(.*?)</title>", body,
                                    re.I | re.S)
            title = title_match.group(1).strip()[:80] if title_match else ""
            # Texto visible (sin etiquetas) para clasificar.
            text = re.sub(r"<[^>]+>", " ", body)
            text = re.sub(r"\s+", " ", text).strip()[:400]
            return port, title, text
    return 0, "", ""


def snmp_probe(ip: str, community: str = DEFAULT_COMMUNITY,
               timeout_s: float = 2.0, retries: int = 1) -> Device:
    """Identifica un equipo concreto por SNMP."""
    device = Device(ip=ip, alive=True)
    oids = [
        OID_SYS_DESCR, OID_SYS_NAME, OID_SYS_LOCATION,
        OID_SYS_CONTACT, OID_SYS_OBJECT_ID,
    ]
    try:
        values = snmp_get(oids, ip, community=community,
                          timeout_s=timeout_s, retries=retries)
    except SnmpError as exc:
        device.error = str(exc)
        return device

    device.oids = values
    device.sys_descr = values.get(OID_SYS_DESCR, "")
    device.sys_name = values.get(OID_SYS_NAME, "")
    device.sys_location = values.get(OID_SYS_LOCATION, "")

    # Unificar todo el texto para clasificar y sacar la serie.
    # Ojo: en varios equipos (GDC) el PRODUCTO va en sysName, no en sysDescr.
    blob = " ".join(
        v for k, v in values.items() if k != OID_SYS_CONTACT
    )
    device.vendor = classify_vendor(blob)
    device.serial = extract_serial(blob) or extract_serial(device.sys_descr)

    # Producto: del conjunto completo (sysName + sysDescr).
    device.product = _guess_product(blob, device.vendor)
    device.software = _guess_software(blob)
    return device


def _guess_product(sys_descr: str, vendor: str) -> str:
    text = sys_descr or ""
    patterns = [
        r"\b(SR-?\d{3,4}[A-Za-z0-9-]*)\b",      # GDC SR1000
        r"\b(CAT\s?745)\b",                      # Dolby CAT745
        r"\b(DSS-?\d{3,4})\b",                   # Dolby DSS1200
        r"\b(IMS\s?\d{3,4})\b",                  # Dolby IMS3000
        r"\b(DCP-?\d{3,4})\b",                   # Doremi DCP2000
        r"\b(CP\d{3,4}[A-Za-z0-9]*)\b",          # Christie CP4230
        r"\b(ICAP-?\w+)\b",                      # Barco
        r"\b(SRX-?\w+)\b",                       # Sony
        r"\b(CineServer\w*)\b",                  # Qube
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            return match.group(1)
    if vendor == "Dolby/Doremi" and "dolby" in text.lower():
        return ""
    return ""


def _guess_software(sys_descr: str) -> str:
    match = re.search(
        r"(?:version|ver|software|v)\s*[:=]?\s*([0-9]+(?:\.[0-9A-Za-z]+)+)",
        sys_descr or "", re.I,
    )
    return match.group(1) if match else ""


# --------------------------------------------------------------------------- #
# 4b. Huella digital: puertos y banners
# --------------------------------------------------------------------------- #
def scan_ports(ip: str, ports: tuple[int, ...] = FINGERPRINT_PORTS,
               timeout_s: float = 0.6) -> list[int]:
    """Puertos abiertos de un equipo (sonda TCP concorrente)."""
    open_ports: list[int] = []

    def check(port: int) -> int | None:
        try:
            with socket.create_connection((ip, port), timeout=timeout_s):
                return port
        except OSError:
            return None

    with ThreadPoolExecutor(max_workers=min(32, len(ports))) as pool:
        for found in pool.map(check, ports):
            if found is not None:
                open_ports.append(found)
    return sorted(open_ports)


def read_banner(ip: str, port: int, timeout_s: float = 2.0) -> str:
    """Banner que manda el servidor al conectar (FTP, SSH, …)."""
    try:
        with socket.create_connection((ip, port), timeout=timeout_s) as sock:
            sock.settimeout(timeout_s)
            if port in BANNER_PORTS or port in (5432, 5900, 6000):
                data = sock.recv(256)
            else:
                sock.sendall(b"HEAD / HTTP/1.0\r\nHost: x\r\n\r\n")
                data = sock.recv(256)
            return data.decode("utf-8", errors="replace").strip()[:160]
    except Exception:  # noqa: BLE001
        return ""


def fingerprint_ports(ports: list[int],
                      banners: dict[str, str] | None = None) -> tuple[str, str, str]:
    """(fabricante, producto, detalle) deducidos de los puertos y banners."""
    banners = banners or {}
    opened = set(ports)

    for needed, vendor, note in _PORT_RULES:
        if needed & opened:
            return vendor, "", note

    # Combinación de señales débiles: HTTP con nombre conocido + puerto extra.
    http = " ".join(
        v for k, v in banners.items() if k in ("80", "443", "8080")
    ).lower()
    if "nginx" in http and 8080 in opened:
        return "GDC", "", "nginx + puerto 8080 (CINITY)"
    if "apache" in http and 22 in opened:
        return "", "", "Apache embebido (reproductor de sala)"

    return "", "", ""


# --------------------------------------------------------------------------- #
# 4c. Consulta a la API propia del equipo (sin usuario)
# --------------------------------------------------------------------------- #
# Algunos reproductores publican su ficha sin pedir autenticación. Verificado
# contra un GDC SR-1000 real:
#   GET /SMS/os/get_info → {"Info": {"Serial": "SR0000", "SysModel": "SR-1000",
#                                    "ScreenNo": "2", "FWVersion": "9.0"}}
# Es la mejor fuente de número de serie: sin ella no se puede pedir después
# el certificado al fabricante.
DEVICE_INFO_PATHS = ("/SMS/os/get_info", "/api/device/info", "/info")


def _device_info(ip: str, timeout_s: float = 2.5) -> dict[str, str]:
    """Ficha del equipo desde su propia web. Devuelve {} si no está disponible."""
    for path in DEVICE_INFO_PATHS:
        for port in (80, 8080):
            url = f"http://{ip}:{port}{path}"
            request = urllib.request.Request(
                url, headers={"User-Agent": "CineKey/1.0"}
            )
            try:
                with urllib.request.urlopen(
                    request, timeout=timeout_s
                ) as response:
                    body = response.read(8192).decode(
                        "utf-8", errors="replace"
                    )
            except Exception:  # noqa: BLE001
                continue
            parsed = _parse_device_info(body)
            if parsed:
                return parsed
    return {}


def _parse_device_info(body: str) -> dict[str, str]:
    """Extrae serie/modelo/software de la respuesta JSON del equipo."""
    body = (body or "").strip()
    if not body.startswith("{"):
        return {}
    try:
        import json

        data = json.loads(body)
    except Exception:  # noqa: BLE001
        return {}

    # Forma del GDC: {"ErrorMessage": "", "Info": {...}}
    info = data.get("Info") if isinstance(data.get("Info"), dict) else data

    out: dict[str, str] = {}
    for key, dest in (
        ("Serial", "serial"), ("serialNumber", "serial"), ("sn", "serial"),
        ("SysModel", "product"), ("ServerModel", "product"),
        ("modelName", "product"), ("Model", "product"),
        ("SMSVersion", "software"), ("FWVersion", "software"),
        ("firmwareVersion", "software"), ("Version", "software"),
        ("ScreenNo", "screen"), ("screenNumber", "screen"),
    ):
        value = info.get(key)
        if value not in (None, "") and dest not in out:
            out[dest] = str(value).strip()
    return out


def enrich_from_api(device: Device, timeout_s: float = 2.5) -> Device:
    """Completa serie/modelo/software desde la web del propio equipo.

    No pisa lo que ya se haya sacado por SNMP: solo rellena huecos.
    """
    if not device.alive:
        return device
    info = _device_info(device.ip, timeout_s)
    if not info:
        return device
    device.serial = device.serial or info.get("serial", "")
    device.product = device.product or info.get("product", "")
    device.software = device.software or info.get("software", "")
    device.screen = device.screen or info.get("screen", "")
    if not device.vendor:
        device.vendor = classify_vendor(
            " ".join((device.product, device.sys_name, device.sys_descr))
        )
    device.source_api = True
    return device


# --------------------------------------------------------------------------- #
# 5. Descubrimiento completo
# --------------------------------------------------------------------------- #
@dataclass
class DiscoveryResult:
    targets: int = 0
    alive: int = 0
    identified: int = 0
    devices: list[Device] = field(default_factory=list)
    error: str = ""


def discover(target_range: str,
             community: str = DEFAULT_COMMUNITY,
             workers: int = 64,
             with_http: bool = True,
             progress: Callable[[str], None] | None = None) -> DiscoveryResult:
    """Escanea el rango, identifica por SNMP y (opcional) mira el puerto web."""

    def report(text: str) -> None:
        if progress:
            progress(text)

    result = DiscoveryResult()
    try:
        ips = parse_target_range(target_range)
    except ValueError as exc:
        result.error = str(exc)
        return result
    if not ips:
        result.error = "No hay ninguna IP que escanear en ese rango"
        return result

    result.targets = len(ips)
    report(f"Escaneando {len(ips)} direcciones…")
    alive_ips = ping_sweep(ips, workers=workers, progress=progress)
    result.alive = len(alive_ips)
    report(f"{len(alive_ips)} equipos responden. Identificando por SNMP…")

    devices: list[Device] = []
    if alive_ips:
        with ThreadPoolExecutor(max_workers=min(32, len(alive_ips))) as pool:
            futures = {
                pool.submit(snmp_probe, ip, community): ip
                for ip in alive_ips
            }
            for future in as_completed(futures):
                ip = futures[future]
                try:
                    device = future.result()
                except Exception as exc:  # noqa: BLE001
                    device = Device(ip=ip, alive=True, error=str(exc))
                if with_http:
                    port, title, text = _http_probe(ip)
                    device.http_port = port
                    device.http_title = title
                    device.http_text = text
                    # Equipo sin SNMP: intentar identificar por su web.
                    if not device.vendor and text:
                        device.vendor = classify_vendor(
                            f"{title} {text} {device.sys_name}"
                        )
                        if not device.product:
                            device.product = _guess_product(
                                f"{title} {text}", device.vendor
                            )

                # Último recurso: huella digital por puertos y banners.
                if not device.vendor:
                    device.ports = scan_ports(ip)
                    device.banners = {
                        str(p): read_banner(ip, p)
                        for p in BANNER_PORTS if p in device.ports
                    }
                    vendor, product, note = fingerprint_ports(
                        device.ports, device.banners
                    )
                    device.vendor = vendor or device.vendor
                    device.product = device.product or product
                    device.fingerprint = note
                    if vendor and not device.product:
                        device.product = _guess_product(
                            " ".join(device.banners.values()), vendor
                        )

                # Completar serie/modelo desde la web del propio equipo:
                # sin serie no se podrá pedir después el certificado.
                if not device.serial or not device.product:
                    try:
                        enrich_from_api(device)
                    except Exception:  # noqa: BLE001
                        pass

                devices.append(device)

    devices.sort(key=lambda d: _ip_key(d.ip))
    result.devices = devices
    result.identified = sum(1 for d in devices if d.vendor or d.product)
    report(
        f"Listo: {result.identified} equipo(s) identificados de "
        f"{len(devices)} en respuesta."
    )
    return result


def _ip_key(ip: str) -> tuple:
    try:
        return tuple(int(p) for p in ip.split("."))
    except ValueError:
        return (999, 999, 999, 999)
