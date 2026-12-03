"""Regresión: los datos del .exe van a %APPDATA%\\CineKey, no junto al .exe.

Antes, `dist/data/` (base con correo, contraseñas cifradas, IP de salas) se
creaba al lado de CineKey.exe y viajaba con él al copiar/comprimir `dist/`.

Se prueba (sin tocar los datos reales):
  · ubicación según modo: desarrollo, .exe normal, .exe con portable.txt,
    y variable CINEKEY_DATA_ROOT;
  · migración desde `data/` antiguo: copia base (aunque esté abierta),
    ajustes e inbox; deja el origen intacto con un aviso;
  · no sobrescribe si el destino ya tiene base; no hace nada sin origen.
"""

from __future__ import annotations

import importlib
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

import app.config as config


def reload_config(frozen: bool, exe_dir: Path | None, env: dict[str, str]):
    saved_env = {k: os.environ.get(k) for k in ("APPDATA", "CINEKEY_DATA_ROOT")}
    saved_frozen = getattr(sys, "frozen", None)
    saved_exe = sys.executable
    try:
        for key in saved_env:
            os.environ.pop(key, None)
        os.environ.update(env)
        if frozen:
            sys.frozen = True
            sys.executable = str(exe_dir / "CineKey.exe")
        elif hasattr(sys, "frozen"):
            del sys.frozen
        return importlib.reload(config)
    finally:
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if saved_frozen is None:
            if hasattr(sys, "frozen"):
                del sys.frozen
        else:
            sys.frozen = saved_frozen
        sys.executable = saved_exe


def test_locations(tmp: Path) -> None:
    exe_dir = tmp / "dist"
    exe_dir.mkdir()
    appdata = tmp / "Roaming"

    cfg = reload_config(False, None, {})
    project = Path(config.__file__).resolve().parent.parent
    assert cfg.DATA_DIR == project / "data", cfg.DATA_DIR

    cfg = reload_config(True, exe_dir, {"APPDATA": str(appdata)})
    assert cfg.DATA_DIR == appdata / "CineKey" / "data", cfg.DATA_DIR
    assert cfg.LEGACY_PORTABLE_DATA_DIR == exe_dir / "data"

    (exe_dir / "portable.txt").write_text("", "utf-8")
    cfg = reload_config(True, exe_dir, {"APPDATA": str(appdata)})
    assert cfg.DATA_DIR == exe_dir / "data", cfg.DATA_DIR
    (exe_dir / "portable.txt").unlink()

    cfg = reload_config(True, exe_dir, {"CINEKEY_DATA_ROOT": str(tmp / "x")})
    assert cfg.DATA_DIR == tmp / "x" / "data", cfg.DATA_DIR

    reload_config(False, None, {})  # restaurar el módulo
    print("ok ubicaciones")


def make_legacy(source: Path) -> sqlite3.Connection:
    source.mkdir(parents=True)
    (source / "settings.json").write_text('{"purge_days": 86}', "utf-8")
    (source / "inbox" / "20261122").mkdir(parents=True)
    (source / "inbox" / "20261122" / "kdm.xml").write_text("<x/>", "utf-8")
    conn = sqlite3.connect(str(source / "asturkdm.db"))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE kdms (id INTEGER PRIMARY KEY, title TEXT)")
    conn.executemany("INSERT INTO kdms (title) VALUES (?)",
                     [(f"peli {i}",) for i in range(670)])
    conn.commit()
    return conn  # se deja ABIERTA: simula el CineKey antiguo en marcha


def test_migration(tmp: Path) -> None:
    source = tmp / "dist" / "data"
    target = tmp / "Roaming" / "CineKey" / "data"
    old_conn = make_legacy(source)
    try:
        assert config.migrate_legacy_data(source, target) == source
    finally:
        old_conn.close()

    with sqlite3.connect(str(target / "asturkdm.db")) as conn:
        assert conn.execute("SELECT COUNT(*) FROM kdms").fetchone()[0] == 670
    assert (target / "settings.json").read_text("utf-8") == '{"purge_days": 86}'
    assert (target / "inbox" / "20261122" / "kdm.xml").exists()
    assert not (target / "asturkdm.db.migrando").exists()
    assert not (target / config.MIGRATION_MARKER).exists()
    # el origen queda intacto, con aviso
    assert (source / "asturkdm.db").exists()
    assert (source / config.MIGRATION_MARKER).exists()
    print("ok migración (con la base abierta)")

    # segunda vez: el destino ya tiene base -> no toca nada
    with sqlite3.connect(str(target / "asturkdm.db")) as conn:
        conn.execute("DELETE FROM kdms WHERE id > 10")
    assert config.migrate_legacy_data(source, target) is None
    with sqlite3.connect(str(target / "asturkdm.db")) as conn:
        assert conn.execute("SELECT COUNT(*) FROM kdms").fetchone()[0] == 10
    print("ok no sobrescribe")

    # sin datos antiguos -> nada
    assert config.migrate_legacy_data(tmp / "no_existe", tmp / "otro") is None
    assert not (tmp / "otro").exists()
    print("ok sin origen")


