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
"""Tema visual de CineKey (claro estilo escritorio).

Todos los colores del tema están en el diccionario PALETTE: cambiándolo
se cambia la apariencia completa de la aplicación sin tocar el QSS.
Estilo sobrio de escritorio (gris claro, bordes finos, esquinas poco
redondeadas, azul solo para lo importante).
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QIcon,
    QLinearGradient,
    QPalette,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QApplication

from app.config import DATA_DIR

# --- paleta del tema --------------------------------------------------------
PALETTE: dict[str, str] = {
    # superficies
    "bg": "#f4f5f7",           # fondo principal
    "bgDeep": "#ffffff",       # tablas, campos, barra lateral
    "surface": "#ffffff",      # tarjetas, cabeceras, menús
    "surfaceAlt": "#eceef1",   # botones y estados hover
    "rowAlt": "#f6f8fa",       # filas alternas de tabla
    # líneas
    "border": "#d0d7de",       # bordes
    "borderSoft": "#e3e6ea",   # líneas de rejilla
    "inputHoverBorder": "#c9d1d9",
    "indicatorBorder": "#8c959f",
    # texto
    "text": "#1f2328",         # texto principal
    "textDim": "#57606a",      # texto secundario
    "textMuted": "#8c959f",    # texto deshabilitado / tenue
    # acento
    "accent": "#0969da",       # color de acento (azul)
    "accentHover": "#0860c7",
    "accentDark": "#054fa8",
    "accentSoft": "#e3effd",   # fondo del elemento de navegación activo
    "onAccent": "#ffffff",     # texto sobre azul
    "selection": "#cfe2ff",    # fila de tabla seleccionada
    "selectionText": "#1f2328",
    # botones
    "btnHover": "#e3e6ea",
    "btnHoverBorder": "#c3cbd3",
    "primaryDisabledBg": "#c7d9f7",
    "primaryDisabledText": "#8c959f",
    "errHover": "#b6232e",
    "errPressed": "#9c1f28",
    # estados
    "ok": "#1a7f37",
    "err": "#cf222e",
    "warn": "#9a6700",
    "warnBg": "#fff8c5",
    "warnBorder": "#d4a72c",
    "warnText": "#7d4e00",
    "infoBg": "#ddf4ff",
    "infoBorder": "#0969da",
    "infoText": "#0550ae",
    # barras de desplazamiento
    "scroll": "#eaecef",
    "scrollHover": "#c9d1d9",
}


def _check_png() -> str:
    """Genera (una vez) el marcadito de los CheckBox y devuelve su ruta."""
    assets = DATA_DIR / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    path = assets / "check.png"
    if not path.exists():
        img = QImage(16, 16, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(
            QPen(
                QColor("#ffffff"),
                2.4,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.drawLine(3.5, 8.3, 6.4, 11.2)
        painter.drawLine(6.4, 11.2, 12.5, 4.6)
        painter.end()
        img.save(str(path))
    return path.as_posix()


def _render(c: dict[str, str]) -> str:
    out = QSS_TEMPLATE
    for key, value in c.items():
        out = out.replace("${" + key + "}", value)
    return out


QSS_TEMPLATE = """
* {
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
    color: ${text};
}

QMainWindow, QWidget#root { background: ${bg}; }

/* --- Barra lateral --- */
QWidget#sidebar { background: ${bgDeep}; border-right: 1px solid ${border}; }
QLabel#appTitle {
    font-size: 17px; font-weight: 700; color: ${text};
    padding: 6px 10px 0 14px;
}
QLabel#appSubtitle { font-size: 11px; color: ${textMuted}; padding: 2px 10px 12px 14px; }

QPushButton#nav {
    background: transparent; color: ${textDim};
    border: none; border-left: 3px solid transparent;
    border-radius: 4px;
    text-align: left; padding: 7px 10px; margin: 1px 8px;
    font-size: 13px;
}
QPushButton#nav:hover { background: ${surfaceAlt}; color: ${text}; }
QPushButton#nav:checked {
    background: ${accentSoft}; color: ${accent};
    border-left: 3px solid ${accent};
    font-weight: 600;
}

/* --- Cabecera de página --- */
QLabel#pageTitle { font-size: 16px; font-weight: 700; color: ${text}; }
QLabel#pageHint { font-size: 12px; color: ${textDim}; }
QLabel#expiryBanner {
    background: ${warnBg}; color: ${warnText};
    border: 1px solid ${warnBorder}; border-left: 4px solid ${warn};
    border-radius: 4px; padding: 8px 12px; font-size: 13px; font-weight: 600;
}

/* --- Aviso: la entrega está apagada (no parecer rota) --- */
QFrame#notice {
    background: ${infoBg}; border: 1px solid ${infoBorder};
    border-left: 4px solid ${accent}; border-radius: 4px;
}
QLabel#noticeText {
    color: ${infoText}; font-size: 13px; font-weight: 600;
    background: transparent; border: none;
}

