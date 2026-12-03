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
"""Descarga de certificados de sala desde el portal público de Dolby.

Fuente: https://www.dolbycustomer.com/cinema/Certificates (no requiere login).

El formulario hace un POST a:
    https://www.dolbycustomer.com/cinema/Certificates/GetFilesAjax?Length=12
    cuerpo: serialNumbersString=SN1,SN2,...
y devuelve un HTML con los enlaces a los ficheros (que a su vez apuntan al
servidor FTP anónimo ftp.cinema.dolby.com).

También existe el FTP directo (anónimo, TLS recomendado) con los certificados
organizados por número de serie; lo usamos como respaldo si el POST falla.
"""

from __future__ import annotations

import html as html_mod
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request

AJAX_URL = "https://www.dolbycustomer.com/cinema/Certificates/GetFilesAjax?Length=12"
PAGE_URL = "https://www.dolbycustomer.com/cinema/Certificates"
FTP_HOST = "ftp.cinema.dolby.com"
USER_AGENT = "KDM-Manager/1.0 (cinema certificate downloader)"

_HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.I)
_CERT_EXT = (".pem", ".crt", ".cer", ".der")

# Sesión compartida (cookies) entre el POST de búsqueda y la descarga
_OPENER = None


def ssl_context() -> ssl.SSLContext:
    """Contexto SSL con las CA de `certifi` si están disponibles.

    En varios PCs (p. ej. Python 3.14 en Windows) el almacén por defecto no
    resuelve la cadena de dolbycustomer.com y la descarga falla con
    CERTIFICATE_VERIFY_FAILED; con `certifi` sí funciona.
    """
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:  # noqa: BLE001 - sin certifi: usamos el del sistema
        return ssl.create_default_context()


def _get_opener():
    global _OPENER
    if _OPENER is None:
        import http.cookiejar

        _OPENER = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ssl_context()),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )
    return _OPENER


class DolbyCertError(Exception):
    pass


def _post_serials(serials: list[str]) -> str:
    """POST al formulario del portal y devuelve el HTML de resultados."""
    payload = urllib.parse.urlencode(
        {"serialNumbersString": ", ".join(serials)}
    ).encode("ascii")
    request = urllib.request.Request(
        AJAX_URL,
        data=payload,
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": PAGE_URL,
        },
        method="POST",
    )
    with _get_opener().open(request, timeout=45) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def list_files(serial: str) -> list[str]:
    """Devuelve las URLs de los ficheros que Dolby ofrece para esa serie."""
    serial = (serial or "").strip()
    if not serial:
        raise DolbyCertError("La sala no tiene número de serie")

    try:
        html = _post_serials([serial])
    except urllib.error.HTTPError as exc:
        raise DolbyCertError(f"Dolby respondió HTTP {exc.code}") from exc
    except Exception as exc:  # noqa: BLE001
        raise DolbyCertError(f"No se pudo contactar con dolbycustomer.com: {exc}") from exc

    links = []
    for href in _HREF.findall(html):
        href = html_mod.unescape(href.strip())
        if not href or href.lower().startswith(("javascript:", "mailto:")):
            continue
        low = href.lower()
        if any(ext in low for ext in _CERT_EXT) or "zip" in low:
            # Los enlaces pueden ser relativos (/cinema/Certificates/Download?…)
            links.append(urllib.parse.urljoin(PAGE_URL, href))

    if links:
        return links

    # Sin enlaces: puede que la serie no exista o haya cambiado el portal
    plain = re.sub(r"<[^>]+>", " ", html)
    plain = re.sub(r"\s+", " ", plain).strip()
    if "no files" in plain.lower() or "not found" in plain.lower():
        raise DolbyCertError(f"Dolby no tiene certificados para la serie {serial}")
    if not plain:
        raise DolbyCertError("Dolby devolvió una respuesta vacía")
    raise DolbyCertError(
        f"Respuesta inesperada de Dolby (sin enlaces): {plain[:160]}"
    )


def _download(url: str) -> tuple[bytes, str]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Referer": PAGE_URL},
    )
    with _get_opener().open(request, timeout=60) as response:
        data = response.read()
    name = url.split("?")[0].rstrip("/").split("/")[-1] or "cert.pem"
    if name.lower() in ("download", "file"):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        name = (query.get("file") or ["cert.pem"])[0]
    return data, urllib.parse.unquote(name)


def get_certificate(serial: str) -> tuple[bytes, str]:
    """Descarga el certificado de la serie indicada.

    Devuelve (bytes_del_certificado, nombre_fichero). Prefiere el certificado
    individual (.pem/.crt) y evita las cadenas de certificados (cert_chain…).
    """
    links = list_files(serial)

    def rank(url: str) -> int:
        low = url.lower()
        if "chain" in low:
            return 3
        if low.endswith(".zip"):
            return 2
        if low.endswith(".der"):
            return 1
        if ".pem" in low or ".crt" in low or ".cer" in low:
            return 0
        return 4

    for url in sorted(links, key=rank):
        data, name = _download(url)
        if name.lower().endswith(".zip"):
            data, name = _from_zip(data) or (data, name)
        return data, name

    raise DolbyCertError("Dolby devolvió enlaces pero ninguno descargable")


def _from_zip(data: bytes) -> tuple[bytes, str] | None:
    """Abre un ZIP de certificados y devuelve el de la sala (no la cadena)."""
    import io
    import zipfile

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = [
                n for n in zf.namelist()
                if n.lower().endswith(_CERT_EXT) and "chain" not in n.lower()
                and not n.endswith("/")
            ]
            if not names:
                return None
            name = sorted(names, key=lambda n: ("chain" in n.lower(), n))[0]
            return zf.read(name), name.split("/")[-1]
    except Exception:  # noqa: BLE001
        return None
