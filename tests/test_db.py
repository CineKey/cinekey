"""T7: WAL, timeout de bloqueo e inserción idempotente."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QLockFile

from app.db import Database


def _db(tmp_path: Path) -> Database:
    db = Database(tmp_path / "cinekey.db")
    db.init_schema()
    return db


def test_wal_and_busy_timeout_are_enabled(tmp_path: Path) -> None:
    db = _db(tmp_path)
    assert db.conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    assert db.conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000


def test_duplicate_kdm_returns_the_existing_id(tmp_path: Path) -> None:
    db = _db(tmp_path)
    data = {
        "kdm_uuid": "u1",
        "cpl_uuid": "c1",
        "target_cn": "CN=SALA-TEST",
        "filename": "kdm.xml",
        "status": "new",
    }
    first = db.save_kdm(data)
    second = db.save_kdm(data)
    assert first == second
    assert db.scalar("SELECT COUNT(*) FROM kdms") == 1


def test_single_instance_lock(tmp_path: Path) -> None:
    path = tmp_path / "cinekey.lock"
    first = QLockFile(str(path))
    second = QLockFile(str(path))
    assert first.tryLock(100)
    try:
        assert not second.tryLock(100)
    finally:
        first.unlock()
    assert second.tryLock(100)
    second.unlock()
