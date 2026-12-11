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
"""Conexión IMAP: prueba de conexión y descarga de posibles KDMs.

Heurística de detección (estudiada en kdm-finder): un correo contiene un KDM
si menciona 'kdm' o 'key' (asunto, remitente, cuerpo o nombre del adjunto) y
lleva adjunto .zip o .xml.  Sobre eso añadimos la validación real del XML.
"""

from __future__ import annotations

import email
import email.header
import imaplib
import re
import zipfile
from dataclasses import dataclass, field
from io import BytesIO

from app.core import oauth2
from app.i18n import tr

KEYWORDS = ("kdm", "key")
VALID_EXTENSIONS = (".zip", ".xml")

#: Topes de seguridad al abrir un ZIP (bomba de descompresión o ZIP gigante).
MAX_XML_BYTES = 20 * 1024 * 1024
MAX_ZIP_ENTRIES = 50


@dataclass
class FoundFile:
    filename: str
    payload: bytes
    sender: str = ""
    subject: str = ""
    date: str = ""
    body: str = ""


@dataclass
class FetchResult:
    ok: bool = True
    error: str = ""
    scanned: int = 0
    skipped: int = 0
    files: list[FoundFile] = field(default_factory=list)


def _login(conn: imaplib.IMAP4, username: str, secret: str,
           auth: str) -> None:
    """Entra en el buzón: contraseña normal u OAuth2 (XOAUTH2)."""
    if auth == "xoauth2":
        try:
            conn.authenticate(
                "XOAUTH2",
                lambda _challenge: oauth2.xoauth2_string(
                    username, secret
                ).encode("ascii"),
            )
        except imaplib.IMAP4.error as exc:
            # El token caducó o fue revocado: decirlo y cómo se arregla.
            raise imaplib.IMAP4.error(
                tr("La autorización OAuth2 ya no vale: pulse «Editar» en la "
                   "fuente y «Conectar» otra vez. (Detalle: {v0})").format(v0=exc)
            ) from exc
        return
    conn.login(username, secret)


def connect(host: str, port: int, username: str, password: str, ssl: bool = True,
            timeout: int = 30, auth: str = "password") -> imaplib.IMAP4:
    cls = imaplib.IMAP4_SSL if ssl else imaplib.IMAP4
    conn = cls(host, port=port, timeout=timeout)
    _login(conn, username, password, auth)
    return conn


def test_connection(host: str, port: int, username: str, password: str,
                    ssl: bool = True, folder: str = "INBOX",
                    auth: str = "password") -> str:
    """Prueba de la fuente: devuelve '' si todo va bien o el error."""
    try:
        conn = connect(host, port, username, password, ssl, auth=auth)
    except Exception as exc:  # noqa: BLE001
        return f"Conexión fallida: {exc}"
    try:
        status, _ = conn.select(folder, readonly=True)
        if status.lower() != "ok":
            return f"No se pudo abrir la carpeta '{folder}': {status}"
        return ""
    except Exception as exc:  # noqa: BLE001
        return f"Error al seleccionar '{folder}': {exc}"
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def _decode_subject(raw) -> str:
    if not raw:
        return ""
    try:
        out = []
        for part, enc in email.header.decode_header(raw):
            if isinstance(part, bytes):
                out.append(part.decode(enc or "utf-8", errors="replace"))
            else:
                out.append(part)
        return "".join(out)
    except Exception:
        return str(raw)


def _keyword_hit(text: str | None) -> bool:
    if not text:
        return False
    low = text.lower()
    return any(k in low for k in KEYWORDS)


def _walk_parts(msg) -> list[tuple[str, bytes]]:
    """Devuelve [(nombre_fichero, bytes)] de los adjuntos .zip/.xml."""
    found: list[tuple[str, bytes]] = []
    for part in msg.walk():
        filename = part.get_filename()
        if not filename:
            continue
        try:
            filename = _decode_subject(filename)
        except Exception:
            pass
        if not filename.lower().endswith(VALID_EXTENSIONS):
            continue
        try:
            payload = part.get_payload(decode=True)
        except Exception:
            payload = None
        if payload:
            found.append((filename, payload))
    return found


def _expand_zip(filename: str, payload: bytes) -> list[tuple[str, bytes]]:
    """Abre los ZIP y devuelve los .xml que contienen (si los hay).

    Con topes: un ZIP con más de `MAX_ZIP_ENTRIES` entradas se ignora y cada
    XML se lee con un máximo de `MAX_XML_BYTES` (no se confía en el tamaño
    que declara la cabecera del ZIP).
    """
    try:
        with zipfile.ZipFile(BytesIO(payload)) as zf:
            names = zf.namelist()
            if len(names) > MAX_ZIP_ENTRIES:
                return []
            out = []
            for name in names:
                if name.lower().endswith(".xml") and not name.endswith("/"):
                    with zf.open(name) as handle:
                        data = handle.read(MAX_XML_BYTES + 1)
                    if len(data) > MAX_XML_BYTES:
                        continue
                    out.append((name, data))
            return out
    except Exception:
        return [(filename, payload)]


def _read_body(msg) -> str:
    """Texto del correo: prefiere text/plain y usa text/html como respaldo."""
    plain = ""
    html_text = ""
    for part in msg.walk():
        ctype = part.get_content_type()
        if ctype not in ("text/plain", "text/html"):
            continue
        try:
            payload = part.get_payload(decode=True) or b""
            text = payload.decode(part.get_content_charset() or "utf-8",
                                  errors="replace")
        except Exception:
            text = ""
        if ctype == "text/plain" and text and not plain:
            plain = text
        elif ctype == "text/html" and text and not html_text:
            html_text = text
        if plain:
            break
    return plain or html_text


