"""OAuth2 (PKCE + bucle local) para Gmail y Microsoft 365.

Nada de esto se puede probar contra Google/Azure sin cuenta y sin Client ID
reales, así que la suite cubre lo que sí depende de nosotros:

  * PKCE (verifier/challenge) y las URLs de autorización de los dos.
  * El intercambio de código y la renovación del token (HTTP simulado).
  * El bucle local: que `authorize()` devuelva el token cuando el navegador
    vuelve con el código y el `state` correctos, y que falle con mensaje
    claro si vuelven mal.
  * Que los tokens se guarden cifrados en la BD y se renueven solos.
  * Que la fuente use XOAUTH2 (y no la contraseña) al entrar en el buzón.
  * El diálogo de fuente: contraseña ↔ OAuth2 y la guía paso a paso.
"""

from __future__ import annotations

import base64
import json
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from app.core import imap_client, oauth2
from app.config import encrypt


def check(problems: list[str], name: str, got, want) -> None:
    ok = got == want
    print(f"  {'ok ' if ok else 'FALLO'} {name}: {got!r}")
    if not ok:
        problems.append(f"{name}: {got!r} (esperado {want!r})")


def check_contains(problems: list[str], name: str, text: str, needle: str) -> None:
    ok = needle in text
    print(f"  {'ok ' if ok else 'FALLO'} {name}")
    if not ok:
        problems.append(f"{name}: {needle!r} no está en {text!r}")


def _id_token(email: str) -> str:
    payload = base64.urlsafe_b64encode(
        json.dumps({"email": email}).encode()
    ).decode().rstrip("=")
    return f"eyJhbGciOiJIUzI1NiJ9.{payload}.firma"


def _post_ok(info: dict):
    def fake(url, data, prov_key="", timeout=30):
        fake.calls.append((url, dict(data)))
        return dict(info)
    fake.calls = []
    return fake


def test_pkce(problems: list[str]) -> None:
    print("PKCE:")
    v1, c1 = oauth2.pkce_pair()
    v2, c2 = oauth2.pkce_pair()
    check(problems, "verifier largo (43..128)",
          43 <= len(v1) <= 128, True)
    check(problems, "verificador sin relleno base64",
          "=" not in v1, True)
    expect = base64.urlsafe_b64encode(
        __import__("hashlib").sha256(v1.encode()).digest()
    ).decode().rstrip("=")
    check(problems, "challenge = S256(verifier)", c1, expect)
    check(problems, "distinto en cada llamada", v1 != v2, True)


def test_urls(problems: list[str]) -> None:
    print("URLs de autorización:")
    g = oauth2.PROVIDERS["google"]
    url = oauth2.build_auth_url(
        g, "cid-123.apps.googleusercontent.com",
        "http://localhost:51234/", "ESTADO", "RETO")
    check_contains(problems, "google: client_id", url, "client_id=cid-123")
    check_contains(problems, "google: redirect local",
                   url, "redirect_uri=http%3A%2F%2Flocalhost%3A51234%2F")
    check_contains(problems, "google: state", url, "state=ESTADO")
    check_contains(problems, "google: PKCE S256",
                   url, "code_challenge_method=S256")
    check_contains(problems, "google: offline (refresh token)",
                   url, "access_type=offline")
    check_contains(problems, "google: scope de Gmail",
                   url, "https%3A%2F%2Fmail.google.com%2F")

    m = oauth2.PROVIDERS["microsoft"]
    url = oauth2.build_auth_url(m, "guid-1", "http://localhost:9/", "s", "r")
    check_contains(problems, "microsoft: IMAP",
                   url, "outlook.office365.com%2FIMAP.AccessAsUser.All")
    check_contains(problems, "microsoft: offline_access",
                   url, "offline_access")
    check_contains(problems, "microsoft: endpoint common",
                   url, "login.microsoftonline.com/common/oauth2/v2.0/authorize")


