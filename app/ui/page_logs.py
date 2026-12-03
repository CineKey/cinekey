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
"""Página de registro de eventos."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.ui import table_sort, timefmt
from app.i18n import tr

LEVEL_COLORS = {"info": "#57606a", "warn": "#9a6700", "error": "#cf222e"}
LEVEL_LABELS = {"info": tr("Información"), "warn": tr("Aviso"), "error": tr("Error")}


class LogsPage(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.filter = QComboBox()
        self.filter.addItem(tr("Todos los niveles"), "")
        for key, label in LEVEL_LABELS.items():
            self.filter.addItem(label, key)
        self.filter.currentIndexChanged.connect(lambda _i: self.refresh())

        self.btn_refresh = QPushButton(tr("Actualizar"))
        self.btn_clear = QPushButton(tr("Vaciar registro"))
        self.count = QLabel("")
        count_label = self.count
        count_label.setObjectName("muted")

        bar.addWidget(self.filter)
        bar.addWidget(self.btn_refresh)
        bar.addWidget(self.btn_clear)
        bar.addStretch(1)
        bar.addWidget(count_label)
        layout.addLayout(bar)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("Fecha y hora"), tr("Nivel"), tr("Mensaje")])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        # Anchos fijos (ver nota en page_kdms): ResizeToContents es cuadrático.
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 150)
        self.table.setColumnWidth(1, 110)
        # Orden al pulsar la cabecera (por defecto, lo más reciente arriba).
        table_sort.enable_sort(self.table, section=0, descending=True)
        layout.addWidget(self.table, 1)

        self.btn_refresh.clicked.connect(self.refresh)
        self.btn_clear.clicked.connect(self._clear)

    def refresh(self) -> None:
        level = self.filter.currentData() or ""
        rows = self.window.db.list_logs(level=level, limit=2000)
        self.table.setUpdatesEnabled(False)
        sorting = table_sort.begin_refill(self.table)
        try:
            self.table.setRowCount(len(rows))
            for i, r in enumerate(rows):
                values = [
                    # `logs.ts` está en UTC sin zona: se enseña en hora local.
                    timefmt.to_local(r["ts"], naive_utc=True, seconds=True),
                    LEVEL_LABELS.get(r["level"], r["level"]),
                    r["message"],
                ]
                for col, value in enumerate(values):
                    # La columna de fecha ordena por el UTC original, no por
                    # el texto local (así el orden no cambia con el horario
                    # de verano).
                    item = table_sort.SortItem(
                        value, key=r["ts"] if col == 0 else None
                    )
                    if col == 1:
                        item.setForeground(QColor(LEVEL_COLORS.get(r["level"], "#57606a")))
                    elif col == 2:
                        # Si la ventana es estrecha el texto se corta con
                        # «…»: con el ratón encima se ve el mensaje entero.
                        item.setToolTip(str(r["message"]))
                    self.table.setItem(i, col, item)
        finally:
            self.table.setUpdatesEnabled(True)
            table_sort.end_refill(self.table, sorting)
        self.count.setText(tr("{v0} evento(s)").format(v0=len(rows)))

    def _clear(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        if (
            QMessageBox.question(
                self, tr("Vaciar"), tr("¿Borrar todos los eventos del registro?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.window.db.execute("DELETE FROM logs")
            self.refresh()
