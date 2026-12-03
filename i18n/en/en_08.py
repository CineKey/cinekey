# CineKey - KDM manager for cinemas.
# Traducciones EN (idioma fuente: español). Clave = cadena en español.
# Bloque: reintento automático de entregas fallidas.

TRANSLATIONS = {
    "Reintentar solas las entregas fallidas (espera creciente)":
        "Retry failed deliveries by themselves (increasing wait)",
    "Si una entrega falla porque el proyector estaba apagado o la IMB "
    "sin alimentar, se vuelve a intentar a los 30 min, 1 h, 2 h y 4 h "
    "(máximo 5 intentos). No manda un correo por cada intento.":
        "If a delivery fails because the projector was off or the IMB was "
        "unpowered, it is tried again after 30 min, 1 h, 2 h and 4 h "
        "(at most 5 attempts). No email is sent for each attempt.",
    "Reintentando entregas fallidas…": "Retrying failed deliveries…",
    "Entrega automática omitida: ya hay una entrega en marcha":
        "Automatic delivery skipped: a delivery is already running",
    "Entrega de golpe los KDM pendientes y vuelve a intentar los que "
    "dieron error antes (por si el equipo ya está encendido)":
        "Delivers every pending KDM at once and tries again the ones that "
        "failed before (in case the equipment is now switched on)",
    "\n\nSe reintentarán {v0} KDM que dieron error antes.":
        "\n\n{v0} KDMs that failed before will be retried.",
    "Hora de este equipo": "This computer's time",
    "{v0} reactivados": "{v0} reactivated",
    "{v0} reintentados": "{v0} retried",
    "{v0} recuperados": "{v0} recovered",
}

# Bloque: pestaña «Acerca de».