def test_xoauth2(problems: list[str]) -> None:
    print("respuesta XOAUTH2:")
    raw = oauth2.xoauth2_string("cine@ejemplo.com", "TOKEN")
    check(problems, "formato user/auth",
          raw, "user=cine@ejemplo.com\x01auth=Bearer TOKEN\x01\x01")
    check(problems, "imaplib la mandaría en base64",
          base64.b64decode(
              base64.b64encode(raw.encode("ascii"))
          ).decode("ascii"), raw)


def test_normalize(problems: list[str]) -> None:
    print("respuesta del token:")
    info = {
        "access_token": "AT", "refresh_token": "RT", "expires_in": 1800,
        "id_token": _id_token("proyeccion@micine.com"),
    }
    tokens = oauth2._normalize(info, "google", "cid")
    check(problems, "access token", tokens["access_token"], "AT")
    check(problems, "caduca en 30 min",
          tokens["expires_at"] > time.time() + 1700, True)
    check(problems, "correo del id_token",
          tokens.get("email"), "proyeccion@micine.com")
    # La renovación no trae id_token: no debe borrar el correo conocido.
    fresh = oauth2._normalize({"access_token": "AT2", "refresh_token": "RT"},
                              "google", "cid")
    check(problems, "renovación sin correo no lo borra",
          "email" not in fresh, True)
    try:
        oauth2._normalize({}, "google", "cid")
        check(problems, "sin access token → error", "no lanzó", True)
    except oauth2.OAuthError as exc:
        check(problems, "sin access token → error", "OAuthError", "OAuthError")
        check_contains(problems, "mensaje en español", str(exc), "token de acceso")


def test_error_messages(problems: list[str]) -> None:
    print("errores entendibles:")
    check_contains(problems, "invalid_client",
                   oauth2._friendly("invalid_client", ""), "Client ID")
    check_contains(problems, "invalid_grant",
                   oauth2._friendly("invalid_grant", ""), "Conectar")
    check_contains(problems, "redirect_uri_mismatch",
                   oauth2._friendly("redirect_uri_mismatch", ""),
                   "http://localhost")
    check_contains(problems, "access_denied",
                   oauth2._friendly("access_denied", ""), "denegó")
    check_contains(problems, "desconocido con detalle",
                   oauth2._friendly("algo_raro", "detalle largo"),
                   "detalle largo")


def test_http_errors(problems: list[str]) -> None:
    print("HTTP simulado (sin red):")
    original = urllib.request.urlopen

    def fake_http_error(url, data=None, timeout=30, **_kw):
        body = json.dumps({"error": "invalid_client",
                           "error_description": "bad client"}).encode()
        raise urllib.error.HTTPError(
            url, 400, "Bad Request", {}, __import__("io").BytesIO(body))

    urllib.request.urlopen = fake_http_error
    try:
        oauth2._post_form("https://example.test/token", {"a": "b"}, "Google")
        check(problems, "HTTP 400 → OAuthError", "no lanzó", True)
    except oauth2.OAuthError as exc:
        check_contains(problems, "mensaje español con el fallo",
                       str(exc), "Client ID")
    finally:
        urllib.request.urlopen = original


