"""El diálogo de sala explica qué hace cada método de entrega.

Sin esto el operador no sabe qué significa «Directo», «FTP / TMS» o
«Ignorar» y elige a ciegas (queja real: «no entiendo qué es cada cosa»).
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app.config import Settings
from app.db import Database
from app.ui.page_screens import (
    DELIVERY_HINTS, DELIVERY_HINTS_DIRECT_DOLBY, DELIVERY_HINTS_DIRECT_GDC,
    DELIVERY_LABELS,
)


def check(problems: list[str], name: str, got, want) -> None:
    ok = got == want
    print(f"  {'ok ' if ok else 'FALLO'} {name}: {got!r}")
    if not ok:
        problems.append(f"{name}: {got!r} (esperado {want!r})")


def main() -> int:
    problems: list[str] = []
    app = QApplication.instance() or QApplication(sys.argv)

    from app.ui.main_window import MainWindow
    from app.ui.theme import apply_theme

    apply_theme(app)
    tmp = Path(tempfile.mkdtemp(prefix="cinekey_methodhint_"))
    db = Database(tmp / "t.db")
    db.init_schema()
    settings = Settings(tmp / "s.json")
    MainWindow.onboarding_auto = False
    win = MainWindow(db=db, settings=settings)

    from app.ui.page_screens import ScreenDialog

    dlg = ScreenDialog(win)

    print("cada método tiene su texto:")
    for key in DELIVERY_LABELS:
        check(problems, f"pista de {key}",
              bool(DELIVERY_HINTS.get(key).strip()), True)

    print("el texto cambia al cambiar de método:")
    seen = {}
    for i, key in enumerate(DELIVERY_LABELS):
        dlg.method.setCurrentIndex(i)
        text = dlg.method_hint.text()
        seen[key] = text
        # El «directo» se explica según la marca de la sala (Dolby o GDC).
        esperado = (DELIVERY_HINTS_DIRECT_DOLBY if key == "direct"
                    else DELIVERY_HINTS[key])
        check(problems, f"pista visible en {key}",
              text == esperado or text.startswith(esperado), True)
    check(problems, "los textos no son todos iguales",
          len(set(seen.values())) == len(DELIVERY_LABELS), True)

    print("significado comprobado:")
    check(problems, "direct habla de confirmar",
          "confirmar" in seen["direct"], True)
    check(problems, "el directo de un GDC habla de FTP intermedio",
          "FTP intermedio" in DELIVERY_HINTS_DIRECT_GDC, True)
    check(problems, "ftp habla de TMS",
          "TMS" in seen["ftp"], True)
    check(problems, "ignore habla de mover a mano",
          "a mano" in seen["ignore"], True)

    print("recomendación por marca (un solo «Directo al equipo»):")
    dlg.vendor.setCurrentText("GDC")
    dlg.method.setCurrentIndex(list(DELIVERY_LABELS).index("ignore"))
    dlg._sync_method()   # en la app lo hace la señal de cambio de método
    check(problems, "GDC + ignorar sugiere el directo",
          "lo recomendado es «Directo al equipo GDC»" in dlg.method_hint.text(),
          True)
    # El nombre de la marca se ve en la opción del directo (con «Ignorar»
    # elegido, la caja muestra «Ignorar», que es lo correcto).
    idx_direct = next(i for i in range(dlg.method.count())
                      if dlg.method.itemData(i) == "direct")
    check(problems, "el desplegable lo llama GDC",
          "Directo al equipo GDC" in dlg.method.itemText(idx_direct), True)
    dlg.method.setCurrentIndex(list(DELIVERY_LABELS).index("direct"))
    check(problems, "GDC + directo sin repetir",
          "lo recomendado" in dlg.method_hint.text(), False)
    check(problems, "el directo de un GDC explica el FTP intermedio",
          "FTP intermedio" in dlg.method_hint.text(), True)
    dlg.vendor.setCurrentText("Dolby/Doremi")
    check(problems, "el mismo directo en Dolby se llama Dolby",
          "Directo al equipo Dolby" in dlg.method.itemText(idx_direct), True)
    check(problems, "y explica el SOAP",
          "SOAP" in dlg.method_hint.text(), True)
    check(problems, "no queda ninguna opción «GDC» aparte",
          any("GDC" in dlg.method.itemText(i) and "Directo" in dlg.method.itemText(i)
              and dlg.method.itemData(i) != "direct"
              for i in range(dlg.method.count())), False)

    print("ayuda en el propio desplegable (tooltip):")
    idx = list(DELIVERY_LABELS).index("direct")
    tip = dlg.method.itemData(idx, Qt.ItemDataRole.ToolTipRole)
    check(problems, "tooltip del método direct", bool(tip) and "Dolby" in tip, True)

    dlg.close()
    win.close()
    db.close()

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
