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
"""Capa de datos: SQLite local (data/asturkdm.db)."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS screens (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,               -- nombre de la sala
    auditorium      TEXT DEFAULT '',             -- nº de sala / auditorium
    vendor          TEXT DEFAULT '',             -- fabricante: Dolby/Doremi, GDC, Qube, Barco, Christie, Sony...
    model           TEXT DEFAULT '',             -- tipo de reproductor («sms_type»): CAT745, DSS220, IMS3000, SR-1000...
    ip              TEXT DEFAULT '',             -- IP de gestión / red de control
    ip_content      TEXT DEFAULT '',             -- IP de contenido / red de datos
    serial          TEXT DEFAULT '',
    delivery_method TEXT NOT NULL DEFAULT 'ignore',  -- direct | ftp | ignore
    ftp_host        TEXT DEFAULT '',
    ftp_port        INTEGER DEFAULT 21,
    ftp_user        TEXT DEFAULT '',
    ftp_password    TEXT DEFAULT '',
    ftp_path        TEXT DEFAULT '',
    ftp_tls         INTEGER NOT NULL DEFAULT 0,  -- FTPS explícito (AUTH TLS)
    cert_pem        TEXT DEFAULT '',             -- certificado público X.509 de la sala
    cert_cn         TEXT DEFAULT '',             -- Common Name extraído del certificado
    contact_name    TEXT DEFAULT '',
    contact_email   TEXT DEFAULT '',
    inform_on_ingest INTEGER NOT NULL DEFAULT 0,
    warn_after_mins INTEGER NOT NULL DEFAULT 60,
    enabled         INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sources (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    kind            TEXT NOT NULL DEFAULT 'imap',   -- imap | folder
    imap_host       TEXT NOT NULL DEFAULT '',
    imap_port       INTEGER NOT NULL DEFAULT 993,
    imap_ssl        INTEGER NOT NULL DEFAULT 1,
    username        TEXT NOT NULL DEFAULT '',
    password        TEXT NOT NULL DEFAULT '',    -- cifrada (DPAPI)
    auth_method     TEXT NOT NULL DEFAULT 'password',  -- password | xoauth2
    oauth_provider  TEXT NOT NULL DEFAULT '',    -- google | microsoft
    oauth_client_id TEXT NOT NULL DEFAULT '',
    oauth_tokens    TEXT NOT NULL DEFAULT '',    -- JSON cifrado (DPAPI)
    folder          TEXT NOT NULL DEFAULT 'INBOX',
    watch_path      TEXT NOT NULL DEFAULT '',    -- solo kind='folder'
    enabled         INTEGER NOT NULL DEFAULT 1,
    last_check      TEXT,
    last_status     TEXT DEFAULT '',
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Ficheros ya procesados por una fuente de carpeta (ruta + tamaño + mtime):
-- evita releerlos en cada pasada sin depender del UUID del KDM.
CREATE TABLE IF NOT EXISTS source_files (
    source_id   INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    path        TEXT NOT NULL,
    size        INTEGER NOT NULL DEFAULT 0,
    mtime       REAL NOT NULL DEFAULT 0,
    seen_at     TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (source_id, path)
);

CREATE TABLE IF NOT EXISTS kdms (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    kdm_uuid        TEXT DEFAULT '',
    cpl_uuid        TEXT DEFAULT '',
    title           TEXT DEFAULT '',
    filename        TEXT DEFAULT '',
    sender          TEXT DEFAULT '',
    subject         TEXT DEFAULT '',
    received_at     TEXT,
    valid_from      TEXT,
    valid_to        TEXT,
    target_cn       TEXT DEFAULT '',
    target_dnq      TEXT DEFAULT '',              -- dnQualifier del certificado destino
    screen_id       INTEGER REFERENCES screens(id) ON DELETE SET NULL,
    source_id       INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    status          TEXT NOT NULL DEFAULT 'new',  -- new | matched | delivered | failed | expired | ignored
    delivered_at    TEXT,
    delivery_detail TEXT DEFAULT '',              -- ruta del XML recibido
    delivery_msg    TEXT DEFAULT '',              -- último resultado de entrega
    target_screen_id INTEGER,                     -- sala real del KDM (si se cruzó)
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (kdm_uuid, cpl_uuid, target_cn, filename)
);

CREATE TABLE IF NOT EXISTS deliveries (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kdm_id      INTEGER NOT NULL REFERENCES kdms(id) ON DELETE CASCADE,
    screen_id   INTEGER REFERENCES screens(id) ON DELETE SET NULL,
    attempted_at TEXT NOT NULL DEFAULT (datetime('now')),
    status      TEXT NOT NULL,                   -- ok | error | skipped
    detail      TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS logs (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      TEXT NOT NULL DEFAULT (datetime('now')),
    level   TEXT NOT NULL DEFAULT 'info',        -- info | warn | error
    message TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_kdms_status ON kdms(status);
CREATE INDEX IF NOT EXISTS idx_kdms_cpl ON kdms(cpl_uuid);
CREATE INDEX IF NOT EXISTS idx_logs_ts ON logs(ts);
"""


