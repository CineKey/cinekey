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
"""Motor de entrega de KDM (Fase 3).

Métodos soportados según la sala (`screens.delivery_method`):
  · ftp      → sube el XML por FTP/FTPS al servidor/TMS indicado (con reintentos)
  · direct   → SOAP Dolby `sendLicense` al DSS/SMS en la IP de gestión:8080
  · gdc      → al servidor GDC (SR-1000): el equipo **descarga**
               la KDM con `INGEST_FILE` y se comprueba en el equipo que la
               tiene (igual que el resto de métodos, nada por confiar)
  · ignore   → no se entrega (KDM queda registrado y se salta)

Cada intento queda en la tabla `deliveries` y el estado en `kdms`.
Los avisos por correo son opcionales (Ajustes → Avisos SMTP).
"""

from __future__ import annotations

import re
import time
import urllib.request
from urllib.parse import quote
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from app.config import Settings, decrypt, resolve_data_path
from app.core import cert_sources, matching, notify
from app.db import Database

SOAP_LICENSE_URL = "http://{ip}:{port}/dcinema/ws/smi/v1/LicenseManagementService"
SOAP_SEND_ACTION = "http://www.dolby.com/dcinema/ws/smi/v1/sendLicense"
SOAP_ACTION_BASE = "http://www.dolby.com/dcinema/ws/smi/v1"
# El WSDL del CAT745 usa un espacio de nombres distinto por operación:
# v1_0 → getLicenses/getLicenseInfos/…, v1_1 → sendLicense/getLicenseLoadState.
NS_V1_0 = "http://www.dolby.com/dcinema/ws/smi/v1_0"
NS_V1_1 = "http://www.dolby.com/dcinema/ws/smi/v1_1"
RETRIES = 3
BACKOFF_SECONDS = 2.0
# Confirmación: el equipo tarda un poco en listar la licencia recién enviada.
CONFIRM_RETRIES = 3
CONFIRM_BACKOFF_SECONDS = 2.0

# Reintento automático de las entregas fallidas. La causa más habitual es que
# el proyector esté apagado o la IMB sin alimentar (HTTP 500 «Could not send
# license»): se reintenta con espera creciente y sin llenar el correo.
RETRY_FAILED_MAX = 5
RETRY_FAILED_BASE_MINUTES = 30      # 30 min, 1 h, 2 h, 4 h…
# Después de esos 5 intentos rápidos no se abandona la KDM: se sigue
# probando cada 12 h hasta que caduque. Un proyector apagado o una sala con
# función toda la semana no pueden dejar una KDM vigente fuera para siempre
# (pasó con varias KDM válidas durante meses y paradas en 7–9 intentos).
RETRY_FAILED_SLOW_MINUTES = 12 * 60
#: Tope absoluto, solo para KDMs sin fecha de caducidad: no se reintentan sin fin.
RETRY_FAILED_HARD_MAX = 400
# Tope por pasada. Con muchas fallidas y 50 por pasada hacían falta horas
# para recuperarlas todas. 300 deja margen para recuperar un cine entero en
# la primera pasada —unos 10 minutos con el equipo lento, menos si responde
# rápido— y deja margen para el resto de fallos de la semana. Se puede
# ajustar en Ajustes («Reintentos por revisión»).
RETRY_FAILED_PER_RUN = 300
#: errores que no se arreglan solos: reintentarlos solo gasta tiempo.
RETRY_FAILED_PERMANENT = (
    "no se encuentra el xml",
    "método de entrega desconocido",
    "sin sala asignada",
    "about_to_expire",
)

# Aviso típico de los CAT745: la KDM solo entra con el proyector encendido y
# sin función en marcha; **en proyección y en standby no** (comprobado en
# sala el 23/11/2026 y otra vez el 02/12/2026: en standby el equipo responde
# «Could not send license»). Solo se enseña cuando el fallo viene del equipo,
# nunca cuando el problema es de un fichero que falta.
CAT745_POWER_HINT = (
    "Aviso CAT745: este equipo no recibe la KDM con el proyector en "
    "proyección ni en standby. Encienda el proyector y déjelo sin función "
    "(en reposo): la KDM queda guardada y se activa sola en su fecha."
)

#: Palabras que delatan un fallo **local** (fichero, permisos, red de este
#: PC): en esos casos el aviso del proyector despista y no se añade.
LOCAL_ERROR_HINTS = (
    "no such file or directory",
    "errno 2",
    "errno 13",
    "permission denied",
    "no se encuentra el xml",
    "winerror 2",
    "winerror 3",
    "winerror 5",
    "connection refused",
    "conexión rechazada",
    "10061",
    "activamente rechazada",
    "no se puede establecer una conexión",
    "name or service not known",
    "getaddrinfo",
    "timed out",
    "tiempo de espera",
)


def _is_local_error(text: str) -> bool:
    """¿El fallo es de este PC (fichero, permisos, red) y no del equipo?"""
    low = (text or "").lower()
    return any(hint in low for hint in LOCAL_ERROR_HINTS)

# El equipo ya tiene la KDM pero aún no ha llegado su fecha de inicio
# (`licenseStatus FUTURE`): no es un error, se activará sola. Es el mismo
# concepto que muestra el TMS: «todavía no es válida».
FUTURE_TEXT = "todavía no es válida"
#: Marca interna al final del detalle. Las entregas de antes de que existiera
#: «FUTURE» (hasta el 22/11/2026) se reconocen por la palabra `FUTURE` del
#: propio mensaje, que trae `licenseStatus FUTURE`; el marcadror es para las
#: nuevas, que dicen «todavía no es válida» sin esa palabra.
FUTURE_MARK = "· [future]"

# Límites del texto que va al Registro (la lista de eventos): allí solo
# interesa leer de un vistazo película, sala y qué pasó. El detalle
# completo (respuesta del equipo, avisos) se guarda en `deliveries` y en
# el panel de detalle del KDM.
LOG_TITLE_MAX = 50
LOG_DETAIL_MAX = 80
#: mismo aviso del CAT745, recortado para el Registro.
LOG_POWER_HINT = " · Aviso CAT745: no la recibe en proyección ni en standby"


def _power_hint(screen, error: str = "") -> str:
    """Aviso del CAT745 si falla una entrega suya (vacío si no toca).

    No se añade cuando el fallo es local (un XML que no está, un permiso, la
    red de este PC): ahí el aviso del proyector solo confunde.
    """
    if _is_local_error(error):
        return ""
    try:
        return CAT745_POWER_HINT if cert_sources.is_cat745(
            str(screen["vendor"] or ""), str(screen["model"] or ""),
            str(screen["cert_cn"] or ""),
        ) else ""
    except Exception:  # noqa: BLE001 - el aviso nunca debe romper la entrega
        return ""