def test_authorize_loopback(problems: list[str]) -> None:
    print("flujo completo con bucle local (navegador simulado):")
    captured: dict[str, str] = {}
    fake_post = _post_ok({
        "access_token": "AT-LB", "refresh_token": "RT-LB",
        "expires_in": 3600, "id_token": _id_token("sala1@micine.com"),
    })
    original_post = oauth2._post_form

    def open_url(url: str) -> bool:
        captured["url"] = url
        parsed = urllib.parse.urlparse(url)
        qs = urllib.parse.parse_qs(parsed.query)
        port = int(urllib.parse.urlparse(qs["redirect_uri"][0]).port)
        state = qs["state"][0]

        def hit() -> None:
            time.sleep(0.3)
            urllib.request.urlopen(
                f"http://127.0.0.1:{port}/?code=CODIGO-1&state={state}",
                timeout=10,
            ).read()

        threading.Thread(target=hit, daemon=True).start()
        return True

    oauth2._post_form = fake_post
    try:
        tokens = oauth2.authorize(
            "google", "cid-bucle", timeout=30, open_url=open_url,
            progress=lambda _t: None,
        )
        check(problems, "devolvió access token", tokens.get("access_token"),
              "AT-LB")
        check(problems, "devolvió refresh token", tokens.get("refresh_token"),
              "RT-LB")
        check(problems, "correo rellenable", tokens.get("email"),
              "sala1@micine.com")
        check(problems, "se canjeó el código",
              fake_post.calls[0][1].get("code"), "CODIGO-1")
        check(problems, "con PKCE", fake_post.calls[0][1].get("code_verifier")
              is not None, True)
        check(problems, "y con el mismo redirect",
              fake_post.calls[0][1].get("redirect_uri"),
              urllib.parse.parse_qs(
                  urllib.parse.urlparse(captured["url"]).query
              )["redirect_uri"][0])
    finally:
        oauth2._post_form = original_post

    # state equivocado → mensaje claro
    def bad_state_open(url: str) -> bool:
        parsed = urllib.parse.urlparse(url)
        qs = urllib.parse.parse_qs(parsed.query)
        port = int(urllib.parse.urlparse(qs["redirect_uri"][0]).port)

        def hit() -> None:
            time.sleep(0.3)
            urllib.request.urlopen(
                f"http://127.0.0.1:{port}/?code=X&state=OTRO", timeout=10
            ).read()

        threading.Thread(target=hit, daemon=True).start()
        return True

    try:
        oauth2.authorize("google", "cid", timeout=30,
                         open_url=bad_state_open)
        check(problems, "state distinto → error", "no lanzó", True)
    except oauth2.OAuthError as exc:
        check_contains(problems, "state distinto → mensaje",
                       str(exc), "no reconocida")

    # el usuario deniega el permiso en el navegador
    def denied_open(url: str) -> bool:
        parsed = urllib.parse.urlparse(url)
        qs = urllib.parse.parse_qs(parsed.query)
        port = int(urllib.parse.urlparse(qs["redirect_uri"][0]).port)
        state = qs["state"][0]

        def hit() -> None:
            time.sleep(0.3)
            urllib.request.urlopen(
                f"http://127.0.0.1:{port}/?error=access_denied&state={state}",
                timeout=10,
            ).read()

        threading.Thread(target=hit, daemon=True).start()
        return True

    try:
        oauth2.authorize("microsoft", "guid", timeout=30,
                         open_url=denied_open)
        check(problems, "access_denied → error", "no lanzó", True)
    except oauth2.OAuthError as exc:
        check_contains(problems, "access_denied → mensaje",
                       str(exc), "denegó")


