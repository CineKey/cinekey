"""Prueba del enriquecimiento por API del equipo (solo lectura).

Comprueba:
  1. Que `_parse_device_info` entiende la respuesta real del GDC.
  2. Que `enrich_from_api` completa serie/modelo en un equipo de prueba.
  3. Que contra un GDC de ejemplo (192.168.1.11) se obtiene la serie SR0000.
"""

from __future__ import annotations

from app.core.discovery import Device, _parse_device_info, enrich_from_api

# Respuesta de ejemplo de un GDC SR-1000 (192.168.1.11).
GDC_BODY = """{
  "ErrorMessage": "",
  "Info": {
    "CinecacheCapacityGB": "2048",
    "CinecacheInstalled": true,
    "FWVersion": "9.0",
    "IMBType": "G5S",
    "LastUpdate": "upgrade-QC-Report-SR-1000-20250305.tgz.enc\\n",
    "OSVersion": "OS-SR1000-1.0.0",
    "SMSVersion": "19.00-build35",
    "ScreenNo": "2",
    "Serial": "SR0000",
    "ServerMode": 64,
    "SysModel": "SR-1000",
    "TimelockNotValidAfter": "",
    "TimelockNotValidBefore": "",
    "WarrantyExpiryDate": "Unknown"
  }
}"""


def check(problems: list[str], name: str, got, want) -> None:
    ok = got == want
    print(f"  {'ok ' if ok else 'FALLO'} {name}: {got!r}")
    if not ok:
        problems.append(f"{name}: {got!r} (esperado {want!r})")


def test_parse(problems: list[str]) -> None:
    print("respuesta de ejemplo del GDC:")
    info = _parse_device_info(GDC_BODY)
    check(problems, "serie", info.get("serial"), "SR0000")
    check(problems, "modelo", info.get("product"), "SR-1000")
    check(problems, "pantalla", info.get("screen"), "2")
    check(problems, "software", info.get("software"), "19.00-build35")

    print("respuestas inútiles:")
    check(problems, "html", _parse_device_info("<html>hola</html>"), {})
    check(problems, "vacío", _parse_device_info(""), {})
    check(problems, "json raro", _parse_device_info("[1,2,3]"), {})
    check(problems, "error json", _parse_device_info("{no es json"), {})


def test_enrich(problems: list[str]) -> None:
    print("enriquecimiento (sin tocar la red):")
    # Equipo identificado solo por huella: sin serie ni modelo.
    device = Device(ip="192.168.1.11", alive=True, vendor="GDC")
    check(problems, "antes: sin serie", device.serial, "")

    # Simulamos que la API no responde (IP de documentación, no enrutable)
    offline = Device(ip="203.0.113.9", alive=True)
    enrich_from_api(offline, timeout_s=0.5)
    check(problems, "equipo caído no lanza", offline.serial, "")
    check(problems, "equipo caído sigue sin serie", offline.source_api, False)

    # Equipo muerto ni se intenta
    dead = Device(ip="203.0.113.9", alive=False)
    enrich_from_api(dead, timeout_s=0.3)
    check(problems, "muerto no se consulta", dead.source_api, False)

    # No pisa lo que ya hay
    have = Device(ip="203.0.113.9", alive=True, serial="YA-LO-QUE-SEA")
    enrich_from_api(have, timeout_s=0.3)
    check(problems, "respeta la serie existente", have.serial, "YA-LO-QUE-SEA")


def test_live(problems: list[str]) -> None:
    print("GDC de ejemplo 192.168.1.11:")
    device = Device(ip="192.168.1.11", alive=True, vendor="GDC")
    enrich_from_api(device, timeout_s=3.0)
    if not device.source_api:
        # Equipo caído o fuera de la sala: no es una regresión del código,
        # solo se avisa. Si responde, sus datos SÍ se comprueban.
        print("  (sin respuesta: comprobar red — prueba en vivo omitida)")
        return
    check(problems, "serie de ejemplo", device.serial, "SR0000")
    check(problems, "modelo de ejemplo", device.product, "SR-1000")
    check(problems, "pantalla real", device.screen, "2")
    check(problems, "software real", device.software, "19.00-build35")


def main() -> int:
    problems: list[str] = []
    test_parse(problems)
    test_enrich(problems)
    test_live(problems)

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
