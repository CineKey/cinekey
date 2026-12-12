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
"""Obtención automática del certificado de sala, por fabricante.

Equivalente a los endpoints `GetCertFromPlayer` y `GetCertFromVendorFtp` de
Cinema Catcher, con lo que de verdad se ha verificado contra equipos reales:

  · **Dolby / Doremi (CAT745, DSS, IMS)**
      – desde el portal del fabricante por número de serie (dolbycustomer.com)
      – desde el propio equipo por SOAP (DSS/IMS en :8080)
      – el **CN lleva la serie en hexadecimal** y el portal pide la decimal:
        `CAT745-0000XXXX` ↔ `H#######`. Se puede ir de un lado a otro, así que
        **basta con un KDM para recuperar el certificado de su sala**.
  · **GDC (SR-1000, DSR…)**
      – por su **protocolo de red** (TCP 49153, comandos XML):
        `GET_CERTIFICATES` devuelve el PEM del equipo — igual que el
        `GetCertFromPlayer` de Cinema Catcher, sin credenciales y sin salir
        de la red local del cine.
      – la web pública da serie/modelo/pantalla por `/SMS/os/get_info`
        (sin usuario) y el CN se puede **proponer** a partir de serie+modelo.
  · Resto de fabricantes: aún sin fuente automática.

Todo es de solo lectura: se descarga un certificado, nunca se envía nada.
"""

from __future__ import annotations

import re
import socket
from dataclasses import dataclass, field
from datetime import datetime

from app import VERSION
from app.core import dolby_certs, gdc_sms, player_certs
from app.core.certs import CertError, certificate_from_bytes


class CertSourceError(Exception):
    """Error apto para el usuario al pedir un certificado."""


# --------------------------------------------------------------------------- #
# Tipo de reproductor («sms_type» de Cinema Catcher) — separado del fabricante
# --------------------------------------------------------------------------- #
# El tipo es lo que forma el CN: `Dolby-CAT745-…`, `Dolby-DSS220-…`,
# `.SR1000.SERVERS…`. Un Dolby DSS220 no puede llevar un CN de CAT745, así
# que el token se toma del campo «tipo» y no se hardcodea por fabricante.
def player_type(vendor: str, model: str) -> str:
    """Tipo de reproductor normalizado (el token que va dentro del CN).

        ("Dolby/Doremi", "cat745")    → CAT745
        ("Dolby/Doremi", "DSS-220")   → DSS220
        ("Dolby/Doremi", "")          → CAT745  (patrón comprobado en varios equipos)
        ("GDC", "SR-1000")            → SR1000
        ("GDC", "")                   → ""      (sin modelo no se adivina)
    """
    clean = re.sub(r"[^A-Za-z0-9]", "", model or "").upper()
    if clean:
        return clean
    if is_dolby(vendor):
        return "CAT745"
    return ""


# --------------------------------------------------------------------------- #
# Serie de Dolby: hexadecimal (en el CN) ↔ decimal (en el portal)
# --------------------------------------------------------------------------- #
# Cualquier tipo de media block (CAT745, DSS220, IMS3000, DCP2000…), no solo
# CAT745: todos numeran en hexadecimal dentro del certificado.
_DOLBY_SERIAL_RE = re.compile(
    r"(?:Dolby[-\s]?)?(?:CAT\s?745|[A-Za-z]{2,8}[-\s]?\d{3,4})"
    r"[-\s]?([0-9A-Fa-f]{4,8})\b",
    re.IGNORECASE,
)
_DECIMAL_RE = re.compile(r"^H?\d{5,9}$", re.IGNORECASE)


def dolby_serial_from_cn(cn: str) -> str:
    """CN `…Dolby-CAT745-0000XXXX` → serie decimal `H#######` (la del portal).

    La media block de Dolby numera en hexadecimal dentro del certificado y en
    decimal en su portal. Comprobado con varios equipos reales.
    """
    match = _DOLBY_SERIAL_RE.search(cn or "")
    if not match:
        return ""
    try:
        return f"H{int(match.group(1), 16):07d}"
    except ValueError:
        return ""


