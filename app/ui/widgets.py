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
"""Piezas de interfaz reutilizables (sin dependencias nuevas)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class ElidedLabel(QLabel):
    """Etiqueta que recorta con «…» en vez de empujar el borde derecho.

    El texto completo queda en el tooltip. Se usa en la cabecera de página y
    en los contadores que antes se salían de la ventana.
    """

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full = ""
        self.setMinimumWidth(0)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        self.setText(text)

    # `QLabel.setText` no se puede llamar desde dentro sin recursión: se
    # guarda el texto completo y se pinta la versión recortada.
    def setText(self, text: str) -> None:  # noqa: N802 - API de Qt
        self._full = text or ""
        self._update_elide()

    def fullText(self) -> str:  # noqa: N802 - estilo Qt
        return self._full

    def resizeEvent(self, event) -> None:  # noqa: N802 - API de Qt
        super().resizeEvent(event)
        self._update_elide()

    def _update_elide(self) -> None:
        width = self.contentsRect().width()
        if width <= 0:
            QLabel.setText(self, self._full)
            return
        shown = self.fontMetrics().elidedText(
            self._full, Qt.TextElideMode.ElideRight, width
        )
        QLabel.setText(self, shown)
        self.setToolTip(self._full if shown != self._full else "")


class KpiCard(QFrame):
    """Tarjeta de métrica clicable: barra de acento, valor y subtítulo."""

    clicked = Signal(str)

    def __init__(
        self,
        key: str,
        label: str,
        tone: str = "accent",
        hint: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.key = key
        self.setObjectName("kpiCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(84)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        bar = QFrame(self)
        bar.setObjectName("kpiBar")
        bar.setProperty("tone", tone)
        bar.setFixedWidth(4)
        bar.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row.addWidget(bar)

        body = QVBoxLayout()
        body.setContentsMargins(14, 11, 14, 10)
        body.setSpacing(1)
        self.value = QLabel("0", self)
        self.value.setObjectName("cardValue")
        self.value.setProperty("tone", tone)
        self.value.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        self.caption = QLabel(label, self)
        self.caption.setObjectName("cardLabel")
        self.caption.setWordWrap(True)
        self.caption.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        self.hint = QLabel(hint, self)
        self.hint.setObjectName("cardHint")
        self.hint.setVisible(bool(hint))
        self.hint.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        body.addWidget(self.value)
        body.addWidget(self.caption)
        body.addWidget(self.hint)
        body.addStretch(1)
        row.addLayout(body, 1)

    def set_value(self, value: int | str) -> None:
        self.value.setText(str(value))

    def set_hint(self, text: str) -> None:
        self.hint.setText(text)
        self.hint.setVisible(bool(text))

    # -- interacción --------------------------------------------------------
    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
        ):
            self.clicked.emit(self.key)
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
            Qt.Key.Key_Space,
        ):
            self.clicked.emit(self.key)
            event.accept()
            return
        super().keyPressEvent(event)
