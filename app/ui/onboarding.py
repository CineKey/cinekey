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
"""Primeros pasos: asistente de cinco pasos para un cine que empieza de cero.

Aparece solo con la base vacía (ni fuentes ni salas) y se puede volver a
abrir desde la barra lateral. Cada paso enseña **lo mínimo**: qué es, por qué
importa, un botón para hacerlo y en qué estado está ya.

El paso 1 es la red de la cabina: sin ella no hay nada que configurar, y es
lo primero que falla en un cine que nunca ha tenido la app en ese puesto.

La idea es que alguien que no ha visto el código llegue a la primera KDM
entregada sin leer nada.
"""

from __future__ import annotations

from PySide6.QtNetwork import QAbstractSocket, QNetworkInterface
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.i18n import tr

STEP_TITLES = [
    tr("1 · La red de la cabina"),
    tr("2 · ¿Dónde llegan las KDM?"),
    tr("3 · ¿A qué sala van?"),
    tr("4 · Certificado de cada sala"),
    tr("5 · Entrega"),
]

METHODS = {"direct": tr("Directo"), "ftp": "FTP", "ignore": tr("Ignorar")}


def network_adapters() -> list[str]:
    """Tarjetas de red del puesto con IPv4, en formato «Ethernet — 192.168.1.208/24».

    Es el termómetro del paso 1: si sale vacío, este PC no está conectado a
    nada y CineKey no podrá hablar con ningún equipo de sala.
    """
    out: list[str] = []
    for iface in QNetworkInterface.allInterfaces():
        flags = iface.flags()
        if not flags & QNetworkInterface.InterfaceFlag.IsUp:
            continue
        if flags & QNetworkInterface.InterfaceFlag.IsLoopBack:
            continue
        for entry in iface.addressEntries():
            ip = entry.ip()
            if ip.protocol() != QAbstractSocket.NetworkLayerProtocol.IPv4Protocol:
                continue
            out.append(
                f"{iface.name()} — {ip.toString()}/{entry.prefixLength()}"
            )
    return out


def _label(text: str, name: str = "") -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    if name:
        lab.setObjectName(name)
    return lab


def _card() -> tuple[QFrame, QLabel]:
    """Recuadro con una lista de una o dos líneas, con scroll por si hay muchas."""
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(14, 12, 14, 12)

    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    inner = QLabel(tr("—"))
    inner.setWordWrap(True)
    inner.setObjectName("muted")
    scroll.setWidget(inner)
    scroll.setMinimumHeight(74)
    scroll.setMaximumHeight(168)
    layout.addWidget(scroll)
    return frame, inner


