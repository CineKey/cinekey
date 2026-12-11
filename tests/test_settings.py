"""T6: los ajustes se guardan de forma atómica."""

from __future__ import annotations

import json
from pathlib import Path

from app.config import Settings


def test_save_is_atomic_and_leaves_valid_json(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    settings = Settings(path)
    settings.set("theme", "dark")
    settings.save()

    assert path.is_file()
    assert not path.with_name(path.name + ".tmp").exists()
    assert json.loads(path.read_text("utf-8"))["theme"] == "dark"


def test_previous_file_survives_a_failed_replace(monkeypatch, tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text('{"theme": "light"}', encoding="utf-8")
    settings = Settings(path)
    settings.set("theme", "dark")

    def boom(_src, _dst):
        raise OSError("disco lleno")

    monkeypatch.setattr("app.config.os.replace", boom)
    try:
        settings.save()
    except OSError:
        pass

    assert json.loads(path.read_text("utf-8"))["theme"] == "light"
