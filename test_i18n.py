"""Multiidioma: español por defecto, inglés con apply() y selector de idioma.

Garantiza las tres reglas del multiidioma de CineKey:

  1. Sin traductor instalado, `tr()` devuelve el español (la suite entera
     y quien solo hable español ven siempre español).
  2. Con `apply(..., language="en")` y el `.qm` presente, `tr()` traduce.
  3. Al terminar el test se vuelve al español: no se puede quedar un
     traductor colgado para el resto de la suite.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.config import Settings
from app import i18n


def check(problems: list[str], name: str, got, want) -> None:
    ok = got == want
    print(f"  {'ok ' if ok else 'FALLO'} {name}: {got!r}")
    if not ok:
        problems.append(f"{name}: {got!r} (esperado {want!r})")


def main() -> int:
    problems: list[str] = []
    app = QApplication.instance() or QApplication(sys.argv)
    tmp = Path(tempfile.mkdtemp(prefix="cinekey_i18n_"))

    print("español por defecto (sin apply):")
    check(problems, "tr sin traductor", i18n.tr("Ajustes guardados"),
          "Ajustes guardados")
    check(problems, "idioma por defecto", i18n.current(), "es")

    print("los ficheros de traducción existen y son completos:")
    qm = Path(__file__).resolve().parent / "i18n" / "cinekey_en.qm"
    check(problems, "existe cinekey_en.qm", qm.exists(), True)
    ts = Path(__file__).resolve().parent / "i18n" / "cinekey_en.ts"
    if ts.exists():
        body = ts.read_text(encoding="utf-8")
        check(problems, "cinekey_en.ts sin unfinished",
              body.count('type="unfinished"'), 0)

    print("resolve() elige el idioma:")
    s = Settings(tmp / "s.json")
    check(problems, "auto por defecto", i18n.resolve(s), "es")  # sistema = ES
    s.set("language", "en")
    check(problems, "explícito en", i18n.resolve(s), "en")
    s.set("language", "es")
    check(problems, "explícito es", i18n.resolve(s), "es")
    s.set("language", "xx")
    check(problems, "idioma desconocido cae a es", i18n.resolve(s), "es")

    print("apply() con inglés traduce:")
    s.set("language", "en")
    lang = i18n.apply(app, s)
    check(problems, "apply devuelve en", lang, "en")
    check(problems, "tr en inglés", i18n.tr("Ajustes guardados"),
          "Settings saved")
    check(problems, "tr de etiqueta", i18n.tr("Todas las salas"),
          "All screens")
    # Las constantes de módulo se evalúan al importar (main.py lo hace tras
    # apply): aquí comprobamos solo el tr() en caliente.
    check(problems, "formato conservado",
          i18n.tr("{v0} KDM nuevos").format(v0=3), "3 new KDMs")

    print("las constantes de módulo se traducen al importar con el idioma ya puesto:")
    from app.ui.page_logs import LEVEL_LABELS          # noqa: PLC0415
    from app.ui.main_window import NAV                 # noqa: PLC0415
    check(problems, "LEVEL_LABELS en", LEVEL_LABELS["info"], "Info")
    check(problems, "NAV en", NAV[0][1], "●  Home")

    print("apply() con español quita el traductor:")
    s.set("language", "es")
    lang = i18n.apply(app, s)
    check(problems, "apply devuelve es", lang, "es")
    check(problems, "tr de nuevo en español", i18n.tr("Ajustes guardados"),
          "Ajustes guardados")

    print("el selector de Ajustes usa los idiomas publicados:")
    check(problems, "LANGS tiene es y en", sorted(i18n.LANGS), ["en", "es"])

    # Siempre se restaura el español para el resto de la suite.
    i18n.apply(app, Settings(tmp / "s.json"))

    if problems:
        print(f"\nFALLOS: {len(problems)}")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("\nTEST i18n: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
