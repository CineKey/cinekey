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
"""Acceso OAuth2 al correo (Gmail y Microsoft 365) con flujo PKCE.

Google y Microsoft ya no dejan entrar con la contraseña de la cuenta en
servicios grandes (Gmail pide contraseña de aplicación o OAuth2; Microsoft
365 ha retirado la autenticación básica). Este módulo implementa el flujo
**código de autorización + PKCE con redirección de bucle local**, sin
servidor intermedio y sin dependencias fuera de la biblioteca estándar:

  1. `authorize()` abre el navegador con el pedido de permisos.
  2. El navegador vuelve a ``http://localhost:<puerto>/`` (este PC).
  3. El código se canjea por un token de acceso + de refresco (PKCE).

Cada cine crea su **propio Client ID** (Google Cloud / Azure) con la guía
paso a paso de `app.ui.oauth_guide`. Los tokens se guardan cifrados con
DPAPI, igual que las contraseñas (`app.config.encrypt`).

Deliberadamente NO hay client secret: es una aplicación de escritorio
pública, la protección es PKCE + que solo este PC recibe la redirección.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

from app.config import decrypt, encrypt
from app.i18n import tr

#: Margen para renovar el access token antes de que caduque (segundos).
_REFRESH_MARGIN = 120
#: Cuánto se espera a que el usuario acepte en el navegador.
DEFAULT_TIMEOUT = 300


class OAuthError(Exception):
    """Fallo de autorización con mensaje listo para el operador."""


@dataclass(frozen=True)
class Provider:
    key: str
    label: str
    auth_url: str
    token_url: str
    scopes: tuple[str, ...]
    imap_host: str
    imap_port: int = 993
    #: Parámetros extra del pedido de autorización (p. ej. los de Google).
    extra: dict[str, str] = field(default_factory=dict)


PROVIDERS: dict[str, Provider] = {
    "google": Provider(
        key="google",
        label="Google (Gmail)",
        auth_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",
        # Este alcance es el que da acceso IMAP completo a Gmail.
        scopes=("https://mail.google.com/", "openid", "email"),
        imap_host="imap.gmail.com",
        extra={
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
        },
    ),
    "microsoft": Provider(
        key="microsoft",
        label="Microsoft (Outlook / Microsoft 365)",
        auth_url="https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        token_url="https://login.microsoftonline.com/common/oauth2/v2.0/token",
        scopes=(
            "https://outlook.office365.com/IMAP.AccessAsUser.All",
            "offline_access",
            "openid",
            "email",
        ),
        imap_host="outlook.office365.com",
    ),
}


def provider(key: str) -> Provider:
    """El proveedor indicado (o uno desconocido → error claro)."""
    prov = PROVIDERS.get(str(key or "").strip().lower())
    if prov is None:
        raise OAuthError(tr("Servicio de correo desconocido: {v0}").format(v0=key))
    return prov


# -- PKCE -------------------------------------------------------------------
def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def pkce_pair() -> tuple[str, str]:
    """(verifier, challenge) para PKCE con método S256."""
    verifier = secrets.token_urlsafe(48).rstrip("=")  # 43..128 sin «=»
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


def build_auth_url(prov: Provider, client_id: str, redirect_uri: str,
                   state: str, challenge: str) -> str:
    params: dict[str, str] = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": " ".join(prov.scopes),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    params.update(prov.extra)
    sep = "&" if "?" in prov.auth_url else "?"
    return f"{prov.auth_url}{sep}{urllib.parse.urlencode(params)}"


# -- HTTP -------------------------------------------------------------------
def _friendly(error: str, description: str) -> str:
    """Mensaje en español para los errores habituales de los dos portales."""
    error = str(error or "").strip()
    table = {
        "invalid_client": tr(
            "El Client ID no es correcto o la aplicación no es de tipo "
            "«escritorio». Revise la guía paso a paso."
        ),
        "unauthorized_client": tr(
            "Ese Client ID no puede usar este flujo: compruebe el tipo de "
            "aplicación en la guía."
        ),
        "invalid_grant": tr(
            "La autorización caducó o fue revocada. Pulse «Conectar» otra vez."
        ),
        "redirect_uri_mismatch": tr(
            "La URI de redirección no coincide: en Azure debe estar "
            "registrada como «http://localhost» y en Google el cliente debe "
            "ser de tipo «Aplicación de escritorio»."
        ),
        "access_denied": tr(
            "Se denegó el acceso. Vuelva a pulsar «Conectar» y acepte los "
            "permisos."
        ),
        "invalid_scope": tr(
            "El alcance (scope) pedido no está permitido para esta aplicación."
        ),
        "unsupported_response_type": tr(
            "Configuración no admitida: el Client ID no admite código con "
            "PKCE."
        ),
        "invalid_request": tr(
            "El pedido de autorización no estaba completo. Inténtelo de nuevo."
        ),
        "server_error": tr(
            "El servidor de autorización devolvió un error. Espere unos "
            "segundos e inténtelo de nuevo."
        ),
        "temporarily_unavailable": tr(
            "El servidor de autorización no responde ahora. Espere unos "
            "segundos e inténtelo de nuevo."
        ),
    }
    if error in table:
        return table[error]
    if description:
        return f"{error}: {description}" if error else str(description)
    return tr("Error de autorización: {v0}").format(v0=error or "?")


def _post_form(url: str, data: dict[str, str], prov_key: str = "",
               timeout: int = 30) -> dict[str, Any]:
    """POST x-www-form-urlencoded → dict JSON. Los fallos, en español."""
    body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(
        url, data=body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "User-Agent": "CineKey/0.3",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        payload = ""
        try:
            payload = exc.read().decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001 - sin cuerpo legible
            pass
        try:
            info = json.loads(payload) if payload else {}
        except Exception:  # noqa: BLE001 - respuesta no JSON
            info = {}
        error = str(info.get("error") or "")
        desc = str(info.get("error_description") or "")
        if not error and payload:
            desc = payload[:200]
        if exc.code == 400 and not error:
            error = "invalid_request"
        raise OAuthError(_friendly(error, desc)) from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", None) or exc
        raise OAuthError(
            tr("Sin conexión con el servidor de autorización de {v0}: {v1}").format(
                v0=prov_key or "OAuth2", v1=reason
            )
        ) from exc
    except TimeoutError as exc:
        raise OAuthError(
            tr("El servidor de autorización no respondió a tiempo. "
               "Compruebe la conexión e inténtelo de nuevo.")
        ) from exc
    try:
        parsed = json.loads(payload) if payload else {}
    except Exception as exc:  # noqa: BLE001
        raise OAuthError(
            tr("Respuesta inesperada del servidor de autorización.")
        ) from exc
    if not isinstance(parsed, dict):
        raise OAuthError(tr("Respuesta inesperada del servidor de autorización."))
    if parsed.get("error"):
        raise OAuthError(_friendly(str(parsed["error"]),
                                   str(parsed.get("error_description") or "")))
    return parsed


# -- flujo de autorización (PKCE + bucle local) -----------------------------
class _LoopHandler(BaseHTTPRequestHandler):
    """Recibe la redirección del navegador y entrega el código."""

    def do_GET(self) -> None:  # noqa: N802 - nombre fijo de http.server
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path not in ("", "/"):
            self.send_error(404)
            return
        qs = urllib.parse.parse_qs(parsed.query)
        state = self.server.state  # type: ignore[attr-defined]
        state["result"] = {k: v[0] for k, v in qs.items() if v}
        state["event"].set()
        html = (
            "<!doctype html><html lang='es'><head><meta charset='utf-8'>"
            "<title>CineKey</title></head>"
            "<body style='font-family:Segoe UI,sans-serif;text-align:center;"
            "padding-top:70px;background:#f6f8fa;color:#1f2328'>"
            "<h2 style='margin-bottom:8px'>CineKey ya tiene acceso a este correo.</h2>"
            "<p style='color:#57606a'>Puede cerrar esta ventana y volver a la "
            "aplicación.</p></body></html>"
        )
        data = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass

    def log_message(self, *_args: Any) -> None:  # silencioso
        return


class _LoopServer(HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _start_servers(state: dict[str, Any]) -> tuple[list[_LoopServer], int]:
    """Escucha en 127.0.0.1 (y en ::1 si existe) en un puerto libre.

    Se usan dos puertos iguales en las dos familias porque el navegador puede
    resolver «localhost» a IPv6; si IPv6 no está disponible se sigue con solo
    127.0.0.1.
    """
    servers: list[_LoopServer] = []
    first = _LoopServer(("127.0.0.1", 0), _LoopHandler)
    first.state = state  # type: ignore[attr-defined]
    servers.append(first)
    port = first.server_port
    try:
        second = _LoopServer(("::1", port), _LoopHandler)
        second.state = state  # type: ignore[attr-defined]
        servers.append(second)
    except OSError:
        pass
    for srv in servers:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    return servers, port


def _stop_servers(servers: list[_LoopServer]) -> None:
    for srv in servers:
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:  # noqa: BLE001 - cierre best effort
            pass


def authorize(provider_key: str, client_id: str, progress: Callable[[str], None] | None = None,
              timeout: int = DEFAULT_TIMEOUT,
              open_url: Callable[[str], bool] | None = None) -> dict[str, Any]:
    """Pide permiso en el navegador y devuelve los tokens (con refresco).

    `progress(texto)` recibe mensajes para la interfaz; `open_url(url)` abre
    el navegador (en los tests se inyecta otro).
    """
    prov = provider(provider_key)
    client_id = str(client_id or "").strip()
    if not client_id:
        raise OAuthError(
            tr("Falta el Client ID: pegue el que le dio Google o Microsoft "
               "(está en la guía paso a paso).")
        )

    def report(text: str) -> None:
        if progress:
            try:
                progress(text)
            except Exception:  # noqa: BLE001 - el progreso no rompe nada
                pass

    verifier, challenge = pkce_pair()
    state_token = secrets.token_urlsafe(16)
    state: dict[str, Any] = {"event": threading.Event(), "result": None}
    servers, port = _start_servers(state)
    redirect_uri = f"http://localhost:{port}/"
    url = build_auth_url(prov, client_id, redirect_uri, state_token, challenge)
    try:
        report(tr("Abriendo el navegador para autorizar «{v0}»…").format(
            v0=prov.label))
        opener = open_url or webbrowser.open
        try:
            opener(url)
        except Exception as exc:  # noqa: BLE001 - sin navegador
            raise OAuthError(
                tr("No se pudo abrir el navegador: {v0}").format(v0=exc)
            ) from exc
        report(tr("Espere a aceptar los permisos en el navegador "
                  "(hasta {v0} min)…").format(v0=timeout // 60))
        if not state["event"].wait(timeout):
            raise OAuthError(
                tr("Se agotó el tiempo de espera ({v0} min). Vuelva a pulsar "
                   "«Conectar».").format(v0=timeout // 60)
            )
    finally:
        _stop_servers(servers)

    result = state["result"] or {}
    if result.get("error"):
        raise OAuthError(_friendly(result["error"],
                                   result.get("error_description") or ""))
    if result.get("state") != state_token:
        raise OAuthError(
            tr("El navegador devolvió una respuesta no reconocida. "
               "Vuelva a intentarlo.")
        )
    code = str(result.get("code") or "")
    if not code:
        raise OAuthError(
            tr("El navegador no devolvió el código de autorización. "
               "Vuelva a intentarlo.")
        )

    report(tr("Canjeando el código por un token…"))
    return _exchange_code(prov, client_id, code, verifier, redirect_uri)


def _exchange_code(prov: Provider, client_id: str, code: str,
                   verifier: str, redirect_uri: str) -> dict[str, Any]:
    info = _post_form(
        prov.token_url,
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "code_verifier": verifier,
        },
        prov.label,
    )
    return _normalize(info, prov.key, client_id)


def _refresh(provider_key: str, client_id: str,
             refresh_token: str) -> dict[str, Any]:
    prov = provider(provider_key)
    info = _post_form(
        prov.token_url,
        {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": client_id,
        },
        prov.label,
    )
    # Google a veces no repite el refresh_token en la renovación.
    if not info.get("refresh_token"):
        info["refresh_token"] = refresh_token
    return _normalize(info, prov.key, client_id)


def _email_from_id_token(token: str) -> str:
    """Correo declarado en el `id_token` (sin verificar la firma: la
    respuesta viene por TLS desde el propio proveedor y solo se usa para
    rellenar el campo de usuario)."""
    if not token:
        return ""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload))
        if isinstance(data, dict):
            return str(data.get("email") or data.get("preferred_username") or "")
    except Exception:  # noqa: BLE001 - token sin correo o malformado
        return ""
    return ""


def _normalize(info: dict[str, Any], provider_key: str,
               client_id: str) -> dict[str, Any]:
    access = str(info.get("access_token") or "")
    if not access:
        raise OAuthError(tr("El servidor de autorización no devolvió "
                            "ningún token de acceso."))
    try:
        expires_in = int(info.get("expires_in") or 3600)
    except (TypeError, ValueError):
        expires_in = 3600
    out: dict[str, Any] = {
        "access_token": access,
        "refresh_token": str(info.get("refresh_token") or ""),
        "expires_at": time.time() + expires_in,
        "obtained_at": time.time(),
        "scope": str(info.get("scope") or ""),
        "provider": provider_key,
        "client_id": client_id,
    }
    # La renovación no trae id_token: no se borra el correo ya conocido.
    email = _email_from_id_token(str(info.get("id_token") or ""))
    if email:
        out["email"] = email
    return out


# -- almacenamiento de tokens (cifrado con DPAPI, como las contraseñas) -----
def _field(row: Any, key: str, default: str = "") -> str:
    try:
        value = row[key]
    except (IndexError, KeyError):
        return default
    return default if value is None else str(value)


def load_tokens(row: Any) -> dict[str, Any]:
    """Tokens de la fila de la fuente (vacío si no hay)."""
    raw = decrypt(_field(row, "oauth_tokens"))
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except Exception:  # noqa: BLE001 - blob corrupto
        return {}
    return data if isinstance(data, dict) else {}


def dump_tokens(tokens: dict[str, Any]) -> str:
    """Tokens listos para guardar en la columna `oauth_tokens` (cifrados)."""
    if not tokens:
        return ""
    return encrypt(json.dumps(tokens, ensure_ascii=False))


def save_tokens(db: Any, source_id: int, tokens: dict[str, Any]) -> None:
    db.execute("UPDATE sources SET oauth_tokens = ? WHERE id = ?",
               (dump_tokens(tokens), source_id))


def is_connected(row: Any) -> bool:
    tokens = load_tokens(row)
    return bool(tokens.get("access_token") or tokens.get("refresh_token"))


def get_access_token(db: Any, row: Any) -> str:
    """Access token vigente para esa fuente; renueva el caducado.

    Los mensajes son accionables: si hay que volver a autorizar, lo dice.
    """
    tokens = load_tokens(row)
    if not tokens:
        raise OAuthError(
            tr("Esta fuente no está conectada por OAuth2: pulse «Editar» y "
               "después «Conectar».")
        )
    try:
        expires_at = float(tokens.get("expires_at") or 0)
    except (TypeError, ValueError):
        expires_at = 0.0
    if expires_at > time.time() + _REFRESH_MARGIN and tokens.get("access_token"):
        return str(tokens["access_token"])

    refresh_token = str(tokens.get("refresh_token") or "")
    client_id = _field(row, "oauth_client_id").strip()
    provider_key = _field(row, "oauth_provider")
    if not refresh_token:
        raise OAuthError(
            tr("La autorización no tiene token de refresco: vuelva a "
               "«Conectar» en la fuente.")
        )
    if not client_id:
        raise OAuthError(
            tr("Falta el Client ID de la fuente: edítela y pegue el de la "
               "guía.")
        )
    try:
        fresh = _refresh(provider_key, client_id, refresh_token)
    except OAuthError as exc:
        prov = PROVIDERS.get(str(provider_key or "").strip().lower())
        label = prov.label if prov is not None else str(provider_key or "OAuth2")
        raise OAuthError(
            tr("No se pudo renovar la autorización de {v0}: {v1}").format(
                v0=label, v1=exc
            )
        ) from exc
    tokens.update(fresh)
    save_tokens(db, int(row["id"]), tokens)
    return str(tokens["access_token"])


def xoauth2_string(username: str, access_token: str) -> str:
    """Respuesta XOAUTH2 que imaplib codifica en base64."""
    return f"user={username}\x01auth=Bearer {access_token}\x01\x01"
