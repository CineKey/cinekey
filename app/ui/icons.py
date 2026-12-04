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
"""Iconos monocromos de CineKey.

Se dibujan con `QPainter` sobre una rejilla de 24×24, así que no hacen falta
ficheros SVG ni el módulo QtSvg: el `.exe` no crece y el color se toma del
tema activo (normal / activo / deshabilitado).

`nav_icon(nombre)` devuelve un `QIcon` con los dos estados que usa un botón
marcable: `Off` (inactivo) y `On` (activo). Al cambiar de tema se vuelven a
pedir y salen con los colores nuevos.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

from app.ui import theme

#: Nombres válidos (los usan el menú, la tabla de fuentes y los avisos).
NAMES = (
    "dashboard", "sources", "screens", "kdms", "settings", "logs", "about",
    "onboarding", "mail", "folder", "portal",
)

_cache: dict[tuple[str, str, int], QPixmap] = {}


def _draw(p: QPainter, name: str) -> None:
    """Traza el icono en la rejilla 24×24 (el lienzo ya está escalado)."""
    if name == "dashboard":
        # Cuatro baldosas: el resumen de un vistazo.
        for x, y in ((3.5, 3.5), (13, 3.5), (3.5, 13), (13, 13)):
            p.drawRoundedRect(QRectF(x, y, 7.5, 7.5), 1.6, 1.6)
    elif name in ("sources", "mail"):
        # Sobre.
        p.drawRoundedRect(QRectF(3, 5, 18, 14), 2, 2)
        p.drawPolyline(
            [QPointF(3.8, 6.2), QPointF(12, 13), QPointF(20.2, 6.2)]
        )
    elif name == "screens":
        # Monitor de sala.
        p.drawRoundedRect(QRectF(3, 4, 18, 12), 2, 2)
        p.drawLine(QPointF(12, 16), QPointF(12, 20))
        p.drawLine(QPointF(8, 20.5), QPointF(16, 20.5))
    elif name == "kdms":
        # Llave.
        p.drawEllipse(QRectF(4.5, 4.5, 7, 7))
        p.drawLine(QPointF(10.2, 10.2), QPointF(20, 20))
        p.drawLine(QPointF(16.4, 16.4), QPointF(13.6, 19.2))
        p.drawLine(QPointF(19, 19), QPointF(16.2, 21.8))
    elif name == "settings":
        # Tres deslizadores.
        for y, knob in ((6, 9.0), (12, 15.0), (18, 7.0)):
            p.drawLine(QPointF(3, y), QPointF(21, y))
            p.save()
            p.setBrush(QColor(p.pen().color()))
            p.drawEllipse(QPointF(knob, y), 1.9, 1.9)
            p.restore()
    elif name == "logs":
        # Lista.
        for y in (7, 12, 17):
            p.drawLine(QPointF(9, y), QPointF(21, y))
            p.save()
            p.setBrush(QColor(p.pen().color()))
            p.drawEllipse(QPointF(5, y), 1.1, 1.1)
            p.restore()
    elif name == "about":
        # Información.
        p.drawEllipse(QRectF(3.5, 3.5, 17, 17))
        p.drawLine(QPointF(12, 11), QPointF(12, 16.5))
        p.save()
        p.setBrush(QColor(p.pen().color()))
        p.drawEllipse(QPointF(12, 8), 1.15, 1.15)
        p.restore()
    elif name == "onboarding":
        # Bandera de salida: primeros pasos.
        p.drawLine(QPointF(6, 3), QPointF(6, 21))
        p.drawPolyline(
            [QPointF(6, 4.5), QPointF(18.5, 7.5), QPointF(6, 10.5)]
        )
    elif name == "folder":
        # Carpeta vigilada.
        p.drawPolyline(
            [
                QPointF(3, 7), QPointF(3, 19), QPointF(21, 19),
                QPointF(21, 7.5), QPointF(12, 7.5), QPointF(10, 4.5),
                QPointF(3, 4.5), QPointF(3, 7),
            ]
        )
    elif name == "portal":
        # Portal del distribuidor: mundo.
        p.drawEllipse(QRectF(3.5, 3.5, 17, 17))
        p.drawEllipse(QRectF(8, 3.5, 8, 17))
        p.drawLine(QPointF(3.5, 12), QPointF(20.5, 12))
    else:  # pragma: no cover - nombre desconocido: punto discreto
        p.drawEllipse(QRectF(9, 9, 6, 6))


def _pixmap(name: str, color_hex: str, px: int) -> QPixmap:
    key = (name, color_hex, px)
    cached = _cache.get(key)
    if cached is not None:
        return cached
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(px / 24.0, px / 24.0)
    p.setPen(
        QPen(
            QColor(color_hex),
            1.7,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    p.setBrush(Qt.BrushStyle.NoBrush)
    _draw(p, name)
    p.end()
    _cache[key] = pm
    return pm


def icon(name: str, *, active: bool = False) -> QIcon:
    """Icono con color normal (o activo) y sus estados deshabilitados."""
    c = theme.palette()
    normal = c["accent"] if active else c["textDim"]
    result = QIcon()
    for px in (16, 18, 20, 24, 32, 36, 48):
        result.addPixmap(
            _pixmap(name, normal, px), QIcon.Mode.Normal, QIcon.State.Off
        )
        result.addPixmap(
            _pixmap(name, c["accent"], px), QIcon.Mode.Normal, QIcon.State.On
        )
        result.addPixmap(
            _pixmap(name, c["textMuted"], px), QIcon.Mode.Disabled,
            QIcon.State.Off,
        )
        result.addPixmap(
            _pixmap(name, c["textMuted"], px), QIcon.Mode.Disabled,
            QIcon.State.On,
        )
    return result


def nav_icon(name: str) -> QIcon:
    """Icono para el menú lateral (inactivo gris, activo azul)."""
    return icon(name)


def source_icon(kind: str) -> QIcon:
    """Icono de la tabla de fuentes según su tipo."""
    return icon({"folder": "folder", "portal": "portal"}.get(kind, "mail"))