/* --- Tarjetas --- */
QFrame#card {
    background: ${surface}; border: 1px solid ${border};
    border-radius: 6px;
}
QLabel#cardValue { font-size: 20px; font-weight: 700; color: ${text}; }
QLabel#cardLabel { font-size: 12px; color: ${textDim}; }

/* --- Botones --- */
QPushButton {
    background: ${surfaceAlt}; color: ${text};
    border: 1px solid ${border}; border-radius: 4px;
    padding: 5px 13px; min-height: 16px;
}
QPushButton:hover { background: ${btnHover}; border-color: ${btnHoverBorder}; }
QPushButton:pressed { background: ${border}; }
QPushButton:focus { border-color: ${accent}; }
QPushButton:disabled {
    color: ${textMuted}; background: ${surface}; border-color: ${borderSoft};
}
QPushButton#primary {
    background: ${accent}; border-color: ${accent}; color: ${onAccent}; font-weight: 600;
}
QPushButton#primary:hover { background: ${accentHover}; border-color: ${accentHover}; }
QPushButton#primary:pressed { background: ${accentDark}; border-color: ${accentDark}; }
QPushButton#primary:disabled {
    background: ${primaryDisabledBg}; border-color: ${primaryDisabledBg};
    color: ${primaryDisabledText};
}
QPushButton#danger {
    background: ${err}; border-color: ${err}; color: ${onAccent}; font-weight: 600;
}
QPushButton#danger:hover { background: ${errHover}; border-color: ${errHover}; }
QPushButton#danger:pressed { background: ${errPressed}; border-color: ${errPressed}; }

/* --- Tablas --- */
QTableWidget, QTableView {
    background: ${bgDeep}; alternate-background-color: ${rowAlt};
    border: 1px solid ${border}; border-radius: 5px;
    gridline-color: ${borderSoft};
    selection-background-color: ${selection}; selection-color: ${selectionText};
}
QTableView::item { padding: 4px 6px; }
QTableView::item:hover { background: ${surfaceAlt}; }
QHeaderView::section {
    background: ${surfaceAlt}; color: ${textDim};
    border: none; border-right: 1px solid ${border}; border-bottom: 1px solid ${border};
    padding: 6px 9px; font-weight: 600; font-size: 12px;
}
QHeaderView::section:hover { background: ${btnHover}; color: ${text}; }
QTableCornerButton::section {
    background: ${surfaceAlt}; border: none;
    border-right: 1px solid ${border}; border-bottom: 1px solid ${border};
}

/* --- Formularios --- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {
    background: ${bgDeep}; border: 1px solid ${border}; border-radius: 4px;
    padding: 5px 9px; color: ${text};
    selection-background-color: ${accent}; selection-color: ${onAccent};
}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {
    border-color: ${inputHoverBorder};
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QPlainTextEdit:focus, QTextEdit:focus {
    border: 1px solid ${accent};
}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    color: ${textMuted}; background: ${surfaceAlt};
}
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background: ${surface}; border: 1px solid ${border};
    selection-background-color: ${selection}; selection-color: ${selectionText};
    outline: none; padding: 2px;
}

/* --- Casillas y botones de opción --- */
QCheckBox, QRadioButton { color: ${text}; spacing: 8px; }
QCheckBox:disabled, QRadioButton:disabled { color: ${textMuted}; }
QCheckBox::indicator, QRadioButton::indicator {
    width: 15px; height: 15px;
    border: 1px solid ${indicatorBorder}; background: ${bgDeep};
}
QCheckBox::indicator { border-radius: 3px; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: ${accent}; }
QCheckBox::indicator:checked {
    background: ${accent}; border-color: ${accent};
    image: url("${check}");
}
QCheckBox::indicator:checked:hover {
    background: ${accentHover}; border-color: ${accentHover};
}
QCheckBox::indicator:disabled { background: ${surfaceAlt}; border-color: ${border}; }
QRadioButton::indicator { border-radius: 9px; }
QRadioButton::indicator:checked { background: ${bgDeep}; border: 4px solid ${accent}; }

/* --- Cajas agrupadas --- */
QGroupBox {
    border: 1px solid ${border}; border-radius: 5px;
    margin-top: 12px; padding-top: 14px; padding-bottom: 4px;
    font-weight: 600; color: ${text};
}
QGroupBox::title {
    subcontrol-origin: margin; left: 10px; padding: 0 6px;
    color: ${textDim};
}

/* --- Pestañas --- */
QTabWidget::pane {
    border: 1px solid ${border}; border-radius: 5px;
    background: ${bg}; top: -1px;
}
QTabBar::tab {
    background: ${surfaceAlt}; color: ${textDim};
    padding: 7px 16px; margin-right: 2px;
    border: 1px solid ${border}; border-bottom: none;
    border-top-left-radius: 4px; border-top-right-radius: 4px;
}
QTabBar::tab:selected {
    background: ${accent}; border-color: ${accent};
    color: ${onAccent}; font-weight: 600;
}
QTabBar::tab:hover:!selected { background: ${btnHover}; color: ${text}; }