def _extract_xml_from_text(text: str) -> bytes | None:
    """Si el cuerpo trae el KDM pegado (con o sin escapado HTML), lo devuelve."""
    import html as html_mod

    if not text or "<" not in text:
        return None

    t = html_mod.unescape(text)
    low = t.lower()
    start = -1
    root = ""

    for tag in ("keydeliverymessage", "kdm"):
        i = low.find("<" + tag)
        if i != -1:
            start, root = i, tag
            break

    if start < 0:
        i = low.find("<?xml")
        if i == -1:
            return None
        match = re.search(r"<([A-Za-z][\w:.-]*)", t[i:])
        if not match:
            return None
        start = i
        root = match.group(1).lower()

    end = low.rfind("</" + root)
    if end != -1:
        end = low.find(">", end)
    if end == -1:
        end = t.rfind(">")
    if end == -1:
        return None

    chunk = t[start:end + 1].strip()
    if not chunk:
        return None
    from app.core.kdm_parser import looks_like_kdm

    data = chunk.encode("utf-8", errors="replace")
    return data if looks_like_kdm(data) else None


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _since_date(days: int) -> str:
    """Fecha IMAP 'SINCE' en formato 01-Jan-2026 (siempre en inglés)."""
    from datetime import datetime, timedelta

    date = datetime.now() - timedelta(days=max(days, 0))
    return f"{date.day:02d}-{_MONTHS[date.month - 1]}-{date.year}"


def fetch_latest(host: str, port: int, username: str, password: str,
                 ssl: bool = True, folder: str = "INBOX", scan_latest: int = 50,
                 since_days: int = 0, progress=None,
                 auth: str = "password") -> FetchResult:
    """`progress(texto)` es opcional: sirve para mostrar avance en la UI.

    `since_days` limita la búsqueda a los últimos N días (el servidor solo
    devuelve esos correos, mucho más rápido que recorrer todo el buzón).
    `scan_latest` es además un tope de seguridad sobre ese conjunto.
    `auth="xoauth2"` usa `password` como token de acceso OAuth2.
    """

    def report(text: str) -> None:
        if progress:
            try:
                progress(text)
            except Exception:
                pass

    result = FetchResult()
    try:
        conn = connect(host, port, username, password, ssl, auth=auth)
    except Exception as exc:  # noqa: BLE001
        return FetchResult(ok=False, error=f"Conexión fallida: {exc}")

    try:
        status, data = conn.select(folder, readonly=True)
        if status.lower() != "ok":
            return FetchResult(ok=False, error=f"No se pudo abrir '{folder}': {status}")

        ids = b""
        if since_days > 0:
            since = _since_date(since_days)
            status, raw = conn.search(None, "SINCE", since)
            if status.lower() == "ok":
                ids = raw[0] or b""
                report(f"Correos desde {since} en «{folder}»…")
            # Si el servidor no soporta SINCE, se continúa con ALL más abajo
        if not ids:
            status, raw = conn.search(None, "ALL")
            if status.lower() != "ok":
                return FetchResult(ok=False, error=f"Error al buscar correos: {status}")
            ids = raw[0] or b""

        all_ids = ids.split()
        result.scanned = min(len(all_ids), max(scan_latest, 0))
        recent = all_ids[-scan_latest:][::-1] if scan_latest else []
        report(f"Leyendo {len(recent)} correos de «{folder}»…")

        for pos, num in enumerate(recent, start=1):
            if pos % 10 == 0:
                report(f"Leyendo correo {pos}/{len(recent)}…")
            status, msg_data = conn.fetch(num, "(BODY.PEEK[])")
            if status.lower() != "ok" or not msg_data or not msg_data[0]:
                result.skipped += 1
                continue
            msg = email.message_from_bytes(msg_data[0][1])
            subject = _decode_subject(msg.get("Subject"))
            sender = str(msg.get("From") or "")
            date = str(msg.get("Date") or "")

            body_text = _read_body(msg)
            attachments = _walk_parts(msg)

            hinted = any(
                _keyword_hit(text)
                for text in (subject, sender, body_text)
            ) or any(_keyword_hit(name) for name, _ in attachments)

            inline_xml = _extract_xml_from_text(body_text)
            if inline_xml:
                # El KDM viene pegado en el cuerpo del correo (sin adjunto)
                result.files.append(
                    FoundFile(
                        filename="kdm_en_cuerpo.xml",
                        payload=inline_xml,
                        sender=sender,
                        subject=subject,
                        date=date,
                        body=body_text[:3000],
                    )
                )
                continue

            if not attachments or not hinted:
                continue

            for name, payload in attachments:
                for xml_name, xml_payload in _expand_zip(name, payload):
                    result.files.append(
                        FoundFile(
                            filename=xml_name,
                            payload=xml_payload,
                            sender=sender,
                            subject=subject,
                            date=date,
                            body=body_text[:3000],
                        )
                    )
    except Exception as exc:  # noqa: BLE001
        return FetchResult(ok=False, error=f"Error durante la descarga: {exc}",
                           scanned=result.scanned, skipped=result.skipped,
                           files=result.files)
    finally:
        try:
            conn.logout()
        except Exception:
            pass

    return result