class Database:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False: la interfaz y los hilos de trabajo comparten
        # la misma base de datos; el candado de abajo serializa el acceso.
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        # WAL deja leer mientras se escribe y busy_timeout evita el clásico
        # «database is locked» cuando coinciden la interfaz y un hilo de fondo.
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.execute("PRAGMA busy_timeout = 5000")
        self._lock = threading.RLock()

    def init_schema(self) -> None:
        with self._lock:
            self.conn.executescript(SCHEMA)
            # Migraciones para bases de datos creadas en versiones anteriores
            cols = {row[1] for row in self.conn.execute("PRAGMA table_info(screens)")}
            if "ip_content" not in cols:
                self.conn.execute(
                    "ALTER TABLE screens ADD COLUMN ip_content TEXT DEFAULT ''"
                )
            if "ftp_tls" not in cols:
                self.conn.execute(
                    "ALTER TABLE screens ADD COLUMN ftp_tls "
                    "INTEGER NOT NULL DEFAULT 0"
                )
            kdm_cols = {row[1] for row in self.conn.execute("PRAGMA table_info(kdms)")}
            if "delivery_msg" not in kdm_cols:
                self.conn.execute(
                    "ALTER TABLE kdms ADD COLUMN delivery_msg TEXT DEFAULT ''"
                )
            # Sala real de un KDM que llegó con otro CN (el distribuidor puso
            # el de otra sala): sin esto se entregaba a la sala equivocada.
            if "target_screen_id" not in kdm_cols:
                self.conn.execute(
                    "ALTER TABLE kdms ADD COLUMN target_screen_id INTEGER"
                )
            if "target_dnq" not in kdm_cols:
                self.conn.execute(
                    "ALTER TABLE kdms ADD COLUMN target_dnq TEXT DEFAULT ''"
                )
            src_cols = {row[1] for row in self.conn.execute("PRAGMA table_info(sources)")}
            if "kind" not in src_cols:
                # Fuentes creadas antes de existir la carpeta vigilada: son IMAP.
                self.conn.execute(
                    "ALTER TABLE sources ADD COLUMN kind TEXT NOT NULL DEFAULT 'imap'"
                )
            if "watch_path" not in src_cols:
                self.conn.execute(
                    "ALTER TABLE sources ADD COLUMN watch_path TEXT NOT NULL DEFAULT ''"
                )
            # Fuentes de correo con OAuth2 (Gmail / Microsoft 365): si la
            # columna no existe, las fuentes antiguas siguen con contraseña.
            for sql in (
                "ALTER TABLE sources ADD COLUMN auth_method "
                "TEXT NOT NULL DEFAULT 'password'",
                "ALTER TABLE sources ADD COLUMN oauth_provider "
                "TEXT NOT NULL DEFAULT ''",
                "ALTER TABLE sources ADD COLUMN oauth_client_id "
                "TEXT NOT NULL DEFAULT ''",
                "ALTER TABLE sources ADD COLUMN oauth_tokens "
                "TEXT NOT NULL DEFAULT ''",
            ):
                column = sql.split("ADD COLUMN ", 1)[1].split(" ", 1)[0]
                if column not in src_cols:
                    self.conn.execute(sql)
            self.conn.commit()

    # -- genéricos ----------------------------------------------------------
    def query(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self.conn.execute(sql, tuple(params)).fetchall()

    def one(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self.conn.execute(sql, tuple(params)).fetchone()

    def execute(self, sql: str, params: Iterable[Any] = ()) -> int:
        with self._lock:
            cur = self.conn.execute(sql, tuple(params))
            self.conn.commit()
            return cur.lastrowid or 0

    def scalar(self, sql: str, params: Iterable[Any] = (), default: Any = 0) -> Any:
        row = self.one(sql, params)
        if row is None or row[0] is None:
            return default
        return row[0]

    # -- salas --------------------------------------------------------------
    def list_screens(self, enabled_only: bool = False) -> list[sqlite3.Row]:
        sql = "SELECT * FROM screens"
        if enabled_only:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY name COLLATE NOCASE"
        return self.query(sql)

    def get_screen(self, screen_id: int) -> sqlite3.Row | None:
        return self.one("SELECT * FROM screens WHERE id = ?", (screen_id,))

    def find_screen_by_cn(self, cn: str) -> sqlite3.Row | None:
        if not cn:
            return None
        return self.one(
            "SELECT * FROM screens WHERE cert_cn != '' AND cert_cn = ? COLLATE NOCASE LIMIT 1",
            (cn.strip(),),
        )

    def save_screen(self, data: dict[str, Any], screen_id: int | None = None) -> int:
        fields = [
            "name", "auditorium", "vendor", "model", "ip", "ip_content", "serial",
            "delivery_method", "ftp_host", "ftp_port", "ftp_user", "ftp_password",
            "ftp_path", "ftp_tls", "cert_pem", "cert_cn", "contact_name",
            "contact_email", "inform_on_ingest", "warn_after_mins", "enabled",
        ]
        values = [data.get(f, "" if f not in ("ftp_port", "warn_after_mins", "ftp_tls") else 0) for f in fields]
        if screen_id:
            sets = ", ".join(f"{f} = ?" for f in fields)
            self.execute(
                f"UPDATE screens SET {sets} WHERE id = ?", values + [screen_id]
            )
            return screen_id
        placeholders = ", ".join("?" for _ in fields)
        return self.execute(
            f"INSERT INTO screens ({', '.join(fields)}) VALUES ({placeholders})", values
        )

    def delete_screen(self, screen_id: int) -> None:
        # Los KDM de esta sala quedan sin sala (FK ON DELETE SET NULL), pero
        # si se les dejara el estado antiguo («Casado»/«Ignorado») no volverían
        # a casar ni a aparecer en la alerta «sin sala asignada». Los que
        # estaban pendientes vuelven a «Recibido»; los entregados/fallidos/
        # caducados conservan su historia (luego `rematch_unmatched` les
        # devuelve la sala si su CN coincide con otra sala viva).
        self.execute(
            "UPDATE kdms SET screen_id = NULL, status = 'new' "
            "WHERE screen_id = ? AND status IN ('new', 'matched', 'ignored')",
            (screen_id,),
        )
        self.execute("DELETE FROM screens WHERE id = ?", (screen_id,))

    # -- fuentes de correo --------------------------------------------------
    def list_sources(self) -> list[sqlite3.Row]:
        return self.query("SELECT * FROM sources ORDER BY name COLLATE NOCASE")

    def get_source(self, source_id: int) -> sqlite3.Row | None:
        return self.one("SELECT * FROM sources WHERE id = ?", (source_id,))

    def save_source(self, data: dict[str, Any], source_id: int | None = None) -> int:
        fields = [
            "name", "kind", "imap_host", "imap_port", "imap_ssl", "username",
            "password", "auth_method", "oauth_provider", "oauth_client_id",
            "oauth_tokens", "folder", "watch_path", "enabled",
        ]
        defaults = {"kind": "imap", "imap_port": 993, "imap_ssl": 1,
                    "auth_method": "password", "folder": "INBOX", "enabled": 1}
        values = [data.get(f, defaults.get(f, "")) for f in fields]
        if source_id:
            sets = ", ".join(f"{f} = ?" for f in fields)
            self.execute(f"UPDATE sources SET {sets} WHERE id = ?", values + [source_id])
            return source_id
        placeholders = ", ".join("?" for _ in fields)
        return self.execute(
            f"INSERT INTO sources ({', '.join(fields)}) VALUES ({placeholders})", values
        )

    def delete_source(self, source_id: int) -> None:
        self.execute("DELETE FROM sources WHERE id = ?", (source_id,))

    def touch_source(self, source_id: int, status: str) -> None:
        self.execute(
            "UPDATE sources SET last_check = datetime('now'), last_status = ? WHERE id = ?",
            (status, source_id),
        )

    # -- ficheros de carpeta vigilada ---------------------------------------
    def file_seen(self, source_id: int, path: str, size: int, mtime: float) -> bool:
        """¿Este fichero de la carpeta ya se procesó sin cambiar?"""
        row = self.one(
            "SELECT 1 FROM source_files WHERE source_id = ? AND path = ? "
            "AND size = ? AND mtime = ?",
            (source_id, path, size, mtime),
        )
        return row is not None

    def mark_file(self, source_id: int, path: str, size: int, mtime: float) -> None:
        """Anota un fichero de carpeta como procesado (upsert)."""
        self.execute(
            "INSERT INTO source_files (source_id, path, size, mtime, seen_at) "
            "VALUES (?, ?, ?, ?, datetime('now')) "
            "ON CONFLICT(source_id, path) DO UPDATE SET "
            "size = excluded.size, mtime = excluded.mtime, seen_at = excluded.seen_at",
            (source_id, path, size, mtime),
        )

    # -- KDMs ---------------------------------------------------------------
    def list_kdms(self, search: str = "", status: str | list[str] = "",
                  limit: int = 500,
                  screen_id: int | None = None,
                  unassigned: bool = False) -> list[sqlite3.Row]:
        sql = """
            SELECT k.*, s.name AS screen_name
            FROM kdms k LEFT JOIN screens s ON s.id = k.screen_id
            WHERE 1 = 1
        """
        params: list[Any] = []
        if isinstance(status, (list, tuple, set)):
            estados = [s for s in status if s]
            if estados:
                sql += " AND k.status IN (" + ",".join("?" * len(estados)) + ")"
                params.extend(estados)
        elif status:
            sql += " AND k.status = ?"
            params.append(status)
        if unassigned:
            # Agrupación «Sin sala» del desplegable
            sql += " AND k.screen_id IS NULL"
        elif screen_id is not None:
            sql += " AND k.screen_id = ?"
            params.append(screen_id)
        if search:
            like = f"%{search}%"
            sql += """ AND (k.title LIKE ? OR k.cpl_uuid LIKE ? OR k.kdm_uuid LIKE ?
                       OR k.sender LIKE ? OR k.subject LIKE ? OR k.filename LIKE ?
                       OR s.name LIKE ? OR k.target_cn LIKE ?)"""
            params += [like] * 8
        sql += " ORDER BY k.id DESC LIMIT ?"
        params.append(limit)
        return self.query(sql, params)

    def get_kdm(self, kdm_id: int) -> sqlite3.Row | None:
        return self.one("SELECT * FROM kdms WHERE id = ?", (kdm_id,))

    def save_kdm(self, data: dict[str, Any], kdm_id: int | None = None) -> int:
        fields = [
            "kdm_uuid", "cpl_uuid", "title", "filename", "sender", "subject",
            "received_at", "valid_from", "valid_to", "target_cn", "target_dnq",
            "screen_id", "source_id", "status", "delivered_at",
            "delivery_detail", "delivery_msg", "target_screen_id",
        ]
        values = [data.get(f) for f in fields]
        try:
            if kdm_id:
                sets = ", ".join(f"{f} = ?" for f in fields)
                self.execute(f"UPDATE kdms SET {sets} WHERE id = ?", values + [kdm_id])
                return kdm_id
            placeholders = ", ".join("?" for _ in fields)
            return self.execute(
                f"INSERT INTO kdms ({', '.join(fields)}) VALUES ({placeholders})", values
            )
        except sqlite3.IntegrityError:
            # Otra pasada guardó el mismo KDM entre la comprobación y el
            # INSERT: no es un fallo, ya está en la base. Se devuelve su id.
            existing = self.one(
                "SELECT id FROM kdms WHERE kdm_uuid = ? AND cpl_uuid = ? "
                "AND target_cn = ? AND filename = ?",
                (data.get("kdm_uuid"), data.get("cpl_uuid"),
                 data.get("target_cn"), data.get("filename")),
            )
            if existing is not None:
                return int(existing["id"])
            raise

    def kdm_exists(self, kdm_uuid: str, cpl_uuid: str, target_cn: str,
                   filename: str = "") -> bool:
        """¿Ya se recibió este KDM?

        Se deduplica por el identificador del propio KDM (más CPL y certificado
        destino), sin el nombre del fichero: el nombre con el que se guarda
        lleva la hora del pase y cambia en cada revisión.
        """
        row = self.one(
            "SELECT 1 FROM kdms WHERE kdm_uuid = ? AND cpl_uuid = ? AND target_cn = ?",
            (kdm_uuid, cpl_uuid, target_cn),
        )
        return row is not None

    # -- entregas -----------------------------------------------------------
    def add_delivery(self, kdm_id: int, screen_id: int | None, status: str, detail: str = "") -> None:
        self.execute(
            "INSERT INTO deliveries (kdm_id, screen_id, status, detail) VALUES (?, ?, ?, ?)",
            (kdm_id, screen_id, status, detail),
        )

    # -- logs ---------------------------------------------------------------
    def log(self, message: str, level: str = "info") -> None:
        self.execute(
            "INSERT INTO logs (level, message) VALUES (?, ?)", (level, message)
        )

    def list_logs(self, level: str = "", limit: int = 1000,
                  search: str = "") -> list[sqlite3.Row]:
        sql = "SELECT * FROM logs"
        where: list[str] = []
        params: list[Any] = []
        if level:
            where.append("level = ?")
            params.append(level)
        if search:
            where.append("message LIKE ?")
            params.append(f"%{search}%")
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        return self.query(sql, params)

    # -- panel --------------------------------------------------------------
    def counts(self) -> dict[str, int]:
        def c(sql: str) -> int:
            return int(self.scalar(sql, default=0))

        return {
            "kdms_total": c("SELECT COUNT(*) FROM kdms"),
            "kdms_new": c("SELECT COUNT(*) FROM kdms WHERE status = 'new'"),
            "kdms_pending": c(
                "SELECT COUNT(*) FROM kdms WHERE status IN ('new', 'matched')"
            ),
            "kdms_delivered": c("SELECT COUNT(*) FROM kdms WHERE status = 'delivered'"),
            "kdms_failed": c("SELECT COUNT(*) FROM kdms WHERE status = 'failed'"),
            "kdms_today": c("SELECT COUNT(*) FROM kdms WHERE date(created_at) = date('now')"),
            "screens": c("SELECT COUNT(*) FROM screens WHERE enabled = 1"),
            "sources": c("SELECT COUNT(*) FROM sources WHERE enabled = 1"),
            "errors_today": c(
                "SELECT COUNT(*) FROM logs WHERE level = 'error' AND date(ts) = date('now')"
            ),
        }

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:
            pass


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")