TRANSLATIONS.update({
    "ⓘ  Acerca de": "ⓘ  About",
    "Qué es CineKey, licencia y cómo colaborar":
        "What CineKey is, licence and how to help",
    "v{v0} · GPL-3.0": "v{v0} · GPL-3.0",
    "CineKey {v0} · Gestor de KDM para cines":
        "CineKey {v0} · KDM manager for cinemas",
    "Lee los correos que traen las claves (KDM), sabe a qué sala va cada "
    "una por su certificado X.509 y la entrega al equipo. Sin nube, sin "
    "cuota y sin límite de salas. No sustituye al TMS ni gestiona el "
    "contenido: solo las claves.":
        "It reads the emails that bring the keys (KDM), knows which screen "
        "each one belongs to from its X.509 certificate, and delivers it to "
        "the equipment. No cloud, no fee and no screen limit. It does not "
        "replace the TMS or handle content: only the keys.",
    "Qué marcas funcionan, y por qué vía":
        "Which brands work, and how",
    "<b>Dolby (CAT745)</b> — directo al equipo (SOAP <i>sendLicense</i>) "
    "con confirmación leyendo el equipo. <b>Probado en sala real.</b><br>"
    "<b>GDC (SR-1000)</b> — directo por su protocolo (49153) con un FTP "
    "intermedio y confirmación. <b>Probado en sala real.</b><br>"
    "<b>Barco, Qube, Sony, Christie</b> — configurados y documentados "
    "según sus manuales, pero <b>sin probar en equipo real</b>. Si tienes "
    "uno, el botón «Informar de un equipo que no funciona…» de la ficha "
    "de la sala permite añadirlo.":
        "<b>Dolby (CAT745)</b> — direct to the equipment (SOAP "
        "<i>sendLicense</i>) with confirmation read from the equipment. "
        "<b>Tested in a real auditorium.</b><br>"
        "<b>GDC (SR-1000)</b> — direct through its protocol (49153) with an "
        "intermediate FTP and confirmation. <b>Tested in a real "
        "auditorium.</b><br>"
        "<b>Barco, Qube, Sony, Christie</b> — configured and documented from "
        "their manuals, but <b>not tested on real equipment</b>. If you have "
        "one, the «Report an equipment that does not work…» button on the "
        "screen form is how to get it added.",
    "El correo: sin miedo": "Email: without fear",
    "CineKey <b>no necesita tu contraseña personal</b> ni la cuenta que "
    "usas para todo. La forma más segura: el distribuidor sigue mandando "
    "las KDM a tu correo de siempre, y ese correo tiene una <b>regla que "
    "reenvía a una cuenta aparte</b> lo que lleve la palabra KDM o un "
    "adjunto .xml. CineKey entra solo en esa cuenta nueva.<br><br>"
    "Con OAuth2 no se guarda ninguna contraseña: se pide permiso al "
    "servidor y se puede revocar cuando quieras. Y también se puede usar "
    "<b>sin correo</b>, con «Importar manualmente».":
        "CineKey <b>does not need your personal password</b> nor the account "
        "you use for everything. The safest way: the distributor keeps "
        "sending the KDMs to your usual email, and that email has a <b>rule "
        "that forwards to a separate account</b> anything carrying the word "
        "KDM or an .xml attachment. CineKey only signs in to that new "
        "account.<br><br>"
        "With OAuth2 no password is stored: permission is requested from the "
        "server and can be revoked whenever you like. It can also be used "
        "<b>without email</b>, through «Import manually».",
    "<b>Lo que CineKey NO hace con tu correo:</b> no borra ni mueve nada, "
    "no marca los correos como leídos, no lee más de lo necesario para "
    "buscar KDM y no manda tu correo ni tu contraseña a ningún sitio. No "
    "hay servidor intermedio: todo pasa entre este PC y tu servidor de "
    "correo.":
        "<b>What CineKey does NOT do with your email:</b> it deletes or moves "
        "nothing, it does not mark emails as read, it reads no more than "
        "needed to look for KDMs, and it sends your email or password "
        "nowhere. There is no server in between: everything passes between "
        "this PC and your mail server.",
    "¿Y el antivirus?": "And the antivirus?",
    "CineKey es Python empaquetado con PyInstaller, y algunos antivirus "
    "dan <b>falsos positivos</b> con ese formato. Se puede comprobar la "
    "suma SHA-256 del fichero, que se publica junto a la descarga.<br>"
    "No se instala nada, no se registra nada, no se abre ningún puerto y "
    "no queda nada corriendo al cerrar la ventana. Solo se conecta a tu "
    "servidor de correo y a los equipos de tu red de sala: sin telemetría "
    "y sin servidor del autor.":
        "CineKey is Python packaged with PyInstaller, and some antivirus "
        "products report <b>false positives</b> with that format. You can "
        "check the file's SHA-256 sum, published next to the download.<br>"
        "Nothing is installed, nothing is registered, no port is opened and "
        "nothing keeps running when the window is closed. It only connects "
        "to your mail server and to the equipment on your auditorium "
        "network: no telemetry and no server of the author's.",
    "Dónde están los datos": "Where the data is",
    "En <b>%APPDATA%\\CineKey\\data</b>, no junto al .exe. Copiar o "
    "comprimir la carpeta del programa no se lleva la base del cine. "
    "Para una copia de seguridad: cerrar CineKey y copiar esa carpeta "
    "entera.":
        "In <b>%APPDATA%\\CineKey\\data</b>, not next to the .exe. Copying or "
        "zipping the program folder does not take the cinema's database with "
        "it. For a backup: close CineKey and copy that whole folder.",
    "Licencia y autoría": "Licence and authorship",
    "<b>GPL-3.0</b>: software libre; se puede usar, copiar y modificar, "
    "y cualquier versión derivada debe seguir siendo GPL-3.0 y mantener "
    "la autoría. No se permite distribuirlo cerrado ni en versión "
    "comercial propietaria.<br><br>"
    "Autor: <b>CineKey authors</b>. <b>Sin ánimo de lucro</b>: no "
    "se cobra licencia, no hay versión «premium» y no se recogen datos "
    "de nadie. La idea es que un cine que no puede pagar esta "
    "herramienta la tenga igual.":
        "<b>GPL-3.0</b>: free software; it can be used, copied and modified, "
        "and any derived version must stay GPL-3.0 and keep the authorship. "
        "Distributing it closed or as a proprietary commercial version is "
        "not allowed.<br><br>"
        "Author: <b>CineKey authors</b>. <b>Non-profit</b>: no licence "
        "fee, no «premium» version and no data collected from anyone. The "
        "idea is that a cinema that cannot pay for this tool gets it anyway.",
    "Si te sirve y quieres que siga creciendo":
        "If it helps you and you want it to keep growing",
    "El desarrollo se hace en tiempo libre. Lo que más ayuda, y es "
    "gratis: <b>contar qué falla</b> (un informe de diagnóstico de un "
    "equipo que no responde permite añadir una marca nueva) y "
    "<b>probar en tu cine</b> si tienes Barco, Qube, Sony o Christie. "
    "Lo que <b>no</b> va a pasar: que CineKey se vuelva de pago, que se "
    "cierre el código o que lo que ya existe pase a una versión de pago.":
        "Development happens in spare time. What helps most, and is free: "
        "<b>reporting what fails</b> (a diagnostic report from an equipment "
        "that does not answer allows a new brand to be added) and <b>testing "
        "it in your cinema</b> if you have Barco, Qube, Sony or Christie. "
        "What will <b>not</b> happen: CineKey becoming paid, the source being "
        "closed, or what already exists moving to a paid version.",
    "Créditos": "Credits",
    "Gracias a <b>Cinema Catcher</b>, que publicó su trabajo antes y "
    "ahorró semanas: su forma de recorrer el flujo completo es la que "
    "sigue CineKey.":
        "Thanks to <b>Cinema Catcher</b>, which published its work earlier and "
        "saved weeks: the way it walks the whole flow is the one CineKey "
        "follows.",
    "Abrir la página del proyecto": "Open the project page",
    "Repositorio, descargas y cómo informar de un fallo":
        "Repository, downloads and how to report a fault",
    "Informar de un problema": "Report a problem",
    "Abre las incidencias del repositorio en GitHub":
        "Opens the repository's issues on GitHub",
})

