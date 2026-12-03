"""Regresión: reintento automático de entregas fallidas (sin tocar la red).

El cine se queda con KDM en «Error de entrega» cuando el proyector estaba
apagado o la IMB sin alimentar (HTTP 500 «Could not send license»), y antes
se quedaban ahí para siempre: nadie las reintentaba.

Aquí se prueba solo la **selección** de candidatas (sin entregar nada):
  · reintenta las fallidas vigentes y de una sala que entrega,
  · respeta el margen entre intentos (5 rápidos y luego cada 12 h),
  · no reintenta errores permanentes (XML perdido, sin sala, ya caducada),
  · no toca salas apagadas, ni KDMs ya entregadas o pendientes,
  · respeta el tope por pasada y ordena por caducidad.
"""

from __future__ import annotations

import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core import delivery
from app.db import Database


def iso(delta_hours: float) -> str:
    moment = datetime.now(timezone.utc) + timedelta(hours=delta_hours)
    return moment.isoformat(timespec="seconds")


def add_screen(db: Database, name: str, method: str = "direct",
               enabled: int = 1) -> int:
    return db.execute(
        "INSERT INTO screens (name, ip, delivery_method, enabled, cert_cn) "
        "VALUES (?, '10.0.0.1', ?, ?, ?)",
        (name, method, enabled, f"CN-{name}"),
    )


def add_kdm(db: Database, title: str, screen_id: int | None, status: str,
            valid_to: str | None = None) -> int:
    return db.execute(
        "INSERT INTO kdms (kdm_uuid, cpl_uuid, title, filename, target_cn, "
        "screen_id, status, valid_to) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (f"u-{title}", f"c-{title}", title, f"{title}.xml", "CN", screen_id,
         status, valid_to if valid_to is not None else iso(24 * 30)),
    )


def add_delivery(db: Database, kdm_id: int, screen_id: int | None,
                 when: str, detail: str, status: str = "error") -> None:
    db.execute(
        "INSERT INTO deliveries (kdm_id, screen_id, attempted_at, status, detail) "
        "VALUES (?, ?, ?, ?, ?)",
        (kdm_id, screen_id, when, status, detail),
    )


