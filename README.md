<p align="center">
  <img src="assets/banner.svg" alt="CineKey — Gestor de KDM para cines" width="880">
</p>

**Para Windows 10 y 11.** No hace falta Linux, ni instalar Python, ni abrir la
consola: se descarga un `.zip`, se descomprime y se abre `CineKey.exe`.

> Los números de serie, las IP y los nombres de sala que aparecen en los
> ejemplos son **ficticios** (`H0000000`, `CAT745-00000000`, `192.168.1.11`).
> No identifican a ningún equipo ni a ningún cine.

Aplicación de Windows para **gestionar KDM** (Key Delivery Messages) en cine digital:
lee los correos que traen las claves, identifica a qué sala va cada una mediante su
certificado X.509, y las entrega al reproductor.

Interfaz gráfica con **PySide6**, datos locales en **SQLite**, sin servidores ni nube.
Pensada para cines pequeños: **sin límite de salas**, en un solo `.exe` y
autoconfigurable.

## Qué es y para quién

Nace en una cabina de cine, para un multicines pequeño que recibía las KDM
por correo y las repartía a mano. Hace una sola cosa y la hace entera:
**coger el correo, saber a qué sala va cada clave, entregarla y dejar
constancia**. Sin nube, sin cuota y sin límite de salas.

### ¿Qué es una KDM?

Una **KDM** (*Key Delivery Message*) es la clave que desbloquea una película
concreta en un proyector concreto y durante unas fechas concretas. El DCP —el
archivo de la película— va cifrado; sin la KDM, el servidor de la sala no puede
reproducirlo.

El distribuidor manda esa clave por correo, en un `.xml`, y alguien tiene que
instalarla en el servidor de cada sala. En un cine pequeño eso se hace a mano,
sala por sala, cada semana. **CineKey hace ese trabajo**: lee el correo, mira a
qué sala va cada clave (por el certificado del equipo), la entrega y comprueba
que ha quedado cargada.

Lo que **no** es: no sustituye al TMS, no gestiona el contenido (DCP), no
toca la programación. Solo las claves.