@dataclass
class Outcome:
    kdm_id: int
    ok: bool
    status: str                 # delivered | failed | ignored | skipped
    detail: str = ""
    screen_name: str = ""
    title: str = ""
    errors: list[str] = field(default_factory=list)
    #: la KDM está en el equipo pero aún no es válida (estado FUTURE)
    future: bool = False


# -- utilidades --------------------------------------------------------------

def _secret(value: str) -> str:
    """Descifra contraseñas guardadas con DPAPI/XOR; acepta texto plano."""
    value = value or ""
    if value.startswith(("dpapi:", "xor:")):
        return decrypt(value)
    return value


IMPLICIT_FTPS_WARNING = (
    "El puerto 990 es FTPS implícito y ftplib no lo soporta. Use el puerto "
    "21 con «FTPS (TLS explícito)» o el FTP sin cifrar que indique la sala."
)


def _ftp_class(port: int, tls: bool):
    """Clase de ftplib según la ficha: FTPS explícito solo si se pidió.

    `ftplib` negocia AUTH TLS (FTPS explícito) en cualquier puerto, pero no
    habla el FTPS implícito del 990. Se avisa antes de intentarlo para no
    acabar en un timeout que no explica nada.
    """
    from ftplib import FTP, FTP_TLS

    if int(port or 21) == 990:
        raise RuntimeError(IMPLICIT_FTPS_WARNING)
    return FTP_TLS if tls else FTP


def _screen_tls(screen) -> bool:
    """Columna `ftp_tls` de la sala (tolerante a filas antiguas en pruebas)."""
    try:
        return bool(screen["ftp_tls"])
    except (IndexError, KeyError):
        return False


def _kdm_xml_path(row) -> Path | None:
    return resolve_data_path(str(row["delivery_detail"] or ""))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _is_expired(row) -> bool:
    valid_to = str(row["valid_to"] or "")
    if not valid_to:
        return False
    try:
        end = datetime.fromisoformat(valid_to.replace("Z", "+00:00"))
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return end < datetime.now(timezone.utc)


# -- entregadores ------------------------------------------------------------

def _ftp_upload(screen, src: Path) -> str:
    """Sube el XML por FTP (o FTPS si el puerto es 990). Devuelve el detalle."""
    from ftplib import FTP_TLS, error_reply, error_perm, error_temp

    host = str(screen["ftp_host"] or "").strip()
    if not host:
        raise RuntimeError("La sala no tiene servidor FTP configurado")
    port = int(screen["ftp_port"] or 21)
    user = str(screen["ftp_user"] or "").strip() or "anonymous"
    password = _secret(str(screen["ftp_password"] or "")) or ""
    remote_dir = str(screen["ftp_path"] or "").strip()

    last_error = ""
    for attempt in range(1, RETRIES + 1):
        ftp = None
        try:
            ftp = _ftp_class(port, _screen_tls(screen))()
            ftp.connect(host, port, timeout=20)
            ftp.login(user, password)
            if isinstance(ftp, FTP_TLS):
                ftp.prot_p()
            if remote_dir:
                ftp.cwd(remote_dir)
            with src.open("rb") as handle:
                ftp.storbinary(f"STOR {src.name}", handle)
            # Verificación: tamaño igual si el servidor soporta SIZE
            try:
                size = ftp.size(src.name)
                if size is not None and size != src.stat().st_size:
                    raise RuntimeError(
                        f"tamaño remoto {size} ≠ local {src.stat().st_size}"
                    )
            except (error_perm, error_temp, error_reply, NotImplementedError):
                pass  # sin SIZE, se da por buena la subida
            return f"FTP {host}:{port}/{remote_dir or ''} → {src.name}"
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            if attempt < RETRIES:
                time.sleep(BACKOFF_SECONDS * attempt)
        finally:
            if ftp is not None:
                try:
                    ftp.quit()
                except Exception:
                    try:
                        ftp.close()
                    except Exception:
                        pass
    raise RuntimeError(f"FTP falló tras {RETRIES} intentos: {last_error}")


# -- GDC (SR-1000) -----------------------------------------------------------
#
# El protocolo de control del GDC (TCP 49153) no tiene «poner KDM»: el único
# comando de subida es `INGEST_FILE` y lo que hace es que **el equipo
# descargue** el fichero desde una URL. Los parámetros que acepta el firmware
# real de Sala 1 (el documento DSR solo describe `source`/`file_type`):
#
#     <source>     CARPETA de origen con las credenciales en la URL:
#                  ftp://usuario:clave@servidor/ruta/     (sin credenciales
#                  falla con «Failed to mount source location»)
#     <path>       nombre del fichero dentro de esa carpeta
#     <asset_type> KDM
#
# Luego se consulta `GET_INGEST_STATUS` con el `ingest_uuid` devuelto y, para
# dar la entrega por buena, el KDM tiene que aparecer en `GET_KDM_LIST`.
# Antes de nada se comprueba `GET_PLAYBACK_STATUS`: si hay función, no se toca
# nada (misma regla que en el resto de métodos).

GDC_OK_TEXT = "ingested successfully"
GDC_MOUNT_ERROR = "failed to mount"
GDC_POLL_TRIES = 20
GDC_POLL_SECONDS = 3.0


class _GdcSourceUnavailable(RuntimeError):
    """El equipo no pudo usar ese origen (se prueba el siguiente)."""


def _gdc_state(gdc_sms, ip: str) -> str:
    """Estado de reproducción del GDC («STOPPED», «PLAYING»…)."""
    root = gdc_sms.send_command(ip, "GET_PLAYBACK_STATUS", timeout=15)
    for node in root.iter():
        if gdc_sms._local_name(node.tag) == "status":
            return str(node.get("state", "")).strip()
    return ""


def _gdc_kdm_ids(gdc_sms, ip: str) -> set[str]:
    """ids de las KDM cargadas (el `asset_uuid` de GET_KDM_LIST)."""
    root = gdc_sms.send_command(ip, "GET_KDM_LIST", timeout=20)
    return {
        (node.text or "").strip().lower()
        for node in root.iter()
        if gdc_sms._local_name(node.tag) == "asset_uuid"
        and (node.text or "").strip()
    }


def _kdm_id_of(path: Path) -> str:
    """id del KDM dentro del XML (es el que el GDC devuelve como asset_uuid)."""
    try:
        text = path.read_text("utf-8", errors="replace")
    except OSError:
        return ""
    match = re.search(r"urn:uuid:[0-9a-fA-F-]{36}", text)
    return match.group(0).lower() if match else ""


