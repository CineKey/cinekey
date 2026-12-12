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
"""Informe de diagnóstico de una sala que no funciona.

Un cine que prueba CineKey con una marca que no conocemos no puede quedarse
atascado: pulsa un botón y se genera un `.zip` con **lo justo** para
implementar esa marca. Sin eso, adivinar es imposible; con eso, se puede.

Qué se recoge (y por qué):

  · Identidad del equipo por SNMP (`sysDescr`, `sysName`, `sysObjectID`,
    ubicación) → dice marca, modelo y versión.
  · Puertos abiertos y banners → dice qué protocolo habla.
  · Qué contestó a cada intento (GDC 49153, Dolby 8080, FTP, web) → dice qué
    falta.

Qué **no** se recoge, nunca:

  · Correos, contraseñas, usuarios de fuentes ni credenciales FTP.
  · Certificados completos: solo el CN y las fechas de validez.
  · La base del cine, la lista de salas ni las KDM.

Todo es de **solo lectura**: se conecta, se pregunta y se cierra. No se envía
nada al equipo.
"""

from __future__ import annotations

import json
import platform
import re
import socket
import ssl
import time
import urllib.request
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import discovery, gdc_sms, method_probe, player_certs

#: Versión del formato del informe: si cambia, se sube.
REPORT_VERSION = 1

#: Puertos que se prueban (los de la matriz de protocolos, más los habituales).
REPORT_PORTS = (
    21, 22, 80, 443, 445, 554, 5000, 5432, 5900, 6000, 8080, 8443,
    11730, 2121, 43748, 43750, 43758, 49152, 49153, 53595,
)


@dataclass
class PortResult:
    port: int
    open: bool = False
    banner: str = ""


@dataclass
class Report:
    """Todo lo que se sabe de una sala, listo para serializar."""

    app_version: str = ""
    created_at: str = ""
    os: str = ""
    #: Cómo la describe el operador (lo que hay en la ficha).
    screen: dict = field(default_factory=dict)
    #: Lo que contesta el equipo por SNMP.
    snmp: dict = field(default_factory=dict)
    #: Puertos abiertos y banners.
    ports: list[PortResult] = field(default_factory=list)
    #: Título y texto de su web, si tiene.
    web: dict = field(default_factory=dict)
    #: Qué contestó a cada protocolo de entrega.
    protocols: list[dict] = field(default_factory=list)
    #: Errores de red encontrados por el camino (para el informe).
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["ports"] = [asdict(p) if isinstance(p, PortResult) else p
                         for p in self.ports]
        return data


#: FTP de cada fabricante, según los manuales. Son los puertos que se prueban
#: en el informe para saber si un equipo desconocido acepta un KDM por FTP
#: (la vía universal). `users` son las cuentas documentadas; se prueban **sin
#: contraseña** solo para ver si el servidor las conoce.
FTP_PORTS: tuple[tuple[int, str], ...] = (
    (21, "FTP estándar (Christie IMB, Sony, TMS, casi todos)"),
    (2121, "FTP del proyector Christie"),
    (43750, "Barco ICMP: FTP de contenido"),
    (990, "FTPS implícito"),
)

#: Puertos de la web de administración de cada fabricante (solo lectura).
WEB_PORTS: tuple[tuple[int, str], ...] = (
    (80, "http"),
    (8080, "http"),     # Dolby/Doremi (SMS), GDC, Qube
    (8081, "http"),
    (8088, "http"),     # GDC SR-1000
    (443, "https"),
    (8443, "https"),    # GDC SR-1000 seguro
)

#: Puertos de control por socket de cada fabricante, solo para ver si están
#: abiertos (no se manda nada que cambie nada).
CONTROL_PORTS: tuple[tuple[int, str], ...] = (
    (11730, "Doremi: KLV (claves)"),
    (1173, "Barco S1/S2: control"),
    (43680, "Barco S1: control"),
    (43728, "Barco S2: control"),
    (43748, "Barco ICMP: comunicación"),
    (43758, "Barco ICMP: API SOAP (HTTPS)"),
    (49152, "GDC: control"),
    (49153, "GDC: control (SMS)"),
    (49155, "GDC: control alternativo"),
    (5000, "Christie: serie por Ethernet · Qube: puerto abierto"),
    (53595, "Sony: control del proyector"),
)


