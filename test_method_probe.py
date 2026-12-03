"""Sondeo de método de entrega: por defecto el de la marca, y botón que comprueba.

Responde a la petición real: «que por defecto sea el más apropiado por marca,
y si no, un test para saber cuál es el adecuado». Todo el sondeo es de solo
lectura (GET_PLAYBACK_STATUS, SOAP sin certificado, FTP sin subir nada).
"""

from __future__ import annotations

import sys

from app.core import gdc_sms as g
from app.core import method_probe as mp
from app.ui.page_screens import DELIVERY_LABELS, default_method

from test_gdc_sms import FakeGdc, _cmd_of, _make_certs


def check(problems: list[str], name: str, got, want) -> None:
    ok = got == want
    print(f"  {'ok ' if ok else 'FALLO'} {name}: {got!r}")
    if not ok:
        problems.append(f"{name}: {got!r} (esperado {want!r})")


class FakePlayback(FakeGdc):
    """Equipo falso que además responde GET_PLAYBACK_STATUS (parado)."""

    def _reply(self, cmd: str) -> bytes:
        if _cmd_of(cmd) == "GET_PLAYBACK_STATUS":
            body = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<response status="OK" version="2.2">'
                '<status state="STOPPED"/></response>'
            )
            payload = body.encode("utf-8")
            return g._RESPONSE_HEADER + g.encode_length(len(payload)) + payload
        return super()._reply(cmd)


def test_default(problems: list[str]) -> None:
    print("método por defecto según la marca:")
    # Un solo «Directo al equipo»: el protocolo lo pone la marca.
    check(problems, "GDC → directo", default_method("GDC"), "direct")
    check(problems, "Dolby/Doremi → direct", default_method("Dolby/Doremi"),
          "direct")
    check(problems, "marca desconocida → ignorar (nunca entrega a ciegas)",
          default_method("Qube"), "ignore")
    check(problems, "sin marca → ignorar", default_method(""), "ignore")


def test_probe_gdc(problems: list[str]) -> None:
    print("sondeo GDC (protocolo real contra equipo falso):")
    leaf, chain = _make_certs()
    server = FakePlayback(leaf, chain)
    try:
        item = mp.probe_gdc("127.0.0.1", port=server.port)
        check(problems, "el protocolo GDC responde", item.ok, True)
        check(problems, "cuenta en qué puerto", str(server.port) in item.detail,
              True)
        check(problems, "dice el estado de reproducción",
              "STOPPED" in item.detail, True)
        check(problems, "marca el método gdc", item.method, "gdc")
    finally:
        server.close()

    # Nada escuchando en el puerto 1 → tiene que fallar sin lanzar excepción.
    item = mp.probe_gdc("127.0.0.1", port=1, timeout=1.0)
    check(problems, "equipo caído no lanza", item.ok, False)
    check(problems, "equipo caído explica", "1" in item.detail, True)


def test_probe_dolby(problems: list[str]) -> None:
    print("sondeo Dolby (SOAP):")
    # Puerto cerrado → «no se pudo conectar».
    item = mp.probe_dolby("127.0.0.1", port=1, timeout=1.0)
    check(problems, "puerto cerrado → no vale", item.ok, False)
    check(problems, "marca el método direct", item.method, "direct")
    check(problems, "puerto cerrado explica", bool(item.detail), True)


def test_probe_ftp(problems: list[str]) -> None:
    print("sondeo FTP:")
    item = mp.probe_ftp("")
    check(problems, "sin servidor → no vale", item.ok, False)
    check(problems, "sin servidor explica",
          "configurado" in item.detail, True)


def test_recommend(problems: list[str]) -> None:
    print("recomendación:")
    ok_gdc = mp.Probe("gdc", True, "protocolo GDC activo")
    ok_ftp = mp.Probe("ftp", True, "conectado")
    ok_ignore = mp.Probe("ignore", True, "siempre")
    bad_direct = mp.Probe("direct", False, "no responde")

    check(problems, "marca GDC + GDC disponible → directo (el suyo)",
          mp.recommend([ok_gdc, bad_direct, ok_ftp, ok_ignore], "GDC"), "direct")
    check(problems, "marca Dolby + direct disponible → direct",
          mp.recommend([mp.Probe("direct", True, "SOAP activo"), ok_ftp,
                        ok_ignore], "Dolby/Doremi"),
          "direct")
    check(problems, "marca desconocida + solo FTP → ftp",
          mp.recommend([bad_direct, mp.Probe("gdc", False, "no"),
                        ok_ftp, ok_ignore], "Qube"), "ftp")
    check(problems, "todo falla → ignorar",
          mp.recommend([bad_direct, mp.Probe("gdc", False, "no"),
                        mp.Probe("ftp", False, "no")], "Qube"), "ignore")
    check(problems, "marca GDC sin GDC disponible → cae en direct",
          mp.recommend([mp.Probe("direct", True, "SOAP"),
                        mp.Probe("gdc", False, "no"),
                        ok_ignore], "GDC"), "direct")