def _local_ip_for(remote_ip: str) -> str:
    """IP local por la que se llega a un equipo (para servirle el fichero)."""
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect((remote_ip, 80))
        return str(sock.getsockname()[0])
    except OSError:
        return ""
    finally:
        sock.close()


def _gdc_stage_ftp(screen, src: Path) -> tuple[str, Callable[[], None]]:
    """Sube el KDM a un servidor FTP que el GDC pueda leer (p. ej. la LMS).

    Devuelve (URL para <source>, función de limpieza).
    """
    from ftplib import FTP_TLS

    host = str(screen["ftp_host"] or "").strip()
    port = int(screen["ftp_port"] or 21)
    user = str(screen["ftp_user"] or "").strip() or "anonymous"
    password = _secret(str(screen["ftp_password"] or ""))
    remote_dir = str(screen["ftp_path"] or "").strip().rstrip("/")
    tls = _screen_tls(screen)

    last_error = ""
    for attempt in range(1, RETRIES + 1):
        ftp = None
        try:
            ftp = _ftp_class(port, tls)()
            ftp.connect(host, port, timeout=20)
            ftp.login(user, password)
            if isinstance(ftp, FTP_TLS):
                ftp.prot_p()
            if remote_dir:
                try:
                    ftp.cwd(remote_dir)
                except Exception:  # noqa: BLE001 - si no existe, se crea
                    ftp.mkd(remote_dir)
                    ftp.cwd(remote_dir)
            with src.open("rb") as handle:
                ftp.storbinary(f"STOR {src.name}", handle)
            ftp.quit()
            ftp = None
            auth = f"{quote(user, safe='')}:{quote(password, safe='')}"
            base = f"ftp://{auth}@{host}"
            if port not in (21, 0):
                base = f"ftp://{auth}@{host}:{port}"
            return f"{base}/{remote_dir}/" if remote_dir else f"{base}/", \
                lambda: _gdc_stage_cleanup(host, port, user, password,
                                           remote_dir, src.name, tls)
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            if attempt < RETRIES:
                time.sleep(BACKOFF_SECONDS * attempt)
        finally:
            if ftp is not None:
                try:
                    ftp.quit()
                except Exception:  # noqa: BLE001
                    try:
                        ftp.close()
                    except Exception:  # noqa: BLE001
                        pass
    raise RuntimeError(f"FTP intermedio falló tras {RETRIES} intentos: {last_error}")


def _gdc_stage_cleanup(host: str, port: int, user: str, password: str,
                       remote_dir: str, filename: str, tls: bool = False) -> None:
    """Borra el fichero temporal del servidor FTP intermedio."""
    from ftplib import FTP_TLS

    try:
        ftp = _ftp_class(port, tls)()
        ftp.connect(host, port, timeout=20)
        ftp.login(user, password)
        if isinstance(ftp, FTP_TLS):
            ftp.prot_p()
        if remote_dir:
            ftp.cwd(remote_dir)
        ftp.delete(filename)
        ftp.quit()
    except Exception:  # noqa: BLE001 - la limpieza nunca falla la entrega
        pass