def main() -> int:
    problems: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="cinekey_retry_"))
    try:
        db = Database(tmp / "t.db")
        db.init_schema()

        sala = add_screen(db, "Sala 1")
        sala_off = add_screen(db, "Sala 2", enabled=0)
        sala_ignore = add_screen(db, "Sala 3", method="ignore")

        # 1) fallida normal, intento hace 3 h → candidata
        ok1 = add_kdm(db, "Vieja", sala, "failed", iso(24 * 10))
        add_delivery(db, ok1, sala, iso(-3), "SOAP falló: HTTP Error 500")

        # 2) fallida recién intentada (5 min) → espera su turno
        pronto = add_kdm(db, "Pronto", sala, "failed", iso(24 * 10))
        add_delivery(db, pronto, sala, iso(-5 / 60), "HTTP Error 500")

        # 3) tras los 5 intentos rápidos se sigue probando cada 12 h:
        #    - última hace 20 h → ya toca
        gastada = add_kdm(db, "Gastada", sala, "failed", iso(24 * 10))
        for n in range(delivery.RETRY_FAILED_MAX):
            add_delivery(db, gastada, sala, iso(-(20 + n)), "HTTP Error 500")
        #    - última hace 2 h → aún en espera
        gastada_reciente = add_kdm(db, "GastadaReciente", sala, "failed",
                                   iso(24 * 10))
        for n in range(delivery.RETRY_FAILED_MAX):
            add_delivery(db, gastada_reciente, sala, iso(-(2 + n)),
                         "HTTP Error 500")

        # 4) error permanente: el XML ya no está
        perdida = add_kdm(db, "SinXml", sala, "failed", iso(24 * 10))
        add_delivery(db, perdida, sala, iso(-3),
                     "No se encuentra el XML: data/inbox/x.xml")

        # 5) caducada
        caduca = add_kdm(db, "Caduca", sala, "failed", iso(-2))
        add_delivery(db, caduca, sala, iso(-3), "HTTP Error 500")

        # 6) sala apagada / sala con entrega desactivada
        off = add_kdm(db, "Apagada", sala_off, "failed", iso(24 * 10))
        add_delivery(db, off, sala_off, iso(-3), "HTTP Error 500")
        ign = add_kdm(db, "Ignorada", sala_ignore, "failed", iso(24 * 10))
        add_delivery(db, ign, sala_ignore, iso(-3), "HTTP Error 500")

        # 7) estados que no se reintentan
        entregada = add_kdm(db, "Entregada", sala, "delivered", iso(24 * 10))
        pendiente = add_kdm(db, "Pendiente", sala, "matched", iso(24 * 10))
        sin_sala = add_kdm(db, "SinSala", None, "failed", iso(24 * 10))
        add_delivery(db, sin_sala, None, iso(-3), "HTTP Error 500")

        # 8) otra fallida vigente, caduca antes → debe ir primero
        urgente = add_kdm(db, "Urgente", sala, "failed", iso(24 * 2))
        add_delivery(db, urgente, sala, iso(-4), "HTTP Error 500")

        candidates = delivery.retry_candidates(db)
        print(f"candidatas: {candidates}")
        expected = {ok1, urgente, gastada}
        if set(candidates) != expected:
            problems.append(f"esperaba {expected}, llegó {set(candidates)}")
        if gastada_reciente in candidates:
            problems.append("reintenta una gastada antes de las 12 h")
        if candidates and candidates[0] != urgente:
            problems.append("no prioriza la que caduca antes")

        # 9) el botón manual salta la espera y también el tope de 5
        manual = delivery.retry_candidates(db, ignore_wait=True)
        print(f"reintento manual: {manual}")
        if gastada_reciente not in manual:
            problems.append("el reintento manual no incluye una gastada reciente")

        # 9) tope por pasada
        limited = delivery.retry_candidates(db, limit=1)
        print(f"con tope 1: {limited}")
        if len(limited) != 1:
            problems.append(f"el tope por pasada no se respeta: {limited}")

        # 10) una vez reintentada (ahora) deja de ser candidata
        add_delivery(db, ok1, sala, iso(0), "HTTP Error 500")
        candidates = delivery.retry_candidates(db)
        print(f"tras reintentar la vieja: {candidates}")
        if ok1 in candidates:
            problems.append("reintenta en la misma pasada otra vez")

        # 11) entregada/pendiente nunca entran
        for kid in (entregada, pendiente):
            if kid in candidates:
                problems.append(f"reintenta un KDM que no está fallido: {kid}")

        # 12) una KDM que el equipo ya tiene (vigencia futura) cuenta como
        #     entregada y no se reintenta cada pasada
        from app.core import maintenance
        futura = add_kdm(db, "Futura", sala, "failed", iso(24 * 40))
        db.execute("UPDATE kdms SET delivery_msg = ? WHERE id = ?", (
            "SOAP falló tras 3 intentos: el equipo tiene la KDM pero en estado "
            "«FUTURE». Aviso CAT745: para que la sala reciba la KDM el "
            "proyector debe estar encendido y la IMB alimentada", futura))
        add_delivery(db, futura, sala, iso(-5), "FUTURE")
        if futura not in delivery.retry_candidates(db, limit=1000):
            problems.append("la FUTURE no entra en la prueba")
        arregladas = maintenance.mark_future_delivered(db)
        print(f"KDM con vigencia futura pasadas a entregadas: {arregladas}")
        if arregladas != 1:
            problems.append(f"esperaba 1 arreglada, llegó {arregladas}")
        estado = db.scalar("SELECT status FROM kdms WHERE id = ?", (futura,))
        print(f"  estado de la futura: {estado}")
        if estado != "delivered":
            problems.append(f"la futura sigue en {estado}")
        if futura in delivery.retry_candidates(db, limit=1000):
            problems.append("la futura sigue siendo candidata a reintento")
        # no toca las fallidas de verdad
        if db.scalar("SELECT status FROM kdms WHERE id = ?", (ok1,)) != "failed":
            problems.append("mark_future_delivered tocó una fallida normal")

        # 13) tope por defecto: un cine entero (200 fallidas) en una pasada
        print("tope por defecto para un cine entero:")
        print(f"  RETRY_FAILED_PER_RUN = {delivery.RETRY_FAILED_PER_RUN}")
        if delivery.RETRY_FAILED_PER_RUN < 200:
            problems.append(
                f"con 200 fallidas haría falta más de una pasada: "
                f"{delivery.RETRY_FAILED_PER_RUN}")
        big = add_screen(db, "Sala 4")
        masivas = [add_kdm(db, f"Masiva {n}", big, "failed", iso(24 * 30))
                   for n in range(260)]
        for kid in masivas:
            add_delivery(db, kid, big, iso(-3), "HTTP Error 500")
        picked = delivery.retry_candidates(db)
        print(f"  candidatas con el tope por defecto: {len(picked)}")
        if len(picked) != len(masivas) + 2:   # las 260 + «Gastada» + «Urgente»
            problems.append(f"el tope por defecto no se aplica: {len(picked)}")

        # 14) el tope se puede ajustar desde los ajustes (sin reiniciar)
        from app.config import Settings
        ajustes = Settings(tmp / "s.json")
        ajustes.set("retry_failed_per_run", 17)
        visto: dict = {}
        original = delivery.retry_candidates

        def espia(database, limit=delivery.RETRY_FAILED_PER_RUN):
            visto["limit"] = limit
            return []

        delivery.retry_candidates = espia
        try:
            delivery.retry_failed(db, ajustes)
        finally:
            delivery.retry_candidates = original
        print(f"  tope leído de los ajustes: {visto.get('limit')}")
        if visto.get("limit") != 17:
            problems.append(f"no respeta el tope de los ajustes: {visto}")

        db.close()

        if problems:
            for p in problems:
                print(f"FALLO: {p}")
            return 1
        print("RESULTADO: OK")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
