"""Test: «Comprobar» no puede dar por buenas ni por malas lo que no sabe.

El caso real: unas KDMs borradas a mano en una sala. CineKey las seguía
enseñando como entregadas porque el equipo aceptó el envío y luego la KDM
desapareció. La comprobación es solo lectura y distingue tres cosas:
  · presente  → el equipo la tiene (el licenseId de la entrega está en su lista)
  · missing   → el equipo lista licencias y esa no está
  · unknown   → no se pudo leer (equipo apagado, marca no Dolby, lista vacía)
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.core import delivery  # noqa: E402
from app.db import Database  # noqa: E402

FALLOS: list[str] = []
LID = "urn:uuid:1111-2222"


def _db() -> Database:
    tmp = Path(tempfile.mkdtemp(prefix="ck_ver_"))
    db = Database(tmp / "t.db")
    db.init_schema()
    return db


def _sala(db: Database, nombre: str, vendor: str, ip: str) -> int:
    db.execute(
        "INSERT INTO screens (name, vendor, ip, delivery_method) VALUES (?,?,?,?)",
        (nombre, vendor, ip, "direct"),
    )
    return int(db.one("SELECT id FROM screens ORDER BY id DESC LIMIT 1")["id"])


def _kdm(db: Database, screen_id: int | None) -> int:
    return int(db.save_kdm({
        "kdm_uuid": "u", "cpl_uuid": "cpl-1", "title": "Pelicula_Test",
        "target_cn": "CN", "screen_id": screen_id, "status": "delivered",
        "delivery_msg": f"SOAP 1 sendLicense · licenseId {LID} · "
                        f"{delivery.CONFIRMADO_POR_LECTURA} · licenseStatus OK",
    }))


def _con_lectura(licencias, exc=None):
    def falso(_screen):
        if exc:
            raise exc
        return set(licencias)
    return falso


def main() -> int:
    # 1. Está en el equipo.
    db = _db()
    sid = _sala(db, "Sala 1", "Dolby/Doremi", "10.0.0.1")
    kid = _kdm(db, sid)
    orig = delivery._leer_licencias
    delivery._leer_licencias = _con_lectura([LID, "urn:uuid:otra"])
    r = delivery.verify_delivered(db, None, [kid])
    delivery._leer_licencias = orig
    if len(r["present"]) != 1 or r["missing"]:
        FALLOS.append(f"una KDM que sí está no salió como presente: {r}")
    print("  está en el equipo → presente:", len(r["present"]) == 1)

    # 2. El equipo lista otras y la suya no: falta.
    db = _db()
    sid = _sala(db, "Sala 2", "Dolby/Doremi", "10.0.0.2")
    kid = _kdm(db, sid)
    delivery._leer_licencias = _con_lectura(["urn:uuid:otra", "urn:uuid:mas"])
    r = delivery.verify_delivered(db, None, [kid])
    delivery._leer_licencias = orig
    if len(r["missing"]) != 1:
        FALLOS.append(f"una KDM borrada no salió como missing: {r}")
    print("  borrada del equipo → falta:", len(r["missing"]) == 1)

    # 3. El equipo no responde: no se acusa a nadie (unknown + error).
    db = _db()
    sid = _sala(db, "Sala 3", "Dolby/Doremi", "10.0.0.3")
    kid = _kdm(db, sid)
    delivery._leer_licencias = _con_lectura(None, RuntimeError("sin conexión"))
    r = delivery.verify_delivered(db, None, [kid])
    delivery._leer_licencias = orig
    if r["missing"]:
        FALLOS.append("sin poder leer el equipo se acusó de falta")
    if not r["errors"] or "Sala 3" not in r["errors"][0]:
        FALLOS.append(f"no se explicó por qué no se pudo comprobar: {r['errors']}")
    print("  equipo sin respuesta → no se acusa:", not r["missing"])

    # 4. Equipo que no es Dolby: no se puede comprobar por SOAP.
    db = _db()
    sid = _sala(db, "Sala 4", "GDC", "10.0.0.4")
    kid = _kdm(db, sid)
    r = delivery.verify_delivered(db, None, [kid])
    if len(r["unknown"]) != 1:
        FALLOS.append(f"un equipo no Dolby debería quedar como unknown: {r}")
    print("  equipo GDC → no comprobable:", len(r["unknown"]) == 1)

    # 5. La entrega nueva deja la marca de que se confirmó leyendo el equipo.
    if delivery.CONFIRMADO_POR_LECTURA not in (
            "confirmada leyendo el equipo · licenseStatus OK"):
        FALLOS.append("la marca de confirmación por lectura no cuadra")
    print("  marca de confirmación por lectura:", delivery.CONFIRMADO_POR_LECTURA)

    if FALLOS:
        print("\nFALLOS:")
        for f in FALLOS:
            print("  -", f)
        return 1
    print("\nRESULTADO: OK (comprobar entregas sin falsos avisos)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