def cn_serial_from_dolby(serial: str) -> str:
    """Cualquier forma de serie → la de 8 dígitos hex que va en el CN.

        CAT745-0000XXXX → 0000XXXX (hexadecimal)
        H#######        → 0000XXXX
        0000XXXX        → 0000XXXX (sin cambios)
    """
    serial = (serial or "").strip()
    if not serial:
        return ""
    match = _DOLBY_SERIAL_RE.search(serial)
    if match:
        try:
            return f"{int(match.group(1), 16):08X}"
        except ValueError:
            return ""
    # Serie decimal del portal (H + dígitos, o solo dígitos).
    digits = re.sub(r"^[A-Za-z]", "", serial)
    if digits.isdigit() and len(digits) <= 7:
        try:
            return f"{int(digits):08X}"
        except ValueError:
            return ""
    # 8 dígitos sin prefijo: ya es la forma del CN (hexadecimal), se queda
    # igual. (Antes se convertía como si fuera decimal y el resultado no
    # coincidía con el CN.)
    if serial.isdigit() and len(serial) == 8:
        return f"{int(serial, 16):08X}"
    return ""


def normalize_dolby_serial(serial: str) -> str:
    """Cualquier forma de serie → la que espera el portal (H + decimal).

        CAT745-0000XXXX → H#######
        0000XXXX        → H#######
        H#######        → H####### (sin cambios)

    Regla: 8 dígitos sin «H» son la forma del CN (hexadecimal); con «H» o
    7 dígitos son la forma decimal del portal.
    """
    serial = (serial or "").strip()
    if not serial:
        return ""
    match = _DOLBY_SERIAL_RE.search(serial)
    if match:
        try:
            return f"H{int(match.group(1), 16):07d}"
        except ValueError:
            pass
    # 8 dígitos sin «H»: forma del CN (hexadecimal) escrita suelta.
    if serial.isdigit() and len(serial) == 8:
        try:
            return f"H{int(serial, 16):07d}"
        except ValueError:
            return serial
    if _DECIMAL_RE.match(serial):
        try:
            return f"H{int(re.sub(r'^[A-Za-z]', '', serial)):07d}"
        except ValueError:
            return serial
    return serial


def is_dolby(vendor: str) -> bool:
    low = (vendor or "").lower()
    return "dolby" in low or "doremi" in low


def is_cat745(vendor: str, model: str = "", cn: str = "") -> bool:
    """¿Es la sala un CAT745 (Dolby/Doremi)?

    Solo ese equipo exige proyector encendido y IMB alimentada para aceptar
    una KDM, así que el motor de entrega avisa cuando algo falla ahí.
    """
    if "CAT745" in (cn or "").upper():
        return True
    return is_dolby(vendor) and player_type(vendor, model) == "CAT745"


# --------------------------------------------------------------------------- #
# Serie de GDC: extraída del CN
# --------------------------------------------------------------------------- #
# CN real verificado: `MD FM SM SPB.<serie>.SR1000.SERVERS.PRODUCTS.CA.GDC-TECH.COM`
_GDC_CN_RE = re.compile(
    r"^MD\s+FM\s+SM\s+SPB\.([A-Za-z0-9]+)\.([A-Za-z0-9]+)\.SERVERS\.PRODUCTS\."
    r"CA\.GDC-TECH\.COM$",
    re.IGNORECASE,
)


def gdc_serial_from_cn(cn: str) -> tuple[str, str]:
    """CN GDC → (serie, modelo). Vacío si no tiene el patrón de GDC.

        MD FM SM SPB.<serie>.SR1000.SERVERS… → ("<serie>", "SR1000")
    """
    match = _GDC_CN_RE.match(normalize_cn(cn or ""))
    if not match:
        return "", ""
    return match.group(1), match.group(2)


