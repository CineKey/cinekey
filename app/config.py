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
"""Ajustes de la aplicación.

Las contraseñas (IMAP/SMTP/FTP) se cifran con DPAPI de Windows: solo el
usuario que las guardó puede descifrarlas en este mismo equipo.
"""

from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path
from typing import Any


def _app_dir() -> Path:
    """Carpeta del programa.

    - En desarrollo: la raíz del proyecto (donde está `main.py`).
    - En el `.exe`: la carpeta donde vive `CineKey.exe`.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _data_root() -> Path:
    """Carpeta que contiene `data/` (base, XML, ajustes).

    - `CINEKEY_DATA_ROOT` en el entorno: manda siempre (pruebas, casos raros).
    - En desarrollo: la raíz del proyecto, como siempre.
    - En el `.exe` con un fichero `portable.txt` al lado: junto al `.exe`
      (modo portátil explícito, p. ej. en un USB).
    - En el `.exe` normal: `%APPDATA%\\CineKey`. Así los datos del cine no
      viajan con el programa al copiar o comprimir la carpeta del `.exe`.
    """
    override = os.environ.get("CINEKEY_DATA_ROOT", "").strip()
    if override:
        return Path(override)
    app_dir = _app_dir()
    if not getattr(sys, "frozen", False):
        return app_dir
    if (app_dir / "portable.txt").exists():
        return app_dir
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(base) / "CineKey"


APP_DIR = _app_dir()
DATA_ROOT = _data_root()
DATA_DIR = DATA_ROOT / "data"
# `data/` junto al `.exe`: donde guardaban los datos las versiones <= 0.3.
LEGACY_PORTABLE_DATA_DIR = APP_DIR / "data"
SETTINGS_FILE = DATA_DIR / "settings.json"
DB_FILE = DATA_DIR / "asturkdm.db"
LEGACY_DB_FILE = DATA_DIR / "kdm_manager.db"  # nombre anterior (KDM Manager)


MIGRATION_MARKER = "MIGRADO_A_APPDATA.txt"
#: Tras migrar, la ruta de los datos que la app usa de verdad. Las rutas
#: guardadas son relativas a `data/` («data\\inbox\\…»), así que con los
#: datos en %APPDATA% hay que resolverlas contra esta raíz.
DATA_ROOT_FILE = "ubicacion_datos.txt"


#: Marca de que los ficheros de una carpeta de datos antigua ya se copiaron.
FILES_MARKER = "COPIADO_A_APPDATA.txt"


def adopt_legacy_files(source: Path | None = None,
                       target: Path | None = None) -> int:
    """Copia a la carpeta en uso los ficheros que se quedaron en la antigua.

    Pasó de verdad (23/11/2026): al migrar a `%APPDATA%` se copiaron la base y
    `inbox/`, pero el `inbox/` de la carpeta que la app usaba en desarrollo
    —`data/` junto al proyecto— **ya existía** en el destino, y
    `copytree(dirs_exist_ok=True)` copió solo las carpetas, **no los ficheros
    nuevos**. Resultado: 670 KDM en la base y sus XML sin llegar, todos
    «No such file or directory» al entregar.

    Esta pasada copia **solo los ficheros que faltan** en el destino (nunca
    sobrescribe) y deja una marca para no repetirlo. Devuelve cuántos copió.
    """
    import shutil

    source = Path(source) if source else legacy_data_root()
    target = Path(target) if target else DATA_DIR
    if source is None or not source.exists():
        return 0
    try:
        if source.resolve() == target.resolve():
            return 0
    except OSError:
        return 0
    if (source / FILES_MARKER).exists():
        # Ya se hizo una vez: se sale antes de recorrer media instalación.
        return 0
    copied = 0
    # Se miran todas las carpetas de datos antiguas conocidas: la de al lado
    # del programa y las que dejó anotadas `ubicacion_datos.txt`.
    folders = [source]
    for marker in (LEGACY_PORTABLE_DATA_DIR / DATA_ROOT_FILE,
                   DATA_DIR / DATA_ROOT_FILE):
        try:
            recorded = marker.read_text("utf-8").strip()
        except OSError:
            continue
        if not recorded:
            continue
        for root in (Path(recorded) / "data", Path(recorded)):
            if root.exists() and root.resolve() != target.resolve():
                folders.append(root)
    # La carpeta de al lado del programa solo entra en el uso normal (no en
    # una prueba con carpetas de mentira).
    if source == legacy_data_root() and LEGACY_PORTABLE_DATA_DIR.exists():
        folders.append(LEGACY_PORTABLE_DATA_DIR)
    # En los volcados, los XML (los KDM) pesan y son lo que falta; el resto de
    # ficheros (la base, los ajustes) se copian solo en la migración inicial.
    files = []
    for folder in folders:
        if not folder.exists():
            continue
        try:
            files.extend(p for p in folder.rglob("*") if p.is_file())
        except OSError:
            continue
    for item in sorted(set(files)):
        if not item.is_file():
            continue
        if item.name.endswith(("-wal", "-shm", "-journal")):
            continue
        try:
            relative = item.relative_to(source)
        except ValueError:
            # Viene de otra carpeta antigua: se copia con su ruta de `data/`.
            relative = Path(item.name)
        dest = target / relative
        if dest.exists():
            continue
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dest)
            copied += 1
        except OSError:
            continue
    try:
        (source / FILES_MARKER).write_text(
            f"{copied} ficheros que faltaban se copiaron a {target}\n",
            "utf-8",
        )
    except OSError:
        pass
    return copied


def migrate_legacy_data(
    source: Path | None = None, target: Path | None = None
) -> Path | None:
    """Copia los datos de una versión antigua (`data/` junto al `.exe`).

    Solo actúa si el destino aún no tiene base de datos y el origen sí.
    Copia, no mueve: el origen queda intacto (con un aviso dentro) por si
    hay que volver atrás. La base se copia con la API de backup de SQLite,
    segura aunque la versión antigua siga abierta.
    Devuelve el origen si migró, None si no hizo nada.
    """
    import shutil
    import sqlite3
    from datetime import datetime

    source = Path(source) if source else LEGACY_PORTABLE_DATA_DIR
    target = Path(target) if target else DATA_DIR
    try:
        if source.resolve() == target.resolve():
            return None
    except OSError:
        return None
    old_db = next(
        (p for p in (source / DB_FILE.name, source / LEGACY_DB_FILE.name)
         if p.exists()),
        None,
    )
    if old_db is None:
        return None
    if (target / DB_FILE.name).exists() or (target / LEGACY_DB_FILE.name).exists():
        return None

    target.mkdir(parents=True, exist_ok=True)
    tmp_db = target / (DB_FILE.name + ".migrando")
    src_conn = sqlite3.connect(f"file:{old_db.as_posix()}?mode=ro", uri=True)
    try:
        dst_conn = sqlite3.connect(str(tmp_db))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()

    for item in source.iterdir():
        if item.name in (old_db.name, MIGRATION_MARKER) or item.name.endswith(
            ("-wal", "-shm", "-journal")
        ):
            continue
        dest = target / item.name
        if item.is_dir():
            shutil.copytree(item, dest, dirs_exist_ok=True)
        elif not dest.exists():
            shutil.copy2(item, dest)

    tmp_db.replace(target / DB_FILE.name)
    _remember_data_root(source.parent if source.name == "data" else source)
    try:
        (source / MIGRATION_MARKER).write_text(
            f"{datetime.now():%Y-%m-%d %H:%M} - CineKey copió estos datos a:\n"
            f"{target}\n\nEsta carpeta ya no se usa. Se puede borrar cuando "
            "se haya comprobado que la versión nueva funciona.\n",
            "utf-8",
        )
    except OSError:
        pass
    return source


def _remember_data_root(legacy_root: Path) -> None:
    """Deja anotada la carpeta nueva en la antigua (y al revés, si se puede).

    Se escribe en las dos: si mañana se abre el `.exe` sin permiso para
    escribir en la carpeta vieja, la nueva también sabe de dónde viene.
    """
    text = f"{DATA_ROOT}\n"
    for folder in {Path(legacy_root), DATA_ROOT}:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / DATA_ROOT_FILE).write_text(text, "utf-8")
        except OSError:
            pass


def legacy_data_root() -> Path | None:
    """Carpeta `data/` antigua, si la hay y no es la que se usa ahora."""
    legacy = LEGACY_PORTABLE_DATA_DIR
    try:
        if legacy.resolve() == DATA_DIR.resolve() or not legacy.exists():
            return None
    except OSError:
        return None
    return legacy


def find_data_file(raw: str) -> Path | None:
    """Encuentra un fichero de `data/` guardado como ruta relativa.

    Prueba, en orden: la ruta tal cual, la carpeta de datos en uso, la
    carpeta `data/` antigua junto al `.exe` y lo que diga `ubicacion_datos.txt`.
    Sirve para que una base copiada de otra versión siga encontrando sus XML.
    """
    if not raw:
        return None
    text = str(raw).strip()
    if not text:
        return None
    candidate = Path(text)
    if candidate.is_file():
        return candidate
    normal = text.replace("\\", "/")
    index = normal.find("data/")
    relative = normal[index:] if index >= 0 else normal.lstrip("/")
    relative = relative[len("data/"):] if relative.startswith("data/") else relative
    roots: list[Path] = [DATA_ROOT]
    legacy = legacy_data_root()
    if legacy is not None:
        roots.append(legacy.parent)
    # `ubicacion_datos.txt` es la pista más fiable cuando el `.exe` vive en un
    # sitio que no es de donde salieron los datos (p. ej. una carpeta de
    # pruebas): se miran todas las raíces anotadas, no solo las de al lado.
    for marker in (LEGACY_PORTABLE_DATA_DIR / DATA_ROOT_FILE,
                   DATA_DIR / DATA_ROOT_FILE):
        try:
            recorded = marker.read_text("utf-8").strip()
        except OSError:
            continue
        if recorded:
            roots.append(Path(recorded))
    # La carpeta desde la que arrancó el programa también cuenta.
    roots.append(APP_DIR)
    for root in roots:
        for attempt in (root / "data" / relative, root / relative):
            if attempt.is_file():
                return attempt
    return None


def store_path(path: Path) -> str:
    """Guarda una ruta dentro de `data/` de forma relativa (app portable).

    Así, si copias la carpeta a otro PC, los XML siguen encontrándose.
    """
    try:
        return str(Path(path).resolve().relative_to(DATA_ROOT))
    except ValueError:
        return str(path)


def resolve_data_path(raw: str) -> Path | None:
    """Resuelve una ruta guardada, tolerante a cambios de equipo/carpeta."""
    if not raw:
        return None
    candidate = Path(raw)
    if candidate.exists():
        return candidate
    text = str(raw).replace("\\", "/")
    markers = ("data/", "data\\")
    for marker in markers:
        index = text.find(marker)
        if index >= 0:
            local = DATA_ROOT / text[index:]
            if local.exists():
                return local
    local = DATA_ROOT / text
    if local.exists():
        return local
    found = find_data_file(raw)
    if found is not None:
        return found
    return candidate

DEFAULTS: dict[str, Any] = {
    # Sondeo de correo
    "imap_interval_minutes": 60,
    "imap_scan_latest": 500,
    "imap_lookback_days": 15,
    "imap_auto_fetch_on_start": True,
    # Avisos SMTP
    "smtp_host": "",
    "smtp_port": 587,
    "smtp_ssl": True,
    "smtp_username": "",
    "smtp_password": "",
    "smtp_from": "",
    "notify_on_delivered": False,
    "notify_on_error": True,
    "auto_deliver_matched": False,
    # Reintento de entregas fallidas: el proyector apagado o la IMB sin
    # alimentar son la causa habitual; se reintenta solo con espera creciente.
    "auto_retry_failed": True,
    "retry_failed_per_run": 300,   # tope de reintentos por pasada
    # Aviso diario de caducidad (como `kdmalert_*` de Cinema Catcher)
    "alert_email_enabled": False,
    "alert_email_time": "09:01",
    "alert_email_days": 2,
    "alert_email_to": "",
    "alert_last_sent": "",        # fecha (YYYY-MM-DD) del último aviso enviado
    "alert_last_attempt": "",     # último intento (reintento a los 10 min)
    # Retención
    "purge_days": 90,
    # Descubrimiento de equipos (red de sala)
    "discovery_range": "",
    "discovery_community": "public",
    # Interfaz
    "theme": "light",             # light | dark | auto
    #: Marca de que el usuario eligió tema alguna vez. Las versiones que
    #: guardaban «dark» como valor por defecto (sin aplicarlo) se migran a
    #: claro para no arrancar en oscuro sin haberlo pedido.
    "theme_choice_made": False,
    "window_geometry": "",
    #: Última revisión automática completada (hora local, ISO sin zona).
    "last_check_at": "",
}


def _blob_type():
    import ctypes
    import ctypes.wintypes as wt

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    return ctypes, DATA_BLOB


def _win_protect(data: bytes) -> bytes | None:
    """Cifra con DPAPI (Windows). Devuelve None si no está disponible."""
    if sys.platform != "win32":
        return None
    try:
        ctypes, DATA_BLOB = _blob_type()
        crypt32 = ctypes.windll.crypt32
        crypt32.CryptProtectData.argtypes = [
            ctypes.POINTER(DATA_BLOB), ctypes.c_wchar_p, ctypes.POINTER(DATA_BLOB),
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(DATA_BLOB),
        ]
        crypt32.CryptProtectData.restype = ctypes.c_int
        ctypes.windll.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        ctypes.windll.kernel32.LocalFree.restype = ctypes.c_void_p

        buf = ctypes.create_string_buffer(data, len(data))
        blob_in = DATA_BLOB(len(data), buf)
        blob_out = DATA_BLOB()
        if not crypt32.CryptProtectData(
            ctypes.byref(blob_in),
            "AsturKDM",
            None,
            None,
            None,
            0x01,  # CRYPTPROTECT_UI_FORBIDDEN
            ctypes.byref(blob_out),
        ):
            return None
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))
    except Exception:
        return None


def _win_unprotect(data: bytes) -> bytes | None:
    if sys.platform != "win32":
        return None
    try:
        ctypes, DATA_BLOB = _blob_type()
        crypt32 = ctypes.windll.crypt32
        crypt32.CryptUnprotectData.argtypes = [
            ctypes.POINTER(DATA_BLOB), ctypes.c_void_p, ctypes.POINTER(DATA_BLOB),
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(DATA_BLOB),
        ]
        crypt32.CryptUnprotectData.restype = ctypes.c_int
        ctypes.windll.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        ctypes.windll.kernel32.LocalFree.restype = ctypes.c_void_p

        buf = ctypes.create_string_buffer(data, len(data))
        blob_in = DATA_BLOB(len(data), buf)
        blob_out = DATA_BLOB()
        if not crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0x01, ctypes.byref(blob_out)
        ):
            return None
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))
    except Exception:
        return None


def encrypt(value: str) -> str:
    """Devuelve un token reversible para guardar una contraseña."""
    if not value:
        return ""
    raw = value.encode("utf-8")
    protected = _win_protect(raw)
    if protected is not None:
        return "dpapi:" + base64.b64encode(protected).decode("ascii")
    # Respaldo (no Windows): XOR con clave derivada de la máquina. Mejor que nada,
    # pero se recomienda usar Windows para protegerlas de verdad.
    import hashlib

    key = hashlib.sha256(
        # NOTA: esta sal no se cambia jamás al renombrar la aplicación; si cambia,
        # las contraseñas guardadas con el respaldo XOR no se podrían descifrar.
        (os.environ.get("COMPUTERNAME", "") + "|kdm-manager").encode("utf-8")
    ).digest()
    xored = bytes(b ^ key[i % len(key)] for i, b in enumerate(raw))
    return "xor:" + base64.b64encode(xored).decode("ascii")


def decrypt(token: str) -> str:
    if not token:
        return ""
    try:
        kind, _, payload = token.partition(":")
        raw = base64.b64decode(payload)
    except Exception:
        return ""
    if kind == "dpapi":
        out = _win_unprotect(raw)
        return out.decode("utf-8", errors="replace") if out else ""
    if kind == "xor":
        import hashlib

        key = hashlib.sha256(
            (os.environ.get("COMPUTERNAME", "") + "|kdm-manager").encode("utf-8")
        ).digest()
        return bytes(b ^ key[i % len(key)] for i, b in enumerate(raw)).decode(
            "utf-8", errors="replace"
        )
    return ""


class Settings:
    """Almacén de ajustes persistido en data/settings.json."""

    def __init__(self, path: Path = SETTINGS_FILE) -> None:
        self.path = Path(path)
        self._data: dict[str, Any] = dict(DEFAULTS)
        self.load()

    # -- lectura / escritura -------------------------------------------------
    def load(self) -> None:
        if self.path.exists():
            try:
                self._data.update(json.loads(self.path.read_text("utf-8")))
            except Exception:
                pass

    def save(self) -> None:
        # Escritura atómica: si se corta la luz a medias, el JSON anterior
        # sigue intacto (el .tmp se reemplaza de golpe con os.replace).
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False), "utf-8"
        )
        os.replace(tmp, self.path)

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, DEFAULTS.get(key, default))

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value

    # -- rutas ---------------------------------------------------------------
    @property
    def db_path(self) -> Path:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        # Migración desde el nombre antiguo de la base de datos (KDM Manager)
        if not DB_FILE.exists() and LEGACY_DB_FILE.exists():
            try:
                LEGACY_DB_FILE.rename(DB_FILE)
            except OSError:
                return LEGACY_DB_FILE
        return DB_FILE

    # -- contraseñas --------------------------------------------------------
    def get_secret(self, key: str) -> str:
        return decrypt(str(self.get(key, "")))

    def set_secret(self, key: str, value: str) -> None:
        self._data[key] = encrypt(value) if value else ""
