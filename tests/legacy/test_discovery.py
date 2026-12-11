"""Pruebas del descubrimiento de equipos (rango, SNMP, identificación)."""

from __future__ import annotations

from app.core import discovery as d


def check(problems: list[str], name: str, got, want) -> None:
    ok = got == want
    print(f"  {'ok ' if ok else 'FALLO'} {name}: {got!r}")
    if not ok:
        problems.append(f"{name}: {got!r} (esperado {want!r})")


def test_ranges(problems: list[str]) -> None:
    print("rangos:")
    check(problems, "inicio,fin", d.parse_target_range("192.168.1.1,192.168.1.254")[:1]
          + d.parse_target_range("192.168.1.1,192.168.1.254")[-1:],
          ["192.168.1.1", "192.168.1.254"])
    check(problems, "inicio,fin cuenta",
          len(d.parse_target_range("192.168.1.1,192.168.1.254")), 254)

    check(problems, "guion corto", d.parse_target_range("192.168.1.1-3"),
          ["192.168.1.1", "192.168.1.2", "192.168.1.3"])

    check(problems, "guion largo", d.parse_target_range("192.168.1.5-192.168.1.7"),
          ["192.168.1.5", "192.168.1.6", "192.168.1.7"])

    check(problems, "cidr /30", d.parse_target_range("192.168.1.0/30"),
          ["192.168.1.1", "192.168.1.2"])

    check(problems, "lista", d.parse_target_range("10.0.0.5, 10.0.0.9,10.0.0.5"),
          ["10.0.0.5", "10.0.0.9"])

    check(problems, "una", d.parse_target_range("10.0.0.7"), ["10.0.0.7"])

    check(problems, "invertido", d.parse_target_range("192.168.1.9-192.168.1.5"),
          ["192.168.1.5", "192.168.1.6", "192.168.1.7", "192.168.1.8", "192.168.1.9"])

    check(problems, "vacío", d.parse_target_range("  "), [])

    try:
        d.parse_target_range("10.0.0.1,10.0.0.1")  # 1 host, ok
        print("  ok  rango de 1")
    except ValueError as exc:
        problems.append(f"rango de 1: {exc}")

    try:
        d.parse_target_range("10.0.0.0/8")
        problems.append("debería rechazar /8 (demasiadas direcciones)")
    except ValueError:
        print("  ok  rechaza /8")


def test_ber(problems: list[str]) -> None:
    print("codec SNMP:")
    # OID bien conocida
    check(problems, "encode sysDescr",
          d._decode_oid(d._encode_oid("1.3.6.1.2.1.1.1.0")[2:]),
          "1.3.6.1.2.1.1.1.0")
    check(problems, "encode entero grande",
          d._decode_int(d._encode_int(1234567)[2:]), 1234567)
    check(problems, "encode negativo",
          d._decode_int(d._encode_int(-5)[2:]), -5)

    # Construir y parsear una respuesta simulada
    oids = ["1.3.6.1.2.1.1.1.0", "1.3.6.1.2.1.1.5.0"]
    varbinds = b"".join(
        d._tlv(0x30, d._encode_oid(o) + d._tlv(0x04, v.encode()))
        for o, v in zip(oids, ["GDC SR1000 firmware 1.2.3", "SALA1"])
    )
    pdu = d._tlv(
        0xA2,
        d._encode_int(1) + d._encode_int(0) + d._encode_int(0)
        + d._tlv(0x30, varbinds),
    )
    data = d._tlv(
        0x30, d._encode_int(1) + d._tlv(0x04, b"public") + pdu
    )
    err, values = d._parse_response(data)
    check(problems, "error-status", err, 0)
    check(problems, "varbinds", len(values), 2)
    decoded = {o: d._decode_value(t, v) for o, t, v in values}
    check(problems, "sysDescr", decoded.get(oids[0]),
          "GDC SR1000 firmware 1.2.3")
    check(problems, "sysName", decoded.get(oids[1]), "SALA1")


def test_classify(problems: list[str]) -> None:
    print("identificación:")
    cases = [
        ("GDC SR1000 Server Board", "GDC"),
        ("Dolby DSS220 Digital Cinema Server", "Dolby/Doremi"),
        ("Doremi DCP2000 IMB", "Dolby/Doremi"),
        ("Dolby CAT745 Cinema Media Server", "Dolby/Doremi"),
        ("Qube CineServer Pro", "Qube"),
        ("Barco ICAP-S3 4K", "Barco"),
        ("Christie CP4230 projector", "Christie"),
        ("Sony SRX-R510", "Sony"),
        ("Linux router generico", ""),
    ]
    for text, want in cases:
        check(problems, f"vendor «{text[:28]}»", d.classify_vendor(text), want)

    check(problems, "serie S/N",
          d.extract_serial("Cinema Server S/N SR0000 rev 2"), "SR0000")
    check(problems, "serie CAT745",
          d.extract_serial("serial=CAT745-0000XXXX"), "CAT745-0000XXXX")
    check(problems, "sin serie", d.extract_serial("nothing here"), "")
    # Regresión: «SNMP4J-Agent» no es una serie (bug en vivo: un aparato
    # con ese sysDescr rellenaba la columna de serie con «MP4J-Agent»).
    check(problems, "SNMP4J-Agent no es serie",
          d.extract_serial("SNMP4J-Agent/3.1.7 Linux"), "")
    check(problems, "SN con dos puntos",
          d.extract_serial("SN: SR0000"), "SR0000")
    check(problems, "SN con espacio",
          d.extract_serial("SN SR0000"), "SR0000")
    check(problems, "Serie con espacio",
          d.extract_serial("Serie H0000000"), "H0000000")
    check(problems, "SNMP normal no ralla",
          d.extract_serial("SNMPv2c agent for SR1000 S/N SR0000"), "SR0000")

    check(problems, "producto GDC",
          d._guess_product("GDC SR1000 Server Board v1.2", "GDC"), "SR1000")
    check(problems, "producto Dolby",
          d._guess_product("Dolby CAT745 Cinema Media Server", "Dolby/Doremi"),
          "CAT745")
    check(problems, "software",
          d._guess_software("GDC SR1000 version 1.2.3 build 7"), "1.2.3")


def test_fingerprint(problems: list[str]) -> None:
    print("huella digital:")
    check(problems, "Dolby por PostgreSQL",
          d.fingerprint_ports([21, 22, 80, 5432, 5900])[0], "Dolby/Doremi")
    check(problems, "GDC por NFS",
          d.fingerprint_ports([21, 22, 80, 2049, 5900, 8080])[0], "GDC")
    check(problems, "GDC por nginx+8080",
          d.fingerprint_ports([80, 8080], {"80": "Server: nginx/1.12.0"})[0],
          "GDC")
    check(problems, "desconocido",
          d.fingerprint_ports([22, 80], {"80": "Server: nginx"})[0], "")
    check(problems, "detalle", d.fingerprint_ports([5432])[2],
          "PostgreSQL embebido (DSS / CAT745 / IMS)")


def main() -> int:
    problems: list[str] = []
    test_ranges(problems)
    test_ber(problems)
    test_classify(problems)
    test_fingerprint(problems)

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
