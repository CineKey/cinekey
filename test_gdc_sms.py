"""Prueba del protocolo de red GDC (TCP 49153) con un equipo falso.

Un servidor local habla el marco real (cabecera 16 B + longitud BER + XML) y
devuelve certificados, para comprobar el cliente completo de `gdc_sms` y la
rama GDC de `cert_sources.from_player` sin tocar ningún equipo real.
"""

from __future__ import annotations

import socket
import threading
from datetime import datetime, timezone

from app.core import cert_sources as cs
from app.core import gdc_sms as g


def check(problems: list[str], name: str, got, want) -> None:
    ok = got == want
    print(f"  {'ok ' if ok else 'FALLO'} {name}: {got!r}")
    if not ok:
        problems.append(f"{name}: {got!r} (esperado {want!r})")


# --------------------------------------------------------------------------- #
# Certificados de prueba
# --------------------------------------------------------------------------- #
def _key():
    from cryptography.hazmat.primitives.asymmetric import rsa

    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _cert(cn: str, key, issuer_cn: str | None = None, issuer_key=None,
          is_ca: bool = False, serial: int = 1) -> bytes:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.x509.oid import NameOID

    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    if issuer_key is None:
        issuer, signer = subject, key
    else:
        issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, issuer_cn)])
        signer = issuer_key
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(serial)
        .not_valid_before(datetime(2025, 1, 1, tzinfo=timezone.utc))
        .not_valid_after(datetime(2035, 1, 1, tzinfo=timezone.utc))
        .add_extension(
            x509.BasicConstraints(ca=is_ca, path_length=1 if is_ca else None),
            critical=True,
        )
        .sign(signer, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.PEM)


LEAF_CN = "MD FM SM SPB.SR0000.SR1000.SERVERS.PRODUCTS.CA.GDC-TECH.COM"


def _make_certs() -> tuple[bytes, bytes]:
    ca_key, leaf_key = _key(), _key()
    root = _cert("GDC-TECH.COM", ca_key, is_ca=True, serial=1)
    leaf = _cert(LEAF_CN, leaf_key,
                 issuer_cn="GDC-TECH.COM", issuer_key=ca_key,
                 is_ca=False, serial=2)
    return leaf, root + leaf


# --------------------------------------------------------------------------- #
# Equipo falso
# --------------------------------------------------------------------------- #
class FakeGdc:
    """Servidor que habla el protocolo GDC: recibe comandos y responde."""

    def __init__(self, leaf_pem: bytes, chain_pem: bytes,
                 support_chain_only: bool = False):
        self.leaf_pem = leaf_pem
        self.chain_pem = chain_pem
        self.support_chain_only = support_chain_only
        self.received: list[str] = []
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(1)
        self.port = self._srv.getsockname()[1]
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._srv.accept()
            except OSError:
                return
            with conn:
                conn.settimeout(5)
                buf = b""
                try:
                    while True:
                        chunk = conn.recv(65536)
                        if not chunk:
                            break
                        buf += chunk
                        frames, buf = g.decode_frames(buf, g._COMMAND_HEADER)
                        if not frames:
                            continue
                        cmd = frames[0]
                        self.received.append(_cmd_of(cmd))
                        conn.sendall(self._reply(cmd))
                        break  # un comando por conexión (como el protocolo)
                except (OSError, g.GdcSmsError):
                    return

    def _reply(self, cmd: str) -> bytes:
        if self.support_chain_only and "GET_CERTIFICATES" == _cmd_of(cmd):
            body = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<response status="ERROR" version="2.2">'
                "<error>Unknown command</error></response>"
            )
        elif _cmd_of(cmd) == "GET_CERTIFICATE_CHAIN":
            body = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<response status="OK" version="2.2">'
                f'<chain algorithm="SHA-256">{self.chain_pem.decode()}</chain>'
                "</response>"
            )
        elif _cmd_of(cmd) == "GET_CERTIFICATES":
            body = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<response status="OK" version="2.2">'
                f"<certificate>{self.leaf_pem.decode()}</certificate>"
                "</response>"
            )
        else:
            body = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<response status="ERROR" version="2.2">'
                "<error>Unknown command</error></response>"
            )
        payload = body.encode("utf-8")
        return g._RESPONSE_HEADER + g.encode_length(len(payload)) + payload

    def close(self) -> None:
        self._stop.set()
        try:
            self._srv.close()
        except OSError:
            pass


def _cmd_of(xml_text: str) -> str:
    import re

    match = re.search(r'cmd="([^"]+)"', xml_text)
    return match.group(1) if match else ""