# Bloque: diálogo de fuente (correo IMAP y ayuda del servidor).

TRANSLATIONS.update({
    "Contraseña normal (IMAP)": "Normal password (IMAP)",
    "Casi todos los correos usan «Contraseña normal (IMAP)»: GMX, "
    "Web.de, Proton, un buzón propio…\n\n"
    "«OAuth2» es solo para Gmail y Microsoft 365/Outlook, que ya no "
    "aceptan contraseña normal. Hay que crear un Client ID (gratis) "
    "con el botón «Guía paso a paso…».":
        "Almost every email service uses «Normal password (IMAP)»: GMX, "
        "Web.de, Proton, your own mailbox…\n\n"
        "«OAuth2» is only for Gmail and Microsoft 365/Outlook, which no "
        "longer accept a normal password. A Client ID must be created (free) "
        "with the «Step-by-step guide…» button.",
    "GMX: imap.gmx.es · Gmail: imap.gmail.com · Outlook: "
    "outlook.office365.com · Proton (Bridge): 127.0.0.1":
        "GMX: imap.gmx.es · Gmail: imap.gmail.com · Outlook: "
        "outlook.office365.com · Proton (Bridge): 127.0.0.1",
})

# Bloque: estado «Pendiente» (antes «Casado con sala»).

TRANSLATIONS.update({
    "Pendiente": "Pending",
    "No hay KDM pendientes de entregar ni errores que merece la pena "
    "reintentar.\n\n"
    "Los que aún no tienen sala aparecen como «Recibido» hasta que la "
    "sala tenga su certificado.":
        "There are no KDMs waiting to be delivered, nor failures worth "
        "retrying.\n\n"
        "Those without a screen yet show as «Received» until the screen has "
        "its certificate.",
})