# --------------------------------------------------------------------------- #
# CN normalizado (la base de datos guarda el CN SIN el prefijo «CN=»)
# --------------------------------------------------------------------------- #
def serial_from_cn(cn: str, vendor: str = "") -> tuple[str, str]:
    """CN leído de un certificado → (serie, modelo) para rellenar el formulario.

    Primero se prueba el patrón estricto de GDC (anclado a su dominio, no
    puede dar falsos positivos); después Dolby, que se aplica solo si el CN
    o el fabricante elegido lo confirman (su regex es laxa y casaría con
    cualquier CN con dígitos hexadecimales).

        `…Dolby-CAT745-0000ZZZZ`  → ("H0001B00", "")
        `MD FM SM SPB.<serie>.SR1000.SERVERS…` → ("<serie>", "SR1000")
    """
    serial, model = gdc_serial_from_cn(cn)
    if serial:
        return serial, model
    text = cn or ""
    if is_dolby(vendor) or "dolby" in text.lower() or "doremi" in text.lower():
        serial = dolby_serial_from_cn(text)
        if serial:
            return serial, ""
    return "", ""


def normalize_cn(cn: str) -> str:
    """Unifica el CN al formato de la base: sin «CN=», sin comillas, sin espacios.

    El parser de KDM (`_cn_from_subject`) ya quita el prefijo, así que todo lo
    que se guarde o se compare tiene que pasar por aquí para que el casado por
    CN (`db.find_screen_by_cn`) funcione.
    """
    cn = (cn or "").strip().strip('"').strip()
    if cn[:3].upper() == "CN=":
        cn = cn[3:].strip().strip('"')
    return cn.strip()


# --------------------------------------------------------------------------- #
# Resultado
# --------------------------------------------------------------------------- #
@dataclass
class CertResult:
    """Certificado obtenido + de dónde salió (para contárselo al operador)."""

    cn: str = ""
    pem: str = ""
    source: str = ""          # "portal Dolby" | "equipo (SOAP)" | "propuesto"
    serial: str = ""
    detail: str = ""
    proposed: bool = False    # True → es una propuesta, no un certificado leído
    #: Todos los CN que el equipo declara como suyos. Un Dolby (CAT745) tiene
    #: dos certificados (Security Manager y Show Store) y un KDM puede venir
    #: con cualquiera de los dos: con uno solo se dan falsos negativos.
    all_cns: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    #: Informe para copiar y mandar cuando todo falla (multimarca).
    diagnosis: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.cn)


# --------------------------------------------------------------------------- #
# Desde el portal del fabricante (por serie)
# --------------------------------------------------------------------------- #
def from_vendor(vendor: str, serial: str, cn_hint: str = "") -> CertResult:
    """Descarga el certificado al portal del fabricante usando la serie.

    `cn_hint` (el CN que ya aparece en los KDM de esa sala) se usa como
    respaldo para deducir la serie si la guardada no vale.
    """
    result = CertResult()
    vendor = (vendor or "").strip()

    if not is_dolby(vendor):
        label = vendor or "sin fabricante"
        result.errors.append(
            f"Sin fuente automática de certificados para «{label}»: solo "
            "Dolby/Doremi está implementado. Cargue el fichero del "
            "certificado o pídale el CN a su distribuidor."
        )
        return result

    # Elegir la serie en formato de portal.
    candidates: list[str] = []
    for candidate in (normalize_dolby_serial(serial),
                      dolby_serial_from_cn(cn_hint)):
        if candidate and candidate not in candidates:
            candidates.append(candidate)
    if not candidates:
        result.errors.append(
            "Esta sala no tiene número de serie de media block "
            "(p. ej. H0000000). Edítala o pégalo desde el CN del KDM."
        )
        return result

    last_error = ""
    for candidate in candidates:
        try:
            data, name = dolby_certs.get_certificate(candidate)
            cn, pem = certificate_from_bytes(data)
        except (dolby_certs.DolbyCertError, CertError) as exc:
            last_error = str(exc)
            continue
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            continue
        result.cn = normalize_cn(cn)
        result.pem = pem
        result.serial = candidate
        result.source = "portal Dolby"
        result.detail = f"{name} · serie {candidate}"
        return result

    result.errors.append(
        f"Dolby no devolvió certificado para "
        f"{' / '.join(candidates)}. {last_error}".strip()
    )
    return result


