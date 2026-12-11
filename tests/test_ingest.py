"""Ingesta con KDMs sintéticos: guarda una vez y deduplica."""

from __future__ import annotations

import shutil
from pathlib import Path

import app.core.ingest as ingest_mod
from app.core.ingest import ingest_files
from app.db import Database


class Item:
    def __init__(self, filename: str, payload: bytes) -> None:
        self.filename = filename
        self.payload = payload
        self.sender = "test@example.com"
        self.subject = "KDM de prueba"
        self.body = ""
        self.date = ""


def _prepare(tmp_path: Path, monkeypatch) -> Database:
    monkeypatch.setattr(ingest_mod, "INBOX_DIR", tmp_path / "inbox")
    db = Database(tmp_path / "test.db")
    db.init_schema()
    return db


def test_synthetic_kdm_is_stored_once(tmp_path: Path, monkeypatch, kdm_xml: bytes) -> None:
    db = _prepare(tmp_path, monkeypatch)
    try:
        first = ingest_files(db, [Item("kdm.xml", kdm_xml)])
        second = ingest_files(db, [Item("kdm.xml", kdm_xml)])
        third = ingest_files(db, [Item("otro-nombre.xml", kdm_xml)])

        assert first.stored == 1
        assert second.stored == 0
        assert second.duplicated == 1
        assert third.stored == 0
        assert db.scalar("SELECT COUNT(*) FROM kdms") == 1
    finally:
        shutil.rmtree(tmp_path, ignore_errors=True)