#: Datos de la sala que sí pueden salir del cine (nunca credenciales).
SAFE_SCREEN_FIELDS = (
    "name", "ip", "vendor", "model", "serial", "delivery_method",
    "ftp_host", "ftp_port", "ftp_path", "ftp_tls", "cert_cn",
)


def safe_screen(screen: dict) -> dict:
    """Solo lo que el informe puede llevar de la ficha de una sala.

    Se construye al revés que lo demás (lista blanca, no lista negra): si
    mañana la tabla `screens` gana una columna con una contraseña, el informe
    no la recoge sin querer.
    """
    return {key: screen.get(key, "") for key in SAFE_SCREEN_FIELDS}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def _app_version() -> str:
    """Versión de CineKey, si el paquete la declara."""
    try:
        from .. import __version__ as version   # type: ignore[attr-defined]
        return str(version)
    except Exception:  # noqa: BLE001 - no es crítico para el informe
        return "desconocida"


def _ftp_probe_port(ip: str, port: int, timeout: float = 4.0) -> dict:
    """¿Hay un FTP vivo en ese puerto? Solo el saludo, sin credenciales.

    Se prueba `anonymous` sin contraseña: lo que se quiere saber es **si el
    servidor contesta** (banner `220`), no si nos deja entrar. Y si contesta
    `530`, es que el FTP está vivo y pide credenciales — también sirve.
    """
    from ftplib import FTP, FTP_TLS, error_perm

    cls = FTP_TLS if port == 990 else FTP
    ftp = cls()
    result = {"port": port, "open": False, "banner": "", "detail": ""}
    try:
        ftp.connect(ip, port, timeout=timeout)
        result["open"] = True
        result["banner"] = (ftp.getwelcome() or "").strip()[:160]
        try:
            ftp.login("anonymous", "")
            if isinstance(ftp, FTP_TLS):
                ftp.prot_p()
            result["detail"] = "acepta acceso anónimo"
        except error_perm as exc:
            result["detail"] = f"pide usuario y contraseña ({exc})"
        except Exception as exc:  # noqa: BLE001
            result["detail"] = f"responde y rechaza el acceso anónimo ({exc})"
    except Exception as exc:  # noqa: BLE001
        result["detail"] = method_probe.short_error(exc)
    finally:
        try:
            ftp.close()
        except Exception:  # noqa: BLE001
            pass
    return result


def _ftp_test(host: str, port: int, user: str, remote_dir: str,
              tls: bool = False) -> str:
    """Prueba el FTP de la ficha **sin contraseña** (solo lectura).

    Se prueba el acceso anónimo a propósito: el informe no debe llevar
    credenciales del cine, y para saber si hay un FTP vivo basta el saludo.
    """
    from ftplib import FTP, FTP_TLS

    if int(port or 21) == 990:
        return ("FTP 990 es FTPS implícito y no está soportado; use el 21 "
                "con FTPS explícito")
    cls = FTP_TLS if tls else FTP
    ftp = cls()
    try:
        ftp.connect(host, int(port or 21), timeout=15)
        welcome = (ftp.getwelcome() or "").strip()
        try:
            ftp.login(user or "anonymous", "")
            if isinstance(ftp, FTP_TLS):
                ftp.prot_p()
        except Exception:  # noqa: BLE001 - pide contraseña: es lo normal
            return (f"FTP {host}:{port} responde y pide contraseña"
                    + (f" · «{welcome[:60]}»" if welcome else ""))
        if remote_dir:
            ftp.cwd(remote_dir)
        try:
            entries = ftp.nlst()
            listed = f"{len(entries)} elemento(s) en la ruta"
        except Exception:  # noqa: BLE001 - algunos servidores no permiten NLST
            listed = "ruta accesible (NLST no permitido)"
        return f"FTP OK · {host}:{port} · {listed}" + (
            f" · «{welcome[:60]}»" if welcome else ""
        )
    finally:
        try:
            ftp.quit()
        except Exception:  # noqa: BLE001
            try:
                ftp.close()
            except Exception:  # noqa: BLE001
                pass