# --------------------------------------------------------------------------- #
# Desde el propio equipo
# --------------------------------------------------------------------------- #
def is_gdc(vendor: str) -> bool:
    return "gdc" in (vendor or "").lower()


def default_port(vendor: str) -> int:
    """Puerto por defecto para leer el certificado del equipo por la red.

    Cada fabricante habla en el suyo: GDC en el **49153** (su protocolo de
    comandos XML) y Dolby/Doremi en el **8080** (SOAP). Usar el de otro
    fabricante hace que el equipo responda basura y falle la lectura.
    """
    return gdc_sms.DEFAULT_PORT if is_gdc(vendor) else player_certs.DEFAULT_PORT


#: Protocolos de certificados que CineKey sabe hablar (solo lectura).
PROTOCOLS = ("gdc", "dolby")


def _protocol_port(proto: str, port: int | None = None) -> int:
    return port or (gdc_sms.DEFAULT_PORT if proto == "gdc"
                    else player_certs.DEFAULT_PORT)


def _port_state(ip: str, port: int, timeout: float = 0.7) -> str:
    """«abierto» / «cerrado» / «sin respuesta» — para el diagnóstico."""
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return "abierto"
    except socket.timeout:
        return "sin respuesta"
    except ConnectionRefusedError:
        return "cerrado"
    except OSError as exc:
        return f"no disponible ({exc.strerror or exc})"


def _port_open(ip: str, port: int, timeout: float = 0.7) -> bool:
    return _port_state(ip, port, timeout) == "abierto"


def _protocol_order(vendor: str, ip: str, port: int | None) -> list[str]:
    """Protocolos a probar, en orden: el de la marca primero.

    El objetivo es que sirva para **cualquier marca**: si la indicada no
    responde (o es «Otro»/desconocida), se prueba el otro protocolo —y solo
    si su puerto está abierto, para no esperar a un timeout inútil.
    """
    native = "gdc" if is_gdc(vendor) else ("dolby" if is_dolby(vendor) else None)
    order: list[str] = [native] if native else []
    standard = (gdc_sms.DEFAULT_PORT, player_certs.DEFAULT_PORT)
    for proto in PROTOCOLS:
        if proto in order:
            continue
        # Solo se añade el otro protocolo si su puerto está abierto: así no
        # se esperan timeouts inútiles. Si el puerto escrito a mano no es el
        # estándar de ningún protocolo, es el del equipo: se prueba ahí.
        target = (port if (port is not None and port not in standard)
                  else _protocol_port(proto))
        if _port_open(ip, target):
            order.append(proto)
    return order or list(PROTOCOLS)


def _read_protocol(proto: str, ip: str, port: int | None,
                   auditorium: str = "") -> tuple[str, str, str, str]:
    """Certificado por un protocolo.

    Devuelve (cn, PEM, detalle para el operador, serie leída del equipo).
    """
    used = _protocol_port(proto, port)
    if proto == "gdc":
        pem, cmd = gdc_sms.get_certificate_pem(ip, used)
        cn, pem = certificate_from_bytes(pem.encode("ascii", "ignore"))
        detail = f"protocolo GDC :{used} · {cmd}"
        try:
            info = gdc_sms.server_info(ip, used)
        except Exception:  # noqa: BLE001 - es un extra: si falla, se ignora
            info = {}
        serial = (info.get("serial") or "").strip()
        firmware = (info.get("firmware") or "").strip()
        if firmware:
            detail += f" · firmware {firmware}"
        return cn, pem, detail, serial
    cn, pem = player_certs.get_certificate_from_player(ip, used, auditorium)
    return cn, pem, f"SOAP :{used}", ""


