"""El aviso del CAT745 y el aviso de «proyector apagado» del CAT745.

Comprobado en sala el 23/11/2026 y el 02/12/2026: un CAT745 no recibe la
KDM en proyección ni en standby (solo con el proyector encendido y sin
función). Pero cuando el fallo es local —un XML que no está, un permiso, la
red de este PC— el aviso del proyector despista y no debe salir.
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core import delivery


CAT745 = {
    "vendor": "Dolby/Doremi",
    "model": "CAT745",
    "cert_cn": "SM SPB MDI MDA MDS FMI FMA.Dolby-CAT745-0000XXXX",
    "ip": "192.168.1.51",
}
GDC = {
    "vendor": "GDC",
    "model": "SR-1000",
    "cert_cn": "MD FM SM SPB.SR0000.SR1000.SERVERS.PRODUCTS.CA.GDC-TECH.COM",
    "ip": "192.168.1.11",
}


def main() -> int:
    fallos = []

    # 1. Fallo del equipo (SOAP 500 sin detalle) → sí lleva aviso.
    aviso = delivery._power_hint(CAT745, "HTTP Error 500: Internal Server Error")
    print("  fallo del equipo, aviso:", bool(aviso))
    if "standby" not in aviso:
        fallos.append("el aviso del CAT745 no menciona el standby")
    if "nciend" not in aviso:
        fallos.append("el aviso no dice que hay que encender el proyector")

    # 2. Fichero que no está → sin aviso (el caso del 23/11).
    for error in (
        "[Errno 2] No such file or directory: 'data\\inbox\\20261122\\x.kdm.xml'",
        "No se encuentra el XML de la KDM",
        "[WinError 5] Acceso denegado",
        "[WinError 10061] No se puede establecer una conexión",
    ):
        if delivery._power_hint(CAT745, error):
            fallos.append(f"aviso de más con un fallo local: {error[:40]}")
    print("  fallos locales sin aviso: ok" if not fallos else "  fallos locales: MAL")

    # 3. Una sala que no es CAT745 nunca lleva aviso.
    if delivery._power_hint(GDC, "HTTP Error 500"):
        fallos.append("aviso de CAT745 en una sala GDC")
    print("  GDC sin aviso: ok")

    # 4. La línea corta del Registro también cambia.
    corta = delivery.LOG_POWER_HINT
    print("  línea del Registro:", corta.strip())
    if "standby" not in corta:
        fallos.append("el Registro no menciona el standby")

    # 5. El puerto de la ficha es del protocolo de la marca: al probar el
    #    otro protocolo no se le pasa (se pedía SOAP al puerto de GDC y todo
    #    acababa en «conexión rechazada», sin poder comparar certificados).
    import inspect
    from app.core import cert_sources
    fuente = inspect.getsource(cert_sources.from_player)
    if "proto_port" not in fuente:
        fallos.append("from_player sigue pasando el puerto de la marca al "
                      "otro protocolo")
    print("  puerto por protocolo: ok")

    # 6. El estado de la licencia se lee también como `status` (el CAT745 lo
    #    devuelve así; sin esto, ABOUT_TO_EXPIRE no se reconocía y se añadía
    #    el aviso del proyector a un estado que no tiene que ver).
    fuente = inspect.getsource(delivery._dolby_confirm)
    if 'licenseStatus")' not in fuente or '"status")' not in fuente:
        fallos.append("_dolby_confirm no lee el estado como `status`")
    print("  estado de la licencia (`status`): ok")

    # 7. Los textos de la interfaz ya no dicen «debe estar encendido».
    for name, texto in (
        ("onboarding", Path("app/ui/onboarding.py").read_text("utf-8")),
        ("ficha de sala", Path("app/ui/page_screens.py").read_text("utf-8")),
    ):
        if "proyector debe estar encendido" in texto:
            fallos.append(f"{name} sigue diciendo «debe estar encendido»")
    print("  textos de la interfaz: ok" if not fallos else "  textos: MAL")

    print()
    if fallos:
        for f in fallos:
            print("  FALLO:", f)
        print("RESULTADO: FALLOS")
        return 1
    print("RESULTADO: OK")
    return 0


from pathlib import Path  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
