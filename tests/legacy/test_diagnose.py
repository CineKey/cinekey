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
"""Informe de diagnóstico de una sala (`app/core/diagnose.py`).

Lo que se comprueba aquí, y por qué importa:

  · **Nunca sale una credencial.** El informe se construye con una lista
    blanca de campos de la ficha: aunque la tabla `screens` gane mañana una
    columna con una contraseña, no se recoge sin querer.
  · **Es de solo lectura.** No se envía nada al equipo: se pregunta y se
    cierra.
  · **El `.zip` se puede revisar.** Lleva un LEEME que dice qué contiene y
    qué no, y el JSON es texto plano.
  · **Sin red también funciona.** Si el equipo no contesta, el informe se
    genera igual: saber que no contesta ya es información.

Ejecutar: `python test_diagnose.py` (sin red, con 127.0.0.1).
"""

from __future__ import annotations

import json
import tempfile
import zipfile
from pathlib import Path

from app.core import diagnose


def check(problems: list[str], label: str, got, expected) -> None:
    if got == expected:
        print(f"  ok  {label}: {got!r}")
    else:
        print(f"  FALLO {label}: {got!r} (esperado {expected!r})")
        problems.append(f"{label}: {got!r} (esperado {expected!r})")


def test_safe_screen(problems: list[str]) -> None:
    print("la ficha solo aporta lo permitido (nunca contraseñas):")
    screen = {
        "name": "Sala 2", "ip": "192.168.1.21", "vendor": "Dolby/Doremi",
        "model": "CAT745", "serial": "H0000000", "delivery_method": "direct",
        "ftp_host": "192.168.1.5", "ftp_port": 21, "ftp_user": "cine",
        "ftp_path": "/kdm/", "cert_cn": "SM SPB",
        # Lo que NUNCA debe salir:
        "ftp_password": "secreto", "cert_pem": "-----BEGIN CERTIFICATE-----",
        "api_password": "otra", "notes": "texto libre del operador",
    }
    safe = diagnose.safe_screen(screen)
    check(problems, "campos", sorted(safe), sorted(diagnose.SAFE_SCREEN_FIELDS))
    check(problems, "sin contraseñas",
          [k for k in safe if "pass" in k.lower()], [])
    check(problems, "sin certificado completo", "cert_pem" in safe, False)
    check(problems, "sin usuario de FTP", "ftp_user" in safe, False)
    check(problems, "sin notas libres", "notes" in safe, False)
    check(problems, "nombre de la sala", safe["name"], "Sala 2")


def test_reporte(problems: list[str], tmp: Path) -> None:
    print("informe completo de una sala (sin red: todo falla rápido):")
    screen = {
        "name": "Sala 9", "ip": "127.0.0.1", "vendor": "Dolby/Doremi",
        "model": "CAT745", "serial": "H0000000", "delivery_method": "direct",
        "ftp_host": "", "ftp_port": 21, "ftp_path": "", "cert_cn": "SM SPB",
        "ftp_password": "no debe salir",
    }
    report = diagnose.build_report(screen)
    data = report.to_dict()

    check(problems, "versión del formato", diagnose.REPORT_VERSION, 1)
    check(problems, "fecha con zona", bool(data["created_at"]), True)
    check(problems, "sistema operativo", bool(data["os"]), True)
    check(problems, "ficha sin contraseña",
          "no debe salir" in json.dumps(data, ensure_ascii=False), False)
    names = [p["protocol"] for p in data["protocols"]]
    check(problems, "protocolos de cada marca",
          [n for n in names if n.split(" ")[0] in
           ("GDC", "Dolby", "Doremi", "Qube", "FTP")],
          ["Qube 8080 SOAP GetPlayerInfo", "GDC 49153 HEARTBEAT",
           "Dolby 8080 SOAP", "Doremi 11730 KLV", "FTP de la ficha"]
          + [f"FTP {port} · {label}" for port, label in diagnose.FTP_PORTS])
    check(problems, "puertos de control de cada marca",
          [n for n in names if n.startswith("Control ")],
          [f"Control {port} · {label}"
           for port, label in diagnose.CONTROL_PORTS])
    check(problems, "Barco se prueba en su puerto",
          any("43750" in p["protocol"] and "Barco" in p["protocol"]
              for p in data["protocols"]), True)
    check(problems, "Qube se prueba por su SOAP",
          any(p["protocol"] == "Qube 8080 SOAP GetPlayerInfo"
              for p in data["protocols"]), True)
    check(problems, "Christie se prueba en el 21 y el 2121",
          any("FTP 21 " in p["protocol"] for p in data["protocols"])
          and any("2121" in p["protocol"] for p in data["protocols"]), True)
    check(problems, "cada protocolo dice algo",
          all(p["result"].strip() for p in data["protocols"]), True)
    check(problems, "sin trazas de Python",
          any("Traceback" in p["result"] for p in data["protocols"]), False)
    check(problems, "FTP de la ficha avisa de que no hay",
          [p["result"] for p in data["protocols"]
           if p["protocol"] == "FTP de la ficha"][0],
          "sin FTP configurado en la sala")

    print("el .zip:")
    path = diagnose.write_report(report, tmp)
    check(problems, "existe", path.exists(), True)
    check(problems, "nombre con la sala", "Sala-9" in path.name, True)
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        text = zf.read("LEEME.txt").decode("utf-8")
        payload = json.loads(zf.read("diagnostico.json"))
    check(problems, "contenido", names, ["diagnostico.json", "LEEME.txt"])
    check(problems, "el LEEME dice qué no lleva",
          "contraseñas" in text, True)
    check(problems, "el LEEME dice que es solo lectura",
          "modo lectura" in text, True)
    check(problems, "el LEEME nombra la sala", "Sala 9" in text, True)
    check(problems, "json sin contraseñas",
          "no debe salir" in json.dumps(payload, ensure_ascii=False), False)


