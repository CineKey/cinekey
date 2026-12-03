#!/usr/bin/env python3
# CineKey - gestión de KDM para cines digitales.
# Copyright (C) 2026  CineKey authors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Pipeline de traducción ES → EN de CineKey.

    py traducir.py [--no-update]

  1. pyside6-lupdate  app/ui/*.py + main.py  →  i18n/cinekey_en.ts
  2. Rellena el .ts con los diccionarios de i18n/en/en_*.py (autorados a mano)
  3. pyside6-lrelease  i18n/cinekey_en.ts  →  i18n/cinekey_en.qm
  4. Informe: cadenas sin traducir, traducciones huérfanas.

El español es el idioma fuente: todo lo que quede «unfinished» se verá en
español, nunca en blanco.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TS = ROOT / "i18n" / "cinekey_en.ts"
QM = ROOT / "i18n" / "cinekey_en.qm"
EN_DIR = ROOT / "i18n" / "en"
#: Qt Linguist vive en Scripts de la instalación de Python; si no está ahí
#: (Python de otro sitio, venv raro), se busca en el PATH.
SCRIPTS = Path(sys.executable).resolve().parent / "Scripts"


def _tool(name: str) -> Path:
    local = SCRIPTS / f"{name}.exe"
    if local.exists():
        return local
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        found = Path(folder) / f"{name}.exe"
        if folder and found.exists():
            return found
    return local


LUPDATE = _tool("pyside6-lupdate")
LRELEASE = _tool("pyside6-lrelease")

SOURCES = [
    ROOT / "main.py",
    ROOT / "app" / "core" / "oauth2.py",   # mensajes de autorización visibles
    ROOT / "app" / "ui" / "oauth_guide.py",
    *sorted((ROOT / "app" / "ui").glob("*.py")),
]


def run(tool: Path, *args: str) -> None:
    if not tool.exists():
        raise SystemExit(f"No se encuentra {tool.name}: {tool}")
    proc = subprocess.run([str(tool), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    out = (proc.stdout or "") + (proc.stderr or "")
    print(out.strip())
    if proc.returncode != 0:
        raise SystemExit(f"{tool.name} devolvió {proc.returncode}")


def load_translations() -> tuple[dict[str, str], list[str]]:
    """Une todos los i18n/en/en_*.py en un solo dict (y lista duplicados)."""
    merged: dict[str, str] = {}
    dupes: list[str] = []
    for path in sorted(EN_DIR.glob("en_*.py")):
        spec = importlib.util.spec_from_file_location(path.stem, path)
        if spec is None or spec.loader is None:
            raise SystemExit(f"No se pudo leer {path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for src, dst in getattr(mod, "TRANSLATIONS", {}).items():
            if src in merged and merged[src] != dst:
                dupes.append(src)
            merged[src] = dst
    return merged, dupes


def fill_ts(trans: dict[str, str]) -> tuple[list[str], list[str]]:
    """Escribe las traducciones en el .ts. Devuelve (sin traducir, huérfanas)."""
    tree = ET.parse(TS)
    used: set[str] = set()
    missing: list[str] = []
    for ctx in tree.getroot().findall("context"):
        for msg in ctx.findall("message"):
            src = msg.find("source")
            dst = msg.find("translation")
            if src is None or dst is None:
                continue
            text = src.text or ""
            if text in trans:
                dst.text = trans[text]
                if "type" in dst.attrib:
                    del dst.attrib["type"]
                used.add(text)
            else:
                dst.text = ""
                dst.set("type", "unfinished")
                missing.append(text)
    orphan = [k for k in trans if k not in used]
    tree.write(TS, encoding="utf-8", xml_declaration=True)
    return missing, orphan


def main() -> int:
    do_update = "--no-update" not in sys.argv

    if do_update:
        print("== lupdate ==")
        # `-no-obsolete`: las cadenas que ya no están en el código se van del
        # .ts en vez de quedarse como «unfinished» para siempre (el informe
        # contaba como pendientes textos que la app ya no usa).
        run(LUPDATE, *[str(p) for p in SOURCES], "-ts", str(TS),
            "-no-obsolete")

    trans, dupes = load_translations()
    print(f"\n== traducciones cargadas: {len(trans)} (duplicados: {len(dupes)}) ==")
    for d in dupes:
        print(f"  DUP mistraducido: {d[:80]!r}")

    missing, orphan = fill_ts(trans)
    used = len(trans) - len(orphan)
    print(f"\n== informe ==")
    print(f"  cadenas en el .ts : {used + len(missing)}")
    print(f"  traducidas         : {used}")
    print(f"  sin traducir       : {len(missing)}")
    for m in missing:
        print(f"    ? {m[:110]!r}")
    print(f"  traducciones sin uso (revisar: ¿código cambiado?): {len(orphan)}")
    for o in orphan:
        print(f"    ! {o[:110]!r}")

    print("\n== lrelease ==")
    run(LRELEASE, str(TS), "-qm", str(QM))
    size = QM.stat().st_size if QM.exists() else 0
    print(f"\n{i18n_verdict(missing)} · {QM.name} = {size} bytes")
    return 0


def i18n_verdict(missing: list[str]) -> str:
    return "sin unfinished: todo traducido" if not missing else \
        f"quedan {len(missing)} unfinished (se verán en español)"


if __name__ == "__main__":
    raise SystemExit(main())