def _gdc_stage_http(src: Path, local_ip: str) -> tuple[str, Callable[[], None]]:
    """Sirve SOLO este fichero, tras un token, mientras el GDC lo descarga.

    Antes se publicaba la carpeta entera en `0.0.0.0`: cualquiera de la red
    podía listar y bajar los XML. Ahora el servidor escucha solo en la IP por
    la que se llega al equipo y únicamente entrega la ruta con token.
    """
    import secrets
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import quote, unquote

    token = secrets.token_urlsafe(24)
    filename = src.name
    expected = f"/{token}/{quote(filename, safe='')}"

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - nombre que impone http.server
            requested = unquote(self.path.split("?", 1)[0])
            if requested != f"/{token}/{filename}":
                self.send_error(404)
                return
            try:
                data = src.read_bytes()
            except OSError:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/xml")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt, *args):  # noqa: N802 - sin ruido en consola
            pass

    httpd = ThreadingHTTPServer((local_ip, 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = int(httpd.server_address[1])

    def cleanup() -> None:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)

    return f"http://{local_ip}:{port}/{token}/", cleanup


def _redact_credentials(text: str) -> str:
    """Oculta la contraseña de una URL FTP antes de mostrarla o registrarla."""
    return re.sub(r"(ftp://[^:/\s@]+:)[^@\s]+@", r"\1***@", text or "")


def _gdc_size_text(size) -> str:
    """Tamaño de la ingesta en MB, con coma decimal (45,6/45,6 MB)."""
    if size is None:
        return ""
    transferred = (size.get("transferred") or "").strip()
    total = (size.get("total") or "").strip()
    if not transferred or not total:
        return ""
    try:
        done = int(transferred)
        full = int(total)
    except ValueError:
        return ""

    def mb(value: int) -> str:
        return f"{value / (1024 * 1024):.1f}".replace(".", ",")

    return f"{mb(done)}/{mb(full)} MB"


def _gdc_ingest(gdc_sms, ip: str, source: str, filename: str) -> str:
    """Pide al GDC que descargue la KDM y espera su veredicto."""
    root = gdc_sms.send_command(
        ip, "INGEST_FILE",
        {"source": source, "path": filename, "asset_type": "KDM"},
        timeout=60,
    )
    uuid = ""
    for node in root.iter():
        if gdc_sms._local_name(node.tag) == "ingest_uuid":
            uuid = (node.text or "").strip()
    if not uuid:
        raise RuntimeError("el equipo aceptó el comando sin devolver ingest_uuid")

    detail = ""
    for _ in range(GDC_POLL_TRIES):
        time.sleep(GDC_POLL_SECONDS)
        try:
            status_root = gdc_sms.send_command(
                ip, "GET_INGEST_STATUS", {"ingest_uuid": uuid}, timeout=20
            )
        except Exception as exc:  # noqa: BLE001 - se reintenta en la vuelta
            detail = str(exc)
            continue

        fields: dict[str, str] = {}
        size = None
        errors: list[dict[str, str]] = []
        warnings: list[dict[str, str]] = []
        for node in status_root.iter():
            name = gdc_sms._local_name(node.tag)
            if name == "size":
                size = node
                continue
            if name in ("error", "warning"):
                item = {
                    key: (node.get(key) or "").strip()
                    for key in ("code", "description", "asset_uuid", "asset_uri")
                }
                (warnings if name == "warning" else errors).append(item)
                continue
            if name in ("status", "description", "asset_uuid", "asset_uri"):
                text = (node.text or "").strip()
                if text and name not in fields:
                    fields[name] = text

        description = _redact_credentials(fields.get("description", ""))
        detail = f"{fields.get('status', '?')} · {description or '—'}"
        if GDC_OK_TEXT.lower() in description.lower():
            size_text = _gdc_size_text(size)
            if size_text:
                detail += f" · {size_text}"
            if warnings:
                detail += f" · {len(warnings)} aviso(s)"
            return detail
        if GDC_MOUNT_ERROR in description.lower():
            raise _GdcSourceUnavailable(
                f"no pudo montar el origen ({description})"
            )
        if errors:
            first = errors[0]
            code = first.get("code", "")
            message = _redact_credentials(first.get("description", ""))
            if code and message:
                raise RuntimeError(f"{code}: {message}")
            raise RuntimeError(code or message or "error del equipo")
        if description and description.lower() != "task is in progress":
            raise RuntimeError(description)
    raise RuntimeError(
        f"el equipo sigue procesando sin confirmar ({detail or 'sin estado'})"
    )


def _gdc_send(screen, src: Path) -> str:
    """Entrega una KDM a un servidor GDC y confirma que la tiene cargada."""
    from app.core import gdc_sms

    ip = str(screen["ip"] or "").strip()
    if not ip:
        raise RuntimeError("La sala no tiene IP de gestión: no hay equipo al "
                           "que entregar la KDM")

    state = _gdc_state(gdc_sms, ip)
    if state.upper() in ("PLAYING", "PLAY"):
        raise RuntimeError(
            "Hay una función en marcha en la sala: no se entrega hasta que "
            "el equipo pare"
        )

    kdm_id = _kdm_id_of(src)
    if kdm_id and kdm_id in _gdc_kdm_ids(gdc_sms, ip):
        return "ya estaba cargada en el equipo · confirmada en el equipo"

    # Orígenes desde los que el equipo puede descargarla, en orden:
    # primero el servidor FTP intermedio si la sala lo tiene configurado,
    # después el propio puesto (HTTP transitorio).
    origins: list[tuple[str, Callable[[], tuple[str, Callable[[], None]]]]] = []
    if str(screen["ftp_host"] or "").strip():
        origins.append(("servidor FTP intermedio",
                        lambda: _gdc_stage_ftp(screen, src)))
    local_ip = _local_ip_for(ip)
    if local_ip:
        origins.append((f"este puesto ({local_ip})",
                        lambda: _gdc_stage_http(src, local_ip)))

    problems: list[str] = []
    for label, factory in origins:
        cleanup = None
        try:
            source, cleanup = factory()
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{label}: no se pudo preparar el origen ({exc})")
            continue
        try:
            detail = _gdc_ingest(gdc_sms, ip, source, src.name)
            if kdm_id and kdm_id not in _gdc_kdm_ids(gdc_sms, ip):
                raise RuntimeError(
                    "el equipo aceptó la descarga pero no la lista en "
                    "GET_KDM_LIST: no se confirma que la tenga"
                )
            return f"{detail} · confirmada en el equipo (GET_KDM_LIST) · " \
                   f"origen: {label}"
        except _GdcSourceUnavailable as exc:
            problems.append(f"{label}: {exc}")
        finally:
            if cleanup is not None:
                try:
                    cleanup()
                except Exception:  # noqa: BLE001
                    pass

    guidance = ""
    if not origins:
        guidance = (" Configure un servidor FTP en la sala (p. ej. la LMS) "
                    "como servidor intermedio, o permita el puerto de CineKey "
                    "en el Firewall de Windows.")
    elif not str(screen["ftp_host"] or "").strip():
        guidance = (" Configure un servidor FTP intermedio que el equipo "
                    "pueda leer (p. ej. la LMS de la sala).")
    if str(screen["ftp_host"] or "").strip() and _screen_tls(screen):
        guidance += (
            " El servidor FTP de esta sala exige FTPS (TLS), pero el GDC "
            "solo descarga por FTP sin cifrar: configure un FTP intermedio "
            "sin TLS (p. ej. la LMS) o deje «FTPS (TLS explícito)» desmarcado "
            "si ese servidor admite las dos formas."
        )
    raise RuntimeError(
        "el equipo no pudo descargar la KDM: " +
        ("; ".join(problems) or "sin origen disponible") + "." + guidance
    )


def _tag_text(body: str, tag: str) -> str:
    """Texto de la primera etiqueta `<…tag…>` del cuerpo (vacío si no está)."""
    match = re.search(rf"<[^>]*{tag}[^>]*>([^<]+)</", body, re.I)
    return " ".join(match.group(1).split()) if match else ""


def _soap_fault_reason(body: str) -> str:
    """Motivo legible del cuerpo de una fault SOAP (vacío si no lo hay).

    Dolby mete el motivo concreto en `<detail><fault><reason>…`
    («SAX error parsing key xml», «device busy»…) mientras que el faultstring
    solo dice «sendLicense failure». Se muestran los dos, porque el genérico
    suele indicar la operación y el específico el porqué.
    """
    if not body:
        return ""
    specific = _tag_text(body, "reason")
    if not specific:
        specific = _tag_text(body, "text") or _tag_text(body, "message")
    generic = _tag_text(body, "faultstring")
    if specific and generic and specific.lower() != generic.lower():
        return f"{generic} · {specific}"
    if specific or generic:
        return specific or generic
    return " ".join(re.sub(r"<[^>]+>", " ", body).split())[:200]


def _soap_error_text(exc: Exception) -> str:
    """Motivo real de un fallo HTTP/SOAP.

    Un «HTTP Error 500» por sí solo no dice nada: el equipo casi siempre
    devuelve en el cuerpo un faultstring («server busy», «invalid license»…),
    que es lo que luego ve el operador en la tabla de KDM.
    """
    body = ""
    reader = getattr(exc, "read", None)
    if callable(reader):
        try:
            body = reader().decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001 - mejor el error de base
            body = ""
    reason = _soap_fault_reason(body)
    base = str(exc)
    return f"{base} · {reason}" if reason else base


def _dolby_send_license(screen, xml_text: str) -> str:
    """Entrega el KDM al DSS/SMS por SOAP `sendLicense` (red de gestión).

    El elemento raíz va en el espacio de nombres `v1_1` (así lo declara el
    WSDL), pero `keyDeliveryMessage` **no**: el esquema no fija
    `elementFormDefault` y por defecto es «unqualified». Si se manda
    cualificado, el servidor no lo mapea al campo, el valor llega a `null` y
    en vez de la KDM se obtiene un error opaco
    («java.lang.IllegalArgumentException: null or empty reason»).
    """
    ip = str(screen["ip"] or "").strip()
    if not ip:
        raise RuntimeError("La sala no tiene IP de gestión configurada")
    url = SOAP_LICENSE_URL.format(ip=ip, port=8080)

    # Un `]]>` literal rompería el CDATA: se parte y se reabre.
    payload = xml_text.replace("]]>", "]]]]><![CDATA[>")
    envelope = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"'
        ' xmlns:v1="http://www.dolby.com/dcinema/ws/smi/v1_1">'
        "<soap:Header/><soap:Body>"
        "<v1:sendLicenseRequest>"
        f"<keyDeliveryMessage><![CDATA[{payload}]]></keyDeliveryMessage>"
        "</v1:sendLicenseRequest>"
        "</soap:Body></soap:Envelope>"
    )
    request = urllib.request.Request(
        url,
        data=envelope.encode("utf-8"),
        headers={
            "Content-Type": 'text/xml; charset="utf-8"',
            "SOAPAction": f'"{SOAP_SEND_ACTION}"',
            "User-Agent": "CineKey/0.3",
        },
        method="POST",
    )

    last_error = ""
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = response.read().decode("utf-8", errors="replace")
            if "Fault" in body and "faultstring" in body:
                reason = _soap_fault_reason(body) or "Fault SOAP"
                # Busy / transport: merece la pena reintentar
                if attempt < RETRIES and any(
                    k in reason.lower() for k in ("busy", "transport", "state")
                ):
                    last_error = reason
                    time.sleep(BACKOFF_SECONDS * attempt)
                    continue
                raise RuntimeError(f"El equipo devolvió: {reason}")

            match = re.search(r"<[^>]*licenseId[^>]*>([^<]+)</", body)
            license_id = match.group(1).strip() if match else ""
            detail = f"SOAP {ip}:8080 sendLicense"
            if license_id:
                detail += f" · licenseId {license_id}"
            return detail
        except RuntimeError:
            raise
        except Exception as exc:  # noqa: BLE001
            last_error = _soap_error_text(exc)
            if attempt < RETRIES:
                time.sleep(BACKOFF_SECONDS * attempt)
    raise RuntimeError(f"SOAP falló tras {RETRIES} intentos: {last_error}")


