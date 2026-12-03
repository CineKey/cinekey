# CineKey - KDM manager for cinemas.
# Traducciones EN (idioma fuente: español). Clave = cadena en español.

TRANSLATIONS = {
    "Descargado «{v0}» · leyendo certificado…":
        "Downloaded «{v0}» · reading certificate…",
    "Certificado de Dolby descargado para {v0} → CN «{v1}» ({v2})":
        "Dolby certificate downloaded for {v0} → CN «{v1}» ({v2})",
    "Certificado {v0} · CN {v1}": "Certificate {v0} · CN {v1}",
    " · {v0} KDM casados": " · {v0} matched KDMs",
    "Certificado descargado: CN {v0}{v1}": "Certificate downloaded: CN {v0}{v1}",
    "Descarga de certificado Dolby ({v0}): {v1}":
        "Dolby certificate download ({v0}): {v1}",
    "No se pudo descargar el certificado": "Could not download the certificate",
    "Serie: {v0}\n\n{v1}\n\n"
    "Si continúa, descárgalo a mano en\n"
    "dolbycustomer.com/cinema/Certificates y cárgalo con «Cargar fichero».":
        "Serial: {v0}\n\n{v1}\n\n"
        "If you continue, download it by hand at\n"
        "dolbycustomer.com/cinema/Certificates and load it with «Load file».",
    "Importación de salas: {v0} creada(s)": "Screen import: {v0} created",
    "{v0} sala(s) creada(s)": "{v0} screen(s) created",
    "{v0} ya existían": "{v0} already existed",
    "{v0} línea(s) no entendida(s)": "{v0} line(s) not understood",
    "Importar lista": "Import list",
    "Se crearán {v0} sala(s) con la IP y el modelo detectados.\n\n"
    "El método de entrega queda en «Ignorar» hasta que ajustes la forma de "
    "entregar los KDM a cada sala.":
        "{v0} screen(s) will be created with the detected IP and model.\n\n"
        "The delivery method stays set to «Ignore» until you adjust how KDMs "
        "are delivered to each screen.",
    "Descubrimiento de red: {v0} sala(s) creadas (rango {v1})":
        "Network discovery: {v0} screen(s) created (range {v1})",
    "Descubrir equipos": "Discover equipment",
    "No se creó ninguna sala nueva.": "No new screen was created.",
    "Configurando {v0} ({v1}/{v2})…": "Configuring {v0} ({v1}/{v2})…",
    "{v0} sala(s) creada(s) desde el escaneo de red.":
        "{v0} screen(s) created from the network scan.",
    "✅ {v0} con certificado descargado.": "✅ {v0} with certificate downloaded.",
    "🟨 {v0} con CN propuesto (los KDM ya casan).":
        "🟨 {v0} with a proposed CN (the KDMs already match).",
    "⚠ {v0} sin CN: revisa su número de serie.":
        "⚠ {v0} without CN: check their serial number.",
    "Detalle:": "Details:",
    "  {v0} {v1}: {v2}": "  {v0} {v1}: {v2}",
    "sin datos": "no data",
    "{v0} con certificado": "{v0} with certificate",
    "{v0} con CN propuesto": "{v0} with proposed CN",
    "{v0} sin CN": "{v0} without CN",
    "sin certificados": "no certificates",
    "Autoconfiguración: {v0} ({v1} sala(s) creadas)":
        "Auto-configuration: {v0} ({v1} screen(s) created)",
    "Autoconfiguración": "Auto-configuration",
    "Se crearon las salas, pero la obtención de certificados falló:\n\n{v0}\n\n"
    "Puedes pedirlos después desde la ficha de cada sala («Descargar del "
    "fabricante»).":
        "The screens were created, but getting the certificates failed:\n\n{v0}\n\n"
        "You can request them later from each screen's record "
        "(«Download from vendor»).",
    "Sala modificada: {v0}": "Screen updated: {v0}",
    "¿Eliminar esta sala? Los KDM asociados quedarán sin sala asignada.":
        "Delete this screen? Its KDMs will be left without a screen.",
    "Sala eliminada": "Screen deleted",
    "Idioma": "Language",
    "Auto (idioma del sistema)": "Auto (system language)",
    "Español": "Spanish",
    "English": "English",
    "El idioma de la interfaz. «Auto» usa el del sistema operativo.":
        "The interface language. «Auto» uses the operating system's.",
    "Idioma de la aplicación": "Application language",
    "Revisión del correo": "Mailbox check",
    " días": " days",
    "El servidor solo devuelve los correos de este periodo: es el filtro que "
    "hace que la revisión sea rápida.":
        "The server only returns mail from this period: that filter is what "
        "makes the check fast.",
    "Buscar KDM al arrancar la aplicación": "Fetch KDMs when the application starts",
    "Entregar automáticamente los KDM casados (FTP / SOAP Dolby)":
        "Deliver matched KDMs automatically (FTP / Dolby SOAP)",
    "Tras cada revisión se entregan solos los KDM que ya están casados con su "
    "sala. Si está apagado, se entregan con «⚡ Entregar pendientes».":
        "After each check, KDMs already matched to their screen are delivered "
        "by themselves. If it is off, deliver them with «⚡ Deliver pending».",
    "Cada": "Every",
    "Buscar correos de los últimos": "Fetch mail from the last",
    "Tope máximo de correos por revisión": "Maximum number of mails per check",
    "Avisos por correo (SMTP)": "Email alerts (SMTP)",
    "smtp.ejemplo.com": "smtp.example.com",
    "Usar TLS explícito (STARTTLS)": "Use explicit TLS (STARTTLS)",
    "kdm@miCine.com (por defecto = usuario)": "kdm@myCinema.com (default = user)",
    "Avisar cuando un KDM se entregue correctamente":
        "Alert when a KDM is delivered successfully",
    "Avisar cuando falle una entrega": "Alert when a delivery fails",
    "Servidor SMTP": "SMTP server",
    "Remitente": "Sender",
    "Aviso diario de caducidad": "Daily expiry alert",
    "Enviar un correo cada mañana con los KDM que van a caducar":
        "Send an email each morning with the KDMs about to expire",
    "09:01": "09:01",
    "Con cuánta antelación avisa de la caducidad (Cinema Catcher usa 2 días).":
        "How far ahead the expiry warning goes (Cinema Catcher uses 2 days).",
    "vacio@ejemplo.com, otro@ejemplo.com  (vacío = remitente)":
        "empty@example.com, other@example.com  (empty = sender)",
    "Hora del aviso": "Alert time",
    "Avisar con": "Alert with",
    "Destinatarios": "Recipients",
    "Funciona con el SMTP de arriba. Si la aplicación está cerrada a esa hora, "
    "el aviso se manda al abrirla (una vez al día).":
        "Uses the SMTP above. If the application is closed at that time, the "
        "alert is sent when you open it (once a day).",
    "Probar envío": "Test send",
    "Guardar ajustes": "Save settings",
    "Retención de datos": "Data retention",
    "Los KDM se eliminan solos en cuanto llega su fecha de fin: fila, entregas "
    "y XML guardado, igual que en el servidor.":
        "KDMs are removed by themselves as soon as their end date arrives: "
        "row, deliveries and stored XML, just like on the server.",
    "Conservar el registro de actividad durante": "Keep the activity log for",
    "La purga se ejecuta automáticamente en cada revisión: borra los avisos del "
    "registro más antiguos que este plazo.":
        "The purge runs automatically on every check: it deletes log entries "
        "older than this period.",
    "Acerca de": "About",
    "<b>CineKey</b> — Gestor de KDM para cines · v0.3<br>Software libre "
    "publicado bajo licencia <b>GPL-3.0</b>: puedes usarlo, copiarlo y "
    "modificarlo; cualquier versión derivada debe seguir siendo GPL-3.0. No se "
    "permite distribuirlo cerrado ni en versión comercial propietaria.<br>Sin "
    "límite de salas, sin servidores ni nube: los datos viven en "
    "<code>data/</code> de esta carpeta.":
        "<b>CineKey</b> — KDM manager for cinemas · v0.3<br>Free software "
        "released under the <b>GPL-3.0</b> licence: you can use, copy and "
        "modify it; any derived version must stay GPL-3.0. Closed or "
        "proprietary commercial distribution is not allowed.<br>No screen "
        "limit, no servers and no cloud: the data lives in this folder's "
        "<code>data/</code>.",
    "Ver licencia completa (LICENSE)": "View full licence (LICENSE)",
    "Ajustes guardados": "Settings saved",
    "Cambiar idioma": "Change language",
    "Para aplicar el idioma, CineKey se tiene que reiniciar.\n\n¿Reiniciar "
    "ahora?":
        "To apply the language, CineKey must restart.\n\nRestart now?",
    "No se encontró el fichero LICENSE junto a la aplicación.":
        "The LICENSE file was not found next to the application.",
    "CineKey — Licencia GPL-3.0": "CineKey — GPL-3.0 licence",
    "No se pudo leer LICENSE: {v0}": "Could not read LICENSE: {v0}",
    "Escriba primero el servidor SMTP.": "Enter the SMTP server first.",
    "Enviando correo de prueba…": "Sending test email…",
    "CineKey - prueba de envío": "CineKey - test email",
    "Si recibes este correo, las notificaciones de KDM funcionan correctamente.":
        "If you receive this email, KDM notifications are working.",
    "Correo de prueba enviado correctamente.":
        "Test email sent successfully.",
    "Prueba SMTP correcta": "SMTP test OK",
    "Error: {v0}": "Error: {v0}",
    "Prueba SMTP fallida: {v0}": "SMTP test failed: {v0}",
    "Nombre": "Name",
    "Origen": "Origin",
}
