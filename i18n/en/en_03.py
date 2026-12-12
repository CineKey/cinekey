# CineKey - KDM manager for cinemas.
# Traducciones EN (idioma fuente: español). Clave = cadena en español.

TRANSLATIONS = {
    "Pidiendo el certificado actualizado…": "Requesting the updated certificate…",
    "Comprobando…": "Checking…",
    "Comprobación del certificado": "Certificate check",
    "No se pudo volver a pedir el certificado; compruebe la serie, la IP o su "
    "conexión.":
        "Could not request the certificate again; check the serial, the IP or "
        "your connection.",
    "Seleccionar certificado de la sala": "Select the screen certificate",
    "Certificados (*.pem *.crt *.cer *.der *.zip);;Todos (*.*)":
        "Certificates (*.pem *.crt *.cer *.der *.zip);;All (*.*)",
    "Certificado no válido": "Invalid certificate",
    "Certificado cargado": "Certificate loaded",
    "CN extraído:\n\n{v0}": "Extracted CN:\n\n{v0}",
    "Servidor FTP intermedio (de aquí descarga el GDC)":
        "Staging FTP server (the GDC downloads from here)",
    "  ·  Para {v0} lo recomendado es «{v1}».":
        "  ·  For {v0} the recommended one is «{v1}».",
    "Escriba primero la IP de la sala: es lo que hace falta para comprobar qué "
    "métodos puede usar.":
        "Enter the screen IP first: that is what the check needs to see which "
        "methods you can use.",
    "Comprobado en {v0} (sin enviar nada):": "Checked on {v0} (nothing sent):",
    "Recomendado: «{v0}».": "Recommended: «{v0}».",
    "En el formulario he puesto «{v0}», que es lo que "
    "responde el equipo (antes tenías otro).":
        "I have set the form to «{v0}», which is what the "
        "player answers (you had another one before).",
    "{v0} ya estaban en el equipo": "{v0} were already on the player",
    "Reintentos por revisión": "Retries per check",
    "Cuántas entregas fallidas se reintentan en cada revisión. Con muchas de "
    "golpe, un número alto las recupera de una vez; si el cine va justo de "
    "red, bájelo.":
        "How many failed deliveries are retried on each check. With many at "
        "once, a high number recovers them in one go; if the cinema is short "
        "of network, lower it.",
    "Lo he dejado seleccionado en el formulario.":
        "I have left it selected in the form.",
    "Qué método le sirve a esta sala": "Which method works for this screen",
    "No se pudo comprobar": "The check failed",
    "Falta el servidor": "The server is missing",
    "Escriba primero el servidor FTP.": "Enter the FTP server first.",
    "Conectando…": "Connecting…",
    "Conectando a {v0}:{v1}…": "Connecting to {v0}:{v1}…",
    "Conexión FTP correcta": "FTP connection OK",
    "No se pudo conectar por FTP": "Could not connect over FTP",
    "{v0}:{v1}\n\n{v2}\n\nCompruebe la IP, el puerto (21 o 990), el usuario, la "
    "contraseña y que el PC esté en la misma red de gestión.":
        "{v0}:{v1}\n\n{v2}\n\nCheck the IP, the port (21 or 990), the user, the "
        "password and that the PC is on the same management network.",
    "Falta la sala": "The screen is missing",
    "Escriba el número (o el nombre) de la sala.":
        "Enter the number (or the name) of the screen.",
    "La entrega directa necesita la IP del equipo de sala.":
        "Direct delivery needs the auditorium equipment IP.",
    "Falta el servidor FTP": "The FTP server is missing",
    "Indique el servidor FTP.": "Set the FTP server.",
    "Sala {0}": "Screen {0}",
    "no disponible": "unavailable",
    "error: {v0}": "error: {v0}",
    "sin respuesta": "no reply",
    "OK ({v0} ms)": "OK ({v0} ms)",
    "Importar lista de salas": "Import screen list",
    "Pega una línea por sala, en cualquiera de estos formatos:\n"
    "   •  CAT745-00000000    2        (serial, luego sala)\n"
    "   •  2  CAT745-00000000          (sala, luego serial)\n"
    "   •  CAT745-00000000<TAB>2\n"
    "También sirve «B00000 → 1» o CSV con coma. Las líneas que no se\n"
    "entiendan se ignoran. Las salas creadas quedan con nombre\n"
    "«Sala N» y el método de entrega en «Ignorar» (se ajusta después).":
        "Paste one line per screen, in any of these formats:\n"
        "   •  CAT745-00000000    2        (serial, then screen)\n"
        "   •  2  CAT745-00000000          (screen, then serial)\n"
        "   •  CAT745-00000000<TAB>2\n"
        "«B00000 → 1» also works, or comma CSV. Lines that are not\n"
        "understood are ignored. Created screens are named\n"
        "«Screen N» with the delivery method set to «Ignore» (adjust later).",
    "B00000\t1\nCAT745-00000000\t2\nCAT745-00000001\t4\n…":
        "B00000\t1\nCAT745-00000000\t2\nCAT745-00000001\t4\n…",
    "Marcar estas salas como «pendientes de certificado»":
        "Mark these screens as «certificate pending»",
    "Crear salas": "Create screens",
    "Crear": "Create",
    "IP": "IP",
    "Software": "Software",
    "Puertos": "Ports",
    "Detalle": "Details",
    "Descubrir equipos en la red de sala": "Discover equipment on the auditorium network",
    "Rango de red:": "Network range:",
    "192.168.1.1,192.168.1.254   ·   192.168.1.0/24   ·   192.168.1.5-40":
        "192.168.1.1,192.168.1.254   ·   192.168.1.0/24   ·   192.168.1.5-40",
    "Formatos admitidos:\n"
    "  192.168.1.1,192.168.1.254   (inicio, fin)\n"
    "  192.168.1.1-254             (guion)\n"
    "  192.168.1.0/24              (CIDR)\n"
    "  192.168.1.5, 192.168.1.9    (lista de IPs)":
        "Supported formats:\n"
        "  192.168.1.1,192.168.1.254   (start, end)\n"
        "  192.168.1.1-254             (dash)\n"
        "  192.168.1.0/24              (CIDR)\n"
        "  192.168.1.5, 192.168.1.9    (IP list)",
    "Comunidad SNMP:": "SNMP community:",
    "Comunidad SNMPv2c (por defecto «public» en la mayoría de reproductores de "
    "sala). Solo lectura.":
        "SNMPv2c community («public» by default on most auditorium players). "
        "Read-only.",
    "🔍 Escanear": "🔍 Scan",
    "Escribe el rango de tu red de sala y pulsa «Escanear».":
        "Type the range of your auditorium network and press «Scan».",
    "Solo los equipos que sirven para KDM (reproductores de sala)":
        "Only equipment that serves for KDMs (auditorium players)",
    "Oculta lo que no es de sala: PCs, impresoras, enrutadores… Desmárcalo para "
    "ver todo lo que haya en la red.":
        "Hides what is not auditorium gear: PCs, printers, routers… Untick it "
        "to see everything on the network.",
    "Crear las salas de los equipos marcados (con su IP y modelo)":
        "Create screens for the ticked equipment (with its IP and model)",
    "Solo se crean salas nuevas: las que ya existan por IP o número de serie se "
    "omiten. El número de sala se puede cambiar en la columna «Sala» antes de "
    "crear.":
        "Only new screens are created: ones that already exist by IP or serial "
        "are skipped. The screen number can be changed in the «Screen» column "
        "before creating.",
    "Falta el rango": "The range is missing",
    "Indica el rango de la red de sala, p. ej.\n192.168.1.1,192.168.1.254":
        "Set the auditorium network range, e.g.\n192.168.1.1,192.168.1.254",
    "Preparando el escaneo…": "Preparing the scan…",
    "{v0} direcciones · {v1} responden · {v2} sirven para KDM · {v3} otros":
        "{v0} addresses · {v1} respond · {v2} serve for KDMs · {v3} other",
    "Solo equipos de sala ({v0} de {v1})":
        "Only auditorium equipment ({v0} of {v1})",
    "Cada sala necesita su certificado X.509: es con lo que se identifica el "
    "KDM que le corresponde (campo CN).":
        "Every screen needs its X.509 certificate: that is what identifies the "
        "KDM meant for it (CN field).",
    "⇩ Importar lista": "⇩ Import list",
    "Pegar una lista «serial → sala» (como la del TMS) para crear todas las "
    "salas de una vez":
        "Paste a «serial → screen» list (like the TMS one) to create all "
        "screens at once",
    "🔎 Descubrir red": "🔎 Discover network",
    "Escanea el rango de la red de sala, identifica los equipos (SNMP / web / "
    "puertos) y crea las salas con su IP y modelo":
        "Scans the auditorium network range, identifies the equipment "
        "(SNMP / web / ports) and creates the screens with their IP and model",
    "Editar": "Edit",
    "Eliminar": "Delete",
    "⇩ Cert. Dolby": "⇩ Dolby cert.",
    "Descarga el certificado de la sala desde dolbycustomer.com usando su "
    "número de serie (portal público de Dolby)":
        "Downloads the screen certificate from dolbycustomer.com using its "
        "serial number (Dolby's public portal)",
    "📶 Probar IP": "📶 Test IP",
    "Comprueba la comunicación con la IP de gestión y la de contenido (ping)":
        "Checks communication with the management and content IPs (ping)",
    "{v0} / {v1}": "{v0} / {v1}",
    "Sí": "Yes",
    "No": "No",
    "⚠ {v0} sala(s) sin certificado": "⚠ {v0} screen(s) without a certificate",
    "{v0} sala(s) configurada(s)": "{v0} screen(s) configured",
    "Duplicar sala": "Duplicate screen",
    "Copia la sala (mismo equipo, mismos ajustes) dejando vacíos el IP, el "
    "número de serie y el certificado":
        "Copies the screen (same equipment, same settings) leaving the IP, the "
        "serial number and the certificate empty",
    "Sala duplicada de «{v0}»: «{v1}»": "Screen duplicated from «{v0}»: «{v1}»",
    "Sin IP": "No IP",
    "Esta sala no tiene IP de gestión ni de contenido configuradas.":
        "This screen has no management or content IP configured.",
    "Haciendo ping…": "Pinging…",
    "Haciendo ping a {v0} (red de {v1})…": "Pinging {v0} ({v1} network)…",
    "{v0}: {v1} → {v2}": "{v0}: {v1} → {v2}",
    "Prueba de IP: {v0}": "IP test: {v0}",
    "Prueba de comunicación IP": "IP communication test",
    "Esta sala no tiene número de serie. Edítala y pon el SN del media block "
    "(p. ej. CAT745-00000000) para poder pedirle el certificado a Dolby.":
        "This screen has no serial number. Edit it and set the media block SN "
        "(e.g. CAT745-00000000) so the certificate can be requested from Dolby.",
    "Pidiendo el certificado de {v0} a Dolby…":
        "Requesting the certificate of {v0} from Dolby…",
    "Consultando dolbycustomer.com con la serie {v0}…":
        "Contacting dolbycustomer.com with serial {v0}…",
}