def diagnose(vendor: str, ip: str, port: int | None = None,
             errors: list[str] | None = None) -> str:
    """Informe para copiar y mandarnos cuando la lectura del certificado falla.

    Quien vaya a actualizar CineKey necesita: qué marca/IP se probó, qué
    puertos tiene abiertos el equipo y qué devolvió cada intento. Eso es
    exactamente lo que recoge esto — sin datos de la KDM ni contraseñas.
    """
    lines = [
        f"CineKey {VERSION} · diagnóstico de certificado · "
        f"{datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"Marca: {vendor or 'desconocida'}",
        f"IP: {ip or '(sin IP)'} · puerto indicado: "
        f"{port or 'el del fabricante'}",
        "",
        "Puertos del equipo:",
    ]
    if ip:
        probe = [port] if port else []
        probe += [gdc_sms.DEFAULT_PORT, player_certs.DEFAULT_PORT, 80]
        seen: set[int] = set()
        for candidate in probe:
            if candidate in seen:
                continue
            seen.add(candidate)
            lines.append(f"  {candidate:<6} {_port_state(ip, candidate)}")
    else:
        lines.append("  (sin IP: no se pudo comprobar nada)")
    lines.append("")
    lines.append("Intentos:")
    for error in (errors or []):
        lines.append(f"  · {error}")
    if not errors:
        lines.append("  · (sin intentos registrados)")
    lines.append("")
    lines.append(
        "Copia este texto y envíalo tal cual: con él se añade el equipo a "
        "CineKey."
    )
    return "\n".join(lines)


def from_player(vendor: str, ip: str, port: int | None = None,
                auditorium: str = "") -> CertResult:
    """Lee el certificado del reproductor por la red (multimarca).

    · **GDC**: su protocolo de red (TCP 49153, comandos XML) con
      `GET_CERTIFICATES` — lo mismo que hace Cinema Catcher con
      `GetCertFromPlayer` sin pedir credenciales.
    · **Dolby/Doremi**: SOAP `getSecurityManagerCertificate` en el 8080.
    · **Cualquier otra marca**: se prueban los dos protocolos (el que tenga
      el puerto abierto gana) para que una sala desconocida no se quede sin
      certificado. Si todo falla, `result.diagnosis` trae el informe.
    """
    result = CertResult()
    vendor = (vendor or "").strip()
    ip = (ip or "").strip()

    if not ip:
        result.errors.append("La sala no tiene IP configurada.")
        return result

    # `port` es el puerto del **equipo** para su propio protocolo; con el
    # otro protocolo se usa el suyo (si no, se pedía el certificado Dolby al
    # puerto de GDC y todo acababa en «conexión rechazada»).
    native = "gdc" if is_gdc(vendor) else ("dolby" if is_dolby(vendor) else None)
    errors: list[str] = []

    for proto in _protocol_order(vendor, ip, port):
        # El puerto escrito en la ficha es del protocolo de la marca. Si es
        # un puerto no estándar (o la marca es desconocida), también se prueba
        # el otro protocolo ahí: puede ser un equipo mal identificado.
        standard = (gdc_sms.DEFAULT_PORT, player_certs.DEFAULT_PORT)
        if port and proto == native:
            proto_port = port
        elif port and port not in standard:
            proto_port = port
        elif port and native is None and port == _protocol_port(proto):
            proto_port = port
        else:
            proto_port = None
        try:
            cn, pem, detail, device_serial = _read_protocol(
                proto, ip, proto_port, auditorium
            )
        except (gdc_sms.GdcSmsError, player_certs.PlayerError, CertError) as exc:
            errors.append(f"{proto} {_protocol_port(proto, proto_port)} → {exc}")
            continue
        except Exception as exc:  # noqa: BLE001 - red de sala: cualquier fallo
            errors.append(f"{proto} {_protocol_port(proto, proto_port)} → {exc}")
            continue

        result.cn = normalize_cn(cn)
        result.pem = pem
        result.source = f"equipo {ip}"
        # Todos los CN del equipo (un Dolby tiene dos certificados).
        if proto == "dolby":
            others = player_certs.all_certificate_cns(
                ip, _protocol_port(proto, proto_port), auditorium
            )
            result.all_cns = [normalize_cn(c) for c in others]
        result.serial = (gdc_serial_from_cn(cn)[0] if proto == "gdc"
                         else dolby_serial_from_cn(cn)) or device_serial
        result.detail = detail
        if native and proto != native:
            result.detail += (
                f" · el protocolo de {vendor} no respondió; se usó el otro"
            )
        elif not native:
            result.detail += " · protocolo detectado automáticamente"
        return result

    result.errors = errors or ["No se pudo hablar con el equipo."]
    result.diagnosis = diagnose(vendor, ip, port, result.errors)
    return result


