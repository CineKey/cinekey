"""Pruebas de `cert_sources.autoconfigure` — la autoconfiguración de salas."""

from __future__ import annotations

from app.core import cert_sources as cs


def check(problems: list[str], name: str, got, want) -> None:
    ok = got == want
    print(f"  {'ok ' if ok else 'FALLO'} {name}: {got!r}")
    if not ok:
        problems.append(f"{name}: {got!r} (esperado {want!r})")


def test_without_network(problems: list[str]) -> None:
    print("sin red (fabricante sin fuente o equipo caído):")

    # Qube: sin fuente, sin serie útil → nota explicativa
    r = cs.autoconfigure("Sala 9", "Qube", serial="ABC123", ip="203.0.113.1")
    check(problems, "qube no lanza", r.ok, False)
    check(problems, "qube explica", bool(r.note), True)

    # Sin nada: ni serie ni IP ni CN
    r = cs.autoconfigure("Sala 10", "")
    check(problems, "vacío no lanza", r.ok, False)
    check(problems, "vacío pide serie", "serie" in r.note.lower(), True)

    # Con CN guardado pero sin serie ni IP → se conserva
    cn = "SM SPB MDI MDA MDS FMI FMA.Dolby-CAT745-0000XXXX"
    r = cs.autoconfigure("Sala 11", "Dolby/Doremi", stored_cn=cn)
    check(problems, "conserva cn", r.ok, True)
    check(problems, "cn igual", r.cn, cn)
    check(problems, "origen", r.source, "ya guardado")

    # IP caída sin serie → no lanza, termina con nota
    r = cs.autoconfigure("Sala 12", "Dolby/Doremi", ip="203.0.113.1")
    check(problems, "ip caída no lanza", r.ok, False)


def test_with_network(problems: list[str]) -> None:
    print("certificado del portal (simulado, sin red):")

    # Sala Dolby con serie de media block → certificado real (simulado).
    r = cs.autoconfigure("Sala 2", "Dolby/Doremi", serial="H0000000",
                         model="cat745")
    if r.ok:
        check(problems, "dolby ok", r.ok, True)
        check(problems, "cn real", r.cn,
              "SM SPB MDI MDA MDS FMI FMA.Dolby-CAT745-00000000")
        check(problems, "tiene pem", bool(r.pem), True)
        check(problems, "fuente", r.source, "portal Dolby")
        check(problems, "nota", "descargado" in r.note, True)
    else:
        problems.append(f"autoconfigure Dolby falló: {r.note}")

    # GDC con serie pero sin fuente de certificado → CN propuesto
    r = cs.autoconfigure("Sala 1", "GDC", serial="SR0000", model="SR-1000")
    check(problems, "gdc propuesto", r.ok, True)
    check(problems, "gdc cn", r.cn,
          "MD FM SM SPB.SR0000.SR1000.SERVERS.PRODUCTS.CA.GDC-TECH.COM")
    check(problems, "gdc sin pem", r.pem, "")
    check(problems, "gdc nota propuesto", "propuesto" in r.note, True)


def test_priority(problems: list[str]) -> None:
    print("prioridad: serie > CN guardado")
    cn_guardado = "CN-VIEJO-DE-ESTA-SALA"
    # Con serie, intenta el portal aunque haya CN guardado
    r = cs.autoconfigure("Sala 2", "Dolby/Doremi", serial="H0000000",
                         stored_cn=cn_guardado)
    if r.ok and r.source == "portal Dolby":
        check(problems, "prefiere el certificado real", r.cn != cn_guardado,
              True)
    else:
        print("  (sin red: se salta al siguiente paso)")


def main() -> int:
    problems: list[str] = []
    test_without_network(problems)

    # El portal de Dolby no se toca en la suite: se simula su respuesta con
    # el CN de la serie de ejemplo (H0000000 → 000003E8).
    real_from_vendor = cs.from_vendor

    def fake_from_vendor(vendor, serial, cn_hint=""):
        if cs.is_dolby(vendor):
            return cs.CertResult(
                cn="SM SPB MDI MDA MDS FMI FMA.Dolby-CAT745-00000000",
                pem="-----BEGIN CERTIFICATE-----\nPRUEBA\n"
                    "-----END CERTIFICATE-----",
                source="portal Dolby",
                detail=f"certificado de prueba · serie {serial}",
            )
        return real_from_vendor(vendor, serial, cn_hint)

    cs.from_vendor = fake_from_vendor
    try:
        test_with_network(problems)
        test_priority(problems)
    finally:
        cs.from_vendor = real_from_vendor

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