# --------------------------------------------------------------------------- #
# Pruebas
# --------------------------------------------------------------------------- #
def test_frame(problems: list[str]) -> None:
    print("marco:")
    xml = g.build_command("GET_CERTIFICATES")
    payload = g.encode_command(xml)

    check(problems, "cabecera de comando", payload[:16], g._COMMAND_HEADER)
    check(problems, "prefijo BER 0x83", payload[16], 0x83)
    length = (payload[17] << 16) | (payload[18] << 8) | payload[19]
    check(problems, "longitud = XML", length, len(xml.encode("utf-8")))
    check(problems, "el XML calza exacto",
          payload[20:].decode("utf-8"), xml)

    # Respuesta simulada → descodificación completa.
    body = '<?xml version="1.0"?><response status="OK" version="2.2"/>'
    frame = (g._RESPONSE_HEADER
             + g.encode_length(len(body.encode()))
             + body.encode())
    frames, rest = g.decode_frames(frame + b" sobra")
    check(problems, "1 frame descodificado", len(frames), 1)
    check(problems, "resto pendiente", rest, b" sobra")
    check(problems, "estado OK leído",
          g.parse_response(frames[0]).get("status"), "OK")

    # Marco partido en dos trozos (como llega por TCP de verdad).
    frames, rest = g.decode_frames(frame[:14])
    check(problems, "trozo corto no revienta", (frames, rest), ([], frame[:14]))

    print("errores de marco:")
    try:
        g.decode_frames(b"\x00" * 24)
        check(problems, "cabecera desconocida avisa", "sin-error", "GdcSmsError")
    except g.GdcSmsError:
        check(problems, "cabecera desconocida avisa", "GdcSmsError", "GdcSmsError")

    resp_err = ('<?xml version="1.0"?><response status="ERROR" version="2.2">'
                "<error>No command_text element found</error></response>")
    try:
        g.parse_response(resp_err)
        check(problems, "status ERROR avisa", "sin-error", "GdcSmsError")
    except g.GdcSmsError as exc:
        check(problems, "status ERROR avisa", "GdcSmsError", "GdcSmsError")
        check(problems, "mensaje del equipo llega",
              "No command_text" in str(exc), True)


def test_live_fake(problems: list[str]) -> None:
    print("GET_CERTIFICATES contra equipo falso:")
    leaf, chain = _make_certs()
    server = FakeGdc(leaf, chain)
    try:
        pem, cmd = g.get_certificate_pem("127.0.0.1", port=server.port)
        check(problems, "comando usado", cmd, "GET_CERTIFICATES")
        check(problems, "comando recibido", server.received, ["GET_CERTIFICATES"])
        cn, parsed = cs.certificate_from_bytes(pem.encode("ascii"))
        check(problems, "CN del equipo", cs.normalize_cn(cn),
              cs.normalize_cn(LEAF_CN))
        check(problems, "un único PEM devuelto",
              parsed.count("BEGIN CERTIFICATE"), 1)
    finally:
        server.close()


def test_chain_fallback(problems: list[str]) -> None:
    print("respuesta con cadena (falla GET_CERTIFICATES → GET_CERTIFICATE_CHAIN):")
    leaf, chain = _make_certs()
    server = FakeGdc(leaf, chain, support_chain_only=True)
    try:
        pem, cmd = g.get_certificate_pem("127.0.0.1", port=server.port)
        check(problems, "comando usado", cmd, "GET_CERTIFICATE_CHAIN")
        check(problems, "recibió los dos comandos",
              server.received, ["GET_CERTIFICATES", "GET_CERTIFICATE_CHAIN"])
        # La cadena trae raíz + hoja: hay que quedarse con la hoja.
        cn, _ = cs.certificate_from_bytes(pem.encode("ascii"))
        check(problems, "elige la hoja de la cadena",
              cs.normalize_cn(cn), cs.normalize_cn(LEAF_CN))
    finally:
        server.close()


def test_from_player(problems: list[str]) -> None:
    print("cert_sources.from_player con un GDC falso:")
    leaf, chain = _make_certs()
    server = FakeGdc(leaf, chain)
    try:
        got = cs.from_player("GDC", "127.0.0.1", port=server.port)
        check(problems, "ok", got.ok, True)
        check(problems, "CN", got.cn, cs.normalize_cn(LEAF_CN))
        check(problems, "fuente es el equipo", got.source, "equipo 127.0.0.1")
        check(problems, "detalle menciona el protocolo GDC",
              "protocolo GDC" in got.detail, True)
        check(problems, "serie extraída del CN", got.serial, "SR0000")
        check(problems, "sin errores", got.errors, [])
    finally:
        server.close()


def test_no_answer(problems: list[str]) -> None:
    print("equipo que no contesta:")
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    try:
        got = cs.from_player("GDC", "127.0.0.1", port=port)
        check(problems, "no da CN", got.ok, False)
        check(problems, "explica el fallo", bool(got.errors), True)
        check(problems, "el error menciona el equipo",
              "127.0.0.1" in got.errors[0], True)
    finally:
        srv.close()


def test_helpers(problems: list[str]) -> None:
    print("series y patrones:")
    check(problems, "serie desde el CN GDC",
          cs.gdc_serial_from_cn(LEAF_CN), ("SR0000", "SR1000"))
    check(problems, "CN propuesto casaría con el leído",
          cs.normalize_cn(cs.propose_cn("GDC", "SR-1000", "SR0000").cn),
          cs.normalize_cn(LEAF_CN))
    check(problems, "CN que no es de GDC",
          cs.gdc_serial_from_cn("Dolby-CAT745-0000XXXX"), ("", ""))
    check(problems, "is_gdc", (cs.is_gdc("GDC"), cs.is_gdc("Dolby")),
          (True, False))
    check(problems, "marca de BER larga",
          g.encode_length(0x1234AB), bytes([0x83, 0x12, 0x34, 0xAB]))


def main() -> int:
    problems: list[str] = []
    test_frame(problems)
    test_live_fake(problems)
    test_chain_fallback(problems)
    test_from_player(problems)
    test_no_answer(problems)
    test_helpers(problems)

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
