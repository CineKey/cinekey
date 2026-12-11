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
"""Página de salas: equipos, certificados X.509 y método de entrega."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.config import encrypt
from app.core import cert_sources, delivery, dolby_certs, maintenance, method_probe
from app.core.certs import CertError, certificate_from_bytes, load_certificate, summarize_pem
from app.ui import table_sort, worker
from app.ui.theme import color as theme_color
from app.ui.widgets import ElidedLabel
from app.i18n import tr

# El CN no sale en la tabla: es configuración de la sala (está en su ficha).
# Aquí lo que importa es la sala, el equipo y cómo se le entregan las llaves.
COLUMNS = [tr("Sala"), tr("Fabricante"), tr("Tipo"), tr("IP gestión / contenido"), tr("Serie"),
           tr("Entrega"), tr("Contacto"), tr("Activa")]

VENDORS = ["Dolby/Doremi", "GDC", "Qube", "Barco", "Christie", "Sony", "Otro"]

#: Columna «Contacto» (se puede ocultar desde la cabecera).
COL_CONTACT = 6


def _is_player(device) -> bool:
    """¿Este equipo sirve para KDM? (tolerante a objetos de prueba)."""
    flag = getattr(device, "is_player", None)
    if flag is not None:
        return bool(flag)
    return bool(str(getattr(device, "vendor", "") or "").strip()
                or str(getattr(device, "product", "") or "").strip())


#: Etiquetas de display; las CLAVES son el dato guardado y no se traducen.
#: Un solo «Directo al equipo»: el método lo pone la marca (Dolby habla SOAP y
#: GDC habla su protocolo) y no hay nada que elegir entre dos «directos».
DELIVERY_LABELS = {
    "direct": tr("Directo al equipo"),
    "ftp": tr("FTP / TMS"),
    "ignore": tr("Ignorar"),
}
#: Cómo se llama el método en la ficha según la marca del equipo.
DELIVERY_LABELS_VENDOR = {
    "direct": {
        "gdc": tr("Directo al equipo GDC"),
        "dolby": tr("Directo al equipo Dolby"),
    },
}


def method_label(key: str, vendor: str = "") -> str:
    """Nombre del método para esta sala (marca aparte, p. ej. GDC/Dolby)."""
    if key == "direct":
        low = (vendor or "").lower()
        if "gdc" in low:
            return DELIVERY_LABELS_VENDOR["direct"]["gdc"]
        if "dolby" in low or "doremi" in low:
            return DELIVERY_LABELS_VENDOR["direct"]["dolby"]
    return DELIVERY_LABELS.get(key, key)

#: Qué hace cada método, en palabras llanas (lo ve el operador al elegirlo).
DELIVERY_HINTS = {
    "direct": tr(
        "Envía el KDM al reproductor por su propio protocolo, sin "
        "intermediarios, y luego vuelve a leer el equipo para confirmar que lo "
        "aceptó. Hoy solo para Dolby/Doremi: el equipo tiene que estar en la "
        "misma red que este PC y encendido y sin función en marcha (en "
        "proyección o en standby no recibe la KDM)."
    ),
    "gdc": tr(
        "Sube el KDM a un servidor FTP intermedio y le dice al GDC que lo "
        "ingiera; después comprueba que está dentro del equipo. Necesita la IP "
        "del equipo y ese servidor FTP."
    ),
    "ftp": tr(
        "Copia el fichero a una carpeta FTP o a un TMS. El sistema del cine lo "
        "recoge y lo reparte él solo; CineKey no puede confirmar si llegó."
    ),
    "ignore": tr(
        "No entrega nada: CineKey guarda el KDM, lo casa con su sala y te "
        "avisa, y tú lo mueves a mano. Sirve mientras no tengas la entrega "
        "montada."
    ),
}

#: El «directo» explicado según la marca: el protocolo lo pone la ficha.
DELIVERY_HINTS_DIRECT_DOLBY = tr(
    "Envía el KDM al reproductor Dolby por su propio protocolo (SOAP), sin "
    "intermediarios, y luego vuelve a leer el equipo para confirmar que lo "
    "aceptó. El equipo tiene que estar en la misma red que este PC y "
    "encendido y sin función en marcha (en proyección o en standby no "
    "recibe la KDM)."
)
DELIVERY_HINTS_DIRECT_GDC = tr(
    "Envía el KDM al reproductor GDC: lo sube a un servidor FTP intermedio y "
    "le dice al equipo que lo ingiera; después comprueba que está dentro. "
    "Necesita la IP del equipo y ese servidor FTP."
)

#: Método recomendado según la marca (solo orientativo). El «directo» es el
#: mismo para todas: CineKey habla el protocolo de la marca de la ficha.
DELIVERY_RECOMMENDED = {"Dolby/Doremi": "direct", "GDC": "direct"}


def default_method(vendor: str) -> str:
    """Método que se marca por defecto para una sala de esa marca.

    Un cine nuevo no debe tener que adivinar: Dolby y GDC → directo al
    equipo; para el resto, mientras no se compruebe, «Ignorar» (que nunca
    entrega algo a ciegas).
    """
    return DELIVERY_RECOMMENDED.get(vendor, "ignore")


#: Cómo se llamaba el método GDC cuando era una opción aparte. Se conserva
#: como dato guardado (lo tienen las bases de los cines) pero ya no se ofrece:
#: es el mismo «directo», que ahora mira la marca de la sala.
LEGACY_METHODS = {"gdc": "direct"}


class ScreenDialog(QDialog):
    def __init__(self, parent=None, row: dict | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Sala / reproductor"))
        self.setMinimumWidth(620)
        self._cert_pem = str(row["cert_pem"]) if row else ""
        #: Fila de la BD, tal cual: el informe de diagnóstico copia de aquí los
        #: datos de la sala que el operador no ve en el formulario.
        self.row = dict(row) if row else None

        outer = QVBoxLayout(self)
        form = QGridLayout()
        form.setSpacing(9)

        self.name = QLineEdit(row["name"] if row else "")
        self.name.setPlaceholderText(tr("nº o nombre · p. ej. 3 o Sala 3"))
        self.name.setToolTip(
            tr("Con poner el número basta: si escribe «3», el nombre «Sala 3» "
            "se completa solo. Ese número es el que usa el equipo de sala.")
        )
        self.vendor = QComboBox()
        self.vendor.addItems(VENDORS)
        if row and row["vendor"] in VENDORS:
            self.vendor.setCurrentText(row["vendor"])
        self.model = QLineEdit(row["model"] if row else "")
        self.model.setPlaceholderText(tr("cat745, DSS220, IMS3000, SR-1000…"))
        self.model.setToolTip(
            tr("Tipo de reproductor («sms_type»): es el token que forma el CN, "
            "por ejemplo CAT745, DSS220, IMS3000, SR-1000")
        )
        self.ip = QLineEdit(row["ip"] if row else "")
        self.ip.setPlaceholderText(tr("Red de control · p. ej. 192.168.1.21"))
        self.ip.setToolTip(
            tr("IP de gestión: la que este PC usa para hablar con el equipo. "
            "Si el PC de cabina abre la web del servidor, CineKey va por "
            "la misma red que ese PC.")
        )
        self.ip_content = QLineEdit(row["ip_content"] if row else "")
        self.ip_content.setPlaceholderText(tr("Red de contenido · p. ej. 192.168.2.21"))
        self.serial = QLineEdit(row["serial"] if row else "")
        self.method = QComboBox()
        for key in DELIVERY_LABELS:
            self.method.addItem(method_label(key, self.vendor.currentText()), key)
        idx = {key: i for i, key in enumerate(DELIVERY_LABELS)}
        for i, key in enumerate(DELIVERY_LABELS):
            self.method.setItemData(
                i, DELIVERY_HINTS[key], Qt.ItemDataRole.ToolTipRole
            )
        # Por defecto, el método más apropiado para la marca. Si la sala ya
        # tenía uno guardado, manda el guardado; y una vez que el operador
        # lo cambia a mano, la marca ya no lo toca.
        self._setting_method = False
        # Hay fila guardada, pero si su método es el antiguo «gdc» no cuenta
        # como elección del operador: es el directo de siempre.
        self._method_user_set = row is not None and str(
            row["delivery_method"]) not in LEGACY_METHODS
        initial = (str(row["delivery_method"]) if row
                   else default_method(self.vendor.currentText()))
        # «gdc» guardado en bases antiguas = el mismo directo (mira la marca)
        initial = LEGACY_METHODS.get(initial, initial)
        self.method.setCurrentIndex(idx.get(initial, idx["ignore"]))
        self.contact_name = QLineEdit(row["contact_name"] if row else "")
        self.contact_email = QLineEdit(row["contact_email"] if row else "")
        self.inform = QCheckBox(tr("Avisar por correo al entregar"))
        self.inform.setChecked(bool(row["inform_on_ingest"]) if row else False)
        self.warn_after = QSpinBox()
        self.warn_after.setRange(0, 10080)
        self.warn_after.setSuffix(tr(" min"))
        self.warn_after.setValue(int(row["warn_after_mins"]) if row else 60)
        self.enabled = QCheckBox(tr("Sala activa"))
        self.enabled.setChecked(bool(row["enabled"]) if row else True)
        def add(row_i: int, label: str, widget) -> None:
            form.addWidget(QLabel(label), row_i, 0)
            form.addWidget(widget, row_i, 1)

        add(0, tr("Sala *"), self.name)
        # Un solo campo: el número de sala es el nombre y el nombre lleva el
        # número. Preguntar las dos cosas era duplicar información.
        name_hint = QLabel(
            tr("Con poner el número basta (p. ej. 3): el nombre «Sala 3» "
            "se completa solo.")
        )
        name_hint.setObjectName("pageHint")
        name_hint.setWordWrap(True)
        form.addWidget(name_hint, 1, 0, 1, 2)
        add(2, tr("Marca"), self.vendor)
        add(3, tr("Tipo de reproductor"), self.model)
        add(4, tr("IP de gestión (control)"), self.ip)
        add(5, tr("IP de contenido (datos)"), self.ip_content)
        # Aviso de red: el fallo número uno de un cine nuevo es que el
        # puesto no ve la sala. Se explica con la misma regla que el
        # asistente («igual que el PC de cabina que abre la web del servidor»).
        net_hint = QLabel(
            tr("La IP de gestión tiene que verse desde este PC: es la misma red "
            "que usa el PC de cabina que abre la web del servidor (p. ej. "
            "192.168.1.x con máscara 255.255.255.0).")
        )
        net_hint.setObjectName("pageHint")
        net_hint.setWordWrap(True)
        form.addWidget(net_hint, 6, 0, 1, 2)
        add(7, tr("Nº de serie"), self.serial)
        add(8, tr("Método de entrega"), self.method)
        # «¿Cuál me sirve?»: el cine nuevo no tiene por qué saberlo.
        self.btn_probe_method = QPushButton(tr("¿Qué método me sirve?"))
        self.btn_probe_method.setToolTip(
            tr("Comprueba en la sala, sin enviar nada, qué puede hablar con el "
            "equipo (protocolo GDC, SOAP Dolby y el FTP de la ficha) y deja "
            "seleccionado el método que funcione.")
        )
        form.addWidget(self.btn_probe_method, 9, 0)
        # Explicación del método elegido: sin esto el operador no sabe qué
        # significa «Directo», «FTP» o «Ignorar» y elige a ciegas.
        self.method_hint = QLabel(DELIVERY_HINTS["ignore"])
        self.method_hint.setObjectName("pageHint")
        self.method_hint.setWordWrap(True)
        form.addWidget(self.method_hint, 9, 1)
        add(10, tr("Contacto"), self.contact_name)
        add(11, tr("Correo del contacto"), self.contact_email)
        add(12, tr("Aviso si falla tras"), self.warn_after)
        form.setColumnStretch(1, 1)
        outer.addLayout(form)

        # Aviso de alimentación: los CAT745 rechazan la KDM en proyección y
        # en standby, así que se enseña solo a esos.
        self.cat745_hint = QLabel(
            tr("Aviso CAT745: este equipo no recibe la KDM con el proyector en "
            "proyección ni en standby. Enciéndalo y déjelo sin función: la "
            "KDM se activa sola en su fecha.")
        )
        self.cat745_hint.setObjectName("pageHint")
        self.cat745_hint.setWordWrap(True)
        outer.addWidget(self.cat745_hint)

        opts = QHBoxLayout()
        opts.addWidget(self.inform)
        opts.addWidget(self.enabled)
        opts.addStretch(1)
        outer.addLayout(opts)

        # --- certificado ---
        self.cert_group = QGroupBox(tr("Certificado X.509 de la sala"))
        cert_layout = QVBoxLayout(self.cert_group)
        cert_btns = QHBoxLayout()
        self.btn_load_cert = QPushButton(tr("Cargar fichero (.pem/.crt/.cer/.der)…"))
        self.btn_from_vendor = QPushButton(tr("Descargar del fabricante"))
        self.btn_from_vendor.setToolTip(
            tr("Pide el certificado al portal del fabricante usando el número de "
            "serie de la media block (hoy: Dolby/Doremi, sin usuario ni "
            "contraseña). Si solo tiene el CN del KDM, se deduce la serie solo.")
        )
        self.btn_from_player = QPushButton(tr("Obtener del equipo"))
        self.btn_from_player.setToolTip(
            tr("Lee el certificado del reproductor por la red: GDC por su "
            "protocolo de comandos (TCP 49153) y Dolby/Doremi por SOAP "
            "(puerto 8080). Necesita la IP de la sala y estar en su red.")
        )
        self.btn_check_cert = QPushButton(tr("Comprobar"))
        self.btn_check_cert.setToolTip(
            tr("Vuelve a pedir el certificado y lo compara con el guardado: "
            "avisa si el CN ha cambiado (equipo renovado) o si sigue igual.")
        )
        self.btn_clear_cert = QPushButton(tr("Quitar"))
        cert_btns.addWidget(self.btn_load_cert)
        cert_btns.addWidget(self.btn_from_vendor)
        cert_btns.addWidget(self.btn_from_player)
        cert_btns.addWidget(self.btn_check_cert)
        cert_btns.addWidget(self.btn_clear_cert)
        cert_btns.addStretch(1)
        cert_layout.addLayout(cert_btns)

        cn_row = QHBoxLayout()
        cn_row.addWidget(QLabel(tr("CN (Common Name):")))
        self.cert_cn = QLineEdit(row["cert_cn"] if row else "")
        self.cert_cn.setPlaceholderText(tr("Se rellena al cargar el certificado"))
        cn_row.addWidget(self.cert_cn, 1)
        cert_layout.addLayout(cn_row)

        self.cert_preview = QTextEdit()
        self.cert_preview.setReadOnly(True)
        self.cert_preview.setPlaceholderText(
            tr("Vista previa del certificado. El CN es la identidad con la que el "
            "distribuidor dirige el KDM a esta sala.")
        )
        self.cert_preview.setMaximumHeight(110)
        if self._cert_pem:
            self.cert_preview.setPlainText(self._cert_pem)
        cert_layout.addWidget(self.cert_preview)
        outer.addWidget(self.cert_group)

        # --- destino FTP (se muestra solo si el método es FTP) ---
        self.ftp_group = QGroupBox(tr("Destino FTP (TMS / servidor)"))
        grid = QGridLayout(self.ftp_group)
        self.ftp_host = QLineEdit(str(row["ftp_host"]) if row else "")
        self.ftp_port = QSpinBox()
        self.ftp_port.setRange(1, 65535)
        self.ftp_port.setValue(int(row["ftp_port"]) if row else 21)
        self.ftp_user = QLineEdit(str(row["ftp_user"]) if row else "")
        self.ftp_pass = QLineEdit()
        self.ftp_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.ftp_pass.setPlaceholderText(tr("Sin cambios") if row else "")
        self._existing_ftp_pass = str(row["ftp_password"]) if row else ""
        self.ftp_path = QLineEdit(str(row["ftp_path"]) if row else "")
        self.ftp_path.setPlaceholderText(tr("/kdm o /ingest"))
        self.ftp_tls = QCheckBox(tr("FTPS (TLS explícito)"))
        self.ftp_tls.setToolTip(
            tr("Cifra la conexión con AUTH TLS. El FTPS implícito del puerto "
               "990 no está soportado: use el puerto 21.")
        )
        self.ftp_tls.setChecked(bool(row["ftp_tls"]) if row else False)
        self.ftp_port_note = QLabel("")
        self.ftp_port_note.setWordWrap(True)
        self.ftp_port_note.setVisible(False)
        grid.addWidget(QLabel(tr("Servidor")), 0, 0)
        grid.addWidget(self.ftp_host, 0, 1)
        grid.addWidget(QLabel(tr("Puerto")), 0, 2)
        grid.addWidget(self.ftp_port, 0, 3)
        grid.addWidget(QLabel(tr("Usuario")), 1, 0)
        grid.addWidget(self.ftp_user, 1, 1)
        grid.addWidget(QLabel(tr("Contraseña")), 1, 2)
        grid.addWidget(self.ftp_pass, 1, 3)
        grid.addWidget(QLabel(tr("Ruta")), 2, 0)
        grid.addWidget(self.ftp_path, 2, 1, 1, 3)
        grid.addWidget(self.ftp_tls, 3, 1, 1, 3)
        grid.addWidget(self.ftp_port_note, 4, 1, 1, 3)
        self.btn_test_ftp = QPushButton(tr("Probar conexión FTP"))
        self.btn_test_ftp.setToolTip(
            tr("Abre el servidor, entra con el usuario indicado y lista la ruta.\n"
            "No sube ningún fichero.")
        )
        grid.addWidget(self.btn_test_ftp, 5, 1, 1, 3)
        grid.setColumnStretch(1, 1)
        self.ftp_port.valueChanged.connect(self._update_ftp_port_note)
        self._update_ftp_port_note()
        outer.addWidget(self.ftp_group)

        # Aviso del método GDC: explica para qué vale ese servidor FTP.
        self.gdc_hint = QLabel(
            tr("El servidor GDC (SR-1000) no recibe la KDM: la "
            "descarga. Arriba indique un servidor FTP que la sala pueda leer "
            "(por ejemplo la LMS de la sala): CineKey sube la KDM ahí, le pide "
            "al equipo que la baje y después comprueba en el equipo que quedó "
            "cargada.")
        )
        self.gdc_hint.setObjectName("pageHint")
        self.gdc_hint.setWordWrap(True)
        outer.addWidget(self.gdc_hint)

        # Un equipo que no funciona no debe dejar al cine atascado: con un
        # botón se recoge lo técnico (solo lectura) y se guarda un .zip.
        self.btn_report = QPushButton(tr("Informar de un equipo que no funciona…"))
        self.btn_report.setToolTip(
            tr("Recoge solo lo técnico de esta sala (modelo, serie, puertos "
               "abiertos y qué contesta cada protocolo) en un .zip, para "
               "poder añadir o corregir su marca.\n"
               "No incluye correos, contraseñas ni certificados completos.")
        )
        outer.addWidget(self.btn_report)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

        self.method.currentIndexChanged.connect(lambda _i: self._sync_method())
        self.method.currentIndexChanged.connect(self._on_method_change)
        # El aviso CAT745 depende del equipo: se recalcula al cambiar marca,
        # tipo o CN (p. ej. al cargar el certificado).
        self.vendor.currentTextChanged.connect(lambda _t: self._sync_method())
        self.vendor.currentTextChanged.connect(self._on_vendor_change)
        self.model.textChanged.connect(lambda _t: self._sync_method())
        self.cert_cn.textChanged.connect(lambda _t: self._sync_method())
        self.btn_load_cert.clicked.connect(self._load_cert)
        self.btn_from_vendor.clicked.connect(self._fetch_from_vendor)
        self.btn_from_player.clicked.connect(self._fetch_from_player)
        self.btn_check_cert.clicked.connect(self._check_cert)
        self.btn_clear_cert.clicked.connect(self._clear_cert)
        self.btn_test_ftp.clicked.connect(self._test_ftp)
        self.btn_report.clicked.connect(self._make_report)
        self.btn_probe_method.clicked.connect(self._probe_method)
        self._sync_method()

    # -- certificado --------------------------------------------------------
    def done(self, result) -> None:  # noqa: D102 - evitar cerrar con hilo vivo
        workers = getattr(self, "_workers", None)
        if workers:
            QMessageBox.information(
                self,
                tr("Espere"),
                tr("Todavía se está leyendo el certificado del equipo. "
                "Espere a que termine."),
            )
            return
        super().done(result)

    def _cert_failed(self, result, title: str, hint: str = "") -> None:
        """Aviso de fallo + informe copiable para que podamos actualizar.

        Si no se puede leer el certificado, el operador necesita dos cosas:
        entender qué ha pasado y poder mandarnos los datos del equipo. El
        informe (marca, IP, puertos abiertos y error de cada intento) va en
        «Mostrar detalles» y en el botón de copiar, y el fallo queda además
        anotado en el Registro.
        """
        diagnosis = getattr(result, "diagnosis", "") or ""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(title)
        box.setText("\n".join(result.errors) or tr("Sin resultado."))
        if hint:
            box.setInformativeText(hint)
        copy_btn = None
        if diagnosis:
            box.setDetailedText(diagnosis)
            copy_btn = box.addButton(
                tr("Copiar diagnóstico"), QMessageBox.ButtonRole.ActionRole
            )
            box.addButton(QMessageBox.StandardButton.Ok)
        while True:
            box.exec()
            if copy_btn is None or box.clickedButton() is not copy_btn:
                break
            QApplication.clipboard().setText(diagnosis)
            box.setText(
                tr("Diagnóstico copiado al portapapeles.\n\n"
                "Pégalo donde te pidan ayuda: con ese texto añadimos este "
                "equipo a CineKey.")
            )
        self._log_cert_failure(result)

    def _log_cert_failure(self, result) -> None:
        """Anota el fallo en el Registro (corto: el detalle va en el informe)."""
        parent = self.parent()
        db = getattr(getattr(parent, "window", parent), "db", None)
        if db is None:
            return
        reason = (result.errors or [tr("sin detalle")])[0]
        name = self.name.text().strip() or tr("la sala")
        message = tr("No se pudo leer el certificado de {v0}: {v1}").format(v0=name, v1=reason)
        try:
            db.log(message[:150], "warn")
        except Exception:  # noqa: BLE001 - el registro no debe romper el aviso
            pass

    def _apply_cert(self, cn: str, pem: str, serial: str = "") -> None:
        """Vuelca un certificado al formulario (común a los tres botones).

        De paso rellena la serie (y el tipo, si viene de GDC) a partir del
        propio CN: el certificado los lleva dentro, no hay que pedirlos a mano.
        Solo se tocan los campos vacíos: lo escrito por el operador manda.
        """
        self._cert_pem = pem
        self.cert_preview.setPlainText(pem)
        self.cert_cn.setText(cn)
        got_serial, got_model = cert_sources.serial_from_cn(
            cn, self.vendor.currentText()
        )
        serial = serial or got_serial
        if serial and not self.serial.text().strip():
            self.serial.setText(serial)
        if got_model and not self.model.text().strip():
            self.model.setText(got_model)

    def _run_cert_job(self, btn, waiting: str, job, title: str,
                      hint: str = "") -> None:
        """Lanza una petición de certificado en segundo plano y aplica el CN.

        `job(progress)` debe devolver un `cert_sources.CertResult`.
        """
        original = btn.text()
        btn.setEnabled(False)
        btn.setText(waiting)

        def runner(progress):
            return job(progress)

        def done(result) -> None:
            btn.setEnabled(True)
            btn.setText(original)
            if not result.ok:
                self._cert_failed(result, title, hint)
                return
            self._apply_cert(result.cn, result.pem, result.serial)
            lines = [
                tr("Fuente:  {v0}").format(v0=result.source),
                tr("Detalle: {v0}").format(v0=result.detail or '—'),
                "",
                tr("CN extraído:"),
                result.cn,
            ]
            if result.proposed:
                lines = [
                    tr("CN propuesto a partir del número de serie (aún no se ha "
                    "descargado ningún certificado)."),
                    "",
                    *lines[2:],
                    "",
                    tr("Sirve para casar los KDM de inmediato; cuando pueda, "
                    "descargue el certificado para confirmarlo."),
                ]
            if result.errors:
                lines += ["", tr("Avisos:"), *result.errors]
            QMessageBox.information(self, title, "\n".join(lines))

        def failed(message: str) -> None:
            btn.setEnabled(True)
            btn.setText(original)
            QMessageBox.critical(self, title, f"{hint}\n\n{message}".strip())

        worker.launch(self, runner, done, failed)

    def _fetch_from_vendor(self) -> None:
        """Descarga el certificado al portal del fabricante (por serie)."""
        vendor = self.vendor.currentText()
        serial = self.serial.text().strip()
        cn_hint = self.cert_cn.text().strip()

        if not serial and not cn_hint:
            QMessageBox.warning(
                self,
                tr("Falta el número de serie"),
                tr("Escriba el SN de la media block (p. ej. H0000000) para pedir "
                "el certificado al fabricante.\n\n"
                "Si tiene el CN de un KDM de esta sala, también sirve: se "
                "deduce la serie sola."),
            )
            return

        def job(progress):
            progress(tr("Pidiendo el certificado al portal del fabricante…"))
            return cert_sources.from_vendor(vendor, serial, cn_hint)

        self._run_cert_job(
            self.btn_from_vendor, tr("Descargando…"), job,
            tr("Certificado del fabricante"),
            tr("Compruebe su conexión a internet. Si el fabricante no tiene "
            "certificados para esa serie, cargue el fichero a mano."),
        )

    def _fetch_from_player(self) -> None:
        """Lee el certificado del reproductor por la red."""
        target = self.ip.text().strip()
        if not target:
            QMessageBox.warning(
                self,
                tr("Falta la IP"),
                tr("Escriba primero la IP de la sala (p. ej. 192.168.1.11). "
                "Si el puerto no es el habitual, puede escribirla como "
                "ip:puerto."),
            )
            return
        # Puerto explícito solo si lo escribió el usuario; si no, cada
        # fabricante usa el suyo (GDC 49153, Dolby 8080) en from_player.
        port: int | None = None
        if ":" in target:
            host, _, maybe_port = target.rpartition(":")
            if maybe_port.isdigit():
                target, port = host, int(maybe_port)

        vendor = self.vendor.currentText()
        auditorium = self._auditorium()
        show_port = port or cert_sources.default_port(vendor)

        def job(progress):
            progress(tr("Consultando el equipo en {v0}:{v1}…").format(v0=target, v1=show_port))
            return cert_sources.from_player(
                vendor, target, port, auditorium
            )

        self._run_cert_job(
            self.btn_from_player, tr("Consultando el equipo…"), job,
            tr("Certificado leído del equipo"),
            tr("IP: {v0}:{v1}\n\nCompruebe la IP, que la sala esté encendida y que esté en la misma red. También puede descargarlo del fabricante o cargar el fichero.").format(v0=target, v1=port),
        )

    def _check_cert(self) -> None:
        """Vuelve a pedir el certificado y lo compara con el guardado."""
        stored_cn = self.cert_cn.text().strip()
        stored_pem = self._cert_pem or ""
        vendor = self.vendor.currentText()
        serial = self.serial.text().strip()
        ip = self.ip.text().strip()

        if not stored_cn and not stored_pem:
            QMessageBox.information(
                self,
                tr("Nada que comprobar"),
                tr("Esta sala todavía no tiene certificado guardado. Use "
                "«Descargar del fabricante» para obtenerlo."),
            )
            return

        def job(progress):
            progress(tr("Pidiendo el certificado actualizado…"))
            result = cert_sources.fetch(
                vendor, serial=serial, ip=ip, cn_hint=stored_cn
            )
            if result.ok:
                result.detail = cert_sources.compare(
                    stored_pem, result.cn, result.pem, stored_cn
                )
            return result

        self._run_cert_job(
            self.btn_check_cert, tr("Comprobando…"), job,
            tr("Comprobación del certificado"),
            tr("No se pudo volver a pedir el certificado; compruebe la serie, "
            "la IP o su conexión."),
        )

    def _load_cert(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Seleccionar certificado de la sala"), "",
            tr("Certificados (*.pem *.crt *.cer *.der *.p7b);;Todos (*.*)"),
        )
        if not path:
            return
        try:
            cn, pem = load_certificate(Path(path))
        except CertError as exc:
            QMessageBox.critical(self, tr("Certificado no válido"), str(exc))
            return
        self._apply_cert(cn, pem)
        QMessageBox.information(self, tr("Certificado cargado"), tr("CN extraído:\n\n{v0}").format(v0=cn))

    def _clear_cert(self) -> None:
        self._cert_pem = ""
        self.cert_preview.clear()

    def _is_gdc(self) -> bool:
        """¿Esta sala es GDC? (su «directo» pasa por el servidor intermedio)."""
        return "gdc" in self.vendor.currentText().lower()

    def _sync_method(self) -> None:
        method = self.method.currentData()
        gdc = method == "direct" and self._is_gdc()
        self.ftp_group.setVisible(method == "ftp" or gdc)
        self.gdc_hint.setVisible(gdc)
        self.ftp_group.setTitle(
            tr("Servidor FTP intermedio (de aquí descarga el GDC)")
            if gdc else tr("Destino FTP (TMS / servidor)")
        )
        self.cat745_hint.setVisible(
            self.method.currentData() == "direct"
            and cert_sources.is_cat745(
                self.vendor.currentText(), self.model.text(),
                self.cert_cn.text(),
            )
        )
        # El «directo» se llama según la marca («…Dolby», «…GDC»). El nombre
        # es de la opción, no de la elegida: se repinta siempre la del directo.
        vendor = self.vendor.currentText()
        for i in range(self.method.count()):
            if self.method.itemData(i) == "direct":
                self.method.setItemText(i, method_label("direct", vendor))
        # Texto bajo el desplegable: qué hace el método elegido (+ cuál
        # conviene para esta marca, si todavía no se ha elegido).
        text = DELIVERY_HINTS.get(method, "")
        if method == "direct":
            text = (DELIVERY_HINTS_DIRECT_GDC if gdc
                    else DELIVERY_HINTS_DIRECT_DOLBY)
        recommended = DELIVERY_RECOMMENDED.get(self.vendor.currentText())
        if recommended and method != recommended:
            text += (
                tr("  ·  Para {v0} lo recomendado es «{v1}».").format(
                    v0=self.vendor.currentText(),
                    v1=method_label(recommended, self.vendor.currentText()))
            )
        self.method_hint.setText(text)

    # -- método de entrega: elección por defecto y sondeo -------------------
    def _set_method(self, key: str) -> None:
        """Cambia el método sin que cuente como elección del operador."""
        idx = {k: i for i, k in enumerate(DELIVERY_LABELS)}
        if key not in idx or self.method.currentData() == key:
            return
        self._setting_method = True
        try:
            self.method.setCurrentIndex(idx[key])
        finally:
            self._setting_method = False

    def _on_method_change(self, _index: int) -> None:
        if not self._setting_method:
            self._method_user_set = True

    def _on_vendor_change(self, _vendor: str) -> None:
        """Mientras el operador no elija a mano, el método sigue a la marca."""
        if not self._method_user_set:
            self._set_method(default_method(self.vendor.currentText()))
        # Cambie o no el método, el texto del «directo» y su ayuda son los de
        # la marca: es lo que decide el protocolo que se usa al entregar.
        self._sync_method()

    def _probe_method(self) -> None:
        """Comprueba en la sala qué métodos le sirven (solo lectura)."""
        ip = self.ip.text().strip()
        if not ip:
            QMessageBox.warning(
                self,
                tr("Falta la IP"),
                tr("Escriba primero la IP de la sala: es lo que hace falta para "
                "comprobar qué métodos puede usar."),
            )
            return
        vendor = self.vendor.currentText()
        ftp = {
            "host": self.ftp_host.text().strip(),
            "port": int(self.ftp_port.value()),
            "user": self.ftp_user.text().strip(),
            "pass": self.ftp_pass.text() or self._existing_ftp_pass,
            "dir": self.ftp_path.text().strip(),
            "tls": self.ftp_tls.isChecked(),
        }
        original = self.btn_probe_method.text()
        self.btn_probe_method.setEnabled(False)
        self.btn_probe_method.setText(tr("Comprobando…"))

        def job(progress):
            return method_probe.probe(ip, vendor, ftp=ftp, progress=progress)

        def done(results) -> None:
            self.btn_probe_method.setEnabled(True)
            self.btn_probe_method.setText(original)
            chosen = method_probe.recommend(results, vendor)
            labels = {k: method_label(k, vendor) for k in DELIVERY_LABELS}
            labels["gdc"] = method_label("direct", "GDC")   # es el mismo método
            lines = [tr("Comprobado en {v0} (sin enviar nada):").format(v0=ip), ""]
            for item in results:
                mark = "✔" if item.ok else "✘"
                lines.append(
                    f"{mark} {labels.get(item.method, item.method)}: "
                    f"{item.detail}"
                )
            lines += ["", tr("Recomendado: «{v0}».").format(v0=labels[chosen])]
            # El sondeo deja siempre seleccionado lo que ha recomendado: es
            # justo lo que se ha pedido al pulsar el botón. Si el operador
            # había elegido otro método a mano, se le dice que se cambia.
            if self.method.currentData() != chosen:
                self._set_method(chosen)
                if self._method_user_set:
                    lines.append(
                        tr("En el formulario he puesto «{v0}», que es lo que "
                           "responde el equipo (antes tenías otro).")
                        .format(v0=labels[chosen])
                    )
                else:
                    lines.append(tr("Lo he dejado seleccionado en el formulario."))
            QMessageBox.information(
                self, tr("Qué método le sirve a esta sala"), "\n".join(lines)
            )

        def failed(message: str) -> None:
            self.btn_probe_method.setEnabled(True)
            self.btn_probe_method.setText(original)
            QMessageBox.warning(self, tr("No se pudo comprobar"), message)

        worker.launch(self, job, done, failed)

    def _make_report(self) -> None:
        """Genera el informe de diagnóstico de esta sala (solo lectura)."""
        from PySide6.QtWidgets import QFileDialog

        from ..core import diagnose

        ip = self.ip.text().strip()
        if not ip:
            QMessageBox.information(
                self, tr("Informe de diagnóstico"),
                tr("Escriba primero la IP del equipo.")
            )
            return
        row = dict(self.row or {})
        row.update({
            "name": self.name.text().strip() or tr("Sala sin nombre"),
            "ip": ip,
            "vendor": self.vendor.currentText(),
            "model": self.model.text().strip(),
            "serial": self.serial.text().strip(),
            "delivery_method": self.method.currentData(),
            "ftp_host": self.ftp_host.text().strip(),
            "ftp_port": self.ftp_port.value(),
            "ftp_user": self.ftp_user.text().strip(),
            "ftp_path": self.ftp_path.text().strip(),
            "ftp_tls": 1 if self.ftp_tls.isChecked() else 0,
            "cert_cn": self.cert_cn.text().strip(),
        })

        folder = QFileDialog.getExistingDirectory(
            self, tr("¿Dónde guardo el informe?"),
            str(Path.home() / "Desktop"),
        )
        if not folder:
            return

        self.btn_report.setEnabled(False)
        original = self.btn_report.text()
        self.btn_report.setText(tr("Recogiendo información…"))

        def job(_progress) -> Path:
            report = diagnose.build_report(row, progress=_progress)
            return diagnose.write_report(report, folder)

        def done(path: Path) -> None:
            self.btn_report.setEnabled(True)
            self.btn_report.setText(original)
            QMessageBox.information(
                self, tr("Informe de diagnóstico"),
                tr("Informe guardado en:\n{0}\n\n"
                   "Ábralo y revíselo: dentro hay un LEEME que explica qué "
                   "lleva y qué no. Si le parece bien, envíelo a quien le "
                   "pasó CineKey.").format(path)
            )

        def failed(message: str) -> None:
            self.btn_report.setEnabled(True)
            self.btn_report.setText(original)
            QMessageBox.warning(
                self, tr("Informe de diagnóstico"),
                tr("No se pudo generar el informe: {0}").format(message)
            )

        worker.launch(self, job, done, failed,
                      on_progress=lambda text: self.btn_report.setText(text))

    def _update_ftp_port_note(self) -> None:
        """Avisa de que el 990 es FTPS implícito, que ftplib no soporta."""
        implicit = int(self.ftp_port.value()) == 990
        self.ftp_port_note.setVisible(implicit)
        if implicit:
            self.ftp_port_note.setText(
                tr("El puerto 990 es FTPS implícito y no está soportado. "
                   "Use el puerto 21 y marque «FTPS (TLS explícito)».")
            )

    def _test_ftp(self) -> None:
        """Comprueba la conexión FTP con los datos del formulario (sin subir nada)."""
        host = self.ftp_host.text().strip()
        if not host:
            QMessageBox.warning(
                self, tr("Falta el servidor"), tr("Escriba primero el servidor FTP.")
            )
            return
        password = self.ftp_pass.text() or self._existing_ftp_pass
        port = int(self.ftp_port.value())
        user = self.ftp_user.text().strip()
        remote_dir = self.ftp_path.text().strip()
        tls = self.ftp_tls.isChecked()
        original = self.btn_test_ftp.text()
        self.btn_test_ftp.setEnabled(False)
        self.btn_test_ftp.setText(tr("Conectando…"))

        def job(progress):
            progress(tr("Conectando a {v0}:{v1}…").format(v0=host, v1=port))
            return delivery.test_ftp_connection(
                host, port, user, password, remote_dir, tls
            )

        def done(detail: str) -> None:
            self.btn_test_ftp.setEnabled(True)
            self.btn_test_ftp.setText(original)
            QMessageBox.information(self, tr("Conexión FTP correcta"), detail)

        def failed(message: str) -> None:
            self.btn_test_ftp.setEnabled(True)
            self.btn_test_ftp.setText(original)
            QMessageBox.critical(
                self,
                tr("No se pudo conectar por FTP"),
                tr("{v0}:{v1}\n\n{v2}\n\nCompruebe la IP, el puerto (21 o 990), el usuario, la contraseña y que el PC esté en la misma red de gestión.").format(v0=host, v1=port, v2=message),
            )

        worker.launch(self, job, done, failed, on_progress=lambda _m: None)

    def _validate(self) -> None:
        if not self.name.text().strip():
            QMessageBox.warning(
                self, tr("Falta la sala"),
                tr("Escriba el número (o el nombre) de la sala."),
            )
            return
        if self.method.currentData() == "direct" and not self.ip.text().strip():
            QMessageBox.warning(
                self, tr("Falta la IP"),
                tr("La entrega directa necesita la IP del equipo de sala."),
            )
            return
        if self.method.currentData() == "ftp" and not self.ftp_host.text().strip():
            QMessageBox.warning(self, tr("Falta el servidor FTP"), tr("Indique el servidor FTP."))
            return
        self.accept()

    def _display_name(self) -> str:
        """Nombre que se guarda a partir de lo que escribió el operador.

        «3» → «Sala 3» (que es como se llaman las salas); si ya trae letras
        («Sala 3», «SALA 2», «Techo») se guarda tal cual.
        """
        text = self.name.text().strip()
        if not text:
            return ""
        if re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", text):
            return text
        # Dato, no texto: es el nombre que se guarda en la BD (ha de ser igual
        # en cualquier idioma, o la deduplicación y el emparejamiento fallan).
        return tr("Sala {0}").format(text)

    def _auditorium(self) -> str:
        """Nº de sala que se manda al equipo (lo que pide el reproductor)."""
        text = self.name.text().strip()
        match = re.search(r"\d+", text)
        return match.group(0) if match else text

    def values(self) -> dict:
        new_pass = self.ftp_pass.text()
        data = {
            "name": self._display_name(),
            "auditorium": self._auditorium(),
            "vendor": self.vendor.currentText(),
            "model": self.model.text().strip(),
            "ip": self.ip.text().strip(),
            "ip_content": self.ip_content.text().strip(),
            "serial": self.serial.text().strip(),
            "delivery_method": self.method.currentData(),
            "ftp_host": self.ftp_host.text().strip(),
            "ftp_port": int(self.ftp_port.value()),
            "ftp_user": self.ftp_user.text().strip(),
            "ftp_password": encrypt(new_pass) if new_pass else self._existing_ftp_pass,
            "ftp_path": self.ftp_path.text().strip(),
            "ftp_tls": 1 if self.ftp_tls.isChecked() else 0,
            "cert_pem": self._cert_pem,
            "cert_cn": self.cert_cn.text().strip(),
            "contact_name": self.contact_name.text().strip(),
            "contact_email": self.contact_email.text().strip(),
            "inform_on_ingest": 1 if self.inform.isChecked() else 0,
            "warn_after_mins": int(self.warn_after.value()),
            "enabled": 1 if self.enabled.isChecked() else 0,
        }
        return data


def _ping(host: str, timeout_s: float = 4.0) -> str:
    """Ping a una IP. Devuelve 'OK (12 ms)' o 'sin respuesta'."""
    import re as _re
    import shutil
    import subprocess
    import sys as _sys

    if not shutil.which("ping"):
        return tr("no disponible")
    count = "1" if _sys.platform == "win32" else "-c 1"
    wait = "1500" if _sys.platform == "win32" else "-W 2"
    cmd = ["ping", "-n", count, "-w", wait, host] if _sys.platform == "win32" \
        else ["ping", count, wait, host]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout_s,
            creationflags=flags, errors="replace",
        )
    except Exception as exc:  # noqa: BLE001
        return tr("error: {v0}").format(v0=exc)
    output = proc.stdout + "\n" + proc.stderr
    if proc.returncode != 0:
        return tr("sin respuesta")
    match = _re.search(r"(?:time|tiempo)\s*=\s*<?(\d+)\s*ms", output, _re.I)
    if match:
        return tr("OK ({v0} ms)").format(v0=match.group(1))
    return "OK"


# Datos (no se traducen): se comparan contra lo que pega el operador, que
# suele pegar una lista TMS en español.
# Datos (no se traducen): se comparan contra lo que pega el operador, que
# suele pegar una lista TMS en español.
_NOISE_TOKENS = {"sala", "salas", "serial", "serie", "servidor", "no", "nº", "#", ":"}


def _parse_serial_line(line: str) -> tuple[str, str, str] | None:
    """Interpreta una línea «modelo / serial / sala».

    Devuelve (serial, sala, modelo) o None si la línea no se entiende.

    Acepta:  B00000 1 · 1 B00000 · CAT745-00000000<TAB>2 · 2,CAT745-… ·
             CAT745-00000000 → 2 · Sala 1: B00000 ·
             DOLBY CAT 745 H0000000 6 · 6, DOLBY CAT 745, H0000000
    """
    text = (line or "").strip()
    if not text:
        return None
    for arrow in ("→", "->", "=>", "—"):
        text = text.replace(arrow, " ")

    if any(sep in text for sep in (",", "\t", ";")):
        raw_tokens = re.split(r"[,;\t]+", text)
    else:
        raw_tokens = re.split(r"\s+", text)
    tokens = [t.strip().strip(":,;") for t in raw_tokens]
    tokens = [t for t in tokens if t and t.lower() not in _NOISE_TOKENS]
    if len(tokens) < 2:
        return None

    # 1) la sala: el token numérico más corto (1..4 dígitos)
    digit_tokens = [
        (len(t), i) for i, t in enumerate(tokens) if t.isdigit() and len(t) <= 4
    ]
    if not digit_tokens:
        return None
    digit_tokens.sort()
    sala_idx = digit_tokens[0][1]
    sala = tokens[sala_idx]

    # 2) el serial: token con letras Y dígitos (B00000, H0000000, CAT745-…)
    serial_idx = -1
    for i, t in enumerate(tokens):
        if i == sala_idx:
            continue
        if re.search(r"\d", t) and re.search(r"[A-Za-z]", t):
            serial_idx = i
            break
    if serial_idx == -1:
        # Respaldo: solo dos tokens → el otro es el serial
        others = [i for i in range(len(tokens)) if i != sala_idx]
        if len(others) == 1 and not tokens[others[0]].isdigit():
            serial_idx = others[0]
        else:
            return None

    serial = tokens[serial_idx]
    modelo = " ".join(
        t for i, t in enumerate(tokens) if i not in (sala_idx, serial_idx)
    )
    return serial, sala, modelo


class ImportScreensDialog(QDialog):
    """Pega una lista «serial → sala» y crea las salas de una vez."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Importar lista de salas"))
        self.setMinimumSize(520, 420)
        layout = QVBoxLayout(self)

        info = QLabel(
            tr("Pega una línea por sala, en cualquiera de estos formatos:\n"
            "   •  CAT745-00000000    2        (serial, luego sala)\n"
            "   •  2  CAT745-00000000          (sala, luego serial)\n"
            "   •  CAT745-00000000<TAB>2\n"
            "También sirve «B00000 → 1» o CSV con coma. Las líneas que no se\n"
            "entiendan se ignoran. Las salas creadas quedan con nombre\n"
            "«Sala N» y el método de entrega en «Ignorar» (se ajusta después).")
        )
        info.setObjectName("pageHint")
        info.setWordWrap(True)
        layout.addWidget(info)

        self.editor = QTextEdit()
        self.editor.setPlaceholderText(
            tr("B00000\t1\n"
            "CAT745-00000000\t2\n"
            "CAT745-00000001\t4\n"
            "…")
        )
        layout.addWidget(self.editor, 1)

        self.chk_certs = QCheckBox(tr("Marcar estas salas como «pendientes de certificado»"))
        self.chk_certs.setChecked(True)
        layout.addWidget(self.chk_certs)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Crear salas"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class DiscoverDialog(QDialog):
    """Escanea la red de sala, identifica los equipos y crea las salas.

    Equivalente al *Device Discovery* de Cinema Catcher: rango de IPs →
    ping → SNMP / web / huella de puertos → crear sala con su IP y modelo.
    """

    COLS = [tr("Crear"), tr("Sala"), tr("IP"), tr("Fabricante"), tr("Tipo"), tr("Serie"),
            tr("Software"), tr("Puertos"), tr("Detalle")]

    def __init__(self, parent=None, settings=None) -> None:
        super().__init__(parent)
        self.window = getattr(parent, "window", parent)
        self.settings = settings
        self.devices = []
        self.all_devices: list = []          # todos los encontrados
        self._numbers: list[int] = []        # nº de sala por equipo (estable)
        self._checked: dict[int, bool] = {}  # marca de cada equipo
        self._visible: list[int] = []        # índices globales visibles
        self.setWindowTitle(tr("Descubrir equipos en la red de sala"))
        self.setMinimumSize(980, 520)

        layout = QVBoxLayout(self)

        form = QHBoxLayout()
        form.setSpacing(8)

        form.addWidget(QLabel(tr("Rango de red:")))
        self.range_edit = QLineEdit(
            str((settings.get("discovery_range", "") if settings else "")) or ""
        )
        self.range_edit.setPlaceholderText(
            tr("192.168.1.1,192.168.1.254   ·   192.168.1.0/24   ·   192.168.1.5-40")
        )
        self.range_edit.setToolTip(
            tr("Formatos admitidos:\n"
            "  192.168.1.1,192.168.1.254   (inicio, fin)\n"
            "  192.168.1.1-254             (guion)\n"
            "  192.168.1.0/24              (CIDR)\n"
            "  192.168.1.5, 192.168.1.9    (lista de IPs)")
        )
        form.addWidget(self.range_edit, 1)

        form.addWidget(QLabel(tr("Comunidad SNMP:")))
        self.community = QLineEdit(
            str(settings.get("discovery_community", "public")) if settings
            else "public"
        )
        self.community.setMaximumWidth(120)
        self.community.setToolTip(
            tr("Comunidad SNMPv2c (por defecto «public» en la mayoría de "
            "reproductores de sala). Solo lectura.")
        )
        form.addWidget(self.community)

        self.btn_scan = QPushButton(tr("Escanear"))
        self.btn_scan.setObjectName("primary")
        self.btn_scan.clicked.connect(self.start_scan)
        form.addWidget(self.btn_scan)
        layout.addLayout(form)

        self.progress = QLabel(
            tr("Escribe el rango de tu red de sala y pulsa «Escanear».")
        )
        self.progress.setObjectName("pageHint")
        self.progress.setWordWrap(True)
        layout.addWidget(self.progress)

        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(8, QHeaderView.ResizeMode.Stretch)
        for col, width in {0: 55, 1: 70, 2: 125, 3: 125, 4: 130,
                           5: 135, 6: 95, 7: 160}.items():
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(col, width)
        layout.addWidget(self.table, 1)
        self.table.itemChanged.connect(self._on_item_changed)

        self.chk_only_players = QCheckBox(
            tr("Solo los equipos que sirven para KDM (reproductores de sala)")
        )
        self.chk_only_players.setChecked(True)
        self.chk_only_players.setToolTip(
            tr("Oculta lo que no es de sala: PCs, impresoras, enrutadores… "
            "Desmárcalo para ver todo lo que haya en la red.")
        )
        self.chk_only_players.toggled.connect(
            lambda _on: self._rebuild()
        )
        layout.addWidget(self.chk_only_players)

        self.chk_create = QCheckBox(
            tr("Crear las salas de los equipos marcados (con su IP y modelo)")
        )
        self.chk_create.setChecked(True)
        layout.addWidget(self.chk_create)

        note = QLabel(
            tr("Solo se crean salas nuevas: las que ya existan por IP o número "
            "de serie se omiten. El número de sala se puede cambiar en la "
            "columna «Sala» antes de crear.")
        )
        note.setObjectName("pageHint")
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText(tr("Crear salas"))
        ok.setEnabled(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.ok_button = ok

    # -- escaneo ------------------------------------------------------------
    def start_scan(self) -> None:
        target = self.range_edit.text().strip()
        if not target:
            QMessageBox.warning(
                self, tr("Falta el rango"),
                tr("Indica el rango de la red de sala, p. ej.\n"
                "192.168.1.1,192.168.1.254"),
            )
            return

        community = self.community.text().strip() or "public"
        self.btn_scan.setEnabled(False)
        self.ok_button.setEnabled(False)
        self.table.setRowCount(0)
        self.progress.setText(tr("Preparando el escaneo…"))
        self.progress.setStyleSheet(f"color: {theme_color('accent')}; font-weight: 600;")

        if self.settings:
            self.settings.set("discovery_range", target)
            self.settings.set("discovery_community", community)

        from app.core.discovery import discover

        def job(progress):
            return discover(target, community=community, progress=progress)

        def done(result) -> None:
            self.btn_scan.setEnabled(True)
            if result.error:
                self.progress.setText(result.error)
                self.progress.setStyleSheet(f"color: {theme_color('err')}; font-weight: 600;")
                self.btn_scan.setEnabled(True)
                return
            self._fill(result)
            n_sala = sum(1 for d in result.devices if _is_player(d))
            self.progress.setText(
                tr("{v0} direcciones · {v1} responden · {v2} sirven para KDM · {v3} otros").format(v0=result.targets, v1=result.alive, v2=n_sala, v3=len(result.devices) - n_sala)
            )
            self.progress.setStyleSheet(f"color: {theme_color('ok')}; font-weight: 600;")

        def failed(message: str) -> None:
            self.btn_scan.setEnabled(True)
            self.progress.setText(message)
            self.progress.setStyleSheet(f"color: {theme_color('err')}; font-weight: 600;")

        worker.launch(self, job, done, failed)

    def _fill(self, result) -> None:
        """Guarda los equipos, les asigna número de sala y pinta la tabla."""
        self.all_devices = list(result.devices)
        used: set[int] = set()
        db = getattr(self.window, "db", None)
        if db is not None:
            for row in db.list_screens():
                match = re.match(r"\s*(?:Sala\s*)?(\d+)\s*$",
                                 str(row["name"] or ""))
                if match:
                    used.add(int(match.group(1)))

        self._numbers = []
        next_number = 1
        for _device in self.all_devices:
            while next_number in used:
                next_number += 1
            used.add(next_number)
            self._numbers.append(next_number)
            next_number += 1

        # Por defecto solo se crean salas con los equipos de sala.
        self._checked = {i: _is_player(d)
                         for i, d in enumerate(self.all_devices)}
        self._rebuild()

    def _rebuild(self) -> None:
        """Vuelca a la tabla los equipos visibles según el filtro."""
        only = self.chk_only_players.isChecked()
        self._visible = [i for i, d in enumerate(self.all_devices)
                         if not only or _is_player(d)]
        self.devices = [self.all_devices[i] for i in self._visible]

        n_players = sum(1 for d in self.all_devices if _is_player(d))
        self.chk_only_players.setText(
            tr("Solo equipos de sala ({v0} de {v1})").format(v0=n_players, v1=len(self.all_devices))
        )

        self.table.blockSignals(True)
        try:
            self.table.setRowCount(len(self._visible))
            for row, gi in enumerate(self._visible):
                device = self.all_devices[gi]
                player = _is_player(device)

                check = QTableWidgetItem()
                check.setFlags(Qt.ItemFlag.ItemIsUserCheckable
                               | Qt.ItemFlag.ItemIsEnabled)
                check.setCheckState(
                    Qt.CheckState.Checked if self._checked.get(gi, player)
                    else Qt.CheckState.Unchecked
                )
                self.table.setItem(row, 0, check)

                number = QTableWidgetItem(str(self._numbers[gi]))
                number.setFlags(Qt.ItemFlag.ItemIsEnabled
                                | Qt.ItemFlag.ItemIsSelectable
                                | Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, 1, number)

                detail = device.fingerprint or device.http_title \
                    or device.sys_descr or device.sys_location or ""
                values = [
                    device.ip,
                    device.vendor or "—",
                    device.product or "—",
                    device.serial or "—",
                    device.software or "—",
                    ", ".join(str(p) for p in device.ports) or "—",
                    detail or "—",
                ]
                for col, value in enumerate(values, start=2):
                    item = QTableWidgetItem(str(value))
                    if not player:
                        # «Otro» (PC, impresora…): apagado, no confundir.
                        item.setForeground(QColor(theme_color("textDim")))
                    elif col == 3 and not device.vendor:
                        item.setForeground(QColor(theme_color("warn")))
                    elif col == 5 and not device.serial:
                        # Sin serie no se podrá pedir el certificado después.
                        item.setForeground(QColor(theme_color("warn")))
                    self.table.setItem(row, col, item)
        finally:
            self.table.blockSignals(False)

        self._update_ok_button()

    def _on_item_changed(self, item) -> None:
        """Anota la marca del usuario (sobrevive a cambiar el filtro)."""
        if item.column() != 0:
            return
        row = item.row()
        if 0 <= row < len(self._visible):
            gi = self._visible[row]
            self._checked[gi] = (
                item.checkState() == Qt.CheckState.Checked
            )
            self._update_ok_button()

    def _update_ok_button(self) -> None:
        ok = getattr(self, "ok_button", None)
        if ok is None:
            return
        ok.setEnabled(any(
            self.table.item(r, 0) is not None
            and self.table.item(r, 0).checkState() == Qt.CheckState.Checked
            for r in range(self.table.rowCount())
        ))

    # -- creación -----------------------------------------------------------
    def screens_to_create(self) -> list[dict]:
        """Filas marcadas → lista de datos para `db.save_screen`."""
        existing: set[str] = set()
        db = getattr(self.window, "db", None)
        if db is not None:
            for row in db.list_screens():
                ip = str(row["ip"] or "").strip()
                if ip:
                    existing.add(ip)
                serial = str(row["serial"] or "").strip().lower()
                if serial:
                    existing.add(serial)

        created: list[dict] = []
        for i in range(self.table.rowCount()):
            check = self.table.item(i, 0)
            if check is None or check.checkState() != Qt.CheckState.Checked:
                continue
            if i >= len(self.devices):
                continue
            device = self.devices[i]

            if device.ip and device.ip in existing:
                continue

            number_item = self.table.item(i, 1)
            sala = (number_item.text().strip() if number_item else "") or "?"
            vendor = device.vendor if device.vendor in VENDORS else "Otro"
            created.append({
                "name": f"Sala {sala}",
                "auditorium": sala,
                "vendor": vendor,
                "model": device.product or "",
                "ip": device.ip,
                "serial": device.serial or "",
                "delivery_method": default_method(vendor),
                "enabled": 1,
            })
        return created


class ScreensPage(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        hint = QLabel(
            tr("Cada sala necesita su certificado X.509: es con lo que se identifica el "
            "KDM que le corresponde (campo CN).")
        )
        hint.setObjectName("pageHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.btn_add = QPushButton(tr("Nueva sala"))
        self.btn_add.setObjectName("primary")
        self.btn_import = QPushButton(tr("Importar lista"))
        self.btn_import.setToolTip(
            tr("Pegar una lista «serial → sala» (como la del TMS) para crear todas "
            "las salas de una vez")
        )
        self.btn_discover = QPushButton(tr("Descubrir red"))
        self.btn_discover.setToolTip(
            tr("Escanea el rango de la red de sala, identifica los equipos "
            "(SNMP / web / puertos) y crea las salas con su IP y modelo")
        )
        self.btn_edit = QPushButton(tr("Editar"))
        self.btn_del = QPushButton(tr("Eliminar"))
        self.btn_del.setObjectName("danger")
        self.btn_dolby = QPushButton(tr("Cert. Dolby"))
        self.btn_dolby.setToolTip(
            tr("Descarga el certificado de la sala desde dolbycustomer.com usando "
            "su número de serie (portal público de Dolby)")
        )
        self.btn_ping = QPushButton(tr("Probar IP"))
        self.btn_ping.setToolTip(
            tr("Comprueba la comunicación con la IP de gestión y la de contenido "
            "(ping)")
        )
        for b in (self.btn_add, self.btn_import, self.btn_discover,
                  self.btn_edit, self.btn_del):
            bar.addWidget(b)
        bar.addStretch(1)
        layout.addLayout(bar)

        # Segunda fila: certificado e IP, con el estado a la derecha.
        bar2 = QHBoxLayout()
        bar2.setSpacing(8)
        bar2.addWidget(self.btn_dolby)
        bar2.addWidget(self.btn_ping)
        self.status = ElidedLabel("")
        self.status.setObjectName("muted")
        self.status.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.status.setMaximumWidth(420)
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
        # Anchos fijos (la columna 1 «Equipo» se estira). NO ResizeToContents:
        # Qt vuelve a medir todas las filas en cada setItem → coste cuadrático.
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col, width in {0: 170, 2: 110, 3: 180, 4: 140, 5: 165,
                           6: 160, 7: 80}.items():
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(col, width)
        # «Contacto» suele estar vacía: oculta de serie para dejar sitio a lo
        # importante. Se recupera con el botón derecho en la cabecera.
        if not bool(self.window.settings.get("screen_show_contact", False)):
            self.table.setColumnHidden(COL_CONTACT, True)
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(self._header_menu)
        # Orden al pulsar la cabecera: por defecto, por nombre de sala.
        table_sort.enable_sort(self.table, section=0)
        # Botón derecho sobre una sala: duplicar (salas que comparten equipo)
        # o editar sin buscar el botón de arriba.
        self.table.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.table.customContextMenuRequested.connect(self._table_menu)
        self.table.itemSelectionChanged.connect(self._on_select)
        layout.addWidget(self.table, 1)

        self.btn_add.clicked.connect(self.add_screen)
        self.btn_import.clicked.connect(self.import_screens)
        self.btn_discover.clicked.connect(self.discover_network)
        self.btn_dolby.clicked.connect(self.fetch_dolby_cert)
        self.btn_ping.clicked.connect(self.ping_screen)
        self.btn_edit.clicked.connect(self.edit_screen)
        self.btn_del.clicked.connect(self.delete_screen)

        self._row_ids: list[int] = []

    def refresh(self) -> None:
        rows = self.window.db.list_screens()
        self._row_ids = [r["id"] for r in rows]
        self.table.setUpdatesEnabled(False)
        sorting = table_sort.begin_refill(self.table)
        try:
            self.table.setRowCount(len(rows))
            for i, r in enumerate(rows):
                ips = str(r["ip"] or "")
                if r["ip_content"]:
                    ips = tr("{v0} / {v1}").format(v0=ips, v1=r['ip_content']) if ips else str(r["ip_content"])
                values = [
                    r["name"],
                    r["vendor"],
                    r["model"],
                    ips or "—",
                    r["serial"],
                    method_label(str(r["delivery_method"] or ""),
                                 str(r["vendor"] or "")),
                    r["contact_name"] or "—",
                    tr("Sí") if r["enabled"] else tr("No"),
                ]
                for col, value in enumerate(values):
                    item = table_sort.SortItem(value)
                    if col == 0:
                        item.setData(table_sort.ID_ROLE, r["id"])
                    if col == 7:
                        item.setForeground(QColor(
                            theme_color("ok") if r["enabled"]
                            else theme_color("textDim")
                        ))
                    self.table.setItem(i, col, item)
        finally:
            self.table.setUpdatesEnabled(True)
            table_sort.end_refill(self.table, sorting)

        pending = len([r for r in rows if not r["cert_cn"]])
        if pending:
            self.status.setText(tr("⚠ {v0} sala(s) sin certificado").format(v0=pending))
            self.status.setStyleSheet(f"color: {theme_color('warn')}; font-weight: 600;")
        else:
            self.status.setText(tr("{v0} sala(s) configurada(s)").format(v0=len(rows)))
            self.status.setStyleSheet(f"color: {theme_color('textDim')};")
        self._on_select()

    def _header_menu(self, pos) -> None:
        """Botón derecho en la cabecera: mostrar u ocultar «Contacto»."""
        menu = QMenu(self)
        act_contact = menu.addAction(tr("Mostrar columna «Contacto»"))
        act_contact.setCheckable(True)
        act_contact.setChecked(not self.table.isColumnHidden(COL_CONTACT))
        chosen = menu.exec(self.table.horizontalHeader().mapToGlobal(pos))
        if chosen is act_contact:
            shown = act_contact.isChecked()
            self.table.setColumnHidden(COL_CONTACT, not shown)
            self.window.settings.set("screen_show_contact", shown)
            try:
                self.window.settings.save()
            except OSError:
                pass

    def _current_id(self) -> int | None:
        return table_sort.row_id(self.table, self._row_ids)

    def _on_select(self) -> None:
        has = self._current_id() is not None
        self.btn_edit.setEnabled(has)
        self.btn_del.setEnabled(has)
        self.btn_dolby.setEnabled(has)
        self.btn_ping.setEnabled(has)

    # -- menú contextual ----------------------------------------------------
    def _table_menu(self, pos) -> None:
        """Botón derecho en la tabla de salas."""
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        item = self.table.item(index.row(), 0)
        sid = item.data(table_sort.ID_ROLE) if item is not None else None
        if sid is None:
            return
        self.table.selectRow(index.row())

        menu = QMenu(self)
        act_dup = menu.addAction(tr("Duplicar sala"))
        act_dup.setToolTip(
            tr("Copia la sala (mismo equipo, mismos ajustes) dejando vacíos el "
            "IP, el número de serie y el certificado")
        )
        act_edit = menu.addAction(tr("Editar"))
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is act_dup:
            self.duplicate_screen(int(sid))
        elif chosen is act_edit:
            self.edit_screen()

    def duplicate_screen(self, sid: int) -> None:
        """Copia una sala: varias salas suelen compartir el mismo equipo.

        Se copia todo salvo lo que es propio de cada sala —IP, número de
        serie y certificado—, que queda vacío para rellenarlo.
        """
        source = dict(self.window.db.get_screen(sid))
        copy = dict(source)
        copy["name"] = ""
        for field in ("ip", "ip_content", "serial", "cert_pem", "cert_cn"):
            copy[field] = ""

        dlg = ScreenDialog(self, copy)
        dlg.setWindowTitle(tr("Duplicar sala"))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        values = dlg.values()
        self.window.db.save_screen(values)
        self.window.db.log(
            tr("Sala duplicada de «{v0}»: «{v1}»").format(v0=source['name'], v1=values['name'])
        )
        self.refresh()
        self.window.say(tr("Sala creada: {v0}").format(v0=values['name']))

    def add_screen(self) -> None:
        dlg = ScreenDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.window.db.save_screen(dlg.values())
            self.window.db.log(tr("Sala creada: {v0}").format(v0=dlg.values()['name']))
            self.refresh()
            self.window.pages["dashboard"].refresh()
            self.window.say(tr("Sala guardada"))

    def ping_screen(self) -> None:
        """Prueba de comunicación IP (gestión y contenido), como en el TMS."""
        sid = self._current_id()
        if sid is None:
            return
        row = dict(self.window.db.get_screen(sid))
        hosts = [
            ("gestión", str(row["ip"] or "").strip()),
            ("contenido", str(row["ip_content"] or "").strip()),
        ]
        hosts = [(label, h) for label, h in hosts if h]
        if not hosts:
            QMessageBox.warning(
                self, tr("Sin IP"),
                tr("Esta sala no tiene IP de gestión ni de contenido configuradas."),
            )
            return

        db = self.window.db
        self.btn_ping.setEnabled(False)
        self.status.setText(tr("Haciendo ping…"))
        self.status.setStyleSheet(f"color: {theme_color('warn')}; font-weight: 600;")

        def job(progress):
            results = []
            for label, host in hosts:
                progress(tr("Haciendo ping a {v0} (red de {v1})…").format(v0=host, v1=label))
                results.append((label, host, _ping(host)))
            return results

        def done(results) -> None:
            self.btn_ping.setEnabled(True)
            self._on_select()
            lines = [tr("{v0}: {v1} → {v2}").format(v0=label, v1=host, v2=detail) for label, host, detail in results]
            all_ok = all(detail.startswith("OK") for _l, _h, detail in results)
            self.status.setText(" · ".join(
                f"{label} {'OK' if detail.startswith('OK') else tr('SIN R')}"
                for label, _h, detail in results
            ))
            self.status.setStyleSheet(
                f"color: {theme_color('ok')}; font-weight: 600;"
                if all_ok
                else f"color: {theme_color('err')}; font-weight: 600;"
            )
            db.log(tr("Prueba de IP: {v0}").format(v0=" | ".join(lines)),
                   "info" if all_ok else "warn")
            QMessageBox.information(
                self, tr("Prueba de comunicación IP"), "\n".join(lines)
            )

        def failed(message: str) -> None:
            self.btn_ping.setEnabled(True)
            self._on_select()
            self.status.setText(message)
            self.status.setStyleSheet(f"color: {theme_color('err')}; font-weight: 600;")

        worker.launch(self, job, done, failed)

    # -- certificados desde el portal de Dolby ------------------------------
    def fetch_dolby_cert(self) -> None:
        sid = self._current_id()
        if sid is None:
            return
        row = dict(self.window.db.get_screen(sid))
        serial = str(row["serial"] or "").strip()
        if not serial:
            QMessageBox.warning(
                self,
                tr("Falta el número de serie"),
                tr("Esta sala no tiene número de serie. Edítala y pon el SN del "
                "media block (p. ej. CAT745-00000000) para poder pedirle el "
                "certificado a Dolby."),
            )
            return

        db = self.window.db
        self.btn_dolby.setEnabled(False)
        self.status.setText(tr("Pidiendo el certificado de {v0} a Dolby…").format(v0=serial))
        self.status.setStyleSheet(f"color: {theme_color('warn')}; font-weight: 600;")

        def job(progress):
            progress(tr("Consultando dolbycustomer.com con la serie {v0}…").format(v0=serial))
            data, name = dolby_certs.get_certificate(serial)
            progress(tr("Descargado «{v0}» · leyendo certificado…").format(v0=name))
            cn, pem = certificate_from_bytes(data)
            return name, cn, pem

        def done(result) -> None:
            name, cn, pem = result
            self.btn_dolby.setEnabled(True)
            merged = dict(row)
            merged["cert_pem"] = pem
            merged["cert_cn"] = cn
            db.save_screen(merged, sid)
            db.log(tr("Certificado de Dolby descargado para {v0} → CN «{v1}» ({v2})").format(v0=serial, v1=cn, v2=name))
            rematched = maintenance.rematch_unmatched(db)
            self.status.setText(tr("Certificado {v0} · CN {v1}").format(v0=name, v1=cn))
            self.status.setStyleSheet(f"color: {theme_color('ok')}; font-weight: 600;")
            self.refresh()
            self.window.pages["kdms"].refresh()
            self.window.pages["dashboard"].refresh()
            extra = tr(" · {v0} KDM casados").format(v0=rematched) if rematched else ""
            self.window.say(tr("Certificado descargado: CN {v0}{v1}").format(v0=cn, v1=extra))

        def failed(message: str) -> None:
            self.btn_dolby.setEnabled(True)
            self.status.setText(message)
            self.status.setStyleSheet(f"color: {theme_color('err')}; font-weight: 600;")
            db.log(tr("Descarga de certificado Dolby ({v0}): {v1}").format(v0=serial, v1=message), "error")
            QMessageBox.critical(
                self,
                tr("No se pudo descargar el certificado"),
                tr("Serie: {v0}\n\n{v1}\n\nSi continúa, descárgalo a mano en\ndolbycustomer.com/cinema/Certificates y cárgalo con «Cargar fichero».").format(v0=serial, v1=message),
            )

        worker.launch(self, job, done, failed)

    # -- importación masiva serial → sala ----------------------------------
    def import_screens(self) -> None:
        dlg = ImportScreensDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        db = self.window.db
        existing_serials = {
            str(r["serial"]).strip().lower()
            for r in db.list_screens()
            if str(r["serial"]).strip()
        }
        existing_names = {str(r["name"]).strip().lower() for r in db.list_screens()}

        created = 0
        skipped = 0
        bad = 0

        for line in dlg.editor.toPlainText().splitlines():
            parsed = _parse_serial_line(line)
            if parsed is None:
                if line.strip():
                    bad += 1
                continue
            serial, sala, modelo = parsed
            name = tr("Sala {0}").format(sala)      # dato: nombre que se guarda

            if serial.lower() in existing_serials or name.lower() in existing_names:
                skipped += 1
                continue

            low_model = modelo.lower()
            if "dolby" in low_model or "doremi" in low_model:
                vendor = "Dolby/Doremi"
            elif "gdc" in low_model:
                vendor = "GDC"
            elif "qube" in low_model:
                vendor = "Qube"
            elif "barco" in low_model:
                vendor = "Barco"
            elif "christie" in low_model:
                vendor = "Christie"
            elif "sony" in low_model:
                vendor = "Sony"
            else:
                vendor = "Otro"

            db.save_screen(
                {
                    "name": name,
                    "auditorium": sala,
                    "vendor": vendor,
                    "model": modelo,
                    "serial": serial,
                    "delivery_method": default_method(vendor),
                    "enabled": 1,
                }
            )
            existing_serials.add(serial.lower())
            existing_names.add(name.lower())
            created += 1

        if created:
            db.log(tr("Importación de salas: {v0} creada(s)").format(v0=created), "info")
        self.refresh()
        self.window.pages["dashboard"].refresh()

        parts = [tr("{v0} sala(s) creada(s)").format(v0=created)]
        if skipped:
            parts.append(tr("{v0} ya existían").format(v0=skipped))
        if bad:
            parts.append(tr("{v0} línea(s) no entendida(s)").format(v0=bad))
        QMessageBox.information(self, tr("Importar lista"), "\n".join(parts))
        self.window.say(" · ".join(parts))

    def discover_network(self) -> None:
        dlg = DiscoverDialog(self, settings=self.window.settings)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if not dlg.chk_create.isChecked():
            return

        db = self.window.db
        rows = dlg.screens_to_create()
        if not QMessageBox.question(
            self, tr("Crear salas"),
            tr("Se crearán {v0} sala(s) con la IP y el modelo detectados.\n\nEl método de entrega queda en «Ignorar» hasta que ajustes la forma de entregar los KDM a cada sala.").format(v0=len(rows)),
        ) == QMessageBox.StandardButton.Yes:
            return

        created: list[tuple[int, dict]] = []
        for data in rows:
            screen_id = db.save_screen(data)
            created.append((screen_id, data))

        if created:
            db.log(
                tr("Descubrimiento de red: {v0} sala(s) creadas (rango {v1})").format(v0=len(created), v1=dlg.range_edit.text().strip()),
                "info",
            )
        self.refresh()
        self.window.pages["dashboard"].refresh()

        if not created:
            QMessageBox.information(self, tr("Descubrir equipos"),
                                    tr("No se creó ninguna sala nueva."))
            return

        # Pedimos el certificado a cada sala en segundo plano: con el CN
        # puesto, los KDM casan sin que nadie tenga que tocar nada.
        self._autoconfig_screens(created)

    def _autoconfig_screens(self, created: list[tuple[int, dict]]) -> None:
        """Pide el certificado de cada sala recién creada (en segundo plano)."""
        db = self.window.db
        total = len(created)

        def job(progress):
            results = []
            for n, (screen_id, data) in enumerate(created, start=1):
                name = str(data.get("name") or tr("Sala {0}").format(n))  # dato (BD)
                progress(tr("Configurando {v0} ({v1}/{v2})…").format(v0=name, v1=n, v2=total))
                got = cert_sources.autoconfigure(
                    name,
                    str(data.get("vendor") or ""),
                    serial=str(data.get("serial") or ""),
                    model=str(data.get("model") or ""),
                    ip=str(data.get("ip") or ""),
                )
                if got.ok and got.cn:
                    row = db.get_screen(screen_id)
                    db.save_screen({
                        **({k: row[k] for k in row.keys()} if row else {}),
                        "cert_cn": got.cn,
                        "cert_pem": got.pem or "",
                    }, screen_id)
                results.append(got)
            return results

        def done(results) -> None:
            self.refresh()
            self.window.pages["dashboard"].refresh()

            def kind(r) -> str:
                if not r.ok:
                    return "fail"
                return "proposed" if r.source.startswith("propuesto") else "cn"

            with_cn = [r for r in results if kind(r) == "cn"]
            proposed = [r for r in results if kind(r) == "proposed"]
            failed = [r for r in results if kind(r) == "fail"]

            lines = [tr("{v0} sala(s) creada(s) desde el escaneo de red.").format(v0=total), ""]
            if with_cn:
                lines.append(tr("✅ {v0} con certificado descargado.").format(v0=len(with_cn)))
            if proposed:
                lines.append(
                    tr("🟨 {v0} con CN propuesto (los KDM ya casan).").format(v0=len(proposed))
                )
            if failed:
                lines.append(tr("⚠ {v0} sin CN: revisa su número de serie.").format(v0=len(failed)))
            lines += ["", tr("Detalle:")]
            marks = {"cn": "✅", "proposed": "🟨", "fail": "⚠"}
            for r in results:
                lines.append(
                    tr("  {v0} {v1}: {v2}").format(
                        v0=marks[kind(r)], v1=r.name, v2=r.note or tr("sin datos")
                    )
                )

            message = " · ".join(
                p for p in (
                    tr("{v0} con certificado").format(v0=len(with_cn)) if with_cn else "",
                    tr("{v0} con CN propuesto").format(v0=len(proposed)) if proposed else "",
                    tr("{v0} sin CN").format(v0=len(failed)) if failed else "",
                ) if p
            ) or tr("sin certificados")
            db.log(
                tr("Autoconfiguración: {v0} ({v1} sala(s) creadas)").format(v0=message, v1=len(created)),
                "info" if not failed else "warn",
            )
            QMessageBox.information(self, tr("Descubrir equipos"), "\n".join(lines))
            self.window.say(message)

        def failed(message: str) -> None:
            QMessageBox.warning(
                self, tr("Autoconfiguración"),
                tr("Se crearon las salas, pero la obtención de certificados falló:\n\n{v0}\n\nPuedes pedirlos después desde la ficha de cada sala («Descargar del fabricante»).").format(v0=message),
            )

        worker.launch(self, job, done, failed)

    def edit_screen(self) -> None:
        sid = self._current_id()
        if sid is None:
            return
        row = dict(self.window.db.get_screen(sid))
        dlg = ScreenDialog(self, row)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.window.db.save_screen(dlg.values(), sid)
            self.window.db.log(tr("Sala modificada: {v0}").format(v0=dlg.values()['name']))
            self.refresh()
            self.window.pages["kdms"].refresh()

    def delete_screen(self) -> None:
        sid = self._current_id()
        if sid is None:
            return
        if (
            QMessageBox.question(
                self, tr("Eliminar"),
                tr("¿Eliminar esta sala? Los KDM asociados quedarán sin sala asignada."),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.window.db.delete_screen(sid)
        self.window.db.log(tr("Sala eliminada"), "warn")
        self.refresh()