# --------------------------------------------------------------------------- #
# Propuesta de CN (cuando no hay certificado que leer)
# --------------------------------------------------------------------------- #
def propose_cn(vendor: str, model: str, serial: str) -> CertResult:
    """Propone el CN de una sala a partir de fabricante + tipo + serie.

    No es un certificado leído: sirve para poder **casar los KDM en cuanto se
    crea la sala**, sin esperar a descargar nada. El operador puede
    sustituirlo por el CN real cuando tenga el certificado.

    El token de tipo sale de `player_type()` (campo «tipo de reproductor»),
    así que un DSS220 no recibe un CN de CAT745.
    """
    result = CertResult(proposed=True)
    vendor = (vendor or "").strip()
    serial = (serial or "").strip()
    model = (model or "").strip()

    if not serial:
        result.errors.append("Sin número de serie: no se puede proponer el CN.")
        return result

    if is_dolby(vendor):
        # El CN de Dolby usa la serie en hexadecimal (comprobado en varios equipos).
        hex_serial = cn_serial_from_dolby(serial)
        if not hex_serial:
            result.errors.append(
                f"Serie «{serial}» no reconocida (debería ser H####### de 7 "
                "dígitos o el CN CAT745-…)."
            )
            return result
        tag = player_type(vendor, model)
        result.cn = normalize_cn(
            f"CN=SM SPB MDI MDA MDS FMI FMA.Dolby-{tag}-{hex_serial}"
        )
        result.serial = normalize_dolby_serial(serial)
        result.source = "propuesto (patrón Dolby)"
        result.detail = f"Tipo {tag}, serie convertida a hexadecimal"
        return result

    if "gdc" in vendor.lower():
        # CN=MD FM SM SPB.<serie>.<MODELO>.SERVERS.PRODUCTS.CA.GDC-TECH.COM
        model_tag = player_type(vendor, model)
        if not model_tag:
            result.errors.append(
                "Indique el modelo del GDC (SR-1000, SX-3000, SA-2100…) o lea "
                "el certificado del equipo: sin modelo el CN propuesto sería "
                "incorrecto."
            )
            return result
        result.cn = normalize_cn(
            f"CN=MD FM SM SPB.{serial}.{model_tag}.SERVERS.PRODUCTS."
            f"CA.GDC-TECH.COM"
        )
        result.serial = serial
        result.source = "propuesto (patrón GDC)"
        result.detail = "Verificado con un GDC real; confírmelo con su CN"
        return result

    result.errors.append(
        f"Sin patrón de CN para «{vendor or 'sin fabricante'}». Cargue el "
        "certificado para obtener el CN."
    )
    return result


# --------------------------------------------------------------------------- #
# Comparación con el certificado ya guardado
# --------------------------------------------------------------------------- #
def compare(stored_pem: str, new_cn: str, new_pem: str = "",
            stored_cn: str = "") -> str:
    """Diagnóstico corto al actualizar un certificado.

    `stored_cn` (el CN que ya tiene la sala) es la referencia; el PEM solo se
    usa si no hay CN guardado. Devuelve una frase lista para un diálogo.
    """
    stored_pem = (stored_pem or "").strip()
    new_cn = normalize_cn(new_cn)
    stored_cn = normalize_cn(stored_cn)

    if not stored_cn and stored_pem:
        try:
            parsed, _ = certificate_from_bytes(
                stored_pem.encode("ascii", "ignore")
            )
            stored_cn = normalize_cn(parsed)
        except Exception:  # noqa: BLE001
            stored_cn = ""

    if not stored_cn:
        return "Era la primera vez que se guardaba el CN de esta sala."

    if stored_cn == new_cn:
        if new_pem and stored_pem and new_pem.strip() == stored_pem:
            return "El certificado no ha cambiado: es idéntico al guardado."
        return (
            "El CN es el mismo que el guardado "
            "(puede haberse renovado el certificado)."
        )
    return (
        f"⚠ El CN ha CAMBIADO:\n\n  antes: {stored_cn}\n"
        f"  ahora: {new_cn or '(vacío)'}\n\n"
        "Si el equipo se ha sustituido o renovado, actualice: los KDM "
        "antiguos dejarán de casar con esta sala."
    )


