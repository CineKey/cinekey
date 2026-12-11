"""Semáforo de validez: los colores del tema claro no cambian."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.ui.page_kdms import validity_state


def iso(delta_days: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=delta_days)).isoformat(
        timespec="seconds"
    )


@pytest.mark.parametrize(
    ("valid_from", "valid_to", "color", "text"),
    [
        (iso(-1), iso(30), "#1a7f37", "En vigor"),
        (iso(-1), iso(5), "#9a6700", "Caduca en"),
        (iso(-1), iso(2), "#cf222e", "Caduca en"),
        (iso(-30), iso(-1), "#cf222e", "Caducado"),
        (iso(1), iso(30), "#0969da", "Empieza en"),
        ("", "", "#57606a", "Sin fechas"),
        (iso(-1), iso(0.5), "#cf222e", "Caduca en"),
    ],
)
def test_validity_colours(valid_from: str, valid_to: str,
                          color: str, text: str) -> None:
    got_text, got_color = validity_state(valid_from, valid_to)
    assert got_color == color
    assert text in got_text
