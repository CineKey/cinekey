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
"""Página de fuentes de KDM: correo IMAP o carpeta vigilada."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import encrypt
from app.core import delivery, fetcher, imap_client, manual_import, oauth2, recover
from app.ui import icons, oauth_guide, table_sort, timefmt, worker
from app.ui.theme import color as theme_color
from app.ui.widgets import ElidedLabel
from app.i18n import tr

COLUMNS = [tr("Nombre"), tr("Origen"), tr("Usuario"), tr("Carpeta"), tr("Activa"), tr("Última revisión")]

#: Tipos de fuente: etiqueta e icono. «portal» queda preparado para futuras
#: integraciones (portales de distribuidor) sin tocar la tabla.
SOURCE_KINDS = {
    "imap": (tr("Correo (IMAP)"), "mail"),
    "folder": (tr("Carpeta vigilada"), "folder"),
    "portal": (tr("Portal del distribuidor"), "portal"),
}


def source_kind_label(kind: str) -> str:
    return SOURCE_KINDS.get(str(kind or "imap"), (str(kind), "mail"))[0]


class SourceDialog(QDialog):
    """Alta/edición de una fuente: correo IMAP o carpeta vigilada."""

    def __init__(self, parent=None, row: dict | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Fuente de KDM"))
        self.setMinimumWidth(480)
        form = QFormLayout(self)
        form.setSpacing(10)

        self.name = QLineEdit(row["name"] if row else "")
        self.kind = QComboBox()
        self.kind.addItem(tr("Correo (IMAP)"), "imap")
        self.kind.addItem(tr("Carpeta vigilada"), "folder")
        current_kind = str(row["kind"] or "imap") if row else "imap"
        self.kind.setCurrentIndex(1 if current_kind == "folder" else 0)

        # -- campos IMAP --
        self.host = QLineEdit(row["imap_host"] if row else "")
        self.host.setPlaceholderText(tr("imap.ejemplo.com"))
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(int(row["imap_port"]) if row else 993)
        self.ssl = QCheckBox(tr("Conexión cifrada (SSL/TLS)"))
        self.ssl.setChecked(bool(row["imap_ssl"]) if row else True)
        self.username = QLineEdit(row["username"] if row else "")
        self.folder = QLineEdit(row["folder"] if row else "INBOX")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText(
            tr("Sin cambios") if row else tr("Para Gmail use una contraseña de aplicación")
        )

        # -- acceso: contraseña o OAuth2 (Gmail / Microsoft 365) --
        self.auth = QComboBox()
        self.auth.addItem(tr("Contraseña normal (IMAP)"), "password")
        self.auth.addItem(tr("OAuth2 (Google / Microsoft)"), "xoauth2")
        self.auth.setToolTip(tr(
            "Casi todos los correos usan «Contraseña normal (IMAP)»: GMX, "
            "Web.de, Proton, un buzón propio…\n\n"
            "«OAuth2» es solo para Gmail y Microsoft 365/Outlook, que ya no "
            "aceptan contraseña normal. Hay que crear un Client ID (gratis) "
            "con el botón «Guía paso a paso…»."))
        auth = str(row.get("auth_method") or "password") if row else "password"
        self.auth.setCurrentIndex(1 if auth == "xoauth2" else 0)

        self.oauth_provider = QComboBox()
        self.oauth_provider.addItem(tr("Google (Gmail)"), "google")
        self.oauth_provider.addItem(
            tr("Microsoft (Outlook / Microsoft 365)"), "microsoft"
        )
        prov = str(row.get("oauth_provider") or "google") if row else "google"
        self.oauth_provider.setCurrentIndex(1 if prov == "microsoft" else 0)

        self.client_id = QLineEdit(
            str(row.get("oauth_client_id") or "") if row else ""
        )
        self.client_id.setPlaceholderText("1234567890-abc.apps.googleusercontent.com")

        self.btn_connect = QPushButton(tr("▶ Conectar…"))
        self.btn_connect.clicked.connect(self._connect_oauth)
        self.btn_guide = QPushButton(tr("Guía paso a paso…"))
        self.btn_guide.clicked.connect(lambda: oauth_guide.open_guide(self))
        oauth_bar = QHBoxLayout()
        oauth_bar.setSpacing(6)
        oauth_bar.addWidget(self.btn_connect)
        oauth_bar.addWidget(self.btn_guide)
        oauth_bar.addStretch(1)
        self.oauth_wrap = QWidget()
        self.oauth_wrap.setLayout(oauth_bar)

        self.oauth_status = QLabel(self._oauth_status_text(row))
        self.oauth_status.setObjectName("muted")
        self.oauth_status.setWordWrap(True)

        self._tokens: dict = {}               # tokens del «Conectar» de aquí
        self._row = row                       # fila existente (o None)
        self._existing_oauth = (
            str(row.get("oauth_tokens") or "") if row else ""
        )
        self._connecting = False

        # -- campo carpeta vigilada --
        self.watch_path = QLineEdit(row["watch_path"] if row else "")
        self.watch_path.setPlaceholderText(tr(r"\\servidor\compartido\kdm  o  C:\kdm"))
        self.btn_browse = QPushButton(tr("Examinar…"))
        self.btn_browse.clicked.connect(self._browse)
        path_row = QHBoxLayout()
        path_row.setSpacing(6)
        path_row.addWidget(self.watch_path, 1)
        path_row.addWidget(self.btn_browse)
        self.watch_wrap = QWidget()
        self.watch_wrap.setLayout(path_row)
        self.watch_hint = QLabel(
            tr("Se revisará en cada pasada automática. Los .xml y .zip que aparezcan "
            "se procesan una sola vez (si un fichero cambia, se vuelve a leer).")
        )
        self.watch_hint.setObjectName("muted")
        self.watch_hint.setWordWrap(True)

        self.enabled = QCheckBox(tr("Fuente activa (se revisa automáticamente)"))
        self.enabled.setChecked(bool(row["enabled"]) if row else True)

        form.addRow(tr("Nombre descriptivo"), self.name)
        form.addRow(tr("Tipo de fuente"), self.kind)
        form.addRow(tr("Servidor IMAP"), self.host)
        self.imap_hint = QLabel(tr(
            "GMX: imap.gmx.es · Gmail: imap.gmail.com · Outlook: "
            "outlook.office365.com · Proton (Bridge): 127.0.0.1"))
        self.imap_hint.setObjectName("muted")
        self.imap_hint.setWordWrap(True)
        form.addRow("", self.imap_hint)
        form.addRow(tr("Puerto"), self.port)
        form.addRow("", self.ssl)
        form.addRow(tr("Correo / usuario"), self.username)
        form.addRow(tr("Acceso"), self.auth)
        form.addRow(tr("Contraseña"), self.password)
        form.addRow(tr("Servicio"), self.oauth_provider)
        form.addRow(tr("Client ID"), self.client_id)
        form.addRow("", self.oauth_wrap)
        form.addRow("", self.oauth_status)
        form.addRow(tr("Carpeta"), self.folder)
        form.addRow(tr("Carpeta vigilada"), self.watch_wrap)
        form.addRow("", self.watch_hint)
        form.addRow("", self.enabled)

        # addRow() no devuelve la fila en PySide6: se ocultan los propios
        # widgets (y sus etiquetas, que se guardan aparte).
        self._imap_widgets = [self.host, self.imap_hint, self.port, self.ssl,
                              self.username,
                              self.password, self.auth, self.oauth_provider,
                              self.client_id, self.oauth_wrap,
                              self.oauth_status, self.folder]
        self._watch_widgets = [self.watch_wrap, self.watch_hint]
        self._password_widgets = [self.password]
        self._oauth_widgets = [self.oauth_provider, self.client_id,
                               self.oauth_wrap, self.oauth_status]
        self._imap_labels: list[QLabel] = []
        self._watch_labels: list[QLabel] = []
        self._password_labels: list[QLabel] = []
        self._oauth_labels: list[QLabel] = []
        for i in range(form.rowCount()):
            field = form.itemAt(i, QFormLayout.ItemRole.FieldRole)
            label = form.itemAt(i, QFormLayout.ItemRole.LabelRole)
            if field is None:
                continue
            widget = field.widget()
            lbl = label.widget() if label is not None else None
            if widget in self._imap_widgets:
                self._imap_labels.append(lbl)
                if widget in self._password_widgets:
                    self._password_labels.append(lbl)
                if widget in self._oauth_widgets:
                    self._oauth_labels.append(lbl)
            elif widget in self._watch_widgets:
                self._watch_labels.append(lbl)

        self.kind.currentIndexChanged.connect(self._on_kind_changed)
        self.auth.currentIndexChanged.connect(self._on_auth_changed)
        self.oauth_provider.currentIndexChanged.connect(self._on_provider_changed)
        self._sync_visibility()

        if row and row.get("password"):
            self._existing_token = str(row["password"])
        else:
            self._existing_token = ""

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self._validate)
        self.buttons.rejected.connect(self.reject)
        form.addRow(self.buttons)

    # -- tipo de fuente -----------------------------------------------------
    def _browse(self) -> None:
        start = self.watch_path.text().strip() or ""
        chosen = QFileDialog.getExistingDirectory(self, tr("Elegir carpeta vigilada"), start)
        if chosen:
            self.watch_path.setText(chosen)

    def _oauth_status_text(self, row: dict | None) -> str:
        tokens = oauth2.load_tokens(row or {})
        if not tokens:
            return tr("Sin conectar por OAuth2 todavía.")
        email = str(tokens.get("email") or "")
        if email:
            return tr("Conectado como {v0}. El token se renueva solo.").format(
                v0=email
            )
        return tr("Conectado. El token se renueva solo.")

    def _show_status(self, tokens: dict | None) -> None:
        """Pinta el estado OAuth2: verde si hay sesión, neutro si no."""
        if tokens:
            email = str(tokens.get("email") or "")
            if email:
                text = tr("Conectado como {v0}. El token se renueva solo.").format(
                    v0=email
                )
            else:
                text = tr("Conectado. El token se renueva solo.")
            self.oauth_status.setText(text)
            self.oauth_status.setStyleSheet(f"color: {theme_color('ok')}; font-weight: 600;")
        else:
            self.oauth_status.setText(self._oauth_status_text(self._row))
            self.oauth_status.setStyleSheet("")

    def _sync_visibility(self) -> None:
        """Carpeta vs. IMAP, y dentro de IMAP: contraseña vs. OAuth2."""
        folder_mode = self.kind.currentData() == "folder"
        use_oauth = self.auth.currentData() == "xoauth2"
        for widget in self._imap_widgets:
            widget.setVisible(not folder_mode)
        for label in self._imap_labels:
            if label is not None:
                label.setVisible(not folder_mode)
        for widget in self._watch_widgets:
            widget.setVisible(folder_mode)
        for label in self._watch_labels:
            if label is not None:
                label.setVisible(folder_mode)
        if not folder_mode:
            for widget in self._password_widgets:
                widget.setVisible(not use_oauth)
            for label in self._password_labels:
                if label is not None:
                    label.setVisible(not use_oauth)
            for widget in self._oauth_widgets:
                widget.setVisible(use_oauth)
            for label in self._oauth_labels:
                if label is not None:
                    label.setVisible(use_oauth)
        self.adjustSize()

    def _on_kind_changed(self) -> None:
        # Al cambiar de tipo no se arrastra la contraseña escrita.
        self.password.clear()
        self._sync_visibility()

    def _on_auth_changed(self) -> None:
        # Al cambiar de acceso no se arrastra nada entre métodos.
        self.password.clear()
        if self.auth.currentData() == "password":
            self._tokens = {}
            self._show_status(None)
        else:
            self._show_status(self._tokens or None)
        self._sync_visibility()

    def _on_provider_changed(self) -> None:
        # Tokens de otro proveedor no sirven: se descartan.
        if self._tokens and str(
            self._tokens.get("provider") or ""
        ) != str(self.oauth_provider.currentData() or ""):
            self._tokens = {}
        self._show_status(self._tokens or None)

    def _connect_oauth(self) -> None:
        """PKCE + bucle local: pide permiso en el navegador y guarda tokens."""
        client_id = self.client_id.text().strip()
        if not client_id:
            QMessageBox.warning(
                self, tr("Falta el Client ID"),
                tr("Pegue el Client ID que le dio Google o Microsoft. Si aún "
                   "no lo tiene, abra la guía paso a paso."),
            )
            return
        prov = str(self.oauth_provider.currentData() or "google")
        self._connecting = True
        self.buttons.setEnabled(False)
        self.btn_connect.setEnabled(False)
        self.oauth_status.setStyleSheet("")
        self.oauth_status.setText(tr("Autorizando en el navegador…"))

        def job(progress):
            return oauth2.authorize(prov, client_id, progress=progress)

        def done(tokens: dict) -> None:
            self._connecting = False
            self.buttons.setEnabled(True)
            self.btn_connect.setEnabled(True)
            self._tokens = tokens
            email = str(tokens.get("email") or "")
            if email and not self.username.text().strip():
                self.username.setText(email)
            if not self.host.text().strip():
                p = oauth2.provider(prov)
                self.host.setText(p.imap_host)
                self.port.setValue(p.imap_port)
            self._show_status(tokens)

        def failed(message: str) -> None:
            self._connecting = False
            self.buttons.setEnabled(True)
            self.btn_connect.setEnabled(True)
            self.oauth_status.setText(tr("ERROR"))
            self.oauth_status.setStyleSheet(f"color: {theme_color('err')}; font-weight: 600;")
            QMessageBox.critical(self, tr("No se pudo conectar"), message)

        worker.launch(
            self, job, done, failed,
            lambda text: self.oauth_status.setText(text),
        )

    def reject(self) -> None:
        # No se cierra el diálogo a mitad de la autorización: se quedaría un
        # hilo escribiendo en widgets ya destruidos.
        if self._connecting:
            return
        super().reject()

    def _validate(self) -> None:
        if not self.name.text().strip():
            QMessageBox.warning(self, tr("Falta el nombre"), tr("Escriba un nombre para la fuente."))
            return
        if self.kind.currentData() == "folder":
            if not self.watch_path.text().strip():
                QMessageBox.warning(
                    self, tr("Falta la carpeta"),
                    tr("Indique la carpeta que se debe revisar (o use «Examinar»)."),
                )
                return
        elif not self.host.text().strip() or not self.username.text().strip():
            QMessageBox.warning(
                self, tr("Datos incompletos"), tr("Debe indicar servidor IMAP y usuario.")
            )
            return
        elif self.auth.currentData() == "xoauth2":
            if not self.client_id.text().strip():
                QMessageBox.warning(
                    self, tr("Falta el Client ID"),
                    tr("Pegue el Client ID que le dio Google o Microsoft. Si "
                       "aún no lo tiene, abra la guía paso a paso."),
                )
                return
            if not self._tokens and not self._existing_oauth:
                QMessageBox.warning(
                    self, tr("Falta la conexión OAuth2"),
                    tr("Pulse «▶ Conectar…» para autorizar el acceso al buzón."),
                )
                return
        self.accept()

    def values(self) -> dict:
        kind = self.kind.currentData()
        auth = str(self.auth.currentData() or "password")
        if auth == "xoauth2":
            # La contraseña no se usa: solo los tokens OAuth2.
            token = ""
            oauth_blob = (
                oauth2.dump_tokens(self._tokens)
                if self._tokens
                else self._existing_oauth
            )
        else:
            pwd = self.password.text()
            token = encrypt(pwd) if pwd else self._existing_token
            oauth_blob = ""
        return {
            "name": self.name.text().strip(),
            "kind": kind,
            "imap_host": self.host.text().strip(),
            "imap_port": int(self.port.value()),
            "imap_ssl": 1 if self.ssl.isChecked() else 0,
            "username": self.username.text().strip(),
            "password": token,
            "auth_method": auth,
            "oauth_provider": (
                str(self.oauth_provider.currentData() or "") if auth == "xoauth2" else ""
            ),
            "oauth_client_id": (
                self.client_id.text().strip() if auth == "xoauth2" else ""
            ),
            "oauth_tokens": oauth_blob,
            "folder": self.folder.text().strip() or "INBOX",
            "watch_path": self.watch_path.text().strip(),
            "enabled": 1 if self.enabled.isChecked() else 0,
        }


class SourcesPage(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        hint = QLabel(
            tr("Las fuentes se revisan cada hora (y con «Buscar ahora»). Tanto los "
            "adjuntos .zip/.xml del correo como los ficheros de una carpeta "
            "vigilada se guardan, se parsean y se casan con las salas.")
        )
        hint.setObjectName("pageHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.btn_add = QPushButton(tr("Añadir"))
        self.btn_edit = QPushButton(tr("Editar"))
        self.btn_del = QPushButton(tr("Eliminar"))
        self.btn_del.setObjectName("danger")
        self.btn_test = QPushButton(tr("Probar"))
        self.btn_fetch = QPushButton(tr("Buscar ahora"))
        self.btn_fetch.setObjectName("primary")
        self.btn_fetch_all = QPushButton(tr("Buscar en todas"))
        self.btn_recover = QPushButton(tr("Recuperar buzón"))
        self.btn_recover.setToolTip(
            tr("Búsqueda profunda del correo (hasta 3000 correos / 90 días), como "
            "«Recuperar KDMs del buzón» del TMS: devuelve al disco los XML que "
            "faltan y recupera los KDM que ya no estén en la base. Los KDM "
            "caducados no se recuperan.")
        )
        self.btn_import = QPushButton(tr("Importar manualmente"))
        self.btn_import.setToolTip(
            tr("Plan B cuando el correo no responde: elige un .zip, uno o varios "
            ".xml, o una carpeta con los KDM. Se procesan igual que los del "
            "correo (se parsean, se casan con las salas y se guardan) y el "
            "original no se toca ni se borra.")
        )
        for b in (self.btn_add, self.btn_edit, self.btn_del, self.btn_test,
                  self.btn_fetch, self.btn_fetch_all):
            bar.addWidget(b)
        bar.addStretch(1)
        layout.addLayout(bar)

        # Segunda fila: acciones de recuperación y el estado, sin recortes.
        bar2 = QHBoxLayout()
        bar2.setSpacing(8)
        bar2.addWidget(self.btn_recover)
        bar2.addWidget(self.btn_import)
        self.status = ElidedLabel("")
        self.status.setObjectName("muted")
        self.status.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.status.setMinimumWidth(120)
        bar2.addWidget(self.status, 1)
        layout.addLayout(bar2)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        # Anchos fijos (la columna 1 «Servidor IMAP» se estira). NO
        # ResizeToContents: es cuadrático en el nº de filas.
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col, width in {0: 170, 2: 150, 3: 110, 4: 70, 5: 230}.items():
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(col, width)
        # Orden al pulsar la cabecera (por defecto, por nombre: el mismo
        # orden en que las traía la consulta).
        table_sort.enable_sort(self.table, section=0)
        self.table.itemSelectionChanged.connect(self._on_select)
        layout.addWidget(self.table, 1)

        self.btn_add.clicked.connect(self.add_source)
        self.btn_edit.clicked.connect(self.edit_source)
        self.btn_del.clicked.connect(self.delete_source)
        self.btn_test.clicked.connect(self.test_source)
        self.btn_fetch.clicked.connect(lambda: self.fetch_selected())
        self.btn_fetch_all.clicked.connect(self.fetch_all)
        self.btn_recover.clicked.connect(self.recover_mailbox)
        self.btn_import.clicked.connect(self.import_manual)

        self._selected_id: int | None = None
        self._row_ids: list[int] = []
        self._recovering = False

    # -- refresco -----------------------------------------------------------
    def refresh(self) -> None:
        rows = self.window.db.list_sources()
        self._row_ids = [r["id"] for r in rows]
        self.table.setUpdatesEnabled(False)
        sorting = table_sort.begin_refill(self.table)
        try:
            self.table.setRowCount(len(rows))
            for i, r in enumerate(rows):
                is_folder = str(r["kind"] or "imap") == "folder"
                origin = r["watch_path"] if is_folder else tr("{v0}:{v1}").format(v0=r['imap_host'], v1=r['imap_port'])
                user = r["username"] or "—"
                try:
                    use_oauth = str(r["auth_method"] or "password") == "xoauth2"
                except (IndexError, KeyError):
                    use_oauth = False
                if use_oauth:
                    user = "{0} · {1}".format(user, tr("OAuth2"))
                last_check = (
                    timefmt.to_local(r["last_check"], naive_utc=True)
                    if r["last_check"] else "—"
                )
                values = [
                    r["name"],
                    origin or "—",
                    "—" if is_folder else user,
                    tr("vigilada") if is_folder else (r["folder"] or "INBOX"),
                    tr("Sí") if r["enabled"] else tr("No"),
                    f"{last_check}  {r['last_status'] or ''}".strip(),
                ]
                for col, value in enumerate(values):
                    item = table_sort.SortItem(value)
                    if col == 0:
                        item.setData(table_sort.ID_ROLE, r["id"])
                    if col == 4:
                        item.setForeground(QColor(
                            theme_color("ok") if r["enabled"]
                            else theme_color("textDim")
                        ))
                    if col == 1:
                        kind = str(r["kind"] or "imap")
                        item.setIcon(icons.source_icon(kind))
                        item.setToolTip(source_kind_label(kind))
                        if is_folder:
                            item.setForeground(QColor(theme_color("purple")))
                    self.table.setItem(i, col, item)
        finally:
            self.table.setUpdatesEnabled(True)
            table_sort.end_refill(self.table, sorting)
        self._on_select()

    def _current_id(self) -> int | None:
        return table_sort.row_id(self.table, self._row_ids)

    def _on_select(self) -> None:
        self._selected_id = self._current_id()
        has = self._selected_id is not None
        self.btn_edit.setEnabled(has)
        self.btn_del.setEnabled(has)
        self.btn_test.setEnabled(has)
        self.btn_fetch.setEnabled(has)

    # -- acciones -----------------------------------------------------------
    def add_source(self) -> None:
        dlg = SourceDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.window.db.save_source(dlg.values())
            self.window.db.log(tr("Fuente creada: {v0}").format(v0=dlg.values()['name']))
            self.refresh()
            self.window.say(tr("Fuente guardada"))

    def edit_source(self) -> None:
        sid = self._current_id()
        if sid is None:
            return
        row = dict(self.window.db.get_source(sid))
        dlg = SourceDialog(self, row)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.window.db.save_source(dlg.values(), sid)
            self.window.db.log(tr("Fuente modificada: {v0}").format(v0=dlg.values()['name']))
            self.refresh()

    def delete_source(self) -> None:
        sid = self._current_id()
        if sid is None:
            return
        if (
            QMessageBox.question(
                self, tr("Eliminar"), tr("¿Eliminar esta fuente?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.window.db.delete_source(sid)
        self.window.db.log(tr("Fuente eliminada"), "warn")
        self.refresh()

    def _source_credentials(self, sid: int) -> tuple[str, int, str, str, bool, str, str]:
        row = self.window.db.get_source(sid)
        if row is None:
            raise ValueError(tr("La fuente ya no existe"))
        return fetcher.credentials(self.window.db, row)

    def test_source(self) -> None:
        sid = self._current_id()
        if sid is None:
            return
        row = self.window.db.get_source(sid)
        if row is None:
            return

        # Fuente de carpeta: comprobar que la carpeta existe y es legible.
        if str(row["kind"] or "imap") == "folder":
            path = str(row["watch_path"] or "").strip()
            if not path:
                error = tr("La fuente no tiene carpeta configurada")
            elif not Path(path).is_dir():
                error = tr("No existe la carpeta «{v0}»").format(v0=path)
            else:
                try:
                    next(iter(Path(path).iterdir()), None)
                    error = ""
                except OSError as exc:
                    error = tr("No se puede leer la carpeta: {v0}").format(v0=exc)
            if error:
                self.status.setText(tr("ERROR"))
                self.status.setStyleSheet(f"color: {theme_color('err')}; font-weight: 600;")
                self.window.db.touch_source(sid, f"error: {error[:80]}")
                self.window.db.log(tr("Prueba de carpeta fallida: {v0}").format(v0=error), "error")
                QMessageBox.critical(self, tr("Carpeta no disponible"), error)
            else:
                self.status.setText(tr("OK"))
                self.status.setStyleSheet(f"color: {theme_color('ok')}; font-weight: 600;")
                self.window.db.touch_source(sid, "ok")
                self.window.db.log(tr("Prueba de carpeta correcta"))
                self.window.say(tr("Carpeta accesible"))
            self.refresh()
            return

        self.status.setText(tr("Probando conexión…"))
        self.btn_test.setEnabled(False)

        def job():
            host, port, user, pwd, ssl, folder, auth = self._source_credentials(sid)
            return imap_client.test_connection(host, port, user, pwd, ssl, folder,
                                               auth=auth)

        def done(error: str) -> None:
            self.btn_test.setEnabled(True)
            if error:
                self.status.setText(tr("ERROR"))
                self.status.setStyleSheet(f"color: {theme_color('err')}; font-weight: 600;")
                self.window.db.touch_source(sid, f"error: {error[:80]}")
                self.window.db.log(tr("Prueba de correo fallida: {v0}").format(v0=error), "error")
                QMessageBox.critical(self, tr("Conexión fallida"), error)
            else:
                self.status.setText(tr("OK"))
                self.status.setStyleSheet(f"color: {theme_color('ok')}; font-weight: 600;")
                self.window.db.touch_source(sid, "ok")
                self.window.db.log(tr("Prueba de correo correcta"))
                self.window.say(tr("Conexión correcta"))
            self.refresh()

        worker.launch(self, job, done, lambda e: (self.btn_test.setEnabled(True),
                                                  self.status.setText(str(e)),
                                                  QMessageBox.critical(self, tr("Error"), str(e))))

    # -- búsqueda de KDMs ---------------------------------------------------
    def fetch_selected(self) -> None:
        sid = self._current_id()
        if sid is None:
            return
        self._fetch([sid])

    def fetch_all(self) -> None:
        rows = self.window.db.list_sources()
        ids = [r["id"] for r in rows if r["enabled"]]
        if not ids:
            QMessageBox.information(
                self, tr("Sin fuentes"),
                tr("No hay fuentes activas. Añada una con «＋ Añadir»."),
            )
            return
        self._fetch(ids)

    def _fetch(self, source_ids: list[int]) -> None:
        self.status.setText(tr("Descargando de {v0} fuente(s)…").format(v0=len(source_ids)))
        self.status.setStyleSheet(f"color: {theme_color('warn')}; font-weight: 600;")
        self._set_busy(True)
        self.window.statusBar().showMessage(
            tr("Descargando KDM… puede tardar unos minutos. No cierres la aplicación.")
        )
        db = self.window.db
        settings = self.window.settings

        def job(progress):
            summaries = fetcher.fetch_sources(
                db, settings, source_ids, progress=progress
            )
            deliver_stats = None
            if settings.get("auto_deliver_matched", False):
                # Mismo candado que la revisión automática: una sola entrega
                # a la vez (antes podían solaparse y repetir envíos).
                if self.window.start_delivery():
                    try:
                        progress(tr("Entregando KDM casados…"))
                        deliver_stats = delivery.deliver_pending(
                            db, settings, progress=progress
                        )
                    finally:
                        self.window.end_delivery()
                else:
                    db.log(
                        tr("Entrega automática omitida: ya hay una entrega en marcha"),
                        "info",
                    )
            return summaries, deliver_stats

        def progress(message: str) -> None:
            self.status.setText(message)
            self.window.statusBar().showMessage(message)

        def done(result) -> None:
            summaries, deliver_stats = result
            self._set_busy(False)
            total_stored = sum(s.stored for s in summaries)
            problems = [tr("{v0}: {v1}").format(v0=s.name, v1=s.error) for s in summaries if not s.ok]

            if not summaries:
                self.status.setText(tr("No había fuentes seleccionadas"))
                self.status.setStyleSheet(f"color: {theme_color('textDim')};")
            else:
                text = tr("Listo · {v0} KDM nuevos").format(v0=total_stored)
                if deliver_stats:
                    sent = deliver_stats.get("delivered", 0)
                    errs = deliver_stats.get("failed", 0)
                    if sent or errs:
                        text += tr(" · {v0} entregados").format(v0=sent)
                        if errs:
                            text += tr(" · {v0} con error").format(v0=errs)
                self.status.setText(text)
                self.status.setStyleSheet(f"color: {theme_color('ok')}; font-weight: 600;")

            self.refresh()
            self.window.pages["kdms"].refresh()
            self.window.pages["dashboard"].refresh()
            self.window.say(tr("Búsqueda terminada: {v0} KDM nuevos").format(v0=total_stored))
            if problems:
                QMessageBox.warning(
                    self, tr("Fuentes con problemas"),
                    tr("No se pudo revisar alguna fuente:\n\n{v0}").format(v0="\n".join(problems[:10])),
                )

        def failed(message: str) -> None:
            self._set_busy(False)
            self.status.setText(message)
            self.status.setStyleSheet(f"color: {theme_color('err')}; font-weight: 600;")
            db.log(tr("Error en la búsqueda: {v0}").format(v0=message), "error")

        worker.launch(self, job, done, failed, on_progress=progress)

    # -- recuperación profunda del buzón -----------------------------------
    def recover_mailbox(self) -> None:
        """Botón «Recuperar buzón»: XML perdidos + KDM ausentes (TMS)."""
        if self._recovering:
            return
        if not any(
            r["enabled"] and str(r["kind"] or "imap") == "imap"
            for r in self.window.db.list_sources()
        ):
            QMessageBox.information(
                self, tr("Sin correo configurado"),
                tr("No hay fuentes de correo activas que recuperar."),
            )
            return

        self._recovering = True
        self._set_busy(True)
        self.status.setText(tr("Recuperando el buzón…"))
        self.status.setStyleSheet(f"color: {theme_color('warn')}; font-weight: 600;")
        self.window.statusBar().showMessage(
            tr("Recuperación del buzón: puede tardar varios minutos. "
            "No cierres la aplicación.")
        )
        db, settings = self.window.db, self.window.settings

        def job(progress):
            return recover.recover(db, settings, progress=progress)

        def progress(message: str) -> None:
            self.status.setText(message)
            self.window.statusBar().showMessage(message)

        def done(stats) -> None:
            self._recovering = False
            self._set_busy(False)
            self.status.setText(stats.describe())
            if not stats.ok:
                color = theme_color("err")
            elif stats.restored or stats.stored:
                color = theme_color("ok")
            else:
                color = theme_color("textDim")
            self.status.setStyleSheet(f"color: {color}; font-weight: 600;")
            self.refresh()
            self.window.pages["kdms"].refresh()
            self.window.pages["dashboard"].refresh()
            self.window.say(tr("Recuperación terminada: {v0}").format(v0=stats.describe()))
            if not stats.ok:
                QMessageBox.warning(
                    self, tr("Recuperación con problemas"),
                    "\n".join(stats.errors[:10]),
                )

        def failed(message: str) -> None:
            self._recovering = False
            self._set_busy(False)
            self.status.setText(str(message))
            self.status.setStyleSheet(f"color: {theme_color('err')}; font-weight: 600;")
            db.log(tr("Recuperación fallida: {v0}").format(v0=message), "error")

        worker.launch(self, job, done, failed, on_progress=progress)

    # -- importación manual (plan B del correo) -----------------------------
    def import_manual(self) -> None:
        """Carga KDM a mano: un .zip, varios .xml o una carpeta entera."""
        menu = QMenu(self)
        act_files = menu.addAction(tr("Archivos (.zip / .xml)…"))
        act_dir = menu.addAction(tr("Carpeta con KDM…"))
        chosen = menu.exec(
            self.btn_import.mapToGlobal(self.btn_import.rect().bottomLeft())
        )
        if chosen is None:
            return
        if chosen is act_files:
            paths, _ = QFileDialog.getOpenFileNames(
                self, tr("Seleccionar KDM (ZIP o XML)"), "",
                tr("KDM (*.zip *.xml);;ZIP (*.zip);;XML (*.xml);;Todos (*.*)"),
            )
        else:
            folder = QFileDialog.getExistingDirectory(
                self, tr("Carpeta que contiene los KDM")
            )
            paths = [folder] if folder else []
        if not paths:
            return

        self._set_busy(True)
        self.status.setText(tr("Leyendo {v0} elemento(s)…").format(v0=len(paths)))
        self.status.setStyleSheet(f"color: {theme_color('warn')}; font-weight: 600;")
        self.window.statusBar().showMessage(
            tr("Importando KDM… no cierres la aplicación.")
        )
        db = self.window.db

        def job(progress):
            return manual_import.import_paths(db, paths, progress=progress)

        def progress(message: str) -> None:
            self.status.setText(message)
            self.window.statusBar().showMessage(message)

        def done(result) -> None:
            self._set_busy(False)
            stats = result.stats
            parts = [tr("{v0} fichero(s) leídos").format(v0=result.read)]
            if stats.total:
                parts.append(tr("{v0} KDM nuevos").format(v0=stats.stored))
            if stats.duplicated:
                parts.append(tr("{v0} ya estaban").format(v0=stats.duplicated))
            if stats.matched:
                parts.append(tr("{v0} con sala").format(v0=stats.matched))
            if stats.unmatched:
                parts.append(tr("{v0} sin sala").format(v0=stats.unmatched))
            if stats.expired:
                parts.append(tr("{v0} caducados").format(v0=stats.expired))
            if stats.rejected:
                parts.append(tr("{v0} no eran KDM").format(v0=stats.rejected))
            text = " · ".join(parts)
            color = (
                theme_color("ok") if stats.stored
                else theme_color("textDim")
            )
            self.status.setText(text)
            self.status.setStyleSheet(f"color: {color}; font-weight: 600;")
            self.window.pages["kdms"].refresh()
            self.window.pages["dashboard"].refresh()
            self.window.say(tr("Importación manual: {v0}").format(v0=text))
            errors = list(result.errors) + list(stats.errors)
            if errors:
                QMessageBox.warning(
                    self, tr("Importación con avisos"),
                    tr("Algunos ficheros no se pudieron leer:\n\n{v0}").format(v0="\n".join(errors[:10])),
                )

        def failed(message: str) -> None:
            self._set_busy(False)
            self.status.setText(str(message))
            self.status.setStyleSheet(f"color: {theme_color('err')}; font-weight: 600;")
            db.log(tr("Importación manual fallida: {v0}").format(v0=message), "error")

        worker.launch(self, job, done, failed, on_progress=progress)

    def _set_busy(self, busy: bool) -> None:
        """Inhabilita todas las acciones mientras hay un escaneo en curso."""
        for btn in (self.btn_add, self.btn_edit, self.btn_del, self.btn_test,
                    self.btn_fetch, self.btn_fetch_all, self.btn_recover,
                    self.btn_import):
            btn.setEnabled(not busy)
        if not busy:
            self._on_select()
