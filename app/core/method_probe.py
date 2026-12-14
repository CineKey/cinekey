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
"""Sondeo: ¿qué método de entrega le sirve a esta sala?

Responde a la duda real de un cine nuevo («no sé qué método poner») con
**comprobaciones de solo lectura**: nada de enviar KDM, nada de escribir en
el equipo.

Se prueba **solo el protocolo de la marca** de la ficha (GDC → TCP 49153
`GET_PLAYBACK_STATUS`; Dolby/Doremi → SOAP en el 8080; marca desconocida →
los dos), y el de la otra marca **solo si el suyo falla**: así se detecta
«la ficha dice Dolby pero el equipo habla GDC». Comprobar siempre los dos
daba un `WinError 10061` largo y alarmante en un equipo que está bien.

Los fallos de red se cuentan en corto (`sin respuesta`, `conexión
rechazada`…), sin el volcado de Python. `FTP / TMS` e `Ignorar` no dependen
del equipo, así que nunca «fallan».
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core import delivery, gdc_sms, player_certs

#: Puerto de cada protocolo (para poder apuntar las pruebas a otro sitio).
GDC_PORT = gdc_sms.DEFAULT_PORT
DOLBY_PORT = player_certs.DEFAULT_PORT


@dataclass
class Probe:
    """Resultado de comprobar un método de entrega."""

    method: str      # "direct" | "gdc" | "ftp" | "ignore"
    ok: bool
    detail: str = ""


#: WinError → frase corta para el operador. `None` = el equipo rechazó la
#: conexión: no hay nada escuchando en ese puerto (equipo apagado, otro
#: protocolo, otro puerto).
_NET_ERRORS = {
    10061: "conexión rechazada",
    10060: "sin respuesta (tiempo agotado)",
    10065: "sin ruta hasta el equipo",
    10054: "el equipo cortó la conexión",
    10051: "sin red hasta el equipo",
    11001: "el nombre o la IP no existen",
}


def short_error(exc: BaseException) -> str:
    """Traduce un fallo de red a una frase corta, sin el volcado de Python."""
    text = str(exc)
    code = None
    for attr in ("winerror", "errno"):
        value = getattr(exc, attr, None)
        if isinstance(value, int) and value:
            code = value
            break
    if code is None:
        for number, _phrase in _NET_ERRORS.items():
            if str(number) in text:
                code = number
                break
    if code is None:
        for cause in getattr(exc, "args", ()):
            number = getattr(cause, "errno", None)
            if isinstance(number, int) and number:
                code = number
                break
    if code in _NET_ERRORS:
        return _NET_ERRORS[code]
    if "refused" in text.lower():
        return "conexión rechazada"
    if isinstance(exc, TimeoutError) or "timed out" in text.lower():
        return "sin respuesta (tiempo agotado)"
    return (text.splitlines()[0] if text else exc.__class__.__name__)[:120]


def probe_gdc(ip: str, port: int = GDC_PORT, timeout: float = 6.0) -> Probe:
    """¿El equipo habla el protocolo GDC? Un comando de estado, nada más."""
    try:
        root = gdc_sms.send_command(ip, "GET_PLAYBACK_STATUS",
                                    port=port, timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - cualquier fallo de red sirve
        return Probe("gdc", False, f"puerto {port}: {short_error(exc)}")
    state = ""
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1] == "status" and node.get("state"):
            state = node.get("state") or ""
    return Probe(
        "gdc", True,
        f"protocolo GDC activo en {port}"
        + (f" · el equipo está {state}" if state else ""),
    )


def probe_dolby(ip: str, port: int = DOLBY_PORT, timeout: float = 8.0) -> Probe:
    """¿El equipo habla SOAP Dolby en el 8080? (solo lectura, sin certificado)."""
    try:
        body = player_certs._post(ip, port, "", timeout=timeout)
    except player_certs.PlayerError as exc:
        message = str(exc)
        if "No se pudo conectar" in message:
            cause = exc.__cause__ or exc
            return Probe("direct", False,
                         f"puerto {port}: {short_error(cause)}")
        # Respondió por HTTP: un código de «esto no es SOAP» (la web del
        # equipo, un 404…) no vale; un error de SOAP (500/Fault) sí.
        code = None
        if "HTTP" in message:
            try:
                code = int(message.rsplit(" ", 1)[-1])
            except ValueError:
                pass
        if code in (403, 404, 405, 415, 301, 302):
            return Probe("direct", False,
                         f"el {port} responde pero no es SOAP Dolby ({message})")
        return Probe("direct", True, f"responde en {port} ({message})")
    if any(token in body for token in ("Envelope", "Fault", "securityManager")):
        return Probe("direct", True, f"SOAP Dolby activo en {port}")
    return Probe("direct", False,
                 f"el {port} responde pero no habla SOAP Dolby")


def probe_ftp(host: str, port: int = 21, user: str = "",
              password_token: str = "", remote_dir: str = "",
              tls: bool = False) -> Probe:
    """¿Se puede entrar en el FTP de destino? (conexión y ruta, sin subir)."""
    if not (host or "").strip():
        return Probe("ftp", False, "no hay servidor FTP configurado en la ficha")
    try:
        detail = delivery.test_ftp_connection(
            host, port, user, password_token, remote_dir, tls
        )
    except Exception as exc:  # noqa: BLE001
        return Probe("ftp", False, f"{host}:{port} → {exc}")
    return Probe("ftp", True, detail)


def probe(ip: str, vendor: str = "", gdc_port: int = GDC_PORT,
          dolby_port: int = DOLBY_PORT, ftp: dict | None = None,
          progress=None) -> list[Probe]:
    """Comprueba qué métodos le sirven a la sala (solo lectura, sin enviar).

    Primero el protocolo de la marca; el de la otra marca solo si el suyo
    falla. Si la marca es desconocida se prueban los dos, para saber qué
    equipo hay al otro lado.

    `ftp` = {"host", "port", "user", "pass", "dir"} de la ficha; si no
    llega, «FTP / TMS» se marca como no comprobado.
    """
    say = progress or (lambda _text: None)
    results: list[Probe] = []
    wanted = recommended_method(vendor)

    def run_gdc() -> Probe:
        say(f"Comprobando el protocolo GDC en {gdc_port}…")
        return probe_gdc(ip, gdc_port)

    def run_dolby() -> Probe:
        say(f"Comprobando el SOAP Dolby en {dolby_port}…")
        return probe_dolby(ip, dolby_port)

    if wanted == "gdc":
        first = run_gdc()
        results.append(first)
        if not first.ok:
            results.append(run_dolby())
    elif wanted == "direct":
        first = run_dolby()
        results.append(first)
        if not first.ok:
            results.append(run_gdc())
    else:
        results.append(run_gdc())
        results.append(run_dolby())

    say("Comprobando el servidor FTP…")
    if ftp:
        results.append(probe_ftp(
            str(ftp.get("host", "")), int(ftp.get("port", 21) or 21),
            str(ftp.get("user", "")), str(ftp.get("pass", "")),
            str(ftp.get("dir", "")), bool(ftp.get("tls", False)),
        ))
    else:
        results.append(Probe("ftp", False, "sin servidor FTP configurado"))

    # Este no depende de nada: siempre está disponible.
    results.append(Probe("ignore", True,
                         "siempre disponible: CineKey solo organiza el KDM"))
    for item in results:
        if item.method in ("gdc", "direct"):
            _relabel(item, vendor)
    _apply_vendor_hint(results, vendor)
    return results


def _relabel(probe: Probe, vendor: str) -> Probe:
    """Nombra la prueba como lo que es para esta sala.

    «directo» es el método de Dolby y «gdc» el de GDC; al operador le importa
    su marca, no el nombre interno. Un GDC no tiene un «directo» aparte.
    """
    if probe.method == "gdc":
        probe.detail = f"protocolo GDC · {probe.detail}"
    elif probe.method == "direct":
        probe.detail = f"protocolo Dolby (SOAP) · {probe.detail}"
    return probe


def _apply_vendor_hint(results: list[Probe], vendor: str) -> None:
    """Añade al detalle qué método es el de la marca y si hay que revisarlo."""
    wanted = recommended_method(vendor)
    by_method = {item.method: item for item in results}
    for item in results:
        if item.method == wanted and item.ok:
            item.detail += f" · es el método de la marca {vendor}"
        elif item.method == wanted and not item.ok:
            item.detail += f" · la marca {vendor} usa este método: revísalo"
    # El equipo contestó por el protocolo de la otra marca: merece la pena
    # decirlo, porque entonces la ficha tiene la marca mal puesta.
    other = {"gdc": "direct", "direct": "gdc"}.get(wanted)
    if other:
        mine = by_method.get(wanted)
        theirs = by_method.get(other)
        if mine is not None and not mine.ok and theirs is not None and theirs.ok:
            theirs.detail += (
                f" · ojo: la ficha dice {vendor}, pero el equipo responde "
                f"al protocolo de {'Dolby' if other == 'direct' else 'GDC'}"
            )


def recommended_method(vendor: str) -> str:
    """Protocolo propio de la marca ("" si no lo sabe).

    GDC habla su protocolo; Dolby/Doremi hablan SOAP. En la ficha los dos son
    «Directo al equipo»: lo que cambia es el protocolo que se prueba aquí.
    """
    low = (vendor or "").lower()
    if "gdc" in low:
        return "gdc"
    if "dolby" in low or "doremi" in low:
        return "direct"
    return ""


def recommend(results: list[Probe], vendor: str = "") -> str:
    """Método de entrega que se deja marcado en la ficha.

    «direct» y «gdc» son el mismo «Directo al equipo» visto desde la ficha, y
    lo que decide el protocolo es la marca de la sala. Así que, si el equipo
    responde por cualquiera de los dos, el método es el directo de la marca
    (para una sala GDC no se marca «otro directo»: es el suyo).
    """
    by_method = {item.method: item for item in results}
    own = recommended_method(vendor)
    # El directo de la sala es el de su marca; el de la otra marca solo vale
    # como «la ficha dice una cosa y el equipo habla otra».
    direct = own if own in ("direct", "gdc") else "direct"
    # El protocolo de la otra marca también vale para «Directo al equipo»:
    # el protocolo lo decide la marca de la sala, no lo que conteste el
    # sondeo (y si contesta el otro, el detalle ya avisa de que no cuadra).
    order = [direct, "gdc" if direct == "direct" else "direct", "ftp", "ignore"]
    for method in order:
        item = by_method.get(method)
        if item is not None and item.ok:
            return "direct" if method == "gdc" else method
    return "ignore"