/* --- Barras de desplazamiento --- */
QScrollBar:vertical { background: ${bg}; width: 12px; border-radius: 6px; }
QScrollBar::handle:vertical {
    background: ${scroll}; border-radius: 6px; min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: ${scrollHover}; }
QScrollBar:horizontal { background: ${bg}; height: 12px; border-radius: 6px; }
QScrollBar::handle:horizontal {
    background: ${scroll}; border-radius: 6px; min-width: 30px;
}
QScrollBar::handle:horizontal:hover { background: ${scrollHover}; }
QScrollBar::add-line, QScrollBar::sub-line {
    height: 0; width: 0; background: transparent; border: none;
}
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QScrollBar::corner { background: transparent; }

/* --- Estados --- */
QLabel#statusOk { color: ${ok}; font-weight: 600; }
QLabel#statusErr { color: ${err}; font-weight: 600; }
QLabel#statusWarn { color: ${warn}; font-weight: 600; }
QLabel#muted { color: ${textDim}; }

/* --- Superficies auxiliares --- */
QScrollArea { border: none; background: transparent; }
QSplitter::handle { background: ${border}; }
QDialog { background: ${bg}; }
QMessageBox { background: ${surface}; }
QStatusBar { background: ${bgDeep}; color: ${textDim}; border-top: 1px solid ${border}; }
QStatusBar::item { border: none; }
/* Reloj de la barra de estado: hora del equipo, a la derecha. */
QLabel#clock { color: ${textDim}; font-family: "Consolas", "Courier New", monospace;
               padding: 0 10px; }
QMenuBar { background: ${bgDeep}; color: ${text}; }
QMenuBar::item:selected { background: ${surfaceAlt}; }
QMenu {
    background: ${surface}; color: ${text};
    border: 1px solid ${border}; border-radius: 5px; padding: 4px;
}
QMenu::item {
    padding: 6px 24px 6px 14px; border-radius: 4px; margin: 1px 3px;
}
QMenu::item:selected { background: ${accent}; color: ${onAccent}; }
QMenu::item:disabled { color: ${textMuted}; }
QMenu::separator { height: 1px; background: ${border}; margin: 4px 8px; }
QToolTip {
    background: ${surface}; color: ${text};
    border: 1px solid ${border}; padding: 5px 8px; border-radius: 4px;
    font-size: 12px;
}
"""


def _build_qss() -> str:
    c = dict(PALETTE)
    c["check"] = _check_png()
    return _render(c)


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(PALETTE["bg"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(PALETTE["text"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(PALETTE["bgDeep"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(PALETTE["rowAlt"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(PALETTE["text"]))
    palette.setColor(QPalette.ColorRole.Button, QColor(PALETTE["surfaceAlt"]))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(PALETTE["text"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(PALETTE["accent"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(PALETTE["onAccent"]))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(PALETTE["surface"]))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(PALETTE["text"]))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(PALETTE["textMuted"]))
    palette.setColor(QPalette.ColorRole.Link, QColor(PALETTE["accent"]))
    palette.setColor(QPalette.ColorRole.Mid, QColor(PALETTE["border"]))
    palette.setColor(QPalette.ColorRole.Dark, QColor(PALETTE["btnHoverBorder"]))
    # Estados deshabilitados
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText,
        QColor(PALETTE["textMuted"]),
    )
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text,
        QColor(PALETTE["textMuted"]),
    )
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText,
        QColor(PALETTE["textMuted"]),
    )
    app.setPalette(palette)
    app.setStyleSheet(_build_qss())


def app_icon(size: int = 256) -> QIcon:
    """Icono de CineKey: cuadrado redondeado azul con una llave blanca."""

    source = QPixmap(size, size)
    source.fill(Qt.GlobalColor.transparent)
    painter = QPainter(source)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    margin = size * 0.06
    rect = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor(PALETTE["accentHover"]))
    gradient.setColorAt(1.0, QColor(PALETTE["accentDark"]))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawRoundedRect(rect, size * 0.22, size * 0.22)

    # Llave blanca (anillo + eje a 45° + dos dientes)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(
        QPen(
            QColor("#ffffff"),
            size * 0.075,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    cx = cy = size * 0.35
    radius = size * 0.135
    painter.drawEllipse(QRectF(cx - radius, cy - radius, 2 * radius, 2 * radius))

    angle = math.radians(45)
    x0 = cx + radius * math.cos(angle)
    y0 = cy + radius * math.sin(angle)
    x1 = y1 = size * 0.78
    painter.drawLine(QPointF(x0, y0), QPointF(x1, y1))
    for t in (0.6, 0.82):
        bx = x0 + (x1 - x0) * t
        by = y0 + (y1 - y0) * t
        painter.drawLine(
            QPointF(bx, by),
            QPointF(bx - size * 0.09, by + size * 0.09),
        )
    painter.end()

    icon = QIcon()
    for px in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(
            source.scaled(
                px, px,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
    return icon