# Bloque: «Comprobar entregas» (leer de los equipos qué KDM tienen de verdad).

TRANSLATIONS.update({
    "✓ Comprobar": "✓ Verify",
    "Pregunta a los equipos qué KDM tienen de verdad, sin enviar "
    "nada, y avisa de las que figuran como entregadas pero ya no "
    "están (borradas a mano, equipo restaurado, IMB cambiada)":
        "Asks the players which KDMs they really have, sending nothing, and "
        "reports the ones listed as delivered that are no longer there "
        "(deleted by hand, player restored, IMB replaced)",
    "Comprobar entregas": "Verify deliveries",
    "Todavía no hay ninguna KDM entregada.":
        "No KDM has been delivered yet.",
    "Se preguntará a los equipos qué KDM tienen de verdad "
    "({v0} entregadas). No se envía nada.\n\n"
    "Tarda unos segundos por sala. ¿Continuar?":
        "The players will be asked which KDMs they really have "
        "({v0} delivered). Nothing is sent.\n\n"
        "It takes a few seconds per screen. Continue?",
    "Nada que comprobar": "Nothing to verify",
    "Comprobando {v0}/{v1}…": "Checking {v0}/{v1}…",
    "Comprobación terminada": "Verification finished",
    "En el equipo: {v0}": "On the player: {v0}",
    "Ya no están: {v0}": "No longer there: {v0}",
    "No se pudo comprobar: {v0}": "Could not be checked: {v0}",
    "Estas figuran como entregadas pero el equipo ya "
    "no las tiene:":
        "These are listed as delivered but the player no longer has them:",
    "… y {v0} más.": "… and {v0} more.",
    "Para volver a entregarlas hace falta su .xml: si "
    "ya no está en la carpeta de entrada, hay que "
    "buscarlo en el correo.":
        "To deliver them again their .xml is needed: if it is no longer in the "
        "input folder, it has to be looked up in the mail.",
})

# Bloque: «Comprobar entregas» (leer de los equipos qué KDM tienen de verdad).

TRANSLATIONS.update({
    "✓ Comprobar": "✓ Verify",
    "Pregunta a los equipos qué KDM tienen de verdad, sin enviar "
    "nada, y avisa de las que figuran como entregadas pero ya no "
    "están (borradas a mano, equipo restaurado, IMB cambiada)":
        "Asks the players which KDMs they really have, sending nothing, and "
        "reports the ones listed as delivered that are no longer there "
        "(deleted by hand, player restored, IMB replaced)",
    "Comprobar entregas": "Verify deliveries",
    "Todavía no hay ninguna KDM entregada.":
        "No KDM has been delivered yet.",
    "Se preguntará a los equipos qué KDM tienen de verdad "
    "({v0} entregadas). No se envía nada.\n\n"
    "Tarda unos segundos por sala. ¿Continuar?":
        "The players will be asked which KDMs they really have "
        "({v0} delivered). Nothing is sent.\n\n"
        "It takes a few seconds per screen. Continue?",
    "Nada que comprobar": "Nothing to verify",
    "Comprobando {v0}/{v1}…": "Checking {v0}/{v1}…",
    "Comprobación terminada": "Verification finished",
    "En el equipo: {v0}": "On the player: {v0}",
    "Ya no están: {v0}": "No longer there: {v0}",
    "No se pudo comprobar: {v0}": "Could not be checked: {v0}",
    "Estas figuran como entregadas pero el equipo ya "
    "no las tiene:":
        "These are listed as delivered but the player no longer has them:",
    "… y {v0} más.": "… and {v0} more.",
    "Para volver a entregarlas hace falta su .xml: si "
    "ya no está en la carpeta de entrada, hay que "
    "buscarlo en el correo.":
        "To deliver them again their .xml is needed: if it is no longer in the "
        "input folder, it has to be looked up in the mail.",
})
