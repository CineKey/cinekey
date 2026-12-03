# CineKey - KDM manager for cinemas.
# Traducciones EN (idioma fuente: español). Clave = cadena en español.

TRANSLATIONS = {
    "Vaciar": "Clear",
    "¿Borrar todos los eventos del registro?": "Delete every event in the log?",
    "Fabricante": "Vendor",
    "Tipo": "Type",
    "IP gestión / contenido": "Management / content IP",
    "Serie": "Serial",
    "Entrega": "Delivery",
    "Contacto": "Contact",
    "Activa": "Enabled",
    "Directo al equipo": "Direct to equipment",
    "Directo al equipo GDC": "Direct to GDC equipment",
    "Directo al equipo Dolby": "Direct to Dolby equipment",
    "Envía el KDM al reproductor Dolby por su propio protocolo (SOAP), sin "
    "intermediarios, y luego vuelve a leer el equipo para confirmar que lo "
    "aceptó. El equipo tiene que estar en la misma red que este PC y "
    "encendido y sin función en marcha (en proyección o en standby no "
    "recibe la KDM).":
        "Sends the KDM to the Dolby player over its own protocol (SOAP), with "
        "no middlemen, then reads the equipment back to confirm it accepted "
        "it. The equipment must be on the same network as this PC, switched "
        "on and not showing a film (it does not receive the KDM while "
        "projecting or in standby).",
    "Envía el KDM al reproductor GDC: lo sube a un servidor FTP intermedio y "
    "le dice al equipo que lo ingiera; después comprueba que está dentro. "
    "Necesita la IP del equipo y ese servidor FTP.":
        "Sends the KDM to the GDC player: uploads it to a staging FTP server "
        "and tells the equipment to ingest it; then checks it is inside. Needs "
        "the equipment IP and that FTP server.",
    "FTP / TMS": "FTP / TMS",
    "Envía el KDM al reproductor por su propio protocolo, sin "
    "intermediarios, y luego vuelve a leer el equipo para confirmar que lo "
    "aceptó. Hoy solo para Dolby/Doremi: el equipo tiene que estar en la "
    "misma red que este PC y encendido y sin función en marcha (en "
    "proyección o en standby no recibe la KDM).":
        "Sends the KDM to the player over its own protocol, with no middlemen, "
        "then reads the equipment back to confirm it accepted it. Currently "
        "only for Dolby/Doremi: the equipment must be on the same network as "
        "this PC, switched on and not showing a film (it does not receive "
        "the KDM while projecting or in standby).",
    "Sube el KDM a un servidor FTP intermedio y le dice al GDC que lo ingiera; "
    "después comprueba que está dentro del equipo. Necesita la IP del equipo y "
    "ese servidor FTP.":
        "Uploads the KDM to a staging FTP server and tells the GDC to ingest "
        "it; then checks it is inside the equipment. Needs the equipment IP "
        "and that FTP server.",
    "Copia el fichero a una carpeta FTP o a un TMS. El sistema del cine lo "
    "recoge y lo reparte él solo; CineKey no puede confirmar si llegó.":
        "Copies the file to an FTP folder or a TMS. The cinema system picks it "
        "up and distributes it by itself; CineKey cannot confirm it arrived.",
    "No entrega nada: CineKey guarda el KDM, lo casa con su sala y te avisa, y "
    "tú lo mueves a mano. Sirve mientras no tengas la entrega montada.":
        "Delivers nothing: CineKey stores the KDM, matches it with its screen "
        "and notifies you, and you move it by hand. Useful until you have "
        "delivery set up.",
    "Sala / reproductor": "Screen / player",
    "nº o nombre · p. ej. 3 o Sala 3": "number or name · e.g. 3 or Screen 3",
    "Con poner el número basta: si escribe «3», el nombre «Sala 3» se completa "
    "solo. Ese número es el que usa el equipo de sala.":
        "The number alone is enough: type «3» and the name «Screen 3» completes "
        "itself. That number is the one the auditorium equipment uses.",
    "cat745, DSS220, IMS3000, SR-1000…": "cat745, DSS220, IMS3000, SR-1000…",
    "Tipo de reproductor («sms_type»): es el token que forma el CN, por ejemplo "
    "CAT745, DSS220, IMS3000, SR-1000":
        "Player type («sms_type»): the token that builds the CN, for example "
        "CAT745, DSS220, IMS3000, SR-1000",
    "Red de control · p. ej. 192.168.1.21": "Control network · e.g. 192.168.1.21",
    "IP de gestión: la que este PC usa para hablar con el equipo. Si el PC de "
    "cabina abre la web del servidor, CineKey va por la misma red que ese PC.":
        "Management IP: the one this PC uses to talk to the equipment. If the "
        "booth PC opens the server web page, CineKey goes over the same "
        "network as that PC.",
    "Red de contenido · p. ej. 192.168.2.21": "Content network · e.g. 192.168.2.21",
    "Avisar por correo al entregar": "Send an email on delivery",
    " min": " min",
    "Sala activa": "Screen enabled",
    "Sala *": "Screen *",
    "Con poner el número basta (p. ej. 3): el nombre «Sala 3» se completa solo.":
        "The number alone is enough (e.g. 3): the name «Screen 3» completes itself.",
    "Marca": "Vendor",
    "Tipo de reproductor": "Player type",
    "IP de gestión (control)": "Management IP (control)",
    "IP de contenido (datos)": "Content IP (data)",
    "La IP de gestión tiene que verse desde este PC: es la misma red que usa el "
    "PC de cabina que abre la web del servidor (p. ej. 192.168.1.x con máscara "
    "255.255.255.0).":
        "The management IP must be reachable from this PC: it is the same "
        "network the booth PC uses to open the server web page (e.g. "
        "192.168.1.x with mask 255.255.255.0).",
    "Nº de serie": "Serial number",
    "Método de entrega": "Delivery method",
    "¿Qué método me sirve?": "Which method works for me?",
    "Comprueba en la sala, sin enviar nada, qué puede hablar con el equipo "
    "(protocolo GDC, SOAP Dolby y el FTP de la ficha) y deja seleccionado el "
    "método que funcione.":
        "Checks on the screen, without sending anything, what can talk to the "
        "equipment (GDC protocol, Dolby SOAP and the FTP from the record) and "
        "selects the method that works.",
    "Correo del contacto": "Contact email",
    "Aviso si falla tras": "Alert if it fails after",
    "Aviso CAT745: este equipo no recibe la KDM con el proyector en "
    "proyección ni en standby. Enciéndalo y déjelo sin función: la "
    "KDM se activa sola en su fecha.":
        "CAT745 notice: this equipment does not receive the KDM while the "
        "projector is showing a film or in standby. Switch it on and leave it "
        "idle: the KDM activates on its own date.",
    "Certificado X.509 de la sala": "Screen X.509 certificate",
    "Cargar fichero (.pem/.crt/.cer/.der)…": "Load file (.pem/.crt/.cer/.der)…",
    "Descargar del fabricante": "Download from vendor",
    "Pide el certificado al portal del fabricante usando el número de serie de "
    "la media block (hoy: Dolby/Doremi, sin usuario ni contraseña). Si solo "
    "tiene el CN del KDM, se deduce la serie solo.":
        "Requests the certificate from the vendor portal using the media block "
        "serial number (currently: Dolby/Doremi, no user or password). If you "
        "only have the KDM's CN, the serial is derived automatically.",
    "Obtener del equipo": "Read from equipment",
    "Lee el certificado del reproductor por la red: GDC por su protocolo de "
    "comandos (TCP 49153) y Dolby/Doremi por SOAP (puerto 8080). Necesita la "
    "IP de la sala y estar en su red.":
        "Reads the player certificate over the network: GDC via its command "
        "protocol (TCP 49153) and Dolby/Doremi via SOAP (port 8080). Needs the "
        "screen IP and to be on its network.",
    "Comprobar": "Check",
    "Vuelve a pedir el certificado y lo compara con el guardado: avisa si el CN "
    "ha cambiado (equipo renovado) o si sigue igual.":
        "Requests the certificate again and compares it with the stored one: "
        "warns if the CN changed (equipment replaced) or if it is the same.",
    "Quitar": "Remove",
    "CN (Common Name):": "CN (Common Name):",
    "Se rellena al cargar el certificado": "Fills in when you load the certificate",
    "Vista previa del certificado. El CN es la identidad con la que el "
    "distribuidor dirige el KDM a esta sala.":
        "Certificate preview. The CN is the identity the distributor uses to "
        "address the KDM to this screen.",
    "Destino FTP (TMS / servidor)": "FTP destination (TMS / server)",
    "Sin cambios": "Unchanged",
    "/kdm o /ingest": "/kdm or /ingest",
    "Servidor": "Server",
    "Puerto": "Port",
    "Usuario": "User",
    "Contraseña": "Password",
    "Ruta": "Path",
    "Probar conexión FTP": "Test FTP connection",
    "Abre el servidor, entra con el usuario indicado y lista la ruta.\n"
    "No sube ningún fichero.":
        "Opens the server, logs in with the given user and lists the path.\n"
        "It does not upload any file.",
    "El servidor GDC (SR-1000) no recibe la KDM: la descarga. "
    "Arriba indique un servidor FTP que la sala pueda leer (por ejemplo la LMS "
    "de la sala): CineKey sube la KDM ahí, le pide al equipo que la baje y "
    "después comprueba en el equipo que quedó cargada.":
        "The GDC server (SR-1000) does not receive the KDM: it "
        "downloads it. Above, set an FTP server the screen can read (for "
        "example the screen's LMS): CineKey uploads the KDM there, asks the "
        "equipment to fetch it and then checks on the equipment that it was "
        "loaded.",
    "Espere": "Please wait",
    "Todavía se está leyendo el certificado del equipo. Espere a que termine.":
        "The equipment certificate is still being read. Wait for it to finish.",
    "Sin resultado.": "No result.",
    "Copiar diagnóstico": "Copy diagnostics",
    "Diagnóstico copiado al portapapeles.\n\n"
    "Pégalo donde te pidan ayuda: con ese texto añadimos este equipo a CineKey.":
        "Diagnostics copied to the clipboard.\n\n"
        "Paste it wherever someone asks for help: with that text we add this "
        "equipment to CineKey.",
    "sin detalle": "no details",
    "la sala": "the screen",
    "No se pudo leer el certificado de {v0}: {v1}":
        "Could not read the certificate of {v0}: {v1}",
    "Fuente:  {v0}": "Source:  {v0}",
    "Detalle: {v0}": "Details: {v0}",
    "CN extraído:": "Extracted CN:",
    "CN propuesto a partir del número de serie (aún no se ha descargado ningún "
    "certificado).":
        "CN proposed from the serial number (no certificate downloaded yet).",
    "Sirve para casar los KDM de inmediato; cuando pueda, descargue el "
    "certificado para confirmarlo.":
        "It matches KDMs right away; when you can, download the certificate to "
        "confirm it.",
    "Avisos:": "Warnings:",
    "Falta el número de serie": "The serial number is missing",
    "Escriba el SN de la media block (p. ej. H0000000) para pedir el "
    "certificado al fabricante.\n\n"
    "Si tiene el CN de un KDM de esta sala, también sirve: se deduce la serie "
    "sola.":
        "Type the media block SN (e.g. H0000000) to request the certificate "
        "from the vendor.\n\n"
        "If you have the CN of a KDM for this screen, that works too: the "
        "serial is derived automatically.",
    "Pidiendo el certificado al portal del fabricante…":
        "Requesting the certificate from the vendor portal…",
    "Descargando…": "Downloading…",
    "Certificado del fabricante": "Vendor certificate",
    "Compruebe su conexión a internet. Si el fabricante no tiene certificados "
    "para esa serie, cargue el fichero a mano.":
        "Check your internet connection. If the vendor has no certificates for "
        "that serial, load the file manually.",
    "Falta la IP": "The IP is missing",
    "Escriba primero la IP de la sala (p. ej. 192.168.1.11). Si el puerto no "
    "es el habitual, puede escribirla como ip:puerto.":
        "Enter the screen IP first (e.g. 192.168.1.11). If the port is not the "
        "usual one, you can write it as ip:port.",
    "Consultando el equipo en {v0}:{v1}…": "Contacting the equipment at {v0}:{v1}…",
    "Consultando el equipo…": "Contacting the equipment…",
    "Certificado leído del equipo": "Certificate read from the equipment",
    "IP: {v0}:{v1}\n\n"
    "Compruebe la IP, que la sala esté encendida y que esté en la misma red. "
    "También puede descargarlo del fabricante o cargar el fichero.":
        "IP: {v0}:{v1}\n\n"
        "Check the IP, that the screen is on and that it is on the same "
        "network. You can also download it from the vendor or load the file.",
    "Nada que comprobar": "Nothing to check",
    "Informar de un equipo que no funciona…":
        "Report equipment that does not work…",
    "Recoge solo lo técnico de esta sala (modelo, serie, puertos "
    "abiertos y qué contesta cada protocolo) en un .zip, para "
    "poder añadir o corregir su marca.\n"
    "No incluye correos, contraseñas ni certificados completos.":
        "Collects only the technical side of this screen (model, serial, open "
        "ports and what each protocol answers) into a .zip, so its brand can "
        "be added or fixed.\n"
        "It does not include email, passwords or full certificates.",
    "Informe de diagnóstico": "Diagnostic report",
    "Escriba primero la IP del equipo.": "Enter the equipment IP first.",
    "Sala sin nombre": "Screen without a name",
    "¿Dónde guardo el informe?": "Where do I save the report?",
    "Recogiendo información…": "Collecting information…",
    "Informe guardado en:\n{0}\n\n"
    "Ábralo y revíselo: dentro hay un LEEME que explica qué "
    "lleva y qué no. Si le parece bien, envíelo a quien le "
    "pasó CineKey.":
        "Report saved to:\n{0}\n\n"
        "Open it and review it: inside there is a README explaining what it "
        "carries and what it does not. If it looks right to you, send it to "
        "whoever gave you CineKey.",
    "No se pudo generar el informe: {0}":
        "The report could not be generated: {0}",
    "Esta sala todavía no tiene certificado guardado. Use «Descargar del "
    "fabricante» para obtenerlo.":
        "This screen has no stored certificate yet. Use «Download from vendor» "
        "to get it.",
    # -- página de KDMs: casillas de marcar y apertura en bloque -----------
    "Marcar todo": "Check all",
    "Marca todas las KDM de la lista (con los filtros aplicados)":
        "Checks every KDM in the list (with the current filters)",
    "Desmarcar": "Uncheck all",
    "Desmarca todas las KDM": "Unchecks every KDM",
    "Marcar esta KDM para entregarla o abrirla junto con las demás":
        "Check this KDM to deliver it or open it together with the others",
    "{v0} KDM marcadas · «Entregar ahora» las entrega todas, «Abrir XML» "
    "las abre todas":
        "{v0} KDM checked · «Deliver now» delivers them all, «Open XML» opens "
        "them all",
    "Marca las KDM con la casilla para entregarlas o abrirlas en bloque":
        "Check KDMs with the box to deliver or open them in one go",
    "No se encuentra ninguno de los {v0} XML marcados.":
        "None of the {v0} checked XML files could be found.",
    "Se abrió la carpeta con {v0} XML marcados.":
        "The folder with the {v0} checked XML files was opened.",
    "\n\nEstán repartidos en {v0} carpetas (una por día de recepción).":
        "\n\nThey are spread over {v0} folders (one per day they were "
        "received).",
    "\n\n{v0} no se encontraron (¿se copió la carpeta «data» a otro equipo?).":
        "\n\n{v0} could not be found (was the «data» folder copied to "
        "another computer?).",
}