# --------------------------------------------------------------------------- #
# Autoconfiguración de una sala recién creada
# --------------------------------------------------------------------------- #
@dataclass
class AutoResult:
    """Resultado de configurar el certificado de una sala de golpe."""

    name: str = ""
    cn: str = ""
    pem: str = ""
    source: str = ""
    note: str = ""
    ok: bool = False


def autoconfigure(name: str, vendor: str, serial: str = "",
                  model: str = "", ip: str = "",
                  stored_cn: str = "") -> AutoResult:
    """Consigue el CN de una sala sin intervención del operador.

    Orden (el más fiable primero):
      1. Certificado descargado al fabricante, si hay serie.
      2. Certificado leído del equipo, si hay IP.
      3. CN propuesto a partir del patrón del fabricante.
      4. El CN que ya tuviera guardado.

    Así, una sala creada desde el escaneo de red queda lista para casar KDM
    sin que nadie tenga que tocar nada.
    """
    result = AutoResult(name=name)
    stored_cn = normalize_cn(stored_cn)

    # 1. Portal del fabricante (serie → certificado real).
    if serial:
        got = from_vendor(vendor, serial, stored_cn)
        if got.ok:
            result.cn, result.pem = got.cn, got.pem
            result.source = got.source
            result.note = f"Certificado descargado ({got.detail})"
            result.ok = True
            return result

    # 2. Del propio equipo por la red.
    if ip:
        got = from_player(vendor, ip)
        if got.ok:
            result.cn, result.pem = got.cn, got.pem
            result.source = got.source
            result.note = f"Certificado leído del equipo ({got.detail})"
            result.ok = True
            return result

    # 3. CN propuesto por el patrón del fabricante (sin descargar nada).
    if serial:
        got = propose_cn(vendor, model, serial)
        if got.ok:
            result.cn = got.cn
            result.source = got.source
            result.note = (
                "CN propuesto a partir del número de serie: los KDM ya casan. "
                "Descargue el certificado cuando pueda para confirmarlo."
            )
            result.ok = True
            return result

    # 4. Lo que ya tuviera.
    if stored_cn:
        result.cn = stored_cn
        result.source = "ya guardado"
        result.note = "Se mantuvo el CN que ya tenía la sala."
        result.ok = True
        return result

    result.note = (
        "Sin número de serie ni CN: edítala y pon el SN de la media block "
        "para poder pedirle el certificado al fabricante."
    )
    return result


# --------------------------------------------------------------------------- #
# Fachada única
# --------------------------------------------------------------------------- #
def fetch(vendor: str, serial: str = "", ip: str = "",
          cn_hint: str = "", port: int | None = None,
          auditorium: str = "",
          prefer: str = "vendor") -> CertResult:
    """Pide el certificado por la vía que mejor encaje.

    `prefer` = "vendor" (portal por serie) o "player" (del equipo por red).
    Si la vía principal falla, se intenta la otra y se acumulan los errores.
    """
    order = ("vendor", "player") if prefer == "vendor" else ("player", "vendor")
    result: CertResult | None = None
    errors: list[str] = []
    diagnosis = ""

    for way in order:
        if way == "vendor":
            if not serial and not cn_hint:
                continue
            candidate = from_vendor(vendor, serial, cn_hint)
        else:
            if not ip:
                continue
            candidate = from_player(vendor, ip, port, auditorium)

        if candidate.ok:
            candidate.errors = errors
            return candidate
        errors.extend(candidate.errors)
        diagnosis = candidate.diagnosis or diagnosis
        result = candidate

    result = result or CertResult()
    result.errors = errors or ["No hay ninguna vía disponible para esta sala."]
    result.diagnosis = diagnosis
    return result