def test_token_storage(problems: list[str]) -> None:
    print("tokens en la base (cifrados):")
    from app.db import Database

    tmp = Path(tempfile.mkdtemp(prefix="cinekey_oauth_"))
    db = Database(tmp / "asturkdm.db")
    db.init_schema()
    sid = db.save_source({
        "name": "Gmail", "kind": "imap", "imap_host": "imap.gmail.com",
        "username": "cine@gmail.com", "auth_method": "xoauth2",
        "oauth_provider": "google", "oauth_client_id": "cid",
        "oauth_tokens": oauth2.dump_tokens({
            "access_token": "VIEJO", "refresh_token": "RT",
            "expires_at": time.time() - 10, "email": "cine@gmail.com",
        }),
    })
    row = db.get_source(sid)
    check(problems, "auth_method guardado", row["auth_method"], "xoauth2")
    check(problems, "client id guardado", row["oauth_client_id"], "cid")
    check(problems, "blob cifrado (no en claro)",
          "VIEJO" in str(row["oauth_tokens"]), False)
    check(problems, "y se puede leer", oauth2.load_tokens(row).get("access_token"),
          "VIEJO")
    check(problems, "is_connected", oauth2.is_connected(row), True)

    print("renovación automática:")
    original_refresh = oauth2._refresh

    def fake_refresh(pkey, cid, rtoken):
        return {"access_token": "NUEVO", "refresh_token": rtoken,
                "expires_at": time.time() + 3600, "obtained_at": time.time(),
                "provider": pkey, "client_id": cid}

    oauth2._refresh = fake_refresh
    try:
        token = oauth2.get_access_token(db, row)
        check(problems, "devuelve el token nuevo", token, "NUEVO")
    finally:
        oauth2._refresh = original_refresh
    again = db.get_source(sid)
    check(problems, "renovado y guardado",
          oauth2.load_tokens(again).get("access_token"), "NUEVO")
    check(problems, "el refresh token no se pierde",
          oauth2.load_tokens(again).get("refresh_token"), "RT")
    check(problems, "el correo se conserva",
          oauth2.load_tokens(again).get("email"), "cine@gmail.com")

    # token aún vigente → no se renueva
    def _boom(*_a):
        raise oauth2.OAuthError("no debería renovar")

    fresh_row = dict(db.get_source(sid))
    original_refresh = oauth2._refresh
    oauth2._refresh = _boom
    try:
        token = oauth2.get_access_token(db, fresh_row)
        check(problems, "vigente → sin renovar", token, "NUEVO")
    except oauth2.OAuthError as exc:
        check(problems, "vigente → sin renovar", f"renovó: {exc}", "NUEVO")
    finally:
        oauth2._refresh = original_refresh

    # sin conexión OAuth2 → mensaje accionable
    sid3 = db.save_source({
        "name": "SinOAuth", "kind": "imap", "imap_host": "imap.x",
        "username": "a@b.c", "auth_method": "password",
    })
    plain = db.get_source(sid3)
    try:
        oauth2.get_access_token(db, plain)
        check(problems, "fuente sin OAuth2 → error", "no lanzó", True)
    except oauth2.OAuthError as exc:
        check_contains(problems, "mensaje: cómo se arregla",
                       str(exc), "Conectar")


def test_fetcher_credentials(problems: list[str]) -> None:
    print("credenciales para el buzón:")
    from app.core import fetcher
    from app.db import Database

    tmp = Path(tempfile.mkdtemp(prefix="cinekey_cred_"))
    db = Database(tmp / "asturkdm.db")
    db.init_schema()
    sid = db.save_source({
        "name": "Pass", "kind": "imap", "imap_host": "imap.x", "imap_port": 993,
        "username": "u", "password": encrypt("SECRETO"),
        "auth_method": "password", "folder": "INBOX", "imap_ssl": 1,
    })
    host, port, user, pwd, ssl, folder, auth = fetcher.credentials(
        db, db.get_source(sid))
    check(problems, "contraseña descifrada", pwd, "SECRETO")
    check(problems, "auth password", auth, "password")
    check(problems, "resto de la tupla", (host, port, user, folder),
          ("imap.x", 993, "u", "INBOX"))

    sid2 = db.save_source({
        "name": "OAuth", "kind": "imap", "imap_host": "imap.gmail.com",
        "imap_port": 993, "username": "cine@gmail.com", "imap_ssl": 1,
        "folder": "INBOX", "auth_method": "xoauth2",
        "oauth_provider": "google", "oauth_client_id": "cid",
        "oauth_tokens": oauth2.dump_tokens({
            "access_token": "AT-OK", "refresh_token": "RT",
            "expires_at": time.time() + 3600,
        }),
    })
    original_refresh = oauth2._refresh

    def _boom(*_a):
        raise oauth2.OAuthError("no debería llamarse")

    oauth2._refresh = _boom
    try:
        _h, _p, _u, token, _s, _f, auth = fetcher.credentials(
            db, db.get_source(sid2))
        check(problems, "auth xoauth2", auth, "xoauth2")
        check(problems, "secreto = access token", token, "AT-OK")
    finally:
        oauth2._refresh = original_refresh


