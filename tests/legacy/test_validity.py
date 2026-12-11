"""Paso 2: semáforo de validez (verde / amarillo / rojo / azul)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.ui.page_kdms import validity_state


def iso(delta_days: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=delta_days)).isoformat(
        timespec="seconds"
    )


def main() -> int:
    cases = [
        # (descripción, desde, hasta, color esperado, texto contiene)
        ("en vigor (fin lejos)", iso(-1), iso(30), "#1a7f37", "En vigor"),
        ("caduca en 5 días (amarillo)", iso(-1), iso(5), "#9a6700", "Caduca en"),
        ("caduca en 2 días (rojo)", iso(-1), iso(2), "#cf222e", "Caduca en"),
        ("caducado", iso(-30), iso(-1), "#cf222e", "Caducado"),
        ("empieza mañana (azul)", iso(1), iso(30), "#0969da", "Empieza en"),
        ("sin fechas", "", "", "#57606a", "Sin fechas"),
        ("caduca en horas (rojo)", iso(-1), iso(0.5), "#cf222e", "Caduca en"),
    ]

    problems: list[str] = []
    for name, vf, vt, color, text in cases:
        got_text, got_color = validity_state(vf, vt)
        ok = got_color == color and text in got_text
        mark = "ok " if ok else "FALLO"
        print(f"  {mark} {name:32s} -> {got_text!r} {got_color}")
        if not ok:
            problems.append(f"{name}: {got_text!r} {got_color} "
                            f"(esperado {text!r} {color})")

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