def test_ftp_saludo(problems: list[str]) -> None:
    """El saludo FTP: saber si hay un FTP vivo, sin credenciales."""
    import socket
    import threading

    def fake_ftp(greeting: bytes) -> int:
        server = socket.socket()
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        port = server.getsockname()[1]
        server.listen(1)

        def serve() -> None:
            conn, _ = server.accept()
            conn.sendall(greeting)
            try:
                while True:
                    data = conn.recv(1024)
                    if not data:
                        break
                    conn.sendall(b"530 Login incorrect.\r\n")
            except Exception:  # noqa: BLE001
                pass
            finally:
                conn.close()
                server.close()

        threading.Thread(target=serve, daemon=True).start()
        return port

    print("saludo de un FTP (sin contraseña):")
    port = fake_ftp(b"220 Barco ICMP FTP content server\r\n")
    result = diagnose._ftp_probe_port("127.0.0.1", port)
    check(problems, "se ve abierto", result["open"], True)
    check(problems, "se lee el banner",
          "Barco" in result["banner"], True)
    check(problems, "se dice que pide credenciales",
          "usuario y contraseña" in result["detail"], True)

    print("un puerto cerrado no miente:")
    closed = diagnose._ftp_probe_port("127.0.0.1", 9)
    check(problems, "cerrado", closed["open"], False)
    check(problems, "con motivo", bool(closed["detail"]), True)


def test_qube(problems: list[str]) -> None:
    """Qube: su SOAP de estado da modelo y serie sin credenciales."""
    import socket
    import threading

    reply = (
        '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/'
        'soap/envelope/"><SOAP-ENV:Body><ns:GetPlayerInfoResponse xmlns:ns="'
        + diagnose.QUBE_NS + '"><GetPlayerInfoResult><a:PlayerInfo xmlns:a="'
        'http://schemas.datacontract.org/2004/07/Qube"><a:Make>Qube</a:Make>'
        "<a:Model>XP-D</a:Model>"
        "<a:SerialNumber>QXPD-00000-00-00</a:SerialNumber>"
        "<a:SoftwareVersion>3.0.1.23</a:SoftwareVersion>"
        "</a:PlayerInfo></GetPlayerInfoResult></ns:GetPlayerInfoResponse>"
        "</SOAP-ENV:Body></SOAP-ENV:Envelope>"
    ).encode()

    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    port = server.getsockname()[1]
    server.listen(1)

    def serve() -> None:
        conn, _ = server.accept()
        conn.settimeout(5)
        data = b""
        try:
            # Leer la petición entera (cabeceras + cuerpo): si se cierra antes,
            # Windows anula la conexión y el cliente no llega a leer nada.
            while b"\r\n\r\n" not in data:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk
            head, _, body = data.partition(b"\r\n\r\n")
            length = 0
            for line in head.split(b"\r\n"):
                if line.lower().startswith(b"content-length:"):
                    length = int(line.split(b":")[1])
            while len(body) < length:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                body += chunk
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/xml\r\n"
                         b"Connection: close\r\n"
                         b"Content-Length: " + str(len(reply)).encode()
                         + b"\r\n\r\n" + reply)
        except Exception:  # noqa: BLE001 - servidor de mentira para la prueba
            pass
        finally:
            conn.close()
            server.close()

    threading.Thread(target=serve, daemon=True).start()

    print("Qube: identidad por SOAP (sin credenciales):")
    notes: list[tuple[str, str]] = []
    saved = diagnose.QUBE_PORT
    diagnose.QUBE_PORT = port
    try:
        diagnose._qube_probe("127.0.0.1", lambda n, o: notes.append((n, o)))
    finally:
        diagnose.QUBE_PORT = saved
    check(problems, "una llamada", len(notes), 1)
    name, outcome = notes[0] if notes else ("", "")
    check(problems, "se llama por su nombre", name,
          "Qube 8080 SOAP GetPlayerInfo")
    check(problems, "modelo y serie", sorted(
        k for k in ("modelo=XP-D", "serie=QXPD-00000-00-00")
        if k in outcome), ["modelo=XP-D", "serie=QXPD-00000-00-00"])

    print("Qube: un equipo que no es Qube no miente:")
    notes.clear()
    saved = diagnose.QUBE_PORT
    diagnose.QUBE_PORT = 9  # cerrado: no puede contestar
    try:
        diagnose._qube_probe("127.0.0.1", lambda n, o: notes.append((n, o)))
    finally:
        diagnose.QUBE_PORT = saved
    check(problems, "dice por qué no", bool(notes and notes[0][1].strip()), True)


def test_sin_ip(problems: list[str]) -> None:
    print("una sala sin IP no rompe el informe:")
    report = diagnose.build_report({"name": "Sala X", "ip": ""})
    check(problems, "se avisa", any("no tiene IP" in n for n in report.notes),
          True)
    check(problems, "sin protocolos", report.protocols, [])


def main() -> int:
    problems: list[str] = []
    tmp = Path(tempfile.mkdtemp())
    test_safe_screen(problems)
    test_reporte(problems, tmp)
    test_ftp_saludo(problems)
    test_qube(problems)
    test_sin_ip(problems)

    if problems:
        print()
        for item in problems:
            print(f"FALLO: {item}")
        return 1
    print()
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