def test_solo_la_marca(problems: list[str]) -> None:
    """El sondeo prueba el protocolo de la marca; el otro solo si aquél falla.

    Queja real: «si el equipo está configurado como Dolby, ¿para qué comprueba
    GDC?» — y encima salía un `WinError 10061` largo que asustaba.
    """
    print("sondeo: solo el protocolo de la marca (puertos cerrados, sin red):")
    seen: list[str] = []

    def track(text: str) -> None:
        seen.append(text)

    for vendor, first, second in (
        ("Dolby/Doremi", "direct", "gdc"),
        ("GDC", "gdc", "direct"),
    ):
        seen.clear()
        results = mp.probe("127.0.0.1", vendor, gdc_port=1, dolby_port=1,
                           progress=track)
        methods = [r.method for r in results]
        check(problems, f"{vendor}: prueba {first} primero", methods[0], first)
        check(problems, f"{vendor}: la otra marca también (falló la suya)",
              methods[1], second)
        check(problems, f"{vendor}: 4 resultados", len(results), 4)
        check(problems, f"{vendor}: se dice en el progreso",
              any("Dolby" in s or "GDC" in s for s in seen), True)
        for item in results:
            check(problems, f"{vendor}: detalle corto ({item.method})",
                  "WinError" in item.detail or "Traceback" in item.detail, False)

    print("marca desconocida: se prueban los dos (para saber qué hay):")
    results = mp.probe("127.0.0.1", "Qube", gdc_port=1, dolby_port=1)
    check(problems, "marca desconocida: gdc y direct",
          [r.method for r in results[:2]], ["gdc", "direct"])


def test_aviso_marca_cambiada(problems: list[str]) -> None:
    """Si la ficha dice Dolby pero contesta el GDC, se avisa en el detalle."""
    print("aviso: la marca de la ficha no es la del equipo:")
    results = [
        mp.Probe("direct", False, "puerto 8080: conexión rechazada"),
        mp.Probe("gdc", True, "protocolo GDC activo en 49153"),
        mp.Probe("ftp", False, "sin servidor FTP configurado"),
        mp.Probe("ignore", True, "siempre"),
    ]
    mp._apply_vendor_hint(results, "Dolby/Doremi")
    gdc = results[1].detail
    check(problems, "avisa del cambio de marca", "la ficha dice" in gdc, True)
    check(problems, "dice qué protocolo contesta", "Dolby" in gdc, True)
    check(problems, "la ficha se queda en directo (es el mismo método)",
          mp.recommend(results, "Dolby/Doremi"), "direct")
    # Si la marca acierta, no se avisa de nada raro.
    results[0] = mp.Probe("direct", True, "SOAP Dolby activo en 8080")
    results[1] = mp.Probe("gdc", False, "puerto 49153: conexión rechazada")
    mp._apply_vendor_hint(results, "Dolby/Doremi")
    check(problems, "sin aviso cuando la marca acierta",
          "la ficha dice" in results[1].detail, False)
    check(problems, "marca confirmada", "método de la marca" in results[0].detail,
          True)


def test_errores_cortos(problems: list[str]) -> None:
    print("errores de red en corto (sin el volcado de Python):")
    refused = OSError(10061, "No connection could be made because the target "
                             "machine actively refused it")
    refused.winerror = 10061
    check(problems, "10061 → conexión rechazada", mp.short_error(refused),
          "conexión rechazada")
    check(problems, "timeout → sin respuesta",
          mp.short_error(TimeoutError("timed out")),
          "sin respuesta (tiempo agotado)")
    check(problems, "texto de urllib → sin respuesta",
          mp.short_error(OSError("<urlopen error timed out>")),
          "sin respuesta (tiempo agotado)")
    check(problems, "otro error → su primera línea, sin volcado",
          mp.short_error(OSError("algo raro\nsegunda línea")), "algo raro")
    item = mp.probe_gdc("127.0.0.1", port=1, timeout=1.0)
    check(problems, "probe_gdc no muestra WinError",
          "WinError" in item.detail, False)


