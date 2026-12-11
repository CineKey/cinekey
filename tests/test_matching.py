"""T4: el nombre de sala solo casa si es inequívoco."""

from __future__ import annotations

from app.core.matching import find_screen_by_text


class FakeDB:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows

    def list_screens(self, enabled_only: bool = False) -> list[dict]:
        return self.rows


def test_unique_room_name_matches() -> None:
    db = FakeDB([{"name": "Sala 1", "serial": "A1"},
                 {"name": "Sala 2", "serial": "B2"}])
    assert find_screen_by_text(db, "KDM para Sala 1")["name"] == "Sala 1"


def test_two_room_names_in_the_same_text_are_ambiguous() -> None:
    db = FakeDB([{"name": "Sala 1", "serial": "A1"},
                 {"name": "Sala 2", "serial": "B2"}])
    assert find_screen_by_text(db, "Sala 1 y Sala 2") is None


def test_no_room_name_returns_none() -> None:
    db = FakeDB([{"name": "Sala 1", "serial": "A1"}])
    assert find_screen_by_text(db, "sin coincidencias") is None