def test_imap_login(problems: list[str]) -> None:
    print("entrada en el buzón con XOAUTH2:")
    original_ssl = imap_client.imaplib.IMAP4_SSL
    seen: dict[str, object] = {}

    class FakeIMAP:
        def __init__(self, *args, **kwargs):
            seen["init"] = (args, kwargs)

        def authenticate(self, mechanism, callback):
            seen["mechanism"] = mechanism
            seen["response"] = callback(b"")

        def login(self, user, pwd):
            seen["login"] = (user, pwd)

        def select(self, folder):
            return "OK", [b"1"]

        def logout(self):
            return "OK", [b""]

    imap_client.imaplib.IMAP4_SSL = FakeIMAP
    try:
        error = imap_client.test_connection(
            "imap.x", 993, "cine@gmail.com", "TOKEN-1",
            auth="xoauth2")
        check(problems, "conexión correcta", error, "")
        check(problems, "mecanismo XOAUTH2", seen.get("mechanism"), "XOAUTH2")
        check(problems, "respuesta esperada",
              seen.get("response"),
              oauth2.xoauth2_string("cine@gmail.com", "TOKEN-1")
              .encode("ascii"))
        check(problems, "no usó login()", "login" in seen, False)

        # y con contraseña normal, login() como siempre
        seen.clear()
        error = imap_client.test_connection("imap.x", 993, "u", "p")
        check(problems, "contraseña: conexión correcta", error, "")
        check(problems, "contraseña: login()", seen.get("login"), ("u", "p"))
        check(problems, "contraseña: sin authenticate",
              "mechanism" in seen, False)
    finally:
        imap_client.imaplib.IMAP4_SSL = original_ssl

    # token caducado → mensaje con la solución
    class RejectIMAP(FakeIMAP):
        def authenticate(self, mechanism, callback):
            raise imap_client.imaplib.IMAP4.error(
                "[AUTHENTICATIONFAILED] Authentication failed.")

    imap_client.imaplib.IMAP4_SSL = RejectIMAP
    try:
        error = imap_client.test_connection(
            "imap.x", 993, "u", "TOKEN-VIEJO", auth="xoauth2")
        check_contains(problems, "token caducado → cómo arreglarlo",
                       error, "Conectar")
    finally:
        imap_client.imaplib.IMAP4_SSL = original_ssl


def test_dialog_and_guide(problems: list[str]) -> None:
    print("diálogo de fuente y guía:")
    from PySide6.QtWidgets import QApplication
    from app.ui.page_sources import SourceDialog
    from app.ui.oauth_guide import GuideDialog

    app = QApplication.instance() or QApplication(sys.argv)

    dlg = SourceDialog()
    app.processEvents()
    check(problems, "acceso por defecto = contraseña",
          dlg.auth.currentData(), "password")
    check(problems, "contraseña visible",
          dlg.password.isVisibleTo(dlg), True)
    check(problems, "OAuth2 oculto",
          dlg.oauth_wrap.isVisibleTo(dlg), False)

    dlg.auth.setCurrentIndex(1)
    app.processEvents()
    check(problems, "con OAuth2 se oculta la contraseña",
          dlg.password.isVisibleTo(dlg), False)
    check(problems, "y se ven proveedor, Client ID y conectar",
          (dlg.oauth_provider.isVisibleTo(dlg),
           dlg.client_id.isVisibleTo(dlg),
           dlg.btn_connect.isVisibleTo(dlg),
           dlg.oauth_status.isVisibleTo(dlg)), (True, True, True, True))
    values = dlg.values()
    check(problems, "values con auth_method",
          values["auth_method"], "xoauth2")
    check(problems, "sin contraseña guardada", values["password"], "")
    check(problems, "proveedor por defecto", values["oauth_provider"], "google")

    dlg.auth.setCurrentIndex(0)
    app.processEvents()
    check(problems, "volver a contraseña", dlg.password.isVisibleTo(dlg), True)
    dlg.close()

    # edición de una fuente OAuth2 ya conectada
    row = {
        "name": "Gmail", "kind": "imap", "imap_host": "imap.gmail.com",
        "imap_port": 993, "imap_ssl": 1, "username": "cine@gmail.com",
        "password": "", "folder": "INBOX", "watch_path": "", "enabled": 1,
        "auth_method": "xoauth2", "oauth_provider": "google",
        "oauth_client_id": "cid-1",
        "oauth_tokens": oauth2.dump_tokens({
            "access_token": "AT", "refresh_token": "RT",
            "expires_at": time.time() + 3600, "email": "cine@gmail.com",
        }),
    }
    dlg = SourceDialog(None, row)
    app.processEvents()
    check(problems, "arranca en OAuth2", dlg.auth.currentData(), "xoauth2")
    check(problems, "Client ID cargado", dlg.client_id.text(), "cid-1")
    check_contains(problems, "estado: conectado",
                   dlg.oauth_status.text(), "cine@gmail.com")
    check(problems, "los tokens existentes se conservan al guardar",
          dlg.values()["oauth_tokens"], row["oauth_tokens"])
    check(problems, "y el Client ID también",
          dlg.values()["oauth_client_id"], "cid-1")
    dlg.close()

    guide = GuideDialog()
    app.processEvents()
    from PySide6.QtWidgets import QTabWidget
    tab_widget = guide.findChild(QTabWidget)
    check(problems, "guía con 3 pestañas",
          tab_widget.count() if tab_widget else 0, 3)
    check(problems, "título de la guía",
          "Guía" in guide.windowTitle(), True)
    guide.close()