def _license_id_from(detail: str) -> str:
    """Extrae el `licenseId` del detalle que devolvió `sendLicense`."""
    match = re.search(r"licenseId\s+(\S+)", detail or "")
    return match.group(1) if match else ""


def _dolby_confirm(screen, license_id: str) -> str:
    """Comprueba en el equipo que la KDM existe de verdad (solo lectura).

    `sendLicense` devolvió HTTP 200 y un `licenseId`, pero eso no garantiza
    que el IMB la haya guardado: se pregunta con `getLicenseInfos` (espacio
    de nombres `v1_0`, el del WSDL del CAT745).

    Devuelve el texto de confirmación. Lanza `RuntimeError` con el motivo
    legible si el equipo no la tiene, la tiene en mal estado, o no se pudo
    consultar — nunca se queda en verde sin estar seguros.
    """
    ip = str(screen["ip"] or "").strip()
    url = SOAP_LICENSE_URL.format(ip=ip, port=8080)
    envelope = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"'
        f' xmlns:v="{NS_V1_0}">'
        "<soap:Header/><soap:Body>"
        f"<v:getLicenseInfosRequest>"
        f"<licenseId>{license_id}</licenseId>"
        "</v:getLicenseInfosRequest>"
        "</soap:Body></soap:Envelope>"
    )
    request = urllib.request.Request(
        url,
        data=envelope.encode("utf-8"),
        headers={
            "Content-Type": 'text/xml; charset="utf-8"',
            "SOAPAction": f'"{SOAP_ACTION_BASE}/getLicenseInfos"',
            "User-Agent": "CineKey/0.3",
        },
        method="POST",
    )

    last_error = ""
    for attempt in range(1, CONFIRM_RETRIES + 1):
        body = ""
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = response.read().decode("utf-8", errors="replace")
        except Exception as exc:  # noqa: BLE001
            last_error = _soap_error_text(exc)
            if attempt < CONFIRM_RETRIES:
                time.sleep(CONFIRM_BACKOFF_SECONDS * attempt)
                continue
            raise RuntimeError(
                f"envío aceptado, pero no se pudo confirmar en el equipo: "
                f"{last_error}"
            ) from exc

        if "Fault" in body and "faultstring" in body:
            reason = _soap_fault_reason(body) or "Fault SOAP"
            last_error = reason
            if attempt < CONFIRM_RETRIES and any(
                k in reason.lower() for k in ("busy", "transport", "state")
            ):
                time.sleep(CONFIRM_BACKOFF_SECONDS * attempt)
                continue
            raise RuntimeError(f"envío aceptado, pero el equipo respondió: {reason}")

        if "Envelope" not in body:
            # El servidor contestó 200 con una página HTML (el «Welcome to
            # JBoss» del propio equipo): no es una respuesta SOAP, así que no
            # dice nada de la KDM. Antes esto pasaba por «no la lista» y la
            # KDM se daba por entregada sin estarlo.
            last_error = "el equipo respondió algo que no es SOAP"
            if attempt < CONFIRM_RETRIES:
                time.sleep(CONFIRM_BACKOFF_SECONDS * attempt)
                continue
            raise RuntimeError(
                "envío aceptado, pero no se pudo confirmar: el equipo "
                "respondió una página web en vez de SOAP (servicio de "
                "licencias no disponible)"
            )

        found = bool(re.search(
            rf"<[^>]*licenseId[^>]*>\s*{re.escape(license_id)}\s*<", body
        ))
        if not found:
            # El equipo tarda en listarla: se reintenta antes de dar por
            # perdida una KDM que sendLicense aceptó.
            last_error = "getLicenseInfos no la lista"
            if attempt < CONFIRM_RETRIES:
                time.sleep(CONFIRM_BACKOFF_SECONDS * attempt)
                continue
            raise RuntimeError(
                "envío aceptado, pero el equipo no tiene la KDM "
                "(getLicenseInfos no la lista): ¿proyector apagado o IMB "
                "sin alimentar?"
            )

        # Sin estado explícito no se da por buena: un «—» se colaba como si
        # el equipo hubiera dicho OK.
        status = (_tag_text(body, "licenseStatus")
                  or _tag_text(body, "status") or "")
        if not status:
            raise RuntimeError(
                "envío aceptado, pero el equipo no devolvió el estado de la "
                "KDM: no se puede confirmar que quedó guardada"
            )
        if "FUTURE" in status.upper():
            # La tiene, pero aún no ha empezado su vigencia: no es un fallo
            # (se activará sola en su fecha). Se marca como confirmada para
            # que cuente como entregada y no la reintente cada pasada.
            return (f"confirmada en el equipo · {FUTURE_TEXT} "
                    f"(licenseStatus {status}) · se activará en su fecha "
                    f"{FUTURE_MARK}")
        if status.upper() != "OK":
            raise RuntimeError(
                f"el equipo tiene la KDM pero en estado «{status}»"
            )
        return f"confirmada en el equipo · licenseStatus {status}"

    raise RuntimeError(f"confirmación fallida tras reintentos: {last_error}")


