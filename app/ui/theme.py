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
"""Tema visual de CineKey (claro y oscuro).

Todos los colores viven en `PALETTES`: cambiando una entrada se cambia la
apariencia completa sin tocar el QSS. El QSS es el mismo para los dos temas;
solo cambian los valores que se sustituyen.

· `light`: el tema de escritorio de siempre (gris claro, azul solo para lo
  importante). Sus valores no se tocan: hay pruebas que comparan colores.
· `dark`: pensado para cabina con poca luz. Fondos gris pizarra, superficies
  elevadas, texto de buen contraste y semáforos suaves.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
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

# --- paletas ----------------------------------------------------------------
#: Tema claro: los mismos valores de siempre.
LIGHT: dict[str, str] = {
    # superficies
    "bg": "#f4f5f7",           # fondo principal
    "bgDeep": "#ffffff",       # tablas, campos, barra lateral
    "surface": "#ffffff",      # tarjetas, cabeceras, menús
    "surfaceAlt": "#eceef1",   # botones y estados hover
    "surfaceHover": "#f6f8fa",  # tarjeta bajo el ratón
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
    "purple": "#8250df",
    "teal": "#0e7490",
    # barras de desplazamiento
    "scroll": "#eaecef",
    "scrollHover": "#c9d1d9",
}

#: Tema oscuro de cabina (gris pizarra, contraste cómodo de noche).
DARK: dict[str, str] = {
    # superficies
    "bg": "#1c2128",
    "bgDeep": "#161b22",
    "surface": "#22272e",
    "surfaceAlt": "#2d333b",
    "surfaceHover": "#262d36",
    "rowAlt": "#1e242c",
    # líneas
    "border": "#3d444d",
    "borderSoft": "#2b323a",
    "inputHoverBorder": "#5a6572",
    "indicatorBorder": "#6e7781",
    # texto
    "text": "#e6edf3",
    "textDim": "#adbac7",
    "textMuted": "#7d8590",
    # acento
    "accent": "#58a6ff",
    "accentHover": "#79b8ff",
    "accentDark": "#388bfd",
    "accentSoft": "#1f2f45",
    "onAccent": "#0d1117",
    "selection": "#1f3b5c",
    "selectionText": "#e6edf3",
    # botones
    "btnHover": "#353c44",
    "btnHoverBorder": "#505a66",
    "primaryDisabledBg": "#26364a",
    "primaryDisabledText": "#7d8590",
    "errHover": "#ff9a9c",
    "errPressed": "#d95f63",
    # estados (semáforos suaves, no fluorescentes)
    "ok": "#56d364",
    "err": "#f2777a",
    "warn": "#d29922",
    "warnBg": "#3a2d0a",
    "warnBorder": "#9e6a03",
    "warnText": "#f0c674",
    "infoBg": "#17293b",
    "infoBorder": "#1f6feb",
    "infoText": "#9ecbff",
    "purple": "#bc8cff",
    "teal": "#39c5cf",
    # barras de desplazamiento
    "scroll": "#2d333b",
    "scrollHover": "#444c56",
}

PALETTES: dict[str, dict[str, str]] = {"light": LIGHT, "dark": DARK}

#: Compatibilidad: el tema claro es la referencia histórica.
PALETTE: dict[str, str] = LIGHT

_active: str = "light"


def palette() -> dict[str, str]:
    """Colores del tema activo (para lo que se pinta a mano)."""
    return PALETTES[_active]


def color(key: str) -> str:
    """Un color del tema activo por su nombre."""
    return PALETTES[_active].get(key, LIGHT.get(key, "#000000"))


def current_mode() -> str:
    """`light` o `dark` (nunca `auto`: eso se resuelve al aplicar)."""
    return _active


def resolve_mode(mode: str) -> str:
    """`auto` → lo que diga el sistema; si no lo sabe, claro."""
    if mode not in ("auto", "light", "dark"):
        return "light"
    if mode != "auto":
        return mode
    try:
        scheme = QGuiApplication.styleHints().colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return "dark"
    except Exception:  # noqa: BLE001 - Qt antiguo o plataforma rara
        pass
    return "light"


def _check_png(check_color: str) -> str:
    """Genera (una vez) el marcadito de los CheckBox y devuelve su ruta."""
    assets = DATA_DIR / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    name = "check_" + check_color.strip("#").lower() + ".png"
    path = assets / name
    if not path.exists():
        img = QImage(16, 16, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(
            QPen(
                QColor(check_color),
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

/* ===================== Barra lateral ===================== */
QWidget#sidebar, QFrame#sidebar {
    background: ${bgDeep};
    border-right: 1px solid ${border};
}
QLabel#appTitle {
    font-size: 17px; font-weight: 700; color: ${text};
    padding: 6px 10px 0 14px;
}
QLabel#appSubtitle { font-size: 11px; color: ${textMuted}; padding: 2px 10px 12px 14px; }

QPushButton#nav {
    background: transparent; color: ${textDim};
    border: none; border-left: 3px solid transparent;
    border-radius: 5px;
    text-align: left; padding: 8px 10px 8px 9px; margin: 1px 8px;
    font-size: 13px;
}
QPushButton#nav:hover { background: ${surfaceAlt}; color: ${text}; }
QPushButton#nav:checked {
    background: ${accentSoft}; color: ${accent};
    border-left: 3px solid ${accent};
    font-weight: 600;
}
QPushButton#nav:focus { outline: none; }
/* Separador fino antes de «Primeros pasos». */
QFrame#navSep { background: ${borderSoft}; border: none; }

/* ===================== Cabecera de página ===================== */
QLabel#pageTitle { font-size: 16px; font-weight: 700; color: ${text}; }
QLabel#pageHint { font-size: 12px; color: ${textDim}; }
QLabel#reviewStatus { font-size: 12px; color: ${textDim}; padding: 1px 2px; }
QLabel#reviewStatus[state="ok"]   { color: ${ok}; }
QLabel#reviewStatus[state="busy"] { color: ${accent}; }
QLabel#reviewStatus[state="idle"] { color: ${warn}; }
QLabel#expiryBanner {
    background: ${warnBg}; color: ${warnText};
    border: 1px solid ${warnBorder}; border-left: 4px solid ${warn};
    border-radius: 5px; padding: 8px 12px; font-size: 13px; font-weight: 600;
}

/* Aviso: la entrega está apagada (no parecer rota) */
QFrame#notice {
    background: ${infoBg}; border: 1px solid ${infoBorder};
    border-left: 4px solid ${accent}; border-radius: 5px;
}
QLabel#noticeText {
    color: ${infoText}; font-size: 13px; font-weight: 600;
    background: transparent; border: none;
}

/* ===================== Tarjetas ===================== */
QFrame#card {
    background: ${surface}; border: 1px solid ${border};
    border-radius: 7px;
}
QLabel#cardValue { font-size: 20px; font-weight: 700; color: ${text}; }
QLabel#cardLabel { font-size: 12px; color: ${textDim}; }
QLabel#cardHint { font-size: 11px; color: ${textMuted}; }
QLabel#sectionTitle { font-size: 14px; font-weight: 700; color: ${text}; }
QLabel#aboutTitle { font-size: 17pt; font-weight: 700; color: ${text}; }
QLabel#aboutSection { font-size: 13pt; font-weight: 700; color: ${text}; margin-top: 10px; }
QLabel#aboutText { color: ${textDim}; }

/* Tarjetas KPI: toda la tarjeta es un botón. */
QFrame#kpiCard {
    background: ${surface}; border: 1px solid ${border};
    border-radius: 7px;
}
QFrame#kpiCard:hover { border-color: ${accent}; background: ${surfaceHover}; }
QLabel#cardValue[tone="accent"] { color: ${accent}; }
QLabel#cardValue[tone="warn"]   { color: ${warn}; }
QLabel#cardValue[tone="ok"]     { color: ${ok}; }
QLabel#cardValue[tone="err"]    { color: ${err}; }
QLabel#cardValue[tone="purple"] { color: ${purple}; }
QLabel#cardValue[tone="teal"]   { color: ${teal}; }
QFrame#kpiBar[tone="accent"] { background: ${accent}; border: none; border-radius: 2px; }
QFrame#kpiBar[tone="warn"]   { background: ${warn}; border: none; border-radius: 2px; }
QFrame#kpiBar[tone="ok"]     { background: ${ok}; border: none; border-radius: 2px; }
QFrame#kpiBar[tone="err"]    { background: ${err}; border: none; border-radius: 2px; }
QFrame#kpiBar[tone="purple"] { background: ${purple}; border: none; border-radius: 2px; }
QFrame#kpiBar[tone="teal"]   { background: ${teal}; border: none; border-radius: 2px; }

/* ===================== Últimos eventos ===================== */
QFrame#eventRow {
    background: transparent; border: none;
    border-bottom: 1px solid ${borderSoft};
}
QFrame#eventRow:hover { background: ${rowAlt}; }
QLabel#eventTime {
    color: ${textMuted}; font-family: "Consolas", "Courier New", monospace;
    font-size: 11px;
}
QLabel#eventLevel { font-size: 11px; font-weight: 700; }
QLabel#eventLevel[level="error"] { color: ${err}; }
QLabel#eventLevel[level="warn"]  { color: ${warn}; }
QLabel#eventLevel[level="info"]  { color: ${textMuted}; }
QLabel#eventMsg { color: ${text}; font-size: 12px; }

/* ===================== Botones ===================== */
QPushButton {
    background: ${surfaceAlt}; color: ${text};
    border: 1px solid ${border}; border-radius: 5px;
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
QPushButton#ghost {
    background: transparent; border: 1px solid transparent;
    color: ${textDim}; padding: 3px 8px; font-size: 12px; min-height: 14px;
}
QPushButton#ghost:hover {
    background: ${surfaceAlt}; border-color: ${border}; color: ${text};
}
QPushButton#ghost:disabled { color: ${textMuted}; background: transparent; }

/* ===================== Tablas ===================== */
QTableWidget, QTableView {
    background: ${bgDeep}; alternate-background-color: ${rowAlt};
    border: 1px solid ${border}; border-radius: 6px;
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

/* ===================== Formularios ===================== */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {
    background: ${bgDeep}; border: 1px solid ${border}; border-radius: 5px;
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

/* ===================== Casillas y botones de opción ===================== */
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

/* ===================== Cajas agrupadas ===================== */
QGroupBox {
    border: 1px solid ${border}; border-radius: 6px;
    margin-top: 14px; padding-top: 16px; padding-bottom: 6px;
    font-weight: 600; color: ${text};
}
QGroupBox::title {
    subcontrol-origin: margin; left: 10px; padding: 0 6px;
    color: ${textDim};
}

/* ===================== Pestañas ===================== */
QTabWidget::pane {
    border: 1px solid ${border}; border-radius: 6px;
    background: ${bg}; top: -1px;
}
QTabBar::tab {
    background: ${surfaceAlt}; color: ${textDim};
    padding: 7px 16px; margin-right: 2px;
    border: 1px solid ${border}; border-bottom: none;
    border-top-left-radius: 5px; border-top-right-radius: 5px;
}
QTabBar::tab:selected {
    background: ${accent}; border-color: ${accent};
    color: ${onAccent}; font-weight: 600;
}
QTabBar::tab:hover:!selected { background: ${btnHover}; color: ${text}; }

/* ===================== Barras de desplazamiento ===================== */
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

/* ===================== Estados ===================== */
QLabel#statusOk { color: ${ok}; font-weight: 600; }
QLabel#statusErr { color: ${err}; font-weight: 600; }
QLabel#statusWarn { color: ${warn}; font-weight: 600; }
QLabel#muted { color: ${textDim}; }

/* ===================== Superficies auxiliares ===================== */
QScrollArea { border: none; background: transparent; }
QSplitter::handle { background: ${border}; width: 1px; height: 1px; }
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
    border: 1px solid ${border}; border-radius: 6px; padding: 4px;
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


def _build_qss(c: dict[str, str]) -> str:
    values = dict(c)
    values["check"] = _check_png(c["onAccent"])
    return _render(values)


def _build_palette(c: dict[str, str]) -> QPalette:
    palette_ = QPalette()
    palette_.setColor(QPalette.ColorRole.Window, QColor(c["bg"]))
    palette_.setColor(QPalette.ColorRole.WindowText, QColor(c["text"]))
    palette_.setColor(QPalette.ColorRole.Base, QColor(c["bgDeep"]))
    palette_.setColor(QPalette.ColorRole.AlternateBase, QColor(c["rowAlt"]))
    palette_.setColor(QPalette.ColorRole.Text, QColor(c["text"]))
    palette_.setColor(QPalette.ColorRole.Button, QColor(c["surfaceAlt"]))
    palette_.setColor(QPalette.ColorRole.ButtonText, QColor(c["text"]))
    palette_.setColor(QPalette.ColorRole.Highlight, QColor(c["accent"]))
    palette_.setColor(QPalette.ColorRole.HighlightedText, QColor(c["onAccent"]))
    palette_.setColor(QPalette.ColorRole.ToolTipBase, QColor(c["surface"]))
    palette_.setColor(QPalette.ColorRole.ToolTipText, QColor(c["text"]))
    palette_.setColor(QPalette.ColorRole.PlaceholderText, QColor(c["textMuted"]))
    palette_.setColor(QPalette.ColorRole.Link, QColor(c["accent"]))
    palette_.setColor(QPalette.ColorRole.Mid, QColor(c["border"]))
    palette_.setColor(QPalette.ColorRole.Dark, QColor(c["btnHoverBorder"]))
    # Estados deshabilitados
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        palette_.setColor(
            QPalette.ColorGroup.Disabled, role, QColor(c["textMuted"])
        )
    return palette_


def apply_theme(app: QApplication, mode: str = "light") -> None:
    """Aplica el tema indicado (`light`, `dark` o `auto`)."""
    global _active
    _active = resolve_mode(mode)
    c = PALETTES[_active]
    app.setStyle("Fusion")
    app.setPalette(_build_palette(c))
    app.setStyleSheet(_build_qss(c))


def app_icon(size: int = 256) -> QIcon:
    """Icono de CineKey: cuadrado redondeado azul con una llave blanca."""

    c = palette()
    source = QPixmap(size, size)
    source.fill(Qt.GlobalColor.transparent)
    painter = QPainter(source)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    margin = size * 0.06
    rect = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor(c["accentHover"]))
    gradient.setColorAt(1.0, QColor(c["accentDark"]))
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
