"""Sondeo: ¿por qué el área de contenido y la tabla salen claras con el tema?"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QTableWidget, QWidget

from app.ui.theme import apply_theme


def px(img, x, y):
    c = img.pixelColor(x, y)
    return f"#{c.red():02x}{c.green():02x}{c.blue():02x}"


def main() -> int:
    app = QApplication(sys.argv)
    apply_theme(app)

    w = QWidget()
    w.resize(300, 200)
    tbl = QTableWidget(2, 2, w)
    tbl.setGeometry(10, 10, 280, 180)
    w.show()
    app.processEvents()

    img = w.grab().toImage()
    print("fondo ventana:", px(img, 295, 195))
    print("tabla (zona celdas):", px(img, 150, 100))
    print("tabla (borde):", px(img, 15, 15))

    # ¿Está la regla de tabla en el QSS aplicado?
    qss = app.styleSheet()
    i = qss.find("QTableWidget")
    print("regla tabla en QSS:", repr(qss[i:i + 120]) if i >= 0 else "AUSENTE")

    # Paleta real de la app
    pal = app.palette()
    print("palette Window:", pal.color(pal.currentColorGroup(),
                                       pal.ColorRole.Window).name())
    print("palette Base:", pal.color(pal.currentColorGroup(),
                                     pal.ColorRole.Base).name())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
