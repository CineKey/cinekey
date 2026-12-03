"""«Entregar pendientes» también reintenta los errores anteriores + reloj.

Lo que se comprueba:
  · con `ignore_wait`, `retry_candidates` devuelve las fallidas que aún
    estaban en espera entre intentos (las que la pasada automática no toca);
  · aun así sigue descartando las que no se arreglan solas (caducadas, XML
    borrado, sin sala, sala apagada);
  · las que agotaron los 5 intentos rápidos ya no se pierden: la automática
    las sigue cada 12 h y «Entregar pendientes» las incluye;
  · el reloj de la barra de estado enseña la hora del equipo y se actualiza.
"""
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    from PySide6.QtWidgets import QApplication

    from app.config import Settings
    from app.core import delivery
    from app.db import Database
    from app.ui.main_window import MainWindow

    fallos: list[str] = []
    tmp = Path(tempfile.mkdtemp(prefix="cinekey_retryall_"))
    db = Database(tmp / "t.db")
    db.init_schema()

    sala = db.save_screen({"name": "Sala 1", "vendor": "Dolby/Doremi",
                           "ip": "192.168.1.11", "delivery_method": "direct",
                           "enabled": 1})
    sala_off = db.save_screen({"name": "Sala 2", "vendor": "Dolby/Doremi",
                               "ip": "192.168.1.12",
                               "delivery_method": "direct", "enabled": 0})

    def kdm(titulo: str, screen_id: int, **extra) -> int:
        base = {"title": titulo, "screen_id": screen_id, "status": "failed",
                "delivery_msg": "no responde", "received_at": "2026-11-24T10:00:00",
                "valid_from": "2026-11-24T00:00:00",
                "valid_to": "2026-12-30T00:00:00",
                "kdm_uuid": f"u-{titulo}"}
        base.update(extra)
        return int(db.save_kdm(base))

    def intento(kid: int, cuando: datetime) -> None:
        db.execute("INSERT INTO deliveries (kdm_id, status, attempted_at, detail) "
                   "VALUES (?, 'error', ?, 'no responde')",
                   (kid, cuando.strftime("%Y-%m-%dT%H:%M:%S")))

    ahora = datetime.now(timezone.utc)
    # 1. Fallo reciente (hace 1 min): la pasada automática aún no lo toca.
    reciente = kdm("Reciente", sala)
    intento(reciente, ahora - timedelta(minutes=1))
    # 2. Fallo viejo: la automática ya lo tocaría.
    viejo = kdm("Viejo", sala)
    intento(viejo, ahora - timedelta(days=1))
    # 3. Caducado.
    caducado = kdm("Caducado", sala, valid_to="2026-01-01T00:00:00")
    intento(caducado, ahora - timedelta(days=1))
    # 4. Sala apagada.
    apagada = kdm("Apagada", sala_off)
    intento(apagada, ahora - timedelta(days=1))
    # 5. XML borrado: no se arregla solo.
    sinxml = kdm("SinXML", sala, delivery_msg="No se encuentra el XML")
    intento(sinxml, ahora - timedelta(days=1))
    # 6. Intentos agotados: ya no se descartan; se sigue cada 12 h.
    agotado = kdm("Agotado", sala)
    for i in range(delivery.RETRY_FAILED_MAX):
        intento(agotado, ahora - timedelta(days=2, minutes=-i))

    automatico = delivery.retry_candidates(db)
    manual = delivery.retry_candidates(db, ignore_wait=True)
    print(f"  automático: {automatico}")
    print(f"  manual:     {manual}")

    if viejo not in automatico:
        fallos.append("la pasada automática debería coger el fallo viejo")
    if reciente in automatico:
        fallos.append("la pasada automática no debe coger el fallo de hace 1 min")
    if agotado not in automatico:
        fallos.append("la pasada automática debe seguir con una gastada (12 h)")
    if reciente not in manual:
        fallos.append("«Entregar pendientes» debe reintentar el fallo reciente")
    if viejo not in manual:
        fallos.append("«Entregar pendientes» debe reintentar el fallo viejo")
    if agotado not in manual:
        fallos.append("«Entregar pendientes» debe reintentar una gastada")
    for nombre, kid in (("caducado", caducado), ("sala apagada", apagada),
                        ("XML borrado", sinxml)):
        if kid in manual:
            fallos.append(f"«Entregar pendientes» no debe reintentar el {nombre}")
    print("  descartes correctos: caducado, sala apagada, sin XML")

    # --- el reloj de la barra de estado -----------------------------------
    app = QApplication.instance() or QApplication([])
    antes_de_la_ventana = datetime.now()
    win = MainWindow(db, Settings(tmp / "s.json"))
    texto = win.clock.text()
    print(f"  reloj: {texto!r}")
    if not texto:
        fallos.append("el reloj de la barra de estado está vacío")
    else:
        try:
            puesto = datetime.strptime(texto, "%H:%M:%S")
        except ValueError:
            fallos.append(f"el reloj no tiene formato HH:MM:SS: {texto!r}")
        else:
            # Se compara con la hora de antes de crear la ventana: construir
            # la ventana tarda (carga las páginas), y comparar con la de ahora
            # daba un desfase falso.
            # `puesto` es solo la hora: se le pone la fecha de la referencia.
            puesto = puesto.replace(year=antes_de_la_ventana.year,
                                    month=antes_de_la_ventana.month,
                                    day=antes_de_la_ventana.day)
            desfase = abs((puesto - antes_de_la_ventana).total_seconds())
            print(f"  desfase al crearla: {desfase:.1f} s")
            if desfase > 10:
                fallos.append(f"el reloj no da la hora del equipo: {texto}")
    if not win._clock_timer.isActive():
        fallos.append("el reloj no se actualiza solo")
    if not (200 <= win._clock_timer.interval() <= 1000):
        fallos.append(f"intervalo del reloj raro: {win._clock_timer.interval()}")
    win.close()

    print()
    if fallos:
        for f in fallos:
            print(f"FALLO: {f}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