def test_find_xml(tmp: Path) -> None:
    """Tras migrar a %APPDATA%, una base copiada sigue encontrando sus XML.

    La base del cine guarda rutas relativas («data\\inbox\\20261120\\…»). Con
    los datos en %APPDATA% y los XML todavía en `dist\\data`, la app tiene que
    dar con ellos: si no, las 241 entregas fallidas se quedan sin reintentar
    («No se encuentra el XML»).
    """
    appdata = tmp / "Roaming" / "CineKey" / "data"
    legacy = tmp / "dist" / "data"
    (legacy / "inbox" / "20261120").mkdir(parents=True)
    xml = legacy / "inbox" / "20261120" / "kdm.xml"
    xml.write_text("<x/>", "utf-8")
    appdata.mkdir(parents=True)
    sqlite3.connect(str(appdata / "asturkdm.db")).close()

    saved = {k: os.environ.get(k) for k in ("CINEKEY_DATA_ROOT", "APPDATA")}
    os.environ["CINEKEY_DATA_ROOT"] = str(tmp / "Roaming" / "CineKey")
    try:
        cfg = importlib.reload(config)
        # la carpeta antigua se busca junto al programa
        cfg.LEGACY_PORTABLE_DATA_DIR = tmp / "dist" / "data"
        raw = "data\\inbox\\20261120\\kdm.xml"
        found = cfg.find_data_file(raw)
        assert found == xml, found
        assert cfg.resolve_data_path(raw) == xml
        # una ruta que no existe en ningún sitio no se inventa
        assert cfg.find_data_file("data\\inbox\\nada.xml") is None
        # y el aviso de dónde están los datos se escribe en las dos carpetas
        cfg._remember_data_root(tmp / "dist")
        assert (tmp / "dist" / cfg.DATA_ROOT_FILE).exists()
        assert (tmp / "Roaming" / "CineKey" / cfg.DATA_ROOT_FILE).exists()
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        importlib.reload(config)
    print("ok XML tras migrar")


def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="cinekey_loc_"))
    try:
        test_locations(tmp / "a")  if (tmp / "a").mkdir() is None else None
        test_migration(tmp / "b") if (tmp / "b").mkdir() is None else None
        test_find_xml(tmp / "c") if (tmp / "c").mkdir() is None else None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("TODO OK")


if __name__ == "__main__":
    main()

def test_adopt_legacy_files() -> None:
    """Los XML que se quedaron atrás se copian; nunca se sobrescribe nada."""
    import tempfile

    from app.config import adopt_legacy_files

    tmp = Path(tempfile.mkdtemp())
    viejo = tmp / "viejo"
    nuevo = tmp / "nuevo"
    (viejo / "inbox" / "20261117").mkdir(parents=True)
    (nuevo / "inbox" / "20261117").mkdir(parents=True)
    (viejo / "inbox" / "20261117" / "a.kdm.xml").write_text("viejo", "utf-8")
    (viejo / "inbox" / "20261117" / "b.kdm.xml").write_text("b", "utf-8")
    (nuevo / "inbox" / "20261117" / "a.kdm.xml").write_text("nuevo", "utf-8")

    copiados = adopt_legacy_files(viejo, nuevo)
    print("  copiados:", copiados)
    assert copiados == 1, copiados
    assert (nuevo / "inbox" / "20261117" / "a.kdm.xml").read_text("utf-8") == "nuevo"
    assert (nuevo / "inbox" / "20261117" / "b.kdm.xml").exists()
    # La segunda vez no recorre nada.
    assert adopt_legacy_files(viejo, nuevo) == 0
    print("  no sobrescribe lo que ya estaba y no repite la pasada: ok")


test_adopt_legacy_files()
