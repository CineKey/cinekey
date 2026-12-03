# CineKey - KDM manager for cinemas.
# Traducciones EN (idioma fuente: español). Clave = cadena en español.
# Este fichero solo se usa en desarrollo (traducir.py); no entra en el .exe.

TRANSLATIONS = {
    "●  Inicio": "●  Home",
    "Resumen del sistema": "System overview",
    "✉  Fuentes": "✉  Sources",
    "Correo y carpetas que reciben los KDM": "Mailboxes and folders that receive the KDMs",
    "▤  Salas": "▤  Screens",
    "Salas, equipos y certificados": "Screens, equipment and certificates",
    "🔑  KDMs": "🔑  KDMs",
    "Mensajes de clave recibidos y entregados": "Key messages received and delivered",
    "⚙  Ajustes": "⚙  Settings",
    "Avisos, retención y notificaciones": "Alerts, retention and notifications",
    "☰  Registro": "☰  Log",
    "Historial de eventos y errores": "History of events and errors",
    "CineKey — Gestor de KDM para cines": "CineKey — KDM manager for cinemas",
    "CineKey": "CineKey",
    "Gestor de KDM para cines": "KDM manager for cinemas",
    "?  Primeros pasos": "?  Getting started",
    "Asistente: fuente, sala, certificado y entrega, paso a paso.":
        "Wizard: source, screen, certificate and delivery, step by step.",
    "Inicio": "Home",
    "Listo": "Done",
    "Revisión automática cada {v0} min": "Automatic check every {v0} min",
    "Aviso diario enviado: {v0}": "Daily alert sent: {v0}",
    "Aviso diario fallido: {v0}": "Daily alert failed: {v0}",
    "Revisando caducidad, purga y alertas…": "Checking expiry, purge and alerts…",
    "Entregando KDM casados…": "Delivering matched KDMs…",
    "{v0} KDM nuevos": "{v0} new KDMs",
    "{v0} caducados": "{v0} expired",
    "{v0} caducados purgados": "{v0} expired purged",
    "{v0} XML borrados de disco": "{v0} XML files deleted from disk",
    "{v0} casados": "{v0} matched",
    "{v0} entregados": "{v0} delivered",
    "{v0} con error de entrega": "{v0} with delivery error",
    "{v0} alerta(s)": "{v0} alert(s)",
    "Revisión automática · {v0}": "Automatic check · {v0}",
    "{v0} fuente(s) no respondieron en la revisión automática":
        "{v0} source(s) did not respond during the automatic check",
    "Revisión automática fallida: {v0}": "Automatic check failed: {v0}",
    "1 · La red de la cabina": "1 · The booth network",
    "2 · ¿Dónde llegan las KDM?": "2 · Where do the KDMs come from?",
    "3 · ¿A qué sala van?": "3 · Which screen do they go to?",
    "4 · Certificado de cada sala": "4 · Certificate for each screen",
    "5 · Entrega": "5 · Delivery",
    "Directo": "Direct",
    "Ignorar": "Ignore",
    "—": "—",
    "Primeros pasos": "Getting started",
    "Cinco pasos y CineKey trabaja solo: red, recibe, casa y entrega.":
        "Five steps and CineKey works on its own: network, receive, match and deliver.",
    "◀ Atrás": "◀ Back",
    "Más tarde": "Later",
    "Siguiente ▶": "Next ▶",
    "CineKey se conecta a los equipos igual que el PC de cabina que abre la web "
    "del servidor: por eso, antes de configurar nada, este PC tiene que estar en "
    "esa misma red.":
        "CineKey connects to the equipment just like the booth PC that opens the "
        "server web page: so, before configuring anything, this PC must be on "
        "that same network.",
    "• Por cable, a la red de sala (no al WiFi de la oficina).\n"
    "• IP fija en el mismo rango que los equipos, p. ej. 192.168.1.x si las "
    "salas están en 192.168.1.11, 192.168.1.21…\n"
    "• Una IP libre: si choca con otra máquina, no verás ninguna.":
        "• Wired, to the auditorium network (not the office WiFi).\n"
        "• Static IP in the same range as the equipment, e.g. 192.168.1.x if the "
        "screens are at 192.168.1.11, 192.168.1.21…\n"
        "• A free IP: if it clashes with another machine, you will not see any.",
    "⟳ Actualizar": "⟳ Refresh",
    "Añade el correo del cine (o una carpeta compartida). CineKey lo revisa solo "
    "y guarda cada KDM. Si el correo falla, la pestaña «Fuentes» también deja "
    "importar un .zip a mano.":
        "Add the cinema mailbox (or a shared folder). CineKey checks it by "
        "itself and stores every KDM. If the mailbox fails, the «Sources» tab "
        "also lets you import a .zip manually.",
    "＋ Añadir fuente": "＋ Add source",
    "✉ Buscar ahora": "✉ Fetch now",
    "Basta con el número de sala («3») y el modelo del equipo: ya aparece como "
    "«Sala 3». La IP es la de gestión, la que usa el TMS.":
        "The screen number («3») and the equipment model are enough: it shows up "
        "as «Screen 3». The IP is the management one, the one the TMS uses.",
    "＋ Añadir sala": "＋ Add screen",
    "El certificado X.509 es lo que hace que cada KDM se case con su sala. Se "
    "lee del propio equipo o se carga el fichero; el CN y la serie se rellenan "
    "solos.":
        "The X.509 certificate is what makes each KDM match its screen. It is "
        "read from the equipment itself or loaded from the file; the CN and "
        "serial fill in automatically.",
    "Cada sala tiene un método: Directo (se la mandamos al equipo), FTP o "
    "Ignorar. Al final cada KDM queda como «Entregada» o «Error», con el motivo "
    "a la vista.":
        "Each screen has a method: Direct (we send it to the equipment), FTP or "
        "Ignore. In the end each KDM shows as «Delivered» or «Error», with the "
        "reason visible.",
    "Entregar automáticamente cuando una KDM case con su sala":
        "Deliver automatically when a KDM matches its screen",
    "CAT745: no recibe la KDM con el proyector en proyección ni en "
    "standby. Enciéndalo y déjelo sin función: se activa sola en su "
    "fecha.":
        "CAT745: it does not receive the KDM while the projector is showing "
        "a film or in standby. Switch it on and leave it idle: it activates "
        "on its own date.",
    "🔑 Ver KDMs": "🔑 View KDMs",
    "{v0} tarjeta(s) de red con IP": "{v0} network adapter(s) with an IP",
    "Falta: este PC no tiene ninguna tarjeta con IP; conecta el cable de sala.":
        "Missing: this PC has no adapter with an IP; plug in the auditorium cable.",
    "Todavía no hay ninguna fuente.": "There is no source yet.",
    "{v0} fuente(s) activa(s)": "{v0} active source(s)",
    "Falta: añade por dónde llegan las KDM.":
        "Missing: add where the KDMs come from.",
    "Todavía no hay ninguna sala.": "There is no screen yet.",
    "{v0} sala(s) activa(s)": "{v0} active screen(s)",
    "Falta: añade la primera sala.": "Missing: add the first screen.",
    "Primero añade una sala.": "Add a screen first.",
    "Todas las salas tienen certificado": "Every screen has a certificate",
    "Sin certificado: ": "Without certificate: ",
    "Falta: añade una sala.": "Missing: add a screen.",
    "{v0} KDM entregada(s)": "{v0} KDM(s) delivered",
    "Automática activada, pero aún no se ha entregado ninguna.":
        "Automatic delivery is on, but none has been delivered yet.",
    "Entrega apagada: los KDM quedan sin enviar.":
        "Delivery is off: the KDMs stay unsent.",
    "Fuente creada: {v0}": "Source created: {v0}",
    "Fuente guardada": "Source saved",
    "Sala creada: {v0}": "Screen created: {v0}",
    "Sala guardada": "Screen saved",
    "Buscando KDMs…": "Fetching KDMs…",
    "Entrega automática activada": "Automatic delivery enabled",
    "Entrega automática desactivada": "Automatic delivery disabled",
    "Terminar ✓": "Finish ✓",
    "✉  Buscar KDMs ahora": "✉  Fetch KDMs now",
    "＋ Nueva sala": "＋ New screen",
    "Ver KDMs": "View KDMs",
    "KDM recibidos hoy": "KDMs received today",
    "Pendientes de entregar": "Pending delivery",
}
