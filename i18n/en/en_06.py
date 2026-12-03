# CineKey - KDM manager for cinemas.
# Traducciones EN (idioma fuente: español). Clave = cadena en español.
# Bloque: OAuth2 (correo de Google y Microsoft) y su guía paso a paso.

TRANSLATIONS = {
    "OAuth2 (Google / Microsoft)": "OAuth2 (Google / Microsoft)",
    "Google (Gmail)": "Google (Gmail)",
    "Microsoft (Outlook / Microsoft 365)": "Microsoft (Outlook / Microsoft 365)",
    "▶ Conectar…": "▶ Connect…",
    "Guía paso a paso…": "Step-by-step guide…",
    "Acceso": "Sign-in",
    "Servicio": "Service",
    "Client ID": "Client ID",
    "Sin conectar por OAuth2 todavía.": "Not connected with OAuth2 yet.",
    "Conectado como {v0}. El token se renueva solo.":
        "Connected as {v0}. The token renews itself.",
    "Conectado. El token se renueva solo.":
        "Connected. The token renews itself.",
    "Falta el Client ID": "The Client ID is missing",
    "Pegue el Client ID que le dio Google o Microsoft. Si aún no lo tiene, "
    "abra la guía paso a paso.":
        "Paste the Client ID Google or Microsoft gave you. If you do not "
        "have one yet, open the step-by-step guide.",
    "Autorizando en el navegador…": "Authorising in the browser…",
    "No se pudo conectar": "Could not connect",
    "Falta la conexión OAuth2": "The OAuth2 connection is missing",
    "Pulse «▶ Conectar…» para autorizar el acceso al buzón.":
        "Press «▶ Connect…» to authorise access to the mailbox.",
    "OAuth2": "OAuth2",
    "Servicio de correo desconocido: {v0}": "Unknown mail service: {v0}",
    "El Client ID no es correcto o la aplicación no es de tipo "
    "«escritorio». Revise la guía paso a paso.":
        "The Client ID is not correct or the application is not of type "
        "«Desktop». Check the step-by-step guide.",
    "Ese Client ID no puede usar este flujo: compruebe el tipo de "
    "aplicación en la guía.":
        "That Client ID cannot use this flow: check the application type "
        "in the guide.",
    "La autorización caducó o fue revocada. Pulse «Conectar» otra vez.":
        "The authorisation expired or was revoked. Press «Connect» again.",
    "La URI de redirección no coincide: en Azure debe estar registrada "
    "como «http://localhost» y en Google el cliente debe ser de tipo "
    "«Aplicación de escritorio».":
        "The redirect URI does not match: in Azure it must be registered "
        "as «http://localhost» and in Google the client must be of type "
        "«Desktop application».",
    "Se denegó el acceso. Vuelva a pulsar «Conectar» y acepte los permisos.":
        "The access was denied. Press «Connect» again and accept the "
        "permissions.",
    "El alcance (scope) pedido no está permitido para esta aplicación.":
        "The requested scope is not allowed for this application.",
    "Configuración no admitida: el Client ID no admite código con PKCE.":
        "Unsupported configuration: the Client ID does not support code "
        "with PKCE.",
    "El pedido de autorización no estaba completo. Inténtelo de nuevo.":
        "The authorisation request was incomplete. Try again.",
    "El servidor de autorización devolvió un error. Espere unos segundos "
    "e inténtelo de nuevo.":
        "The authorisation server returned an error. Wait a few seconds "
        "and try again.",
    "El servidor de autorización no responde ahora. Espere unos segundos "
    "e inténtelo de nuevo.":
        "The authorisation server is not responding right now. Wait a few "
        "seconds and try again.",
    "Error de autorización: {v0}": "Authorisation error: {v0}",
    "Sin conexión con el servidor de autorización de {v0}: {v1}":
        "Cannot reach the authorisation server of {v0}: {v1}",
    "El servidor de autorización no respondió a tiempo. Compruebe la "
    "conexión e inténtelo de nuevo.":
        "The authorisation server did not respond in time. Check the "
        "connection and try again.",
    "Respuesta inesperada del servidor de autorización.":
        "Unexpected response from the authorisation server.",
    "Falta el Client ID: pegue el que le dio Google o Microsoft (está en "
    "la guía paso a paso).":
        "The Client ID is missing: paste the one Google or Microsoft gave "
        "you (it is in the step-by-step guide).",
    "Abriendo el navegador para autorizar «{v0}»…":
        "Opening the browser to authorise «{v0}»…",
    "No se pudo abrir el navegador: {v0}":
        "Could not open the browser: {v0}",
    "Espere a aceptar los permisos en el navegador (hasta {v0} min)…":
        "Wait to accept the permissions in the browser (up to {v0} min)…",
    "Se agotó el tiempo de espera ({v0} min). Vuelva a pulsar "
    "«Conectar».":
        "The wait timed out ({v0} min). Press «Connect» again.",
    "El navegador devolvió una respuesta no reconocida. Vuelva a "
    "intentarlo.":
        "The browser returned an unrecognised response. Please try again.",
    "El navegador no devolvió el código de autorización. Vuelva a "
    "intentarlo.":
        "The browser did not return the authorisation code. Please try "
        "again.",
    "Canjeando el código por un token…":
        "Exchanging the code for a token…",
    "El servidor de autorización no devolvió ningún token de acceso.":
        "The authorisation server did not return any access token.",
    "Esta fuente no está conectada por OAuth2: pulse «Editar» y después "
    "«Conectar».":
        "This source is not connected with OAuth2: press «Edit» and then "
        "«Connect».",
    "La autorización no tiene token de refresco: vuelva a «Conectar» en "
    "la fuente.":
        "The authorisation has no refresh token: go back to «Connect» on "
        "the source.",
    "Falta el Client ID de la fuente: edítela y pegue el de la guía.":
        "The source Client ID is missing: edit it and paste the one from "
        "the guide.",
    "No se pudo renovar la autorización de {v0}: {v1}":
        "Could not renew the authorisation of {v0}: {v1}",
    "CineKey nunca ve tu contraseña: solo pide permiso para leer el buzón "
    "que trae los KDM. Los permisos (tokens) se guardan cifrados en este "
    "PC (DPAPI) y se renuevan solos.":
        "CineKey never sees your password: it only asks for permission to "
        "read the mailbox that carries the KDMs. The permissions (tokens) "
        "are stored encrypted on this PC (DPAPI) and renew themselves.",
    "<p>Si solo hace falta Gmail y la cuenta del cine tiene verificación "
    "en dos pasos, esta es la vía más rápida: no hay que crear nada en "
    "Google.</p><ol><li>Abre <b>myaccount.google.com</b> con la cuenta del "
    "cine.</li><li>Ve a <b>Seguridad → Verificación en dos pasos</b> y "
    "actívala si está apagada.</li><li>Busca <b>Contraseñas de "
    "aplicación</b> (o abre <b>google.com/apppasswords</b>), pon el nombre "
    "«CineKey» y pulsa <b>Crear</b>.</li><li>Copia la contraseña de 16 "
    "caracteres y pégala en el campo <b>Contraseña</b> de la fuente "
    "(servidor <b>imap.gmail.com</b>, puerto <b>993</b>).</li><li>Pulsa "
    "<b>Probar</b>: si dice OK, ya está.</li></ol><p>Si la cuenta no tiene "
    "verificación en dos pasos, esa página no aparece: usa OAuth2 en la "
    "pestaña siguiente.</p>":
        "<p>If you only need Gmail and the cinema account has two-step "
        "verification, this is the quickest path: nothing has to be "
        "created in Google.</p><ol><li>Open <b>myaccount.google.com</b> "
        "with the cinema account.</li><li>Go to <b>Security → Two-step "
        "verification</b> and turn it on if it is off.</li><li>Find "
        "<b>App passwords</b> (or open "
        "<b>google.com/apppasswords</b>), name it «CineKey» and press "
        "<b>Create</b>.</li><li>Copy the 16-character password and paste "
        "it into the <b>Password</b> field of the source (server "
        "<b>imap.gmail.com</b>, port <b>993</b>).</li><li>Press "
        "<b>Test</b>: if it says OK, you are done.</li></ol><p>If the "
        "account does not have two-step verification, that page does not "
        "appear: use OAuth2 in the next tab.</p>",
    "<p>Crea tu propio Client ID en Google Cloud (gratis, unos 5 "
    "minutos). Después CineKey lo usa para pedir permiso en el "
    "navegador.</p><ol><li>Abre <b>console.cloud.google.com</b> → arriba, "
    "<b>Seleccionar proyecto → Nuevo proyecto</b> → nombre «CineKey» → "
    "<b>Crear</b>.</li><li><b>APIs y servicios → Pantalla de consentimiento "
    "de OAuth</b> → tipo <b>Externo</b> → <b>Crear</b>. Rellena nombre y "
    "correo de contacto; en «Alcances» y «Dominios» puedes <b>Guardar y "
    "continuar</b> sin nada.</li><li>En <b>Usuarios de prueba</b> → "
    "<b>Añadir usuarios</b> → el correo del cine. (La app quedará «sin "
    "verificar»: como solo entrarás tú, no importa.)</li><li><b>Credenciales "
    "→ Crear credenciales → ID de cliente OAuth</b> → tipo <b>Aplicación "
    "de escritorio</b> → <b>Crear</b> → <b>Copiar</b> el Client "
    "ID.</li><li>En CineKey: pega el Client ID en la fuente, elige "
    "<b>Google (Gmail)</b> y pulsa <b>▶ Conectar…</b> → se abre el "
    "navegador.</li><li>Aviso «Google no ha verificado esta aplicación» → "
    "<b>Avanzado → Ir a CineKey (no seguro) → Permitir</b>. Vuelve a "
    "CineKey: verás «Conectado».</li></ol><p>Servidor "
    "<b>imap.gmail.com</b>, puerto <b>993</b>. El correo se rellena solo "
    "con el que uses para autorizar.</p>":
        "<p>Create your own Client ID in Google Cloud (free, about 5 "
        "minutes). CineKey then uses it to ask for permission in the "
        "browser.</p><ol><li>Open <b>console.cloud.google.com</b> → at the "
        "top, <b>Select project → New project</b> → name «CineKey» → "
        "<b>Create</b>.</li><li><b>APIs & services → OAuth consent "
        "screen</b> → type <b>External</b> → <b>Create</b>. Fill in name "
        "and contact email; in «Scopes» and «Domains» you can <b>Save and "
        "continue</b> with nothing.</li><li>In <b>Test users</b> → <b>Add "
        "users</b> → the cinema email. (The app will be «unverified»: "
        "since only you will sign in, it does not matter.)</li><li><b>"
        "Credentials → Create credentials → OAuth client ID</b> → type "
        "<b>Desktop app</b> → <b>Create</b> → <b>Copy</b> the Client "
        "ID.</li><li>In CineKey: paste the Client ID into the source, "
        "choose <b>Google (Gmail)</b> and press <b>▶ Connect…</b> → the "
        "browser opens.</li><li>Warning «Google hasn't verified this "
        "app» → <b>Advanced → Go to CineKey (unsafe) → Allow</b>. Back "
        "in CineKey you will see «Connected».</li></ol><p>Server "
        "<b>imap.gmail.com</b>, port <b>993</b>. The email fills in "
        "automatically with the one you authorise with.</p>",
    "<p>Microsoft 365 ya no admite contraseñas normales para IMAP: aquí "
    "hace falta OAuth2. Se registra la aplicación en Azure (gratis con "
    "cualquier cuenta Microsoft).</p><ol><li>Abre <b>portal.azure.com</b> "
    "→ <b>Registros de aplicaciones</b> → <b>Nuevo registro</b>.</li>"
    "<li>Nombre «CineKey». En <b>Cuentas admitidas</b>: <b>Cuentas "
    "personales de Microsoft</b> (outlook.com) o <b>Cuentas en cualquier "
    "directorio de organizaciones y cuentas personales de "
    "Microsoft</b> (Microsoft 365 del cine).</li><li>En <b>URI de "
    "redirección</b>: tipo <b>Aplicaciones móviles y de escritorio</b> → "
    "<b>Añadir</b> → escribe <b>http://localhost</b> → "
    "<b>Registrar</b>.</li><li>Copia el <b>ID de cliente (o "
    "aplicación)</b>.</li><li>En CineKey: pega el ID, elige <b>Microsoft "
    "(Outlook / Microsoft 365)</b> y pulsa <b>▶ Conectar…</b> → inicia "
    "sesión con la cuenta del cine y pulsa <b>Aceptar</b>.</li></ol>"
    "<p>Servidor <b>outlook.office365.com</b>, puerto <b>993</b>. Si es "
    "una cuenta de empresa, puede que el administrador tenga que aprobar "
    "la aplicación antes («concesión de administrador»).</p>":
        "<p>Microsoft 365 no longer accepts normal passwords for IMAP: "
        "OAuth2 is required here. The application is registered in Azure "
        "(free with any Microsoft account).</p><ol><li>Open "
        "<b>portal.azure.com</b> → <b>App registrations</b> → <b>New "
        "registration</b>.</li><li>Name «CineKey». In <b>Supported "
        "account types</b>: <b>Personal Microsoft accounts</b> "
        "(outlook.com) or <b>Accounts in any organizational directory "
        "and personal Microsoft accounts</b> (the cinema's Microsoft "
        "365).</li><li>In <b>Redirect URI</b>: type <b>Mobile and desktop "
        "applications</b> → <b>Add</b> → type <b>http://localhost</b> → "
        "<b>Register</b>.</li><li>Copy the <b>Application (client) "
        "ID</b>.</li><li>In CineKey: paste the ID, choose <b>Microsoft "
        "(Outlook / Microsoft 365)</b> and press <b>▶ Connect…</b> → "
        "sign in with the cinema account and press <b>Accept</b>.</li></"
        "ol><p>Server <b>outlook.office365.com</b>, port <b>993</b>. If "
        "it is a work account, the administrator may have to approve the "
        "application first («admin consent»).</p>",
    "Guía paso a paso: correo del cine":
        "Step-by-step guide: cinema mailbox",
    "Gmail · contraseña de aplicación": "Gmail · app password",
    "Google · OAuth2": "Google · OAuth2",
    "Microsoft 365 · OAuth2": "Microsoft 365 · OAuth2",
}