def _web_probe(ip: str, port: int, scheme: str = "http") -> dict:
    """Título, `Server:` y primeras palabras de la web del equipo.

    Se quedan solo los datos que identifican el equipo, no la página entera:
    el título («Barco ICMP», «Christie», «Sony»), la cabecera `Server:` y, si
    no hay título, el principio del HTML (por si la marca aparece ahí).
    """
    ctx = ssl._create_unverified_context()  # noqa: S323 - equipo de sala
    try:
        request = urllib.request.Request(
            f"{scheme}://{ip}:{port}/",
            headers={"User-Agent": "CineKey/1.0 (informe)"},
        )
        with urllib.request.urlopen(
            request, timeout=3, context=ctx if scheme == "https" else None
        ) as response:
            body = response.read(8192).decode("utf-8", errors="replace")
            server = response.headers.get("Server", "") or ""
            status = getattr(response, "status", 0)
    except Exception:  # noqa: BLE001 - se prueba el siguiente
        return {}
    title = ""
    match = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    if match:
        title = " ".join(match.group(1).split())[:120]
    return {
        "port": port,
        "scheme": scheme,
        "status": status,
        "server": server[:120],
        "title": title,
        "text": "" if title else " ".join(body.split())[:400],
    }


#: OIDs de identidad por fabricante (de los manuales y de los scripts de
#: descubrimiento de cine `jamiegau/cinema-nmap-scripts`). La MIB-II solo da
#: `sysDescr`; la serie y el modelo de verdad están en la MIB privada.
VENDOR_OIDS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    ("GDC", (
        (".1.3.6.1.4.1.28713.1.1.1.0", "modelo"),
        (".1.3.6.1.4.1.28713.1.1.2.0", "serie"),
        (".1.3.6.1.4.1.28713.1.1.3.0", "SO"),
        (".1.3.6.1.4.1.28713.1.1.4.0", "software"),
        (".1.3.6.1.4.1.28713.1.1.7.0", "fabricante"),
        (".1.3.6.1.4.1.28713.1.1.9.0", "sala"),
    )),
    ("Barco", (
        (".1.3.6.1.4.1.12612.220.11.2.2.1.0", "serie"),
        (".1.3.6.1.4.1.12612.220.11.2.2.8.0", "versión de paquete"),
        (".1.3.6.1.4.1.12612.220.11.1.2.12.0", "TI"),
        (".1.3.6.1.4.1.12612.220.11.1.2.18.0", "Enigma"),
    )),
)


def _snmp_identity(ip: str, snmp: dict, progress=None) -> None:
    """Serie, modelo y versión por la MIB del fabricante (solo lectura)."""
    blob = " ".join(str(v) for v in snmp.values() if isinstance(v, str))
    for vendor, oids in VENDOR_OIDS:
        if vendor.lower() not in blob.lower():
            continue
        if progress:
            progress(f"Identidad {vendor} por SNMP…")
        try:
            values = discovery.snmp_get([oid for oid, _ in oids], ip)
        except Exception as exc:  # noqa: BLE001
            snmp[f"error {vendor}"] = method_probe.short_error(exc)
            continue
        for oid, label in oids:
            value = str(values.get(oid) or "").strip()
            if value:
                snmp[f"{vendor} · {label}"] = value


#: Qube: su servicio de estado por SOAP 1.1, sin credenciales. Devuelve modelo,
#: serie y versión — lo mismo que hace el script de Nmap con GetPlayerInfo.
QUBE_PORT = 8080
QUBE_PATH = "/services/Status"
QUBE_NS = "http://services.qubecinema.com/XP/Status/2012-07-01/"
QUBE_ACTION = QUBE_NS + "IStatusService/"