**Para probarlo solo hay que descargar un `.zip` y abrir un `.exe`** — sin
instalar, sin consola y sin cuenta en ningún sitio:
[Descargar y abrir](#descargar-y-abrir-empieza-aquí).

## Quién lo hace y por qué

**CineKey** — un proyecto libre hecho por gente de cabina, no por una empresa de software.

CineKey nace de un problema propio: un multicines pequeño recibiendo las KDM
por correo y repartiéndolas a mano, sala por sala, cada semana. Las
herramientas que había o costaban una cuota al mes o pedían un TMS que un
cine así no tiene.

**No hay ánimo de lucro detrás.** No se cobra licencia, no hay versión
«premium», no se pide nada a cambio de usarlo y no se recogen datos de nadie:
la aplicación no habla con ningún servidor del autor, todo queda en el PC del cine.
La idea es simple: **que un cine que no puede pagar esta herramienta la tenga
igual.**

### Si te sirve y quieres que siga creciendo

El desarrollo se hace en tiempo libre. Si CineKey te ahorra trabajo y
quieres devolver algo, hay tres formas — ninguna obligatoria:

| Cómo | Qué consigue |
|---|---|
| **Contar qué falla** | Es lo que más ayuda y es gratis: un *issue* con el informe de diagnóstico de un equipo que no responde permite añadir una marca nueva. |
| **Probar en tu cine** | Si tienes Barco, Qube, Sony o Christie, tu informe convierte «sin probar» en «funciona». |
| **Una aportación económica** | Paga las horas y las herramientas (entre ellas la IA con la que se escribe el código) para seguir añadiendo marcas y arreglando fallos. |

Si algún día hay aportaciones, se dirán aquí a qué se han dedicado. Lo que
**no** va a pasar: que CineKey se vuelva de pago, que se cierre el código o
que las funciones que ya existen pasen a una versión de pago.

### Créditos

Gracias a **Cinema Catcher** (`jamiegau/cinema-catcher-app`), que publicó su
trabajo antes y ahorró semanas: su forma de recorrer el flujo
completo —fuentes, parseo, casar certificados, entregar, avisar, guardar
historial y purgar— es la que sigue CineKey. Sin ese conocimiento publicado
esto no existiría.

Y a los operadores de cabina que han probado cada versión en su sala.

## Licencia

GPL-3.0 (ver [`LICENSE`](LICENSE)). Software libre: puedes usarlo, copiarlo y
modificarlo; cualquier versión derivada debe seguir siendo GPL-3.0 y mantener
visible la autoría. **No está permitido distribuirlo cerrado ni en versión
comercial propietaria.**

CineKey usa **PySide6/Qt**, publicado bajo **LGPL-3.0**. El código fuente de
CineKey está disponible en este repositorio y las bibliotecas de Qt se
distribuyen sin modificar, para cumplir con esa licencia.

Autor: **CineKey authors**.

---

## Descargar y abrir (empieza aquí)

1. Entra en la página de **Releases** del repositorio y descarga
   **`CineKey-v0.6.1.zip`**, o el ejecutable directo:
   - [CineKey.exe](https://github.com/CineKey/cinekey/releases/latest/download/CineKey.exe)
     (sin descomprimir; el más rápido)
   - [CineKey-v0.6.1.zip](https://github.com/CineKey/cinekey/releases/download/v0.6.1/CineKey-v0.6.1.zip)
     (incluye `LEEME`, `LICENSE` y `README`)
2. Si usas el ZIP, descomprímelo (clic derecho → *Extraer todo*).
3. Abre **`CineKey.exe`**. Ya está.

No hace falta instalar nada, ni Python, ni permisos de administrador. No hay
que escribir ningún comando en ningún momento.

`CineKey.exe` es un solo fichero: se puede copiar donde se quiera (el
Escritorio, un pendrive) y abrirlo desde ahí.

> Si Windows enseña un aviso azul de «Windows protegió tu PC» la primera vez,
> es por ser un programa descargado, no por ser peligroso: *Más información →
> Ejecutar de todas formas*. Cómo comprobar que el fichero es el auténtico,
> más abajo en [¿Y el antivirus?](#y-el-antivirus).

### Dónde quedan los datos

En `%APPDATA%\CineKey\data`
(`C:\Users\<usuario>\AppData\Roaming\CineKey\data`), **no** junto al
`.exe`. Así, copiar o comprimir la carpeta del programa no se lleva la base
del cine (correo, contraseñas cifradas, IP y serie de las salas).

- Para verla: en el Explorador, escribir `%APPDATA%\CineKey` en la barra de
  direcciones.
- **Copia de seguridad**: cerrar CineKey y copiar esa carpeta entera, no solo
  `asturkdm.db`. La base usa SQLite en modo WAL (`asturkdm.db`,
  `asturkdm.db-wal` y `asturkdm.db-shm`): copiar únicamente el `.db` con la app
  abierta puede dejar una copia incompleta.
- **Contraseñas y tokens**: se cifran con DPAPI de Windows. Si copias `data/` a
  otro PC u otro usuario, la base se abre, pero las credenciales de correo,
  FTP y OAuth hay que volver a escribirlas.
- **Modo USB a propósito**: si se crea un fichero vacío `portable.txt` junto al
  `.exe`, los datos van a `data\` al lado del programa (útil para llevarlo en
  un pendrive).
- **Si viene de una versión anterior** (0.3 o antes), que guardaba `data\`
  junto al `.exe`: al abrir el `.exe` nuevo, CineKey **copia** esos datos a
  `%APPDATA%` y deja en la carpeta vieja un `MIGRADO_A_APPDATA.txt`. La carpeta
  antigua no se borra sola: se puede borrar cuando se compruebe que todo está.

## Para quien quiera el código (opcional)

Todo lo de arriba es lo que usa un cine. Esta parte es solo para quien quiera
leerlo, cambiarlo o compilar su propio `.exe`; no hace falta para nada.

- Windows 10/11 y Python 3.10 o superior
  ([descargar](https://www.python.org/downloads/), marcando *“Add python.exe
  to PATH”*).

```powershell
git clone https://github.com/CineKey/cinekey.git
cd cinekey
pip install -r requirements.txt
python main.py
```

### Pruebas

La suite usa solo KDMs sintéticos: no necesita la base real ni equipos de sala.

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

Los scripts de prueba antiguos (los que se ejecutaban a mano contra equipos
reales) se conservan en `tests/legacy/` como referencia y no se ejecutan en CI.

Los datos se guardan en `data/` dentro del proyecto (el `.exe`, en
`%APPDATA%\CineKey\data`):

| Fichero | Contenido |
|---|---|
| `data/asturkdm.db` | Salas, certificados, KDM, entregas y registro |
| `data/settings.json` | Ajustes (contraseñas cifradas con DPAPI de Windows) |
| `data/inbox/AAAA/MMDD/` | Copia de los XML KDM recibidos |

## Qué marcas funcionan, y por qué vía

CineKey habla directamente con los equipos de sala. No todas las marcas se
entregan igual, y aquí se dice tal cual, sin adornos:

| Marca | Cómo entrega CineKey | Estado |
|---|---|---|
| **Dolby / Doremi** (CAT745, IMS, DSS, DCP-2000) | Directo al equipo (SOAP en el 8080) y **confirmación** de que la KDM quedó cargada | ✅ Probado en sala real |
| **GDC** (SR-1000, SR-1000 II…) | Directo al equipo (su protocolo, 49153) con un FTP intermedio, y **confirmación** leyendo el equipo | ✅ Probado en sala real |
| **Barco** (ICMP, ICMP-X, Alchemy) | Carpeta / FTP (puerto 43750) que el equipo recoge | ⚠️ **Sin probar en equipo real** |
| **Qube** (XP-D, XP-I, XP-S) | Carpeta / FTP / CIFS que el equipo recoge | ⚠️ **Sin probar en equipo real** |
| **Sony** (SRX-R515, XCT) | Carpeta de red (*hot folder*) del servidor | ⚠️ **Sin probar en equipo real** |
| **Christie** (IMB-S2/S3/S4, CineLife+) | FTP del IMB (puerto 21) o su web | ⚠️ **Sin probar en equipo real** |
| **Cualquier TMS o servidor** | Carpeta / FTP | ✅ Vía universal |

En el **GDC SR-1000** probado en sala, el firmware solo admite origen **FTP**
en `INGEST_FILE`: con `http://` responde `Failed to mount source location` y ni
siquiera llega a pedir el fichero. Por eso CineKey entrega al GDC a través de un
FTP intermedio (por ejemplo, la LMS) y confirma después la KDM en
`GET_KDM_LIST`.

Los cuatro de «sin probar» están **configurados y documentados** con lo que
dicen sus manuales, pero hasta que no se prueben en una cabina no se promete
nada: si tienes uno, el botón de abajo es justo para eso.

El detalle de cada marca (puertos, comandos, certificados y trampas conocidas)
está en [`docs/protocolos-entrega-por-fabricante.md`](docs/protocolos-entrega-por-fabricante.md).

**¿Tu equipo no está en la lista, o está y no funciona?** En la ficha de la sala
hay un botón **«Informar de un equipo que no funciona»**: recoge solo lo técnico
(modelo, serie, puertos abiertos, qué contestó cada intento) y lo guarda en un
`.zip` para que lo revises y lo envíes. Sin eso, arreglar una marca nueva es
adivinar; con eso, se puede implementar. Lo que lleva y lo que no, en
[§10 del documento técnico](docs/protocolos-entrega-por-fabricante.md#10-informe-de-diagnóstico-colaboración-de-usuarios).

---

## La red de la cabina (antes de configurar)

Lo primero que hay que acertar, y lo que más falla en un cine que monta la
app por primera vez: **CineKey tiene que hablar con los equipos de sala,
igual que el PC de cabina que abre la web del servidor**. En cabinas tipo
ICMP o GDC siempre hay un PC conectado para eso — ese PC es la referencia.

1. Conecta **este** PC a la misma red que ese PC de cabina (por cable, no el
   WiFi de la oficina).
2. IP **fija** en el mismo rango que los equipos: si las salas están en
   `192.168.1.11`, `192.168.1.21`…, pon al puesto una libre de ese rango
   (p. ej. `192.168.1.208`) con máscara `255.255.255.0`.
3. Cuidado con chocar con otra máquina: si la IP ya está en uso, no se verá
   ningún equipo.
4. La red de **contenido** (la que usa el servidor para leer los DCP) es
   solo para el contenido: ahí no va CineKey.

El asistente de primeros pasos (paso 1) lista las tarjetas de red del puesto
y avisa si alguna tiene IP; el diálogo de sala explica la regla junto a los
campos de IP.

---

## El correo: qué cuenta usar y cómo (sin miedo)

Es la parte que más frena a la gente, así que va con detalle. **CineKey nunca
necesita tu contraseña personal**, y no hay que darle la cuenta que usas
para todo.

### Cómo usar una cuenta aparte (la forma más segura)

No hay que dar a CineKey el correo de trabajo. Se usa una **cuenta aparte,
solo para las KDM**:

1. **El distribuidor manda las KDM** al correo de siempre (el que ya tiene
   apuntado, no hay que cambiar nada con él).
2. Ese correo tiene una **regla que reenvía a una cuenta nueva** (por
   ejemplo, una de `gmx.es`) todo lo que lleva la palabra `KDM` o un `.xml`.
3. **CineKey entra solo en esa cuenta nueva**, con su contraseña. Si algún día
   algo saliera mal, lo que se expone es un buzón que solo tiene claves de
   cine — nada personal.

Así el correo de trabajo no se toca, y si quieres dejar de usar CineKey se
borra la regla y la cuenta, y no queda rastro.

**Ventaja añadida**: el buzón de las KDM se puede abrir desde cualquier móvil
o navegador y comprobar a mano que las claves han llegado, sin depender de la
aplicación.

### Si prefieres la cuenta de siempre: OAuth2

CineKey **no guarda tu contraseña** cuando usas OAuth2. En su lugar, tú creas
una credencial (un *Client ID*) y la app pide permiso al servidor de correo.
El permiso se puede **revocar en cualquier momento** desde la cuenta de
Google o Microsoft, sin cambiar la contraseña.

En el diálogo de fuentes hay un botón **«Guía paso a paso…»** con capturas y
los valores exactos que pide cada servidor:

| Servidor | Qué hace falta | Dónde se crea |
|---|---|---|
| **Microsoft 365 / Outlook / Hotmail** | OAuth2 obligatorio (ya no aceptan contraseñas) | *Azure Portal* → *App registrations*, con `http://localhost` como dirección de retorno. Gratis. |
| **Gmail / Google Workspace** | OAuth2 (o una *contraseña de aplicación* si la cuenta no tiene 2FA obligatorio) | *Google Cloud Console* → *APIs & Services* → *Credentials*. Gratis. |
| **GMX, Web.de, otros** | Contraseña normal, con **IMAP activado** en sus ajustes | La web del propio correo |

Cada cine crea **su propia** credencial: no hay una compartida, y nadie más
puede usarla. Los permisos se guardan cifrados en el PC con la protección de
Windows (DPAPI) y se renuevan solos.

### ¿Y si no quieres dar ningún correo?

También se puede usar CineKey **sin correo**: *Fuentes → 📦 Importar
manualmente* acepta un `.zip`, uno o varios `.xml` o una carpeta entera con
las KDM. Se procesan igual que las del correo y el original no se toca.

### Lo que CineKey NO hace con tu correo

- **No lee** nada que no sea buscar KDM. En el servidor solo pide los correos
  recientes y mira asunto, remitente y adjuntos.
- **No borra** ni mueve correos.
- **No marca** los correos como leídos (los lee sin cambiar su estado).
- **No manda** tu correo ni tu contraseña a ningún sitio: no hay servidor
  intermedio. Todo pasa entre tu PC y el servidor de correo.

### ¿Y el antivirus?

Es normal desconfiar de un `.exe` descargado. CineKey es un programa de
Python empaquetado con PyInstaller, y eso tiene dos consecuencias que conviene
saber:

- Algunos antivirus **avisan de «falso positivo»** con ejecutables de
  PyInstaller (no porque hagan nada malo, sino porque el formato se parece al
  que usan otros programas para esconderse). Si te sale el aviso, lo mejor es
  **comprobar la suma SHA-256** del fichero: está publicada junto a la
  descarga y en el `.sha256` del zip. Si coincide, el fichero es el que se
  publicó, sin tocar.
- **No se instala nada, no se registra nada y no se abre ningún puerto.** No
  hay servicio en segundo plano: si cierras la ventana, no queda nada
  corriendo.
- **No se conecta a internet** salvo a los dos sitios que tú configures: tu
  servidor de correo y los equipos de tu red de sala. No hay telemetría, ni
  actualizaciones automáticas, ni servidor del autor.
- **Todo el código es público** (GPL-3.0): cualquiera puede leerlo, y el
  `.exe` se puede reconstruir desde el repositorio.

Si tu antivirus lo pone en cuarentena, añade una exclusión para la carpeta
donde lo tengas — o compílalo tú mismo desde el código, que es la forma de
estar seguro al cien por cien.

## Uso rápido

1. **Fuentes** → *＋ Añadir*: servidor IMAP, correo y contraseña.
   - En **Gmail** hay que usar una *contraseña de aplicación*
     (https://support.google.com/accounts/answer/185833); es el plan A y el
     más rápido. Dentro del diálogo hay un botón **Guía paso a paso…** que
     lo explica todo (también para crear un Client ID y usar **OAuth2**).
   - **Microsoft 365 / Outlook**: ya no admite contraseñas normales → hay que
     usar **OAuth2** (combo *Acceso* → «OAuth2 (Google / Microsoft)» y el
     botón **▶ Conectar…**; la misma guía explica el registro en Azure con
     `http://localhost`). Cada cine crea su **propio Client ID** (gratis);
     los permisos se guardan cifrados en el PC (DPAPI) y se renuevan solos.
   - Botón **Probar** (verde/rojo) y **✉ Buscar ahora**.
   - **Si el correo falla**: *📦 Importar manualmente* → un `.zip`, uno o varios
     `.xml`, o una carpeta con los KDM. Se procesan igual que los del correo y
     el original no se toca.
2. **Salas** → *＋ Nueva sala*: basta el **número de sala** («3» queda como
   «Sala 3»), marca/modelo, IP, nº de serie y **certificado X.509**; el **CN**
   y la serie se rellenan solos. Método de entrega: Directo / FTP / Ignorar.
   - Botón derecho sobre una sala → **Duplicar sala** (varias salas comparten
     equipo: se copia todo menos IP, serie y certificado).
   - **CAT745**: con el proyector **en proyección** el equipo no recibe la
     KDM; **en reposo sí** (queda guardada y se activa sola en su fecha). La
     IMB tiene que estar alimentada. La app lo avisa solo cuando el fallo es
     del equipo.
3. **KDMs**: búsqueda por película, sala o remitente; cada KDM se casa solo
   con la sala cuyo CN coincida. Pulsando una cabecera se ordena la tabla;
   botón *Entregar ahora* o *⚡ Entregar pendientes*.
   - Si una entrega falla (proyector apagado, IMB sin alimentar), CineKey la
     **reintenta sola** a los 30 min, 1 h, 2 h y 4 h (máx. 5 intentos) sin
     mandar un correo por cada intento. Se desactiva en *Ajustes*, donde
     también se elige cuántas se reintentan por revisión (300 por defecto:
     un cine entero de golpe).
   - Si el equipo contesta que la KDM está cargada pero **empieza más
     adelante** (vigencia futura), cuenta como **entregada**: está en el
     equipo y se activará sola en su fecha.
   - Botón **¿Qué método me sirve?** en la ficha de la sala: comprueba el
     protocolo de su marca (Dolby o GDC) y deja seleccionado el que responde.
   - Botón **Informar de un equipo que no funciona…**: si tu marca no está
     soportada o algo no responde, genera un `.zip` con lo técnico (modelo,
     serie, puertos abiertos, qué contesta cada protocolo) para enviarlo. No
     incluye correos, contraseñas ni certificados completos.
4. **Registro**: todo lo que falla queda anotado ahí y en el estado de cada
   KDM («Error de entrega» con el motivo).

---

## Idioma

Interfaz en **español** e **inglés**: *Ajustes → Idioma* → **Auto** (el del
sistema), **Español** o **English**. Al cambiarlo, CineKey se reinicia para
aplicarlo. El español es el idioma fuente: cualquier cadena sin traducir se
ve en español, nunca vacía.

Para desarrolladores: tras cambiar texto en el código, ejecutar `py traducir.py`
(actualiza `i18n/cinekey_en.ts`, informa de cadenas sin traducir y de
traducciones huérfanas, y recompila `i18n/cinekey_en.qm`) antes de buildear.

---

## Aspecto

*Ajustes → Aspecto* permite elegir **Claro** (el de siempre, para oficina),
**Oscuro** (para cabina con poca luz) o **Auto** (sigue el modo de Windows).
El cambio se aplica al momento y se recuerda entre arranques. Los dos temas
están completos en español e inglés, y el menú lateral usa iconos que adaptan
su color al tema y al estado activo.

---

---

## Probar CineKey y contar qué falla

CineKey está probado **en sala** con **Dolby (CAT745)** y **GDC (SR-1000)**.
Barco, Qube, Sony y Christie están **configurados y documentados, pero sin
probar contra un equipo real** — y eso solo se arregla con la ayuda de quien
tenga esas marcas.

Para eso está el botón **«Informar de un equipo que no funciona…»**, en la
ficha de cada sala:

1. Pulsa el botón con la sala seleccionada.
2. CineKey sondea la sala **sin cambiar nada** (puertos, FTP sin contraseña,
   web, SNMP, y el protocolo de la marca) y guarda un `.zip` con
   `diagnostico.json` y un `LEEME.txt`.
3. **Ábrelo y léelo** antes de mandarlo: no lleva contraseñas ni claves, pero
   sí la IP y la marca del equipo.
4. Adjúntalo en un *issue* del repositorio (o mándalo a quien te lo pidió).

Con ese informe se puede añadir la marca a la lista de las que funcionan de
verdad. Sin él, no hay forma de saber por qué un equipo no responde.

**Qué nos es útil contar** (en un *issue* o por correo):

| Cuenta esto | Ejemplo |
|---|---|
| Marca y modelo del reproductor | «Sony SRX-R515P», «Barco ICMP» |
| Qué intentaste y qué dijo la app | el texto del error, tal cual |
| El informe de diagnóstico | el `.zip` del botón de arriba |
| Versión de CineKey | abajo a la izquierda de la ventana |

Lo que **no** hay que mandar nunca: contraseñas, el `.db` del cine, ni el
`.exe` con la carpeta de datos al lado.

---

## Fases del proyecto

| Fase | Contenido | Estado |
|---|---|---|
| 1 | Estructura, BD, ventana, salas + certificados, fuentes IMAP, parser de KDM | ✅ |
| 2 | Revisión automática cada N minutos, alertas y purga automática | ✅ |
| 2+ | Progreso en vivo, búsqueda por fecha (15 días), casado por serie, KDM en el cuerpo del correo, importación masiva serial→sala, descarga de certificados desde Dolby, lectura del certificado desde el equipo (SOAP 8080) | ✅ |
| 3 | Motor de entrega (FTP + reintentos) y avisos SMTP | ✅ |
| 4 | Entrega directa por fabricante (Dolby SOAP `sendLicense`, verificación KLV) | ✅ |
| 5 | Empaquetado a un solo `.exe` (datos en `%APPDATA%`) | ✅ |
| 6 | Fuentes adicionales: carpeta vigilada ✅ · portal del distribuidor ⬜ | 🔄 |
| 7 | Multiidioma ES/EN ✅ · **OAuth2 para el correo** (Gmail + Microsoft 365, con guía paso a paso dentro de la app) ✅ | ✅ |

### Qué queda por hacer

El trabajo pendiente se sigue en los
[*issues* del repositorio](https://github.com/CineKey/cinekey/issues). El
principio que lo gobierna: **fácil y completo** — si un cine pequeño se atasca
en el primer paso, la app muere y el trabajo se olvida.

### Conocimiento ya incorporado de las referencias

- **Cinema Catcher** (`jamiegau/cinema-catcher-app`): el flujo completo AutoKDM
  (fuentes → parseo → casar certificados → entrega → aviso → historial → purga),
  que es el que sigue CineKey. También la heurística de detección en el correo
  (palabras `kdm`/`key` + adjunto `.zip`/`.xml`) y la conexión IMAP.
- **Protocolo KLV** (TCP 11730): `GetKDMInfo2` devuelve el
  `x509_subject_name`, `GetProductCertificate` descarga el certificado de sala,
  `ValidateCPL` avisa de que falta la clave. *Sin comando de ingesta: la entrega
  va por SOAP/FTP.*
- **WSDL de Dolby** (ficheros locales): `sendLicense` empuja el XML del KDM al
  servidor, `getLicenseLoadState` confirma el resultado y
  `getSecurityManagerCertificate` lee el certificado de la sala.
- **Portal del distribuidor** (`/siteinfo`,
  `/kdm/search_cinema_cert_download`, `/riskcc/get_pass`,
  `/play/kdmstorage_download`) como fuente futura tipo.
- **Portal de certificados de Dolby** (`dolbycustomer.com/cinema/Certificates`,
  público): POST `…/Certificates/GetFilesAjax` con `serialNumbersString=SN…`
  devuelve los enlaces de descarga; además hay **FTP anónimo**
  `ftp.cinema.dolby.com` (TLS recomendado) con los certificados por serie.
  Implementado en `app/core/dolby_certs.py` (botón «⇩ Cert. Dolby» en Salas).

---

## Apoyo

CineKey no pide dinero ni tiene versión de pago. Si aun así quieres aportar
para las horas y las herramientas con las que se hace —incluida la IA que
ayuda a escribir el código—, aquí tienes una forma:
[**invítame a un café**](https://ko-fi.com/cinekey).