class OnboardingDialog(QDialog):
    """Asistente de primeros pasos (red → fuente → sala → cert → entrega)."""

    def __init__(self, window, parent=None) -> None:
        super().__init__(parent or window)
        self.window = window
        self.index = 0

        self.setWindowTitle(tr("Primeros pasos"))
        self.setMinimumWidth(640)
        self.setMinimumHeight(470)

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 18)
        root.setSpacing(10)

        title = QLabel(tr("Primeros pasos"))
        title.setObjectName("pageTitle")
        subtitle = _label(
            tr("Cinco pasos y CineKey trabaja solo: red, recibe, casa y entrega."),
            "pageHint",
        )
        root.addWidget(title)
        root.addWidget(subtitle)

        self.dots = QLabel("")
        self.dots.setObjectName("muted")
        root.addWidget(self.dots)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._page_network())
        self.stack.addWidget(self._page_source())
        self.stack.addWidget(self._page_screen())
        self.stack.addWidget(self._page_cert())
        self.stack.addWidget(self._page_delivery())
        root.addWidget(self.stack, 1)

        nav = QHBoxLayout()
        nav.setSpacing(8)
        self.btn_back = QPushButton(tr("◀ Atrás"))
        self.btn_close = QPushButton(tr("Más tarde"))
        self.btn_next = QPushButton(tr("Siguiente ▶"))
        self.btn_next.setObjectName("primary")
        nav.addWidget(self.btn_back)
        nav.addStretch(1)
        nav.addWidget(self.btn_close)
        nav.addWidget(self.btn_next)
        root.addLayout(nav)

        self.btn_back.clicked.connect(lambda: self._go(-1))
        self.btn_close.clicked.connect(self.reject)
        self.btn_next.clicked.connect(self._next)

        self._reload()
        self._go(0)

    # -- construcción de los pasos -----------------------------------------
    @staticmethod
    def _page() -> tuple[QWidget, QVBoxLayout]:
        """Contenedor de un paso: `QStackedWidget` necesita widgets, no layouts."""
        wrap = QWidget()
        layout = QVBoxLayout(wrap)
        layout.setContentsMargins(0, 0, 0, 0)
        return wrap, layout

    def _page_network(self):
        """Paso 1: que el puesto hable con la red de sala antes de nada."""
        wrap, page = self._page()
        page.addWidget(_label(STEP_TITLES[0], "pageTitle"))
        page.addWidget(_label(
            tr("CineKey se conecta a los equipos igual que el PC de cabina que "
            "abre la web del servidor: por eso, antes de configurar nada, "
            "este PC tiene que estar en esa misma red.")
        ))
        page.addWidget(_label(
            tr("• Por cable, a la red de sala (no al WiFi de la oficina).\n"
            "• IP fija en el mismo rango que los equipos, p. ej. "
            "192.168.1.x si las salas están en 192.168.1.11, 192.168.1.21…\n"
            "• Una IP libre: si choca con otra máquina, no verás ninguna."),
            "muted",
        ))
        frame, self.net_list = _card()
        page.addWidget(frame)
        self.net_status = _label("")
        page.addWidget(self.net_status)

        row = QHBoxLayout()
        self.btn_net_refresh = QPushButton(tr("⟳ Actualizar"))
        row.addWidget(self.btn_net_refresh)
        row.addStretch(1)
        page.addLayout(row)
        page.addStretch(1)

        self.btn_net_refresh.clicked.connect(self._reload)
        return wrap

    def _page_source(self):
        wrap, page = self._page()
        page.addWidget(_label(STEP_TITLES[1], "pageTitle"))
        page.addWidget(_label(
            tr("Añade el correo del cine (o una carpeta compartida). CineKey lo "
            "revisa solo y guarda cada KDM. Si el correo falla, la pestaña "
            "«Fuentes» también deja importar un .zip a mano.")
        ))
        frame, self.src_list = _card()
        page.addWidget(frame)
        self.src_status = _label("")
        page.addWidget(self.src_status)

        row = QHBoxLayout()
        self.btn_add_source = QPushButton(tr("＋ Añadir fuente"))
        self.btn_add_source.setObjectName("primary")
        self.btn_fetch = QPushButton(tr("✉ Buscar ahora"))
        row.addWidget(self.btn_add_source)
        row.addWidget(self.btn_fetch)
        row.addStretch(1)
        page.addLayout(row)
        page.addStretch(1)

        self.btn_add_source.clicked.connect(self._add_source)
        self.btn_fetch.clicked.connect(self._fetch_now)
        return wrap

    def _page_screen(self):
        wrap, page = self._page()
        page.addWidget(_label(STEP_TITLES[2], "pageTitle"))
        page.addWidget(_label(
            tr("Basta con el número de sala («3») y el modelo del equipo: ya "
            "aparece como «Sala 3». La IP es la de gestión, la que usa el TMS.")
        ))
        frame, self.scr_list = _card()
        page.addWidget(frame)
        self.scr_status = _label("")
        page.addWidget(self.scr_status)

        row = QHBoxLayout()
        self.btn_add_screen = QPushButton(tr("＋ Añadir sala"))
        self.btn_add_screen.setObjectName("primary")
        row.addWidget(self.btn_add_screen)
        row.addStretch(1)
        page.addLayout(row)
        page.addStretch(1)

        self.btn_add_screen.clicked.connect(self._add_screen)
        return wrap

    def _page_cert(self):
        wrap, page = self._page()
        page.addWidget(_label(STEP_TITLES[3], "pageTitle"))
        page.addWidget(_label(
            tr("El certificado X.509 es lo que hace que cada KDM se case con su "
            "sala. Se lee del propio equipo o se carga el fichero; el CN y la "
            "serie se rellenan solos.")
        ))
        frame, self.cert_list = _card()
        page.addWidget(frame)
        self.cert_status = _label("")
        page.addWidget(self.cert_status)

        row = QHBoxLayout()
        self.btn_cert_screen = QPushButton(tr("＋ Añadir sala"))
        self.btn_cert_screen.setObjectName("primary")
        row.addWidget(self.btn_cert_screen)
        row.addStretch(1)
        page.addLayout(row)
        page.addStretch(1)

        self.btn_cert_screen.clicked.connect(self._add_screen)
        return wrap

    def _page_delivery(self):
        wrap, page = self._page()
        page.addWidget(_label(STEP_TITLES[4], "pageTitle"))
        page.addWidget(_label(
            tr("Cada sala tiene un método: Directo (se la mandamos al equipo), "
            "FTP o Ignorar. Al final cada KDM queda como «Entregada» o "
            "«Error», con el motivo a la vista.")
        ))
        frame, self.del_list = _card()
        page.addWidget(frame)
        self.del_status = _label("")
        page.addWidget(self.del_status)

        self.auto = QCheckBox(
            tr("Entregar automáticamente cuando una KDM case con su sala")
        )
        self.auto.setChecked(bool(self.window.settings.get(
            "auto_deliver_matched", False
        )))
        self.auto.toggled.connect(self._toggle_auto)
        page.addWidget(self.auto)

        self.power_hint = _label(
            tr("CAT745: no recibe la KDM con el proyector en proyección ni en "
            "standby. Enciéndalo y déjelo sin función: se activa sola en su "
            "fecha."),
            "muted",
        )
        page.addWidget(self.power_hint)

        row = QHBoxLayout()
        self.btn_see_kdms = QPushButton(tr("🔑 Ver KDMs"))
        self.btn_see_kdms.setObjectName("primary")
        row.addWidget(self.btn_see_kdms)
        row.addStretch(1)
        page.addLayout(row)
        page.addStretch(1)

        self.btn_see_kdms.clicked.connect(self._finish)
        return wrap

    # -- estado ------------------------------------------------------------
    def _reload(self) -> None:
        """Vuelve a leer la base y pinta el estado real de cada paso."""
        db = self.window.db
        sources = [dict(r) for r in db.query(
            "SELECT name, kind, enabled FROM sources ORDER BY name"
        )]
        screens = [dict(r) for r in db.query(
            "SELECT name, cert_cn, delivery_method, enabled FROM screens "
            "ORDER BY name"
        )]
        delivered = int(db.scalar(
            "SELECT COUNT(*) FROM kdms WHERE status = 'delivered'", default=0
        ))
        auto = bool(self.window.settings.get("auto_deliver_matched", False))

        active_src = [s for s in sources if s["enabled"]]
        active_scr = [s for s in screens if s["enabled"]]

        # 1 · red de la cabina
        adapters = network_adapters()
        self.net_list.setText("\n".join(adapters) or "—")
        self._set_status(
            self.net_status, bool(adapters),
            tr("{v0} tarjeta(s) de red con IP").format(v0=len(adapters)),
            tr("Falta: este PC no tiene ninguna tarjeta con IP; conecta el "
            "cable de sala."),
        )

        # 2 · fuentes
        self.src_list.setText(
            "\n".join(
                f"{'✓' if s['enabled'] else '○'}  {s['name'] or '—'}"
                f"  ·  {tr('correo') if s['kind'] == 'imap' else tr('carpeta')}"
                for s in sources
            ) or tr("Todavía no hay ninguna fuente.")
        )
        self._set_status(
            self.src_status, bool(active_src),
            tr("{v0} fuente(s) activa(s)").format(v0=len(active_src)),
            tr("Falta: añade por dónde llegan las KDM."),
        )
        self.btn_fetch.setEnabled(bool(active_src))

        # 3 · salas
        self.scr_list.setText(
            "\n".join(
                f"{'✓' if s['enabled'] else '○'}  {s['name'] or '—'}"
                for s in screens
            ) or tr("Todavía no hay ninguna sala.")
        )
        self._set_status(
            self.scr_status, bool(active_scr),
            tr("{v0} sala(s) activa(s)").format(v0=len(active_scr)),
            tr("Falta: añade la primera sala."),
        )

        # 4 · certificados
        if screens:
            self.cert_list.setText("\n".join(
                f"{'✓' if s['cert_cn'] else '○'}  {s['name'] or '—'}"
                f"  ·  {s['cert_cn'] or tr('sin certificado')}"
                for s in screens
            ))
        else:
            self.cert_list.setText(tr("Primero añade una sala."))
        without = [s["name"] or "—" for s in screens if not s["cert_cn"]]
        self._set_status(
            self.cert_status,
            bool(screens) and not without,
            tr("Todas las salas tienen certificado"),
            tr("Sin certificado: ") + ", ".join(without) if without
            else tr("Falta: añade una sala."),
        )

        # 5 · entrega
        if screens:
            self.del_list.setText("\n".join(
                f"{s['name'] or '—'}  →  "
                f"{METHODS.get(str(s['delivery_method']), tr('Ignorar'))}"
                for s in screens
            ))
        else:
            self.del_list.setText(tr("Primero añade una sala."))
        if delivered:
            self._set_status(self.del_status, True,
                             tr("{v0} KDM entregada(s)").format(v0=delivered), "")
        elif auto:
            self._set_status(
                self.del_status, False,
                "", tr("Automática activada, pero aún no se ha entregado ninguna."),
            )
        else:
            self._set_status(
                self.del_status, False, "",
                tr("Entrega apagada: los KDM quedan sin enviar."),
            )
        self.auto.blockSignals(True)
        self.auto.setChecked(auto)
        self.auto.blockSignals(False)

        has_cat745 = any(
            "CAT745" in str(s.get("cert_cn") or "").upper() for s in screens
        )
        self.power_hint.setVisible(has_cat745)

        flags = [bool(adapters), bool(active_src), bool(active_scr),
                 bool(screens) and not without,
                 delivered > 0 or auto]
        self.dots.setText("      ".join(
            f"{'✓' if ok else '○'} {title.split(' · ')[-1]}"
            for title, ok in zip(STEP_TITLES, flags, strict=True)
        ))

    @staticmethod
    def _set_status(label: QLabel, ok: bool, ok_text: str, pending: str) -> None:
        text = ok_text if ok else pending
        label.setText(text)
        label.setObjectName("statusOk" if ok else ("statusWarn" if text else "muted"))
        label.ensurePolished()

    # -- acciones ----------------------------------------------------------
    def _add_source(self) -> None:
        from PySide6.QtWidgets import QDialog as _QDialog  # noqa: PLC0415

        from app.ui.page_sources import SourceDialog  # noqa: PLC0415

        dlg = SourceDialog(self.window)
        if dlg.exec() == _QDialog.DialogCode.Accepted:
            values = dlg.values()
            self.window.db.save_source(values)
            self.window.db.log(tr("Fuente creada: {v0}").format(v0=values['name']))
            self.window.say(tr("Fuente guardada"))
            self.window.refresh_current()
            self._reload()

    def _add_screen(self) -> None:
        from PySide6.QtWidgets import QDialog as _QDialog  # noqa: PLC0415

        from app.ui.page_screens import ScreenDialog  # noqa: PLC0415

        dlg = ScreenDialog(self.window)
        if dlg.exec() == _QDialog.DialogCode.Accepted:
            values = dlg.values()
            self.window.db.save_screen(values)
            self.window.db.log(tr("Sala creada: {v0}").format(v0=values['name']))
            self.window.say(tr("Sala guardada"))
            self.window.refresh_current()
            self._reload()

    def _fetch_now(self) -> None:
        page = self.window.pages.get("sources")
        fetch = getattr(page, "fetch_all", None)
        if callable(fetch):
            self.window.say(tr("Buscando KDMs…"))
            fetch()

    def _toggle_auto(self, on: bool) -> None:
        self.window.settings.set("auto_deliver_matched", bool(on))
        self.window.settings.save()
        self.window.say(
            tr("Entrega automática activada") if on
            else tr("Entrega automática desactivada")
        )
        self._reload()

    def _finish(self) -> None:
        self.accept()
        self.window.goto("kdms")

    # -- navegación --------------------------------------------------------
    def _next(self) -> None:
        if self.index >= len(STEP_TITLES) - 1:
            self._finish()
        else:
            self._go(1)

    def _go(self, delta: int) -> None:
        self.index = max(0, min(len(STEP_TITLES) - 1, self.index + delta))
        self.stack.setCurrentIndex(self.index)
        self.btn_back.setEnabled(self.index > 0)
        last = self.index == len(STEP_TITLES) - 1
        self.btn_next.setText(tr("Terminar ✓") if last else tr("Siguiente ▶"))
        self._reload()