#: En el detalle de una entrega confirmada por lectura posterior se apunta
#: también qué respondió `sendLicense`. Sin esta marca no se puede distinguir
#: una KDM que el equipo guardó de una que aceptó y luego perdió (p. ej. al
#: borrarla a mano para probar): las dos dicen «confirmada en el equipo».
CONFIRMADO_POR_LECTURA = "confirmada leyendo el equipo"


def _leer_licencias(screen) -> set[str]:
    """`licenseId` de todas las licencias que el equipo tiene ahora (lectura)."""
    ip = str(screen["ip"] or "").strip()
    url = SOAP_LICENSE_URL.format(ip=ip, port=8080)
    envelope = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"'
        f' xmlns:v="{NS_V1_0}">'
        "<soap:Header/><soap:Body>"
        "<v:getLicensesRequest/>"
        "</soap:Body></soap:Envelope>"
    )
    request = urllib.request.Request(
        url,
        data=envelope.encode("utf-8"),
        headers={
            "Content-Type": 'text/xml; charset="utf-8"',
            "SOAPAction": f'"{SOAP_ACTION_BASE}/getLicenses"',
            "User-Agent": "CineKey/0.4",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read().decode("utf-8", errors="replace")
    if "Envelope" not in body:
        raise RuntimeError(
            "el equipo respondió una página web en vez de SOAP "
            "(servicio de licencias no disponible)"
        )
    if "Fault" in body and "faultstring" in body:
        raise RuntimeError(_soap_fault_reason(body) or "Fault SOAP")
    return {
        m.strip() for m in re.findall(
            r"<[^>]*licenseId[^>]*>\s*([^<\s]+)\s*<", body)
    }


def verify_delivered(db, settings, kdm_ids: list[int],
                     progress=None) -> dict[str, list]:
    """Comprueba en el equipo que las KDMs dadas por entregadas siguen ahí.

    Solo lectura: no envía nada. Sirve para detectar el caso en que el equipo
    aceptó el envío y luego la KDM no quedó guardada (borrada a mano, equipo
    restaurado, IMB sustituida). No toca la base: devuelve el resultado para
    que la interfaz avise.

    Devuelve ``{"present": [...], "missing": [...], "unknown": [...],
    "errors": [texto, …]}`` con las filas de `kdms` (o el texto del error).
    """
    out: dict[str, list] = {"present": [], "missing": [], "unknown": [],
                            "errors": []}
    if not kdm_ids:
        return out

    cache: dict[int, set[str]] = {}
    for index, kdm_id in enumerate(kdm_ids, start=1):
        if progress:
            progress(index, len(kdm_ids))
        row = db.get_kdm(kdm_id)
        if row is None:
            continue
        screen = (db.one("SELECT * FROM screens WHERE id = ?", (row["screen_id"],))
                  if row["screen_id"] else None)
        if screen is None:
            out["unknown"].append(row)
            continue
        if str(screen["vendor"] or "").lower().find("dolby") < 0:
            # Solo Dolby (y Doremi) lista sus licencias por SOAP.
            out["unknown"].append(row)
            continue
        sid = int(screen["id"])
        if sid not in cache:
            try:
                cache[sid] = _leer_licencias(screen)
            except Exception as exc:  # noqa: BLE001
                cache[sid] = set()
                out["errors"].append(
                    f"{screen['name']}: {exc}")
                continue
        licencias = cache[sid]
        if not licencias:
            # El equipo no lista nada: no se puede afirmar que falte.
            out["unknown"].append(row)
            continue
        # Se busca el licenseId apuntado en la entrega o, si no lo hay, por el
        # identificador del propio KDM (cpl_uuid), que el equipo guarda.
        license_id = _license_id_from(row["delivery_msg"] or "")
        if license_id:
            presente = any(license_id.strip() == i for i in licencias)
        else:
            cpl = str(row["cpl_uuid"] or "")
            presente = any(cpl and cpl in i for i in licencias)
        out["present" if presente else "missing"].append(row)
    return out


# -- orquestador -------------------------------------------------------------

def test_ftp_connection(host: str, port: int, user: str, password_token: str,
                        remote_dir: str = "", tls: bool = False) -> str:
    """Prueba de conexión FTP sin subir nada. Devuelve el detalle o lanza error."""
    from ftplib import FTP_TLS

    host = (host or "").strip()
    if not host:
        raise RuntimeError("Falta el servidor FTP")
    password = _secret(password_token or "")
    cls = _ftp_class(int(port or 21), tls)
    ftp = cls()
    try:
        ftp.connect(host, int(port or 21), timeout=20)
        welcome = (ftp.getwelcome() or "").strip()
        ftp.login((user or "").strip() or "anonymous", password)
        if isinstance(ftp, FTP_TLS):
            ftp.prot_p()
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


def deliver_kdm(db: Database, settings: Settings, kdm_id: int,
                quiet: bool = False) -> Outcome:
    """Entrega un KDM a su sala y deja constancia en la base de datos.

    `quiet` lo usa el reintento automático: guarda el intento pero no escribe
    en el Registro ni manda correo (lo resume la pasada de reintentos).
    """
    row = db.get_kdm(kdm_id)
    if row is None:
        return Outcome(kdm_id, False, "skipped", "El KDM ya no existe")

    screen = db.get_screen(row["screen_id"]) if row["screen_id"] else None
    screen_name = screen["name"] if screen else "— sin sala —"
    outcome = Outcome(kdm_id, False, "skipped", "", screen_name,
                      row["title"] or row["filename"] or "KDM")

    if screen is None:
        outcome.detail = "Sin sala asignada (falta certificado o serie)"
        return outcome

    # ¿Es este KDM de esta sala de verdad? Un KDM puede traer el certificado
    # de otro equipo; entregarlo por protocolo a la sala equivocada no hace
    # nada (el equipo lo rechaza) y se queda como fallo para siempre.
    screen, mismatch = matching.delivery_screen(db, row, screen)
    if mismatch:
        db.log(f"{_short_title(outcome.title)}: {mismatch}", "warn")
    if screen is None:
        outcome.status = "failed"
        outcome.detail = mismatch or "No se sabe a qué sala va este KDM"
        outcome.errors.append(outcome.detail)
        _record(db, row, screen, outcome, settings, quiet)
        return outcome
    if screen["id"] != row["screen_id"]:
        # Se recuerda la sala real para no repetir la lectura al equipo en
        # cada reintento.
        db.execute("UPDATE kdms SET target_screen_id = ?, screen_id = ? "
                   "WHERE id = ?", (screen["id"], screen["id"], kdm_id))
        row = db.get_kdm(kdm_id)
        outcome.screen_name = screen["name"]

    if row["status"] == "delivered":
        outcome.status = "skipped"
        outcome.detail = "Ya estaba entregado"
        return outcome
    if _is_expired(row):
        db.execute("UPDATE kdms SET status = 'expired' WHERE id = ?", (kdm_id,))
        outcome.status = "skipped"
        outcome.detail = "KDM caducado, no se entrega"
        db.log(f"KDM caducado, no entregado: {_short_title(outcome.title)}",
               "warn")
        return outcome

    method = str(screen["delivery_method"] or "ignore")

    if method == "ignore":
        outcome.ok = True
        outcome.status = "ignored"
        outcome.detail = "Entrega desactivada para esta sala (Ignorar)"
        _record(db, row, screen, outcome, settings, quiet)
        return outcome

    src = _kdm_xml_path(row)
    if src is None:
        outcome.status = "failed"
        outcome.detail = f"No se encuentra el XML: {row['delivery_detail'] or '—'}"
        _record(db, row, screen, outcome, settings, quiet)
        return outcome

    try:
        if method == "ftp":
            outcome.detail = _ftp_upload(screen, src)
        elif method == "gdc":
            outcome.detail = _gdc_send(screen, src)
        elif method == "direct":
            xml_text = src.read_text("utf-8", errors="replace")
            outcome.detail = _dolby_send_license(screen, xml_text)
            # HTTP 200 no basta: se le al equipo que la tiene de verdad.
            license_id = _license_id_from(outcome.detail)
            if not license_id:
                raise RuntimeError(
                    "el equipo aceptó el envío pero no devolvió licenseId: "
                    "no se puede confirmar que la KDM quedó guardada"
                )
            confirm = _dolby_confirm(screen, license_id)
            if CONFIRMADO_POR_LECTURA not in confirm:
                confirm = f"{CONFIRMADO_POR_LECTURA} · {confirm}"
            outcome.detail += " · " + confirm
            if FUTURE_MARK in confirm:
                outcome.future = True
                # El detalle queda en corto («confirmada · licenseStatus
                # FUTURE»); la frase larga sobra en la ficha y en el Registro.
                outcome.detail = outcome.detail.replace(
                    " · " + FUTURE_MARK, "")
        else:
            outcome.status = "failed"
            outcome.detail = f"Método de entrega desconocido: {method}"
            _record(db, row, screen, outcome, settings, quiet)
            return outcome
        outcome.ok = True
        outcome.status = "delivered"
    except Exception as exc:  # noqa: BLE001
        outcome.status = "failed"
        outcome.detail = str(exc)
        outcome.errors.append(str(exc))
        if method == "direct":
            hint = _power_hint(screen, str(exc))
            if hint:
                outcome.detail = f"{outcome.detail}. {hint}"
                outcome.errors.append(hint)

    _record(db, row, screen, outcome, settings, quiet)
    return outcome


def _short_title(title: str, limit: int = LOG_TITLE_MAX) -> str:
    """Título de película corto para el Registro (los CPL son enormes)."""
    text = (title or "KDM").strip() or "KDM"
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _log_summary(outcome: Outcome) -> str:
    """Texto corto para el Registro: película, sala y qué pasó.

    El Registro es una lista que se lee de un vistazo: nada de párrafos con
    la respuesta del equipo pegada. El detalle completo sigue guardado en
    `deliveries` y en el panel de detalle del KDM («Entrega: …»).
    """
    base = f"Entrega «{_short_title(outcome.title)}» → {outcome.screen_name}: "
    if outcome.status == "delivered":
        if outcome.future:
            return base + f"{FUTURE_TEXT} (se activará en su fecha)"
        return base + "entregada y confirmada"
    if outcome.status == "ignored":
        return base + "desactivada para esta sala (Ignorar)"
    if outcome.status == "skipped":
        return base + (outcome.detail or "sin cambios")
    # Falló: el motivo en una línea y como mucho 80 caracteres; el aviso
    # del proyector se reduce a lo accionable (el texto entero está en la
    # ficha del KDM y en el aviso por correo).
    detail = " ".join(outcome.detail.split())
    hint = ""
    if ". Aviso CAT745" in detail:
        detail = detail.split(". Aviso CAT745")[0].strip()
        hint = LOG_POWER_HINT
    if len(detail) > LOG_DETAIL_MAX:
        detail = detail[: LOG_DETAIL_MAX - 1] + "…"
    return base + (detail + hint or "fallo sin detalle")


def _record(db: Database, row, screen, outcome: Outcome,
            settings: Settings | None = None, quiet: bool = False) -> None:
    """Guarda el resultado: deliveries + estado del KDM + log + aviso.

    `quiet` es para el reintento automático: se anota el intento (hace falta
    para la espera creciente y para el historial) pero no se escribe una
    línea de Registro ni se manda un correo por cada reintento; el resumen
    de la pasada se anota una sola vez.
    """
    now = _now()
    db.add_delivery(
        outcome.kdm_id,
        screen["id"] if screen else None,
        "ok" if outcome.ok else ("skipped" if outcome.status == "skipped" else "error"),
        outcome.detail,
    )

    full = dict(row)
    full["delivery_msg"] = outcome.detail
    if outcome.future:
        # Está en el equipo (aunque empiece más adelante): entregada.
        outcome.status = "delivered"
        outcome.ok = True
    if outcome.status == "delivered":
        full["status"] = "delivered"
        full["delivered_at"] = now
    elif outcome.status == "failed":
        full["status"] = "failed"
    elif outcome.status == "ignored":
        full["status"] = "ignored"
    db.save_kdm(full, outcome.kdm_id)

    if quiet:
        return

    level = "info" if outcome.ok else "error"
    db.log(_log_summary(outcome), level)

    _maybe_notify(settings, db, screen, outcome)


def _maybe_notify(settings: Settings | None, db: Database, screen,
                  outcome: Outcome) -> None:
    if settings is None:
        return
    want_ok = bool(settings.get("notify_on_delivered", False))
    want_err = bool(settings.get("notify_on_error", True))
    if (outcome.ok and not want_ok) or (not outcome.ok and not want_err):
        return
    if not notify.smtp_configured(settings):
        return

    recipient = ""
    if screen is not None:
        recipient = str(screen["contact_email"] or "")

    subject = (
        f"[KDM] Entregado · {outcome.title}" if outcome.ok
        else f"[KDM] ERROR de entrega · {outcome.title}"
    )
    body = (
        f"Sala: {outcome.screen_name}\n"
        f"Película: {outcome.title}\n"
        f"Estado: {outcome.status}\n"
        f"Detalle: {outcome.detail}\n\n"
        "— CineKey"
    )
    error = notify.send(settings, subject, body, recipient)
    if error:
        db.log(f"Aviso por correo fallido: {error}", "warn")


def deliver_pending(db: Database, settings: Settings, progress=None) -> dict:
    """Entrega todos los KDM casados pendientes. Devuelve un resumen."""

    def report(text: str) -> None:
        if progress:
            try:
                progress(text)
            except Exception:
                pass

    rows = db.query(
        "SELECT id FROM kdms WHERE status = 'matched' ORDER BY id"
    )
    summary = {"delivered": 0, "failed": 0, "ignored": 0, "skipped": 0}
    for index, item in enumerate(rows, start=1):
        report(f"Entregando KDM {index}/{len(rows)}…")
        outcome = deliver_kdm(db, settings, item["id"])
        summary[outcome.status] = summary.get(outcome.status, 0) + 1
    return summary


def deliver_one(db: Database, settings: Settings, kdm_id: int,
                progress=None) -> Outcome:
    if progress:
        progress("Entregando KDM…")
    return deliver_kdm(db, settings, kdm_id)


# -- reintento automático de entregas fallidas -------------------------------
#
# El fallo más frecuente no es de la app: el proyector estaba apagado o la IMB
# sin alimentar y el equipo respondió HTTP 500 «Could not send license». Esas
# KDM se quedaban en «Error de entrega» para siempre. Aquí se reintentan solas
# con espera creciente (30 min, 1 h, 2 h, 4 h), sin correo por intento y con
# un tope por pasada para no bloquear la revisión.

def _parse_attempt(value: str | None) -> datetime | None:
    """Fecha de `deliveries.attempted_at` (UTC, sin zona en la base)."""
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def retry_candidates(db: Database,
                     limit: int = RETRY_FAILED_PER_RUN,
                     ignore_wait: bool = False) -> list[int]:
    """KDM fallidas que toca reintentar ahora, de la que caduca antes a la última.

    No entran las de salas apagadas o con entrega desactivada, ni los fallos
    que no se arreglan solos (XML borrado, sin sala, método desconocido), ni
    las que aún están en espera. Los 5 primeros intentos van seguidos (30 min,
    1 h, 2 h, 4 h); a partir de ahí se prueba cada 12 h hasta que caduque.

    `ignore_wait` salta la espera entre intentos: lo usa la entrega manual
    («Entregar pendientes»), donde el operador decide que ya es el momento
    —el equipo está encendido, la red arreglada— sin aguardar a la pasada
    automática. Tampoco le aplica el tope de los 5 intentos rápidos.
    """
    rows = db.query(
        "SELECT k.id, k.valid_to, k.delivery_msg, "
        "       s.enabled AS screen_enabled, s.delivery_method AS method, "
        "       (SELECT COUNT(*) FROM deliveries d "
        "         WHERE d.kdm_id = k.id AND d.status = 'error') AS attempts, "
        "       (SELECT MAX(d.attempted_at) FROM deliveries d "
        "         WHERE d.kdm_id = k.id AND d.status = 'error') AS last_attempt, "
        "       (SELECT d.detail FROM deliveries d "
        "         WHERE d.kdm_id = k.id AND d.status = 'error' "
        "         ORDER BY d.id DESC LIMIT 1) AS last_error "
        "FROM kdms k JOIN screens s ON s.id = k.screen_id "
        "WHERE k.status = 'failed' "
        "ORDER BY k.valid_to IS NULL, k.valid_to, k.id"
    )
    now = datetime.now(timezone.utc)
    picked: list[int] = []
    for row in rows:
        if len(picked) >= limit:
            break
        if not row["screen_enabled"]:
            continue
        method = str(row["method"] or "").strip().lower()
        if not method or method == "ignore":
            continue
        detail = f"{row['delivery_msg'] or ''} {row['last_error'] or ''}".lower()
        if any(marker in detail for marker in RETRY_FAILED_PERMANENT):
            continue
        if _is_expired(row):
            continue
        attempts = int(row["attempts"] or 0)
        if attempts >= RETRY_FAILED_HARD_MAX:
            continue
        last = _parse_attempt(row["last_attempt"])
        if not ignore_wait and last is not None and attempts > 0:
            if attempts < RETRY_FAILED_MAX:
                wait = RETRY_FAILED_BASE_MINUTES * (2 ** (attempts - 1))
            else:
                wait = RETRY_FAILED_SLOW_MINUTES
            if now - last < timedelta(minutes=wait):
                continue
        picked.append(row["id"])
    return picked


def retry_failed(db: Database, settings: Settings, progress=None,
                 limit: int | None = None) -> dict:
    """Reintenta las entregas fallidas que ya toca. Devuelve un resumen.

    Los intentos van en silencio (`quiet`): cada uno queda en `deliveries`
    para la espera creciente, pero el Registro recibe **una** línea por
    pasada y no se manda correo por cada reintento.
    """
    def report(text: str) -> None:
        if progress:
            try:
                progress(text)
            except Exception:
                pass

    if limit is None:
        limit = int(settings.get("retry_failed_per_run", RETRY_FAILED_PER_RUN)
                    or RETRY_FAILED_PER_RUN)
    ids = retry_candidates(db, limit=limit)
    summary = {"retried": 0, "delivered": 0, "failed": 0, "skipped": 0,
               "ignored": 0}
    for index, kdm_id in enumerate(ids, start=1):
        report(f"Reintentando entrega {index}/{len(ids)}…")
        outcome = deliver_kdm(db, settings, kdm_id, quiet=True)
        summary["retried"] += 1
        summary[outcome.status] = summary.get(outcome.status, 0) + 1
    if summary["retried"]:
        parts = [f"{summary['delivered']} entregados"]
        if summary["failed"]:
            parts.append(f"{summary['failed']} siguen fallando")
        if summary["skipped"]:
            parts.append(f"{summary['skipped']} omitidos")
        left = int(db.scalar(
            "SELECT COUNT(*) FROM kdms WHERE status = 'failed'", default=0) or 0)
        if left > summary["failed"]:
            parts.append(f"{left} fallidas en total, el resto va en la "
                         "próxima pasada")
        db.log("Reintento automático · " + " · ".join(parts),
               "warn" if summary["failed"] else "info")
    return summary