def _soap_call(ip: str, port: int, path: str, action: str, operation: str,
               namespace: str, timeout: float = 6.0) -> str:
    """Una llamada SOAP 1.1 sin credenciales; devuelve el XML de respuesta."""
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<SOAP-ENV:Envelope xmlns:SOAP-ENV='
        '"http://schemas.xmlsoap.org/soap/envelope/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        f'xmlns:ns0="{namespace}" '
        'xmlns:ns1="http://schemas.xmlsoap.org/soap/envelope/">'
        f"<SOAP-ENV:Header/><ns1:Body><ns0:{operation}/></ns1:Body>"
        "</SOAP-ENV:Envelope>"
    )
    request = urllib.request.Request(
        f"http://{ip}:{port}{path}",
        data=body.encode("utf-8"),
        headers={
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": action,
            "User-Agent": "CineKey/1.0 (informe)",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(65536).decode("utf-8", errors="replace")


def _qube_probe(ip: str, note, progress=None) -> None:
    """Qube: `GetPlayerInfo` por SOAP (modelo, serie y versión)."""
    try:
        xml = _soap_call(ip, QUBE_PORT, QUBE_PATH,
                         QUBE_ACTION + "GetPlayerInfo", "GetPlayerInfo",
                         QUBE_NS)
    except Exception as exc:  # noqa: BLE001
        note("Qube 8080 SOAP GetPlayerInfo", method_probe.short_error(exc))
        return
    fields = {}
    for tag, label in (("Make", "fabricante"), ("Model", "modelo"),
                       ("SerialNumber", "serie"),
                       ("SoftwareVersion", "software"),
                       ("Version", "hardware")):
        match = re.search(rf"<[^>]*{tag}>(.*?)</[^>]*{tag}>", xml, re.S)
        if match and match.group(1).strip():
            fields[label] = " ".join(match.group(1).split())[:80]
    note("Qube 8080 SOAP GetPlayerInfo",
         " · ".join(f"{k}={v}" for k, v in fields.items())
         or "responde, pero sin datos de identidad")


def _dolby_licenses(ip: str, note) -> None:
    """Dolby: cuántas KDM tiene cargadas (solo lectura, `getLicenseInfos`).

    Importa porque un Dolby **rechaza** las KDM nuevas con el proyector en
    proyección o en standby: el equipo responde y el certificado sale, pero
    la entrega falla. Saber cuántas claves tiene es la mitad del diagnóstico.
    """
    envelope = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"'
        ' xmlns:v="http://www.dolby.com/dcinema/ws/smi/v1_0">'
        "<soap:Header/><soap:Body><v:getLicenseInfosRequest/>"
        "</soap:Body></soap:Envelope>"
    )
    request = urllib.request.Request(
        f"http://{ip}:{player_certs.DEFAULT_PORT}"
        "/dcinema/ws/smi/v1/LicenseManagementService",
        data=envelope.encode("utf-8"),
        headers={
            "Content-Type": 'text/xml; charset="utf-8"',
            "SOAPAction":
                '"http://www.dolby.com/dcinema/ws/smi/v1/getLicenseInfos"',
            "User-Agent": "CineKey/1.0 (informe)",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            body = response.read(262144).decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        note("Dolby getLicenseInfos", method_probe.short_error(exc))
        return
    ids = re.findall(r"<[^>]*licenseId[^>]*>\s*([^<]+?)\s*<", body)
    if not ids:
        note("Dolby getLicenseInfos", "responde, pero no lista ninguna KDM")
        return
    # Estados, sin los identificadores (el informe no lleva contenido de KDMs).
    states: dict[str, int] = {}
    for state in re.findall(r"<[^>]*licenseStatus[^>]*>\s*([^<]+?)\s*<", body):
        states[state.strip()] = states.get(state.strip(), 0) + 1
    detail = f"{len(ids)} KDM cargadas"
    if states:
        detail += " · " + ", ".join(f"{k}: {v}" for k, v in states.items())
    note("Dolby getLicenseInfos", detail)


def _web_probe_all(ip: str, progress=None) -> dict:
    """La web de administración de cada fabricante, en sus puertos.

    Se prueba en http y https y se guardan título, `Server:` y el texto
    inicial: con eso se sabe qué marca y qué modelo es un equipo desconocido
    (la web de Barco, Christie, Sony o Qube se identifica sola).
    """
    found: dict = {}
    for port, scheme in WEB_PORTS:
        if progress:
            progress(f"web {scheme} {port}")
        result = _web_probe(ip, port, scheme)
        if not result:
            continue
        result["port"] = port
        result["scheme"] = scheme
        found[f"{scheme}:{port}"] = result
    return found


def _protocol_probes(ip: str, screen: dict, progress=None) -> list[dict]:
    """Qué contesta cada protocolo de entrega (solo lectura)."""
    results: list[dict] = []

    def note(name: str, outcome: str) -> None:
        results.append({"protocol": name, "result": outcome})
        if progress:
            progress(f"{name}: {outcome}")

    # Qube (8080) — su SOAP de estado, sin credenciales.
    _qube_probe(ip, note, progress)

    # GDC (49153) — HEARTBEAT es lo más barato y no cambia nada.
    try:
        gdc_sms.send_command(ip, "HEARTBEAT", timeout=6)
        note("GDC 49153 HEARTBEAT", "responde")
        try:
            info = gdc_sms.send_command(ip, "GET_SERVER_INFO", timeout=8)
            fields = {
                node.tag.rsplit("}", 1)[-1]: (node.text or "").strip()
                for node in info.iter()
                if (node.text or "").strip() and node.tag.rsplit("}", 1)[-1]
                in ("model", "serial_number", "software_version",
                    "api_version", "firmware_version")
            }
            note("GDC GET_SERVER_INFO",
                 " · ".join(f"{k}={v}" for k, v in fields.items())
                 or "responde sin datos")
        except Exception as exc:  # noqa: BLE001
            note("GDC GET_SERVER_INFO", method_probe.short_error(exc))
        try:
            supported = gdc_sms.send_command(
                ip, "GET_SUPPORTED_COMMANDS", timeout=8
            )
            names = [n.text.strip() for n in supported.iter()
                     if n.text and n.text.strip()]
            note("GDC GET_SUPPORTED_COMMANDS",
                 f"{len(names)} comandos · " + ", ".join(names[:40]))
        except Exception as exc:  # noqa: BLE001
            note("GDC GET_SUPPORTED_COMMANDS", method_probe.short_error(exc))
    except Exception as exc:  # noqa: BLE001
        note("GDC 49153 HEARTBEAT", method_probe.short_error(exc))

    # Dolby (8080) — SOAP de estado, sin credenciales. Se lee el certificado
    # del equipo: da el CN y el número de certificados de la cadena, que es
    # justo lo que identifica la sala (y lo que hace falta para configurarla).
    try:
        xml = player_certs._post(ip, player_certs.DEFAULT_PORT, "", timeout=8)
    except Exception as exc:  # noqa: BLE001
        note("Dolby 8080 SOAP", method_probe.short_error(exc))
    else:
        pems = re.findall(
            r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----",
            xml, re.S,
        )
        cn = ""
        if pems:
            try:
                from .cert_sources import certificate_from_bytes
                cn = certificate_from_bytes(pems[0].encode())[0]
            except Exception:  # noqa: BLE001 - el informe no puede romperse
                cn = ""
        detail = "responde"
        if cn:
            detail += f" · certificado del equipo: {cn}"
        if len(pems) > 1:
            detail += f" · cadena de {len(pems)} certificados"
        note("Dolby 8080 SOAP", detail)
        _dolby_licenses(ip, note)

    # Doremi KLV (11730) — solo el saludo, para saber si habla KLV.
    try:
        with socket.create_connection((ip, 11730), timeout=4):
            note("Doremi 11730 KLV", "puerto abierto (KLV sin probar)")
    except Exception as exc:  # noqa: BLE001
        note("Doremi 11730 KLV", method_probe.short_error(exc))

    # FTP de la ficha, si lo hay (sin subir nada).
    host = str(screen.get("ftp_host") or "").strip()
    if host:
        try:
            note("FTP de la ficha", _ftp_test(
                host, int(screen.get("ftp_port") or 21),
                str(screen.get("ftp_user") or ""),
                str(screen.get("ftp_path") or ""),
                bool(screen.get("ftp_tls")),
            ))
        except Exception as exc:  # noqa: BLE001
            note("FTP de la ficha", method_probe.short_error(exc))
    else:
        note("FTP de la ficha", "sin FTP configurado en la sala")

    # Control por socket de cada fabricante: solo si el puerto está abierto.
    for port, label in CONTROL_PORTS:
        try:
            with socket.create_connection((ip, port), timeout=3):
                note(f"Control {port} · {label}", "puerto abierto")
        except Exception as exc:  # noqa: BLE001
            note(f"Control {port} · {label}", method_probe.short_error(exc))

    # FTP de cada fabricante (la vía universal): saber si el equipo acepta un
    # KDM por fichero es lo que hace falta para Barco, Christie, Sony, Qube
    # o un TMS. Solo el saludo: no se prueba ninguna contraseña.
    for port, label in FTP_PORTS:
        result = _ftp_probe_port(ip, port)
        if result["open"]:
            note(f"FTP {port} · {label}",
                 f"responde · {result['detail']}"
                 + (f" · «{result['banner'][:60]}»" if result["banner"] else ""))
        else:
            note(f"FTP {port} · {label}", result["detail"])

    return results


def build_report(screen: dict, progress=None) -> Report:
    """Reúne el informe de una sala. Solo lectura, sin credenciales."""
    ip = str(screen.get("ip") or "").strip()
    report = Report(
        app_version=_app_version(),
        created_at=_now(),
        os=f"{platform.system()} {platform.release()} · Python "
           f"{platform.python_version()}",
        screen=safe_screen(screen),
    )
    if not ip:
        report.notes.append("La sala no tiene IP: no hay nada que sondear.")
        return report

    if progress:
        progress("Identificando el equipo por SNMP…")
    try:
        device = discovery.snmp_probe(ip)
        report.snmp = {
            "vendor": device.vendor,
            "product": device.product,
            "serial": device.serial,
            "software": device.software,
            "sys_name": device.sys_name,
            "sys_location": device.sys_location,
            "sys_descr": device.sys_descr,
            "error": device.error,
        }
    except Exception as exc:  # noqa: BLE001
        report.notes.append(f"SNMP: {method_probe.short_error(exc)}")
    _snmp_identity(ip, report.snmp, progress)

    if progress:
        progress("Mirando qué puertos tiene abiertos…")
    try:
        open_ports = discovery.scan_ports(ip, REPORT_PORTS, timeout_s=0.8)
    except Exception as exc:  # noqa: BLE001
        open_ports = []
        report.notes.append(f"Puertos: {method_probe.short_error(exc)}")
    for port in open_ports:
        banner = discovery.read_banner(ip, port) if port in (21, 22) else ""
        report.ports.append(PortResult(port=port, open=True, banner=banner))

    if progress:
        progress("Mirando su web…")
    report.web = _web_probe_all(ip)

    if progress:
        progress("Probando cada protocolo de entrega (sin enviar nada)…")
    report.protocols = _protocol_probes(ip, report.screen, progress)

    return report


def _readme(report: Report) -> str:
    """Texto que acompaña al informe: qué lleva y qué no."""
    screen = report.screen
    return f"""CineKey · informe de diagnóstico de una sala

Sala: {screen.get('name', '')} ({screen.get('ip', '')})
Ficha: marca {screen.get('vendor') or '—'} · modelo {screen.get('model') or '—'}
       · serie {screen.get('serial') or '—'}
Método de entrega: {screen.get('delivery_method') or '—'}
Fecha: {report.created_at} · CineKey {report.app_version} · {report.os}

QUÉ LLEVA ESTE FICHERO
  · diagnostico.json   todo lo que CineKey ha podido averiguar del equipo:
                       identidad por SNMP, puertos abiertos, su web y qué
                       contestó a cada protocolo de entrega.
  · LEEME.txt          este texto.

QUÉ NO LLEVA (no se ha recogido)
  · Correos, contraseñas, usuarios de fuentes ni credenciales de FTP.
  · Certificados completos (solo el CN que ya está en la ficha).
  · La base de datos del cine, la lista de salas ni ninguna KDM.

CÓMO USARLO
  Revísalo si quieres (es texto plano dentro del .zip). Si te parece bien,
  envíalo a quien te pasó CineKey junto con una línea contando qué esperabas
  que pasara y qué pasó. Con esto se puede implementar la marca de tu equipo
  sin tener que adivinar.

  Todo lo que hay dentro se ha obtenido en modo lectura: CineKey se ha
  conectado, ha preguntado y se ha desconectado. No se ha enviado ni cambiado
  nada en el equipo.
"""


def write_report(report: Report, target_dir: Path | str) -> Path:
    """Guarda el informe en un `.zip` con nombre fechado."""
    target_dir = Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M")
    sala = "".join(
        c for c in str(report.screen.get("name") or "sala")
        if c.isalnum() or c in "-_ "
    ).strip().replace(" ", "-") or "sala"
    path = target_dir / f"CineKey-informe-{sala}-{stamp}.zip"

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "diagnostico.json",
            json.dumps(report.to_dict(), indent=2, ensure_ascii=False),
        )
        zf.writestr("LEEME.txt", _readme(report))
    return path