def test_dialog_default(problems: list[str]) -> None:
    """El diálogo arranca con el método de la marca y no pisa al operador."""
    import tempfile
    from pathlib import Path

    from PySide6.QtWidgets import QApplication

    from app.config import Settings
    from app.db import Database
    from app.ui.main_window import MainWindow
    from app.ui.page_screens import ScreenDialog
    from app.ui.theme import apply_theme

    app = QApplication.instance() or QApplication(sys.argv)
    apply_theme(app)
    tmp = Path(tempfile.mkdtemp(prefix="cinekey_probe_"))
    db = Database(tmp / "t.db")
    db.init_schema()
    settings = Settings(tmp / "s.json")
    MainWindow.onboarding_auto = False
    win = MainWindow(db=db, settings=settings)

    print("el diálogo arranca con el método de la marca:")
    dlg = ScreenDialog(win)
    check(problems, "marca por defecto (Dolby) → directo",
          dlg.method.currentData(), "direct")
    dlg.vendor.setCurrentText("GDC")
    check(problems, "cambiar a GDC mantiene el directo",
          dlg.method.currentData(), "direct")
    check(problems, "y el desplegable lo llama GDC",
          "GDC" in dlg.method.currentText(), True)
    dlg.vendor.setCurrentText("Qube")
    check(problems, "marca sin método propio → ignorar",
          dlg.method.currentData(), "ignore")

    print("si el operador elige a mano, la marca ya no lo toca:")
    dlg.vendor.setCurrentText("Dolby/Doremi")
    idx = list(DELIVERY_LABELS).index("ftp")
    dlg.method.setCurrentIndex(idx)   # elección manual
    dlg.vendor.setCurrentText("GDC")
    check(problems, "no se pisa la elección manual",
          dlg.method.currentData(), "ftp")

    print("tras el sondeo, el formulario se queda con lo recomendado:")
    import app.ui.page_screens as ps

    class FakeResults:
        """Sondeo simulado: el equipo contesta por GDC, no por Dolby."""

        @staticmethod
        def probe(ip, vendor, ftp=None, progress=None):
            return [
                mp.Probe("direct", False, "puerto 8080: conexión rechazada"),
                mp.Probe("gdc", True, "protocolo GDC activo en 49153"),
                mp.Probe("ftp", False, "sin servidor FTP configurado"),
                mp.Probe("ignore", True, "siempre"),
            ]

        @staticmethod
        def recommend(results, vendor=""):
            return mp.recommend(results, vendor)

    saved_probe, saved_worker, saved_box = ps.method_probe, ps.worker, ps.QMessageBox
    shown: list[str] = []
    ps.method_probe = FakeResults
    ps.worker = type("W", (), {"launch": staticmethod(
        lambda parent, job, done, failed: done(job(lambda _t: None)))})()
    ps.QMessageBox = type("B", (), {
        "information": staticmethod(lambda *a, **k: shown.append(a[2])),
        "warning": staticmethod(lambda *a, **k: shown.append(a[2])),
    })
    try:
        dlg2 = ScreenDialog(win)
        dlg2.ip.setText("192.168.1.99")
        dlg2.vendor.setCurrentText("Dolby/Doremi")    # ficha dice Dolby
        # el operador ya había elegido otro método a mano
        dlg2._set_method("ftp")
        dlg2._method_user_set = True
        dlg2._probe_method()
        check(problems, "deja seleccionado el directo de la sala",
              dlg2.method.currentData(), "direct")
        text = "\n".join(shown)
        # Antes (Dolby) estaba «FTP»; ahora el sondeo ha puesto el directo.
        check(problems, "lo explica en el mensaje",
              "he puesto" in text and "Directo" in text, True)
        check(problems, "dice qué protocolo contesta el equipo",
              "protocolo GDC activo" in text, True)
        dlg2.close()
    finally:
        ps.method_probe, ps.worker, ps.QMessageBox = saved_probe, saved_worker, saved_box

    dlg.close()
    win.close()
    db.close()


def main() -> int:
    problems: list[str] = []
    test_default(problems)
    test_probe_gdc(problems)
    test_probe_dolby(problems)
    test_probe_ftp(problems)
    test_recommend(problems)
    test_solo_la_marca(problems)
    test_aviso_marca_cambiada(problems)
    test_errores_cortos(problems)
    test_dialog_default(problems)

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
