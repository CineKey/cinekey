"""Lectura de certificados multimarca + informe cuando falla.

Requisito real: la app la usarán cines con equipos que no conocemos, así que
`from_player` no puede limitarse a Dolby y GDC marcados a mano — tiene que
probar lo que haga falta y, si falla, devolver información con la que
podamos actualizar CineKey (`result.diagnosis`).

Sin equipos reales: un servidor local habla el protocolo GDC de verdad.
"""

from __future__ import annotations

import sys

from app.core import cert_sources as cs
from app.core import player_certs

from test_gdc_sms import FakeGdc, _make_certs


def check(problems: list[str], name: str, got, want) -> None:
    ok = got == want
    print(f"  {'ok ' if ok else 'FALLO'} {name}: {got!r}")
    if not ok:
        problems.append(f"{name}: {got!r} (esperado {want!r})")


def test_unknown_brand(problems: list[str]) -> None:
    print("marca desconocida («Otro») contra un equipo GDC falso:")
    leaf, chain = _make_certs()
    server = FakeGdc(leaf, chain)
    try:
        r = cs.from_player("Otro", "127.0.0.1", port=server.port)
        check(problems, "consigue el certificado", r.ok, True)
        check(problems, "protocolo detectado solo",
              "detectado automáticamente" in r.detail, True)
        check(problems, "CN del equipo", cs.normalize_cn(r.cn),
              cs.normalize_cn("MD FM SM SPB.SR0000.SR1000.SERVERS"
                              ".PRODUCTS.CA.GDC-TECH.COM"))
        check(problems, "serie extraída del CN", r.serial, "SR0000")
        check(problems, "sin informe en éxito", r.diagnosis, "")
    finally:
        server.close()


def test_fallback(problems: list[str]) -> None:
    print("la marca indicada no responde → se prueba el otro protocolo:")
    leaf, chain = _make_certs()
    server = FakeGdc(leaf, chain)
    real = player_certs.get_certificate_from_player

    def no_dolby(*_a, **_k):
        raise player_certs.PlayerError("simulado: el Dolby no responde")

    player_certs.get_certificate_from_player = no_dolby
    try:
        r = cs.from_player("Dolby/Doremi", "127.0.0.1", port=server.port)
        check(problems, "recuperado por el otro protocolo", r.ok, True)
        check(problems, "cuenta qué pasó",
              "no respondió" in r.detail, True)
    finally:
        player_certs.get_certificate_from_player = real
        server.close()


def test_order(problems: list[str]) -> None:
    print("orden de protocolos:")
    # 192.0.2.x es rango de documentación: nada escucha ahí (y no es un cine).
    dead = "192.0.2.1"
    check(problems, "GDC empieza por el suyo",
          cs._protocol_order("GDC", dead, None)[0], "gdc")
    check(problems, "Dolby empieza por el suyo",
          cs._protocol_order("Dolby/Doremi", dead, None)[0], "dolby")
    check(problems, "GDC sin puertos abiertos no insiste en Dolby",
          "dolby" in cs._protocol_order("GDC", dead, None), False)


def test_diagnosis(problems: list[str]) -> None:
    print("informe cuando todo falla:")
    r = cs.from_player("GDC", "127.0.0.1", port=1)
    check(problems, "hay informe", bool(r.diagnosis), True)
    check(problems, "informe con cabecera",
          "diagnóstico de certificado" in r.diagnosis, True)
    check(problems, "informe con la marca", "Marca: GDC" in r.diagnosis, True)
    check(problems, "informe con la IP", "127.0.0.1" in r.diagnosis, True)
    check(problems, "informe con los puertos", "Puertos del equipo" in r.diagnosis,
          True)
    check(problems, "informe con los intentos", "gdc 1 →" in r.diagnosis, True)
    check(problems, "informe sin datos de la KDM", "BEGIN" in r.diagnosis, False)

    text = cs.diagnose("", "", None, ["nada"])
    check(problems, "sin IP no se rompe", "sin IP" in text, True)


def main() -> int:
    problems: list[str] = []
    test_unknown_brand(problems)
    test_fallback(problems)
    test_order(problems)
    test_diagnosis(problems)

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
