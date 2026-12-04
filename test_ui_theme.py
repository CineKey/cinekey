"""Tema claro/oscuro: paletas completas, QSS resuelto e iconos."""

from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.config import DEFAULTS  # noqa: E402
from app.ui import icons, theme  # noqa: E402


def main() -> int:
    app = QApplication([])
    problems: list[str] = []

    if DEFAULTS.get("theme") != "light":
        problems.append(f"tema por defecto = {DEFAULTS.get('theme')!r}")
    if "theme_choice_made" not in DEFAULTS:
        problems.append("falta theme_choice_made en DEFAULTS")

    for mode in ("light", "dark"):
        theme.apply_theme(app, mode)
        if theme.current_mode() != mode:
            problems.append(f"apply_theme({mode}) dejó {theme.current_mode()}")
        qss = app.styleSheet()
        if "${" in qss:
            problems.append(f"{mode}: quedan marcadores ${{...}} sin sustituir")
        for key in ("bg", "surface", "text", "accent", "ok", "warn", "err"):
            if not theme.color(key).startswith("#"):
                problems.append(f"{mode}: color {key} inválido")
        if icons.icon("dashboard").isNull():
            problems.append(f"{mode}: icono de Inicio nulo")
        if icons.icon("kdms").isNull():
            problems.append(f"{mode}: icono de KDMs nulo")

    # El oscuro no puede ser el mismo fondo que el claro.
    theme.apply_theme(app, "light")
    light_bg = theme.color("bg")
    theme.apply_theme(app, "dark")
    dark_bg = theme.color("bg")
    if light_bg == dark_bg:
        problems.append("claro y oscuro comparten fondo")

    # «Auto» se resuelve a uno de los dos temas reales.
    theme.apply_theme(app, "auto")
    if theme.current_mode() not in ("light", "dark"):
        problems.append(f"auto resolvió a {theme.current_mode()!r}")

    # La paleta clara conserva los colores históricos (los comparan pruebas).
    theme.apply_theme(app, "light")
    for key, expected in (
        ("ok", "#1a7f37"),
        ("warn", "#9a6700"),
        ("err", "#cf222e"),
        ("accent", "#0969da"),
        ("textDim", "#57606a"),
    ):
        if theme.color(key) != expected:
            problems.append(f"claro: {key} = {theme.color(key)} (esperado {expected})")

    if problems:
        for problem in problems:
            print(f"FALLO: {problem}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