def test_migration(problems: list[str]) -> None:
    print("base de datos de una versión anterior (sin columnas OAuth):")
    import sqlite3
    from app.db import Database

    tmp = Path(tempfile.mkdtemp(prefix="cinekey_mig_"))
    path = tmp / "vieja.db"
    conn = sqlite3.connect(str(path))
    conn.execute(
        "CREATE TABLE sources ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " name TEXT NOT NULL,"
        " kind TEXT NOT NULL DEFAULT 'imap',"
        " imap_host TEXT NOT NULL DEFAULT '',"
        " imap_port INTEGER NOT NULL DEFAULT 993,"
        " imap_ssl INTEGER NOT NULL DEFAULT 1,"
        " username TEXT NOT NULL DEFAULT '',"
        " password TEXT NOT NULL DEFAULT '',"
        " folder TEXT NOT NULL DEFAULT 'INBOX',"
        " watch_path TEXT NOT NULL DEFAULT '',"
        " enabled INTEGER NOT NULL DEFAULT 1,"
        " last_check TEXT, last_status TEXT DEFAULT '',"
        " created_at TEXT NOT NULL DEFAULT (datetime('now')))"
    )
    conn.execute(
        "INSERT INTO sources (name, kind, imap_host, username, password) "
        "VALUES ('Vieja', 'imap', 'imap.x', 'a@b.c', 'dpapi:zzz')"
    )
    conn.commit()
    conn.close()

    db = Database(path)
    db.init_schema()                      # añade las columnas nuevas
    row = db.get_source(1)
    check(problems, "la fuente antigua sigue ahí", row["name"], "Vieja")
    check(problems, "y sigue con contraseña",
          row["auth_method"], "password")
    check(problems, "tokens vacíos", row["oauth_tokens"], "")
    check(problems, "y la contraseña no se toca",
          oauth2._field(row, "password"), "dpapi:zzz")
    check(problems, "se puede guardar una nueva con OAuth2",
          db.save_source({"name": "Nueva", "kind": "imap",
                          "imap_host": "imap.gmail.com", "username": "u",
                          "auth_method": "xoauth2",
                          "oauth_provider": "google",
                          "oauth_client_id": "cid"}) > 1, True)


def main() -> int:
    problems: list[str] = []
    test_pkce(problems)
    test_urls(problems)
    test_xoauth2(problems)
    test_normalize(problems)
    test_error_messages(problems)
    test_http_errors(problems)
    test_authorize_loopback(problems)
    test_token_storage(problems)
    test_fetcher_credentials(problems)
    test_imap_login(problems)
    test_dialog_and_guide(problems)
    test_migration(problems)

    if problems:
        print(f"\nFALLOS: {len(problems)}")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("\nTEST oauth2: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
