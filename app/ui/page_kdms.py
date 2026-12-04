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
"""Página de KDMs: tabla de búsqueda, detalle y estado de entrega."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.config import resolve_data_path
from app.core import delivery, maintenance
from app.ui import table_sort, timefmt, worker
from app.ui.theme import color as theme_color
from app.ui.widgets import ElidedLabel
from app.i18n import tr

STATUS_LABELS = {
    "new": tr("Recibido"),
    "matched": tr("Pendiente"),
    "delivered": tr("Entregado"),
    "failed": tr("Error de entrega"),
    "expired": tr("Caducado"),
    "ignored": tr("Ignorado"),
}

def status_color(status: str) -> str:
    """Color del estado según el tema activo."""
    return {
        "new": theme_color("accent"),
        "matched": theme_color("warn"),
        "delivered": theme_color("ok"),
        "failed": theme_color("err"),
        "expired": theme_color("textDim"),
        "ignored": theme_color("textDim"),
    }.get(status, theme_color("textDim"))

#: Columna de la casilla de verificación (marcar KDM para entregarlos).
CHECK_COL = 0
COLUMNS = [
    "", tr("Recibido"), tr("Película"), tr("Validez"), tr("Sala"),
    tr("Válido desde"), tr("Válido hasta"), tr("Estado"),
]
#: Columna de cada dato, ya con la casilla delante.
COL_RECEIVED, COL_TITLE, COL_VALIDITY, COL_SCREEN = 1, 2, 3, 4
COL_FROM, COL_TO, COL_STATUS = 5, 6, 7

# Anchos fijos (la columna 1 «Película» se estira). NO usar ResizeToContents:
# Qt vuelve a medir todas las filas en cada setItem → coste cuadrático y la
# ventana se quedaba en «No responde» con cientos de KDM.
# Fuera el CN (ya está en la sala) y el CPL (solo ruido): lo que importa es
# la caducidad, la película, la sala y cuándo se recibió.
# La columna «Validez» va la tercera, para verse sin scroll.
COLUMN_WIDTHS = {
    CHECK_COL: 34,   # casilla de marcar
    1: 145,   # Recibido
    2: 420,   # Película (el nombre del KDM es largo: se arrastra si hace falta)
    3: 130,   # Validez (semáforo)
    4: 150,   # Sala
    5: 120,   # Válido desde
    6: 120,   # Válido hasta
    7: 115,   # Estado
}

#: Ajuste de las columnas guardado por el usuario (Ajustes → settings.json).
COLUMNS_SETTING = "kdm_columns_widths"

# El semáforo de la columna «Validez» sale del tema activo (en claro, los
# colores de siempre; hay pruebas que los comparan).


def validity_state(valid_from: str, valid_to: str) -> tuple[str, str]:
    """(texto, color) de la validez de un KDM en este momento."""
    from app.core.maintenance import _parse_dt

    now = datetime.now(timezone.utc)
    end = _parse_dt(valid_to)
    start = _parse_dt(valid_from)

    if end is None and start is None:
        return tr("Sin fechas"), theme_color("textDim")
    if end is not None and end < now:
        return tr("Caducado"), theme_color("err")
    if start is not None and start > now:
        days = (start - now).total_seconds() / 86400
        return tr("Empieza en {v0}").format(v0=_days(days)), theme_color("accent")
    if end is not None:
        days = (end - now).total_seconds() / 86400
        if days <= 2:
            return tr("Caduca en {v0}").format(v0=_days(days)), theme_color("err")
        if days <= 7:
            return tr("Caduca en {v0}").format(v0=_days(days)), theme_color("warn")
        return tr("En vigor"), theme_color("ok")
    return tr("En vigor"), theme_color("ok")


def _days(days: float) -> str:
    if days < 1:
        hours = max(1, int(round(days * 24)))
        return tr("{v0} h").format(v0=hours)
    return tr("{v0} d").format(v0=int(round(days)))


_bold_font_cache = None


def _bold_font():
    """Fuente en negrita para la columna de validez (se crea una sola vez)."""
    global _bold_font_cache
    if _bold_font_cache is None:
        from PySide6.QtGui import QFont
        font = QFont()
        font.setBold(True)
        _bold_font_cache = font
    return _bold_font_cache


class KdmsPage(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # -- barra de herramientas --
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Buscar por película, CPL, sala, remitente…"))
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(300)

        self.filter_status = QComboBox()
        self.filter_status.addItem(tr("Todos los estados"), "")
        self.filter_status.addItem(tr("Pendientes de entregar"), "pending")
        for key, label in STATUS_LABELS.items():
            self.filter_status.addItem(label, key)
        self.filter_status.currentIndexChanged.connect(lambda _i: self.refresh())

        # Agrupación por salas: cada sala es una entrada del desplegable y los
        # KDM sin sala asignada quedan aparte, en «— Sin sala —».
        self.filter_screen = QComboBox()
        self.filter_screen.setMinimumWidth(180)
        self.filter_screen.currentIndexChanged.connect(lambda _i: self.refresh())

        self.btn_refresh = QPushButton(tr("Actualizar"))
        self.btn_open = QPushButton(tr("Abrir XML"))
        self.btn_deliver = QPushButton(tr("Entregar ahora"))
        self.btn_deliver.setObjectName("primary")
        self.btn_deliver.setEnabled(False)
        self.btn_deliver.setToolTip(
            tr("Entrega el KDM seleccionado a su sala: FTP con reintentos o "
            "SOAP Dolby (sendLicense) según el método de la sala")
        )
        self.btn_verify = QPushButton(tr("Comprobar"))
        self.btn_verify.setToolTip(tr(
            "Pregunta a los equipos qué KDM tienen de verdad, sin enviar "
            "nada, y avisa de las que figuran como entregadas pero ya no "
            "están (borradas a mano, equipo restaurado, IMB cambiada)"))
        self.btn_deliver_all = QPushButton(tr("Entregar pendientes"))
        self.btn_deliver_all.setToolTip(
            tr("Entrega de golpe los KDM pendientes y vuelve a intentar los que "
            "dieron error antes (por si el equipo ya está encendido)")
        )

        # Marcar varios: casillas en la tabla (también con Ctrl/Mayús), sin
        # depender de la fila seleccionada. Lo marcado se entrega o se abre
        # junto, en un solo paso.
        self.btn_check_all = QPushButton(tr("Marcar todo"))
        self.btn_check_all.setToolTip(
            tr("Marca todas las KDM de la lista (con los filtros aplicados)")
        )
        self.btn_uncheck_all = QPushButton(tr("Desmarcar"))
        self.btn_uncheck_all.setToolTip(tr("Desmarca todas las KDM"))

        self.lbl_checked = ElidedLabel("")
        self.lbl_checked.setObjectName("pageHint")

        # Dos filas: buscar/filtrar arriba y acciones abajo. Antes iba todo
        # en una sola y los botones de la derecha se recortaban.
        bar.addWidget(self.search, 1)
        bar.addWidget(self.filter_screen)
        bar.addWidget(self.filter_status)
        bar.addWidget(self.btn_refresh)
        layout.addLayout(bar)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(self.btn_open)
        actions.addWidget(self.btn_deliver)
        actions.addWidget(self.btn_verify)
        actions.addWidget(self.btn_deliver_all)
        actions.addStretch(1)
        actions.addWidget(self.btn_check_all)
        actions.addWidget(self.btn_uncheck_all)
        layout.addLayout(actions)
        layout.addWidget(self.lbl_checked)

        # -- aviso de caducidad (KDM que acaban y no se han renovado) --
        # Se resume en una línea y el listado completo queda tras «Ver detalle»:
        # con muchas salas, concatenarlas todas no cabía.
        self.banner_wrap = QWidget()
        banner_row = QHBoxLayout(self.banner_wrap)
        banner_row.setContentsMargins(0, 0, 0, 0)
        banner_row.setSpacing(8)
        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.setObjectName("expiryBanner")
        self.btn_expiry_detail = QPushButton(tr("Ver detalle"))
        self.btn_expiry_detail.setObjectName("ghost")
        self.btn_expiry_detail.clicked.connect(self._show_expiry_detail)
        banner_row.addWidget(self.banner, 1)
        banner_row.addWidget(
            self.btn_expiry_detail, 0, Qt.AlignmentFlag.AlignTop
        )
        self.banner_wrap.setVisible(False)
        layout.addWidget(self.banner_wrap)
        #: Filas (sala, película, caduca) del aviso actual.
        self._expiry_rows: list[tuple[str, str, str]] = []

        # -- aviso: la entrega está apagada (no debe parecer rota) --
        # Un solo sitio, una sola línea y el botón al lado: el operador ve el
        # KDM «Casado» y nada más, y cree que la app no funciona.
        self.notice = QFrame()
        self.notice.setObjectName("notice")
        notice_layout = QHBoxLayout(self.notice)
        notice_layout.setContentsMargins(14, 10, 14, 10)
        notice_layout.setSpacing(12)
        self.notice_text = QLabel()
        self.notice_text.setObjectName("noticeText")
        self.notice_text.setWordWrap(True)
        self.btn_notice = QPushButton("")
        self.btn_notice.setObjectName("primary")
        notice_layout.addWidget(self.notice_text, 1)
        notice_layout.addWidget(self.btn_notice, 0, Qt.AlignmentFlag.AlignTop)
        self.notice.setVisible(False)
        layout.addWidget(self.notice)
        self.btn_notice.clicked.connect(self._notice_action)

        # Escribir no debe rellenar la tabla en cada tecla: se retarda 300 ms.
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(300)
        self._search_timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda _t: self._search_timer.start())

        # -- tabla + detalle --
        split = QSplitter(Qt.Orientation.Vertical)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        # Varias filas a la vez (Ctrl/Mayús): el detalle muestra la última
        # pulsada y la entrega usa las casillas marcadas.
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        # La casilla va fija y estrecha. El resto —incluida «Película»— lo
        # puede arrastrar el usuario: el nombre del KDM se corta por el ancho
        # de la columna (no por número de caracteres), así que quien quiera
        # verlo entero solo tiene que ensancharla, y el ancho se guarda.
        header.setSectionResizeMode(CHECK_COL, QHeaderView.ResizeMode.Fixed)
        for col, width in COLUMN_WIDTHS.items():
            if col == CHECK_COL:
                continue
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
            self.table.setColumnWidth(col, width)
        self.table.setColumnWidth(CHECK_COL, COLUMN_WIDTHS[CHECK_COL])
        header.setStretchLastSection(False)
        self._restore_column_widths()
        # Orden al pulsar la cabecera: por defecto, lo más reciente arriba
        # (que es el mismo orden en que los traía la consulta).
        table_sort.enable_sort(self.table, section=0, descending=True)
        self.table.itemSelectionChanged.connect(self._show_detail)
        split.addWidget(self.table)

        detail_box = QWidget()
        detail_layout = QVBoxLayout(detail_box)
        detail_layout.setContentsMargins(0, 8, 0, 12)
        detail_layout.setSpacing(6)
        self.detail_title = QLabel(tr("Detalle del KDM"))
        self.detail_title.setObjectName("sectionTitle")
        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setMaximumHeight(210)
        self.detail.document().setDocumentMargin(10)
        detail_layout.addWidget(self.detail_title)
        detail_layout.addWidget(self.detail)
        split.addWidget(detail_box)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)

        layout.addWidget(split, 1)

        self.btn_refresh.clicked.connect(self.refresh)
        self.btn_open.clicked.connect(self._open_xml)
        self.btn_deliver.clicked.connect(self.deliver_selected)
        self.btn_deliver_all.clicked.connect(self.deliver_all_pending)
        self.btn_verify.clicked.connect(self.verify_delivered)
        self.btn_check_all.clicked.connect(lambda: self._set_all_checked(True))
        self.btn_uncheck_all.clicked.connect(lambda: self._set_all_checked(False))
        self.table.itemChanged.connect(self._on_item_changed)

        self._row_ids: list[int] = []
        self._notice_mode = ""
        self._filling = False
        #: ids marcados con la casilla (sobreviven al orden y al refresco).
        self._checked: set[int] = set()

    # -- refresco -----------------------------------------------------------
    def _fill_screens(self) -> None:
        """Rellena el desplegable de salas sin perder la selección.

        Los datos de cada entrada son claves de texto («all», «none»,
        «screen:<id>»): PySide6 no compara bien las tuplas en findData().
        """
        current = self.filter_screen.currentData()
        self.filter_screen.blockSignals(True)
        try:
            self.filter_screen.clear()
            self.filter_screen.addItem(tr("Todas las salas"), "all")
            for s in self.window.db.list_screens():
                count = self.window.db.scalar(
                    "SELECT COUNT(*) FROM kdms WHERE screen_id = ?", (s["id"],)
                )
                self.filter_screen.addItem(
                    tr("{v0}  ({v1})").format(v0=s['name'], v1=count), f"screen:{s['id']}"
                )
            none_count = self.window.db.scalar(
                "SELECT COUNT(*) FROM kdms WHERE screen_id IS NULL"
            )
            self.filter_screen.addItem(
                tr("— Sin sala —  ({v0})").format(v0=none_count), "none"
            )
            index = self.filter_screen.findData(current)
            if index < 0:
                index = 0
            self.filter_screen.setCurrentIndex(index)
        finally:
            self.filter_screen.blockSignals(False)

    def refresh(self) -> None:
        self._fill_screens()
        search = self.search.text().strip()
        status = self.filter_status.currentData() or ""
        if status == "pending":
            # «Pendientes» agrupa recibidos y casados sin entregar; el
            # contador de Inicio usa la misma suma.
            status = ["new", "matched"]
        key = self.filter_screen.currentData() or "all"
        screen_id = None
        unassigned = False
        if key == "none":
            unassigned = True
        elif key.startswith("screen:"):
            screen_id = int(key.split(":", 1)[1])
        rows = self.window.db.list_kdms(
            search=search, status=status,
            screen_id=screen_id, unassigned=unassigned,
        )
        self._row_ids = [r["id"] for r in rows]
        # Lo marcado que ya no está en la lista (otro filtro, borrado) se
        # olvida: si no, «Entregar» tras cambiar de filtro enviaría invisibles.
        self._checked &= {r["id"] for r in rows}
        # Sin repintado por celda: se pinta una sola vez al terminar.
        self.table.setUpdatesEnabled(False)
        sorting = table_sort.begin_refill(self.table)
        self._filling = True
        try:
            self.table.setRowCount(len(rows))

            for i, r in enumerate(rows):
                screen_name = r["screen_name"] or tr("— sin sala —")
                vtext, vcolor = validity_state(
                    r["valid_from"] or "", r["valid_to"] or ""
                )
                # La casilla va la primera y lleva el id: marcar es local.
                check = table_sort.SortItem("")
                check.setFlags(
                    Qt.ItemFlag.ItemIsUserCheckable
                    | Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                )
                check.setData(table_sort.ID_ROLE, r["id"])
                check.setData(
                    Qt.ItemDataRole.CheckStateRole,
                    Qt.CheckState.Checked
                    if r["id"] in self._checked
                    else Qt.CheckState.Unchecked,
                )
                check.setToolTip(
                    tr("Marcar esta KDM para entregarla o abrirla junto con "
                       "las demás")
                )
                self.table.setItem(i, CHECK_COL, check)

                values = [
                    timefmt.to_local(r["received_at"]) or "—",
                    r["title"] or "—",
                    vtext,
                    screen_name,
                    timefmt.to_local(r["valid_from"]) or "—",
                    timefmt.to_local(r["valid_to"]) or "—",
                    STATUS_LABELS.get(r["status"], r["status"]),
                ]
                # La fecha visible va en hora local, pero se ordena por el
                # valor guardado (UTC con zona), que sí es cronológico.
                raw = {
                    0: r["received_at"],
                    4: r["valid_from"],
                    5: r["valid_to"],
                }
                for offset, value in enumerate(values):
                    col = offset + 1
                    item = table_sort.SortItem(value, key=raw.get(offset))
                    if col == COL_TITLE:
                        # El nombre del KDM es largo y se corta por el ancho:
                        # el tooltip lo enseña entero sin ensanchar nada.
                        item.setToolTip(value)
                    if col == COL_RECEIVED:
                        # El id viaja en la celda: así ordenar por una
                        # columna no descuadra «Entregar» / «Abrir XML».
                        item.setData(table_sort.ID_ROLE, r["id"])
                    if col == COL_STATUS:
                        item.setForeground(QColor(status_color(r["status"])))
                    elif col == COL_VALIDITY:
                        item.setForeground(QColor(vcolor))
                        item.setFont(_bold_font())
                    elif col in (COL_FROM, COL_TO):
                        # Las fechas se tiñen con el mismo semáforo
                        item.setForeground(QColor(vcolor))
                    if col == COL_SCREEN and not r["screen_name"]:
                        item.setForeground(QColor(theme_color("warn")))
                    self.table.setItem(i, col, item)
        finally:
            self._filling = False
            self.table.setUpdatesEnabled(True)
            table_sort.end_refill(self.table, sorting)

        if self.table.rowCount():
            self.table.selectRow(0)
        else:
            self.detail.setPlainText("")
            self.detail_title.setText(tr("Detalle del KDM"))

        self._update_checked_label()
        self._update_banner(rows)
        self._update_notice()
        self.window.pages["dashboard"].refresh()

    def _update_notice(self) -> None:
        """Aviso único de que la entrega está apagada (no debe parecer rota).

        Dos casos, en este orden:
          1. auto-entrega desactivada con KDM casados → «Activar entrega»;
          2. auto-entrega activa pero la sala está en «Ignorar» → «Ver salas».
        """
        db, settings = self.window.db, self.window.settings
        try:
            pending = int(db.scalar(
                "SELECT COUNT(*) FROM kdms WHERE status = 'matched'", default=0
            ))
        except Exception:  # noqa: BLE001 - el aviso no debe romper la página
            pending = 0

        if not pending:
            self._notice_mode = ""
            self.notice.setVisible(False)
            return

        if not settings.get("auto_deliver_matched", False):
            self._notice_mode = "auto"
            self.notice_text.setText(
                tr("Entrega automática desactivada: {v0} KDM casado(s) esperando y no se enviarán a las salas.").format(v0=pending)
            )
            self.btn_notice.setText(tr("Activar entrega"))
            self.notice.setVisible(True)
            return

        try:
            ignored = int(db.scalar(
                "SELECT COUNT(*) FROM kdms k JOIN screens s ON s.id = k.screen_id "
                "WHERE k.status = 'matched' AND s.delivery_method = 'ignore'",
                default=0,
            ))
        except Exception:  # noqa: BLE001
            ignored = 0
        if ignored:
            self._notice_mode = "screens"
            self.notice_text.setText(
                tr("{v0} KDM casado(s) en salas con entrega «Ignorar»: no se entregarán hasta cambiar el método de la sala.").format(v0=ignored)
            )
            self.btn_notice.setText(tr("Ver salas"))
            self.notice.setVisible(True)
            return

        self._notice_mode = ""
        self.notice.setVisible(False)

    def _notice_action(self) -> None:
        """Botón del aviso: activa la entrega o lleva a las salas."""
        if getattr(self, "_notice_mode", "") == "auto":
            self.window.settings.set("auto_deliver_matched", True)
            self.window.settings.save()
            self.window.db.log(tr("Entrega automática activada desde el aviso de KDMs"))
            self.window.say(tr("Entrega automática activada"))
            self.refresh()
        elif self._notice_mode == "screens":
            self.window.goto("screens")

    def set_status_filter(self, status: str = "") -> None:
        """Selecciona un filtro de estado por su clave (lo usan las tarjetas)."""
        index = self.filter_status.findData(status or "")
        if index < 0:
            index = 0
        if self.filter_status.currentIndex() == index:
            # Aunque no cambie el índice, el refresco es necesario al venir
            # de otra vista.
            self.refresh()
        else:
            self.filter_status.setCurrentIndex(index)

    def _update_banner(self, rows) -> None:
        """Aviso de KDM que caducan en menos de 2 días sin renovación.

        Se busca entre las filas visibles (con los filtros aplicados) para no
        avisar de cosas que el operador ya tiene filtradas fuera. El resumen
        dice cuántos y en qué salas; el listado completo, en «Ver detalle».
        """
        soon: dict[str, list[tuple[str, str]]] = {}
        for r in rows:
            if r["status"] in ("expired", "ignored"):
                continue
            text, color = validity_state(
                r["valid_from"] or "", r["valid_to"] or ""
            )
            if color != theme_color("err") or not text.startswith(tr("Caduca en")):
                continue
            screen = r["screen_name"] or tr("sin sala")
            soon.setdefault(screen, []).append(
                (r["title"] or "—", timefmt.to_local(r["valid_to"]) or "—")
            )

        if not soon:
            self._expiry_rows = []
            self.banner.setVisible(False)
            self.banner_wrap.setVisible(False)
            self.banner.setText("")
            return

        total = sum(len(v) for v in soon.values())
        salas = ", ".join(sorted(soon))
        self.banner.setText(
            tr("⚠ {v0} KDM caducan en menos de 2 días ({v1}).\n"
               "Comprueba si la película sigue en cartel: si sale de la "
               "programación de esta semana, pide la renovación al "
               "distribuidor.").format(v0=total, v1=salas)
        )
        self._expiry_rows = [
            (sala, titulo, caduca)
            for sala, items in sorted(soon.items())
            for titulo, caduca in items
        ]
        self.banner.setVisible(True)
        self.banner_wrap.setVisible(True)

    def _show_expiry_detail(self) -> None:
        """Listado completo de las KDM del aviso, una por línea."""
        if not self._expiry_rows:
            return
        lines = [
            tr("Sala · Película · Caduca"),
            "",
        ]
        lines += [
            f"· {sala} · {titulo} · {caduca}"
            for sala, titulo, caduca in self._expiry_rows[:80]
        ]
        if len(self._expiry_rows) > 80:
            lines.append(tr("… y {v0} más.").format(v0=len(self._expiry_rows) - 80))
        box = QMessageBox(self)
        box.setWindowTitle(tr("KDM próximas a caducar"))
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(tr("{v0} KDM caducan en menos de 2 días").format(
            v0=len(self._expiry_rows)))
        box.setInformativeText(
            tr("Comprueba si la película sigue en cartel y pide la renovación "
               "al distribuidor si hace falta.")
        )
        box.setDetailedText("\n".join(lines))
        box.exec()

    # -- casillas de verificación -------------------------------------------
    def _on_item_changed(self, item) -> None:
        """Casilla pulsada: se apunta el id marcado (no toca la BD)."""
        if self._filling or item is None or item.column() != CHECK_COL:
            return
        kid = item.data(table_sort.ID_ROLE)
        if kid is None:
            return
        if item.checkState() == Qt.CheckState.Checked:
            self._checked.add(int(kid))
        else:
            self._checked.discard(int(kid))
        self._update_checked_label()

    def _set_all_checked(self, checked: bool) -> None:
        """«Marcar todo» / «Desmarcar»: solo las filas de la lista actual."""
        self._filling = True
        self.table.setUpdatesEnabled(False)
        try:
            for row in range(self.table.rowCount()):
                item = self.table.item(row, CHECK_COL)
                if item is None:
                    continue
                kid = item.data(table_sort.ID_ROLE)
                item.setData(
                    Qt.ItemDataRole.CheckStateRole,
                    Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked,
                )
                if kid is not None:
                    if checked:
                        self._checked.add(int(kid))
                    else:
                        self._checked.discard(int(kid))
        finally:
            self.table.setUpdatesEnabled(True)
            self._filling = False
        self._update_checked_label()

    def checked_ids(self) -> list[int]:
        """KDM marcadas, en el orden en que se ven en la tabla."""
        ids: list[int] = []
        for row in range(self.table.rowCount()):
            item = self.table.item(row, CHECK_COL)
            if item is None or item.checkState() != Qt.CheckState.Checked:
                continue
            kid = item.data(table_sort.ID_ROLE)
            if kid is not None:
                ids.append(int(kid))
        return ids

    def _update_checked_label(self) -> None:
        total = len(self.checked_ids())
        if total:
            self.lbl_checked.setText(
                tr("{v0} KDM marcadas · «Entregar ahora» las entrega todas, "
                "«Abrir XML» las abre todas").format(v0=total)
            )
        else:
            self.lbl_checked.setText(
                tr("Marca las KDM con la casilla para entregarlas o abrirlas "
                "en bloque")
            )

    # -- anchos de columna (los ajusta el usuario y se recuerdan) -----------
    def _restore_column_widths(self) -> None:
        """Devuelve las columnas al ancho que dejó el usuario."""
        saved = self.window.settings.get(COLUMNS_SETTING) or {}
        if not isinstance(saved, dict):
            return
        for key, width in saved.items():
            try:
                col, px = int(key), int(width)
            except (TypeError, ValueError):
                continue
            if not 0 <= col < len(COLUMNS):
                continue
            if px >= 30:
                self.table.setColumnWidth(col, px)

    def save_column_widths(self) -> None:
        """Guarda el ancho actual de cada columna (se llama al salir)."""
        widths = {}
        for col in range(len(COLUMNS)):
            if col == CHECK_COL:
                continue
            widths[str(col)] = int(self.table.columnWidth(col))
        self.window.settings.set(COLUMNS_SETTING, widths)
        self.window.settings.save()

    def _current_id(self) -> int | None:
        return table_sort.row_id(self.table, self._row_ids)

    def _show_detail(self) -> None:
        kid = self._current_id()
        self._update_actions()
        if kid is None:
            self.detail.setPlainText("")
            return
        r = self.window.db.get_kdm(kid)
        if r is None:
            return
        screen_name = tr("— sin sala —")
        if r["screen_id"]:
            scr = self.window.db.get_screen(r["screen_id"])
            screen_name = scr["name"] if scr else "—"

        state = STATUS_LABELS.get(r["status"], r["status"])
        if r["delivered_at"]:
            state = tr("{v0} · {v1}").format(
                v0=state, v1=timefmt.to_local(r['delivered_at']))

        # Lo esencial primero: qué película, para qué sala, si está bien y
        # qué cuenta la entrega. El CN no sale (es configuración de la sala)
        # salvo que el KDM no tenga sala: entonces es lo único que explica
        # por qué no ha casado.
        vtext, vcolor = validity_state(r["valid_from"] or "", r["valid_to"] or "")
        dim = theme_color("textDim")
        muted = theme_color("textMuted")

        def row(label: str, value: object, value_color: str = "") -> str:
            text = html.escape(str(value))
            if value_color:
                text = (f'<span style="color:{value_color}; font-weight:600;">'
                        f"{text}</span>")
            return (
                f'<p style="margin:0 0 3px 0;">'
                f'<span style="color:{dim};">{html.escape(label)}</span>'
                f"&nbsp;&nbsp;{text}</p>"
            )

        parts = [
            row(tr("Película"), r["title"] or "—"),
            row(tr("Sala"), screen_name),
            row(tr("Estado"), state, status_color(r["status"])),
            row(
                tr("Válido"),
                tr("{v0}  →  {v1}").format(
                    v0=timefmt.to_local(r["valid_from"]) or "—",
                    v1=timefmt.to_local(r["valid_to"]) or "—",
                ),
                vcolor,
            ),
            row(tr("Validez"), vtext, vcolor),
            row(tr("Recibido"), timefmt.to_local(r["received_at"]) or "—"),
        ]
        if r["delivery_msg"]:
            parts.append(row(tr("Entrega"), r["delivery_msg"]))
        if r["sender"] or r["subject"]:
            parts.append(row(
                tr("Correo"),
                tr("{v0} · {v1}").format(
                    v0=r["sender"] or "—", v1=r["subject"] or "—"
                ),
            ))

        if not r["screen_id"]:
            parts.append(
                f'<p style="margin:8px 0 0 0; color:{theme_color("warn")};">'
                f'{html.escape(tr("Sin sala asignada: el CN de este KDM no coincide con ninguna sala configurada."))}'
                "</p>"
            )
            parts.append(row(tr("CN destino"), r["target_cn"] or "—"))

        parts.append(
            f'<p style="margin:10px 0 4px 0; color:{dim}; font-weight:600;">'
            f'{html.escape(tr("Detalle técnico"))}</p>'
        )
        for label, value in (
            (tr("Fichero"), r["filename"] or "—"),
            (tr("KDM UUID"), r["kdm_uuid"] or "—"),
            (tr("CPL UUID"), r["cpl_uuid"] or "—"),
            (tr("Ruta XML"), r["delivery_detail"] or "—"),
        ):
            parts.append(row(label, value, muted))

        self.detail_title.setText(tr("Detalle · {v0}").format(v0=r['title'] or r['filename'] or 'KDM'))
        self.detail.setHtml("".join(parts))

    def _update_actions(self) -> None:
        kid = self._current_id()
        r = self.window.db.get_kdm(kid) if kid else None
        self.btn_deliver.setEnabled(r is not None and r["status"] in ("matched", "failed"))
        self.btn_open.setEnabled(r is not None and bool(r["delivery_detail"]))

    # -- entrega ------------------------------------------------------------
    def deliver_selected(self) -> None:
        # Si hay casillas marcadas, se entregan esas; si no, la fila
        # seleccionada (lo de siempre, sin cambiar de costumbre).
        ids = self.checked_ids()
        if not ids:
            kid = self._current_id()
            if kid is None:
                return
            ids = [kid]
        self._run_delivery(ids)

    def verify_delivered(self) -> None:
        """Comprueba en los equipos (solo lectura) que las KDMs dadas por
        entregadas siguen estando, y avisa de las que ya no."""
        db = self.window.db
        rows = db.list_kdms(status="delivered", limit=2000)
        if not rows:
            QMessageBox.information(
                self, tr("Nada que comprobar"),
                tr("Todavía no hay ninguna KDM entregada."))
            return
        if QMessageBox.question(
            self, tr("Comprobar entregas"),
            tr("Se preguntará a los equipos qué KDM tienen de verdad "
               "({v0} entregadas). No se envía nada.\n\n"
               "Tarda unos segundos por sala. ¿Continuar?").format(v0=len(rows)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return

        ids = [int(r["id"]) for r in rows]
        self.btn_verify.setEnabled(False)

        def job(progress):
            return delivery.verify_delivered(
                db, self.window.settings, ids,
                progress=lambda i, n: progress(
                    tr("Comprobando {v0}/{v1}…").format(v0=i, v1=n)),
            )

        def done(result) -> None:
            self.btn_verify.setEnabled(True)
            self.window.statusBar().showMessage(tr("Comprobación terminada"), 5000)
            self._show_verify_result(result)

        def failed(error: str) -> None:
            self.btn_verify.setEnabled(True)
            QMessageBox.warning(self, tr("Comprobar entregas"), str(error))

        worker.launch(
            self, job, done, failed,
            on_progress=lambda msg: self.window.statusBar().showMessage(msg),
        )

    def _show_verify_result(self, result: dict) -> None:
        """Resumen de la comprobación, y aviso aparte de lo que falta."""
        missing = result.get("missing") or []
        present = result.get("present") or []
        unknown = result.get("unknown") or []
        errors = result.get("errors") or []

        lines = [
            tr("En el equipo: {v0}").format(v0=len(present)),
            tr("Ya no están: {v0}").format(v0=len(missing)),
            tr("No se pudo comprobar: {v0}").format(v0=len(unknown)),
        ]
        if errors:
            lines.append("")
            lines.extend(f"· {e}" for e in errors[:6])
        if missing:
            lines.append("")
            lines.append(tr("Estas figuran como entregadas pero el equipo ya "
                            "no las tiene:"))
            for row in missing[:20]:
                lines.append(f"· {row['screen_name'] or '—'} · "
                             f"{delivery._short_title(row['title'], 60)}")
            if len(missing) > 20:
                lines.append(tr("… y {v0} más.").format(v0=len(missing) - 20))
            lines.append("")
            lines.append(tr("Para volver a entregarlas hace falta su .xml: si "
                            "ya no está en la carpeta de entrada, hay que "
                            "buscarlo en el correo."))

        box = QMessageBox(self)
        box.setWindowTitle(tr("Comprobar entregas"))
        box.setIcon(QMessageBox.Icon.Warning if missing
                    else QMessageBox.Icon.Information)
        box.setText(tr("Comprobación terminada"))
        box.setInformativeText("\n".join(lines))
        box.exec()

    def deliver_all_pending(self) -> None:
        # Antes de entregar, un recasado: si la sala se añadió (o se borró)
        # después de recibir la KDM, aquí recupera su sala sin esperar a la
        # revisión automática.
        rematched = maintenance.rematch_unmatched(self.window.db)
        rows = self.window.db.list_kdms(status="matched", limit=2000)
        ids = [r["id"] for r in rows]
        # Los que dieron error antes también: el equipo puede estar ya
        # encendido, la red arreglada o la IMB alimentada. Se reintentan los
        # mismos que elegiría el reintento automático (sin los fallos que no se
        # arreglan solos, sin caducados, sin salas apagadas y sin los que
        # agotaron los intentos) — pero sin esperar el plazo entre intentos:
        # el operador lo está pidiendo a mano.
        retry = [k for k in delivery.retry_candidates(
            self.window.db,
            limit=delivery.RETRY_FAILED_PER_RUN,
            ignore_wait=True,
        )
            if k not in ids]
        ids += retry
        if not ids:
            QMessageBox.information(
                self,
                tr("Sin pendientes"),
                tr("No hay KDM pendientes de entregar ni errores que "
                "merece la pena reintentar.\n\n"
                "Los que aún no tienen sala aparecen como «Recibido» hasta que "
                "la sala tenga su certificado."),
            )
            return
        extra = ""
        if rematched:
            extra += tr("\n\nSe han vuelto a casar {v0} KDM que estaban sin sala.").format(
                v0=rematched
            )
        if retry:
            extra += tr(
                "\n\nSe reintentarán {v0} KDM que dieron error antes."
            ).format(v0=len(retry))
        if (
            QMessageBox.question(
                self,
                tr("Entregar pendientes"),
                tr("Se entregarán {v0} KDM a sus salas.{v1}\n\n¿Continuar?").format(
                    v0=len(ids), v1=extra
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        self._run_delivery(ids)

    def _run_delivery(self, ids: list[int]) -> None:
        db = self.window.db
        settings = self.window.settings
        total = len(ids)
        # Solo una entrega a la vez: la revisión automática también entrega y
        # antes se solapaban (dos envíos al mismo equipo en el mismo segundo).
        if not self.window.start_delivery():
            QMessageBox.information(
                self,
                tr("Entrega en marcha"),
                tr("Ya se están entregando KDM (revisión automática o una "
                   "entrega anterior). Espera a que termine y vuelve a probar."),
            )
            return
        for btn in (self.btn_deliver, self.btn_deliver_all, self.btn_refresh):
            btn.setEnabled(False)

        def job(progress):
            summary = {"delivered": 0, "failed": 0, "ignored": 0, "skipped": 0}
            last_detail = ""
            for index, kdm_id in enumerate(ids, start=1):
                progress(tr("Entregando KDM {v0}/{v1}…").format(v0=index, v1=total))
                outcome = delivery.deliver_kdm(db, settings, kdm_id)
                summary[outcome.status] = summary.get(outcome.status, 0) + 1
                last_detail = tr("{v0}: {v1}").format(v0=outcome.screen_name, v1=outcome.detail)
            return summary, last_detail

        def progress(message: str) -> None:
            self.window.statusBar().showMessage(message)

        def done(result) -> None:
            summary, last_detail = result
            for btn in (self.btn_deliver, self.btn_deliver_all, self.btn_refresh):
                btn.setEnabled(True)
            self.window.end_delivery()
            self.refresh()
            parts = [
                tr("{v0} entregados").format(v0=summary.get('delivered', 0)),
                tr("{v0} con error").format(v0=summary.get('failed', 0)),
                tr("{v0} ignorados").format(v0=summary.get('ignored', 0)),
            ]
            if summary.get("skipped"):
                parts.append(tr("{v0} omitidos").format(v0=summary["skipped"]))
            message = tr("Entrega · {v0}").format(v0=" · ".join(parts))
            self.window.say(message)
            self.window.pages["dashboard"].refresh()
            if (
                summary.get("delivered", 0)
                or summary.get("failed", 0)
                or summary.get("skipped", 0)
            ):
                text = "\n".join(parts)
                if summary.get("skipped", 0):
                    text += tr(
                        "\n\nLos «omitidos» no tienen sala asignada, ya estaban "
                        "entregados o la KDM estaba caducada."
                    )
                if last_detail:
                    text += tr("\n\nÚltimo: {v0}").format(v0=last_detail)
                if summary.get("failed", 0):
                    text += tr("\n\nRevisa el Registro para ver los errores.")
                QMessageBox.information(self, tr("Entrega de KDM"), text)

        def failed(message: str) -> None:
            for btn in (self.btn_deliver, self.btn_deliver_all, self.btn_refresh):
                btn.setEnabled(True)
            self.window.end_delivery()
            self.window.db.log(tr("Entrega fallida: {v0}").format(v0=message), "error")
            QMessageBox.critical(self, tr("Error en la entrega"), message)

        worker.launch(self, job, done, failed, on_progress=progress)

    def _open_xml(self) -> None:
        marcadas = self.checked_ids()
        if len(marcadas) > 1:
            self._open_many(marcadas)
            return
        kid = marcadas[0] if marcadas else self._current_id()
        if kid is None:
            return
        r = self.window.db.get_kdm(kid)
        if not r or not r["delivery_detail"]:
            return
        path = resolve_data_path(r["delivery_detail"])
        if path and path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            QMessageBox.warning(
                self,
                tr("XML no encontrado"),
                tr("No se encuentra el fichero:\n{v0}\n\nSi has copiado la aplicación a otro equipo, copia también la carpeta «data».").format(v0=r['delivery_detail']),
            )

    def _open_many(self, ids: list[int]) -> None:
        """Abre varios XML: primero la carpeta (si no, se abre un editor por
        fichero y la pantalla se llena de ventanas)."""
        rutas = []
        faltan = 0
        for kid in ids:
            r = self.window.db.get_kdm(kid)
            if not r or not r["delivery_detail"]:
                faltan += 1
                continue
            path = resolve_data_path(r["delivery_detail"])
            if path and path.exists():
                rutas.append(path)
            else:
                faltan += 1
        if not rutas:
            QMessageBox.warning(
                self,
                tr("XML no encontrado"),
                tr("No se encuentra ninguno de los {v0} XML marcados.").format(
                    v0=len(ids)),
            )
            return
        if len(rutas) == 1:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(rutas[0])))
            return
        carpetas = {p.parent for p in rutas}
        if len(carpetas) == 1:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(rutas[0].parent)))
        else:
            # Varias carpetas (KDM recibidas en días distintos): se abre la
            # del primero y se dice dónde están las demás.
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(rutas[0].parent)))
        aviso = tr("Se abrió la carpeta con {v0} XML marcados.").format(v0=len(rutas))
        if len(carpetas) > 1:
            aviso += tr("\n\nEstán repartidos en {v0} carpetas (una por día "
                        "de recepción).").format(v0=len(carpetas))
        if faltan:
            aviso += tr("\n\n{v0} no se encontraron (¿se copió la carpeta "
                        "«data» a otro equipo?).").format(v0=faltan)
        self.window.say(aviso)
