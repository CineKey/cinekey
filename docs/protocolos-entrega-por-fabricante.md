# Protocolos de entrega de KDM por fabricante

> Documento de trabajo de CineKey. Qué sabemos de cada marca, qué está probado
> en equipo real y qué falta. Se actualiza cuando llega información nueva
> (un informe de diagnóstico, un manual, una prueba en cabina).
>
> Última revisión: 2026-11-23 · Fuentes: documentación pública, manuales de
> fabricante, código abierto y pruebas en cabina.

**Leyenda**: `[OK]` verificado (documentación pública, manual o equipo real) ·
`[~]` inferido, falta probar · `[?]` sin información fiable.

---

## 0. Resumen

No existe un protocolo estándar para «empujar» un KDM a un proyector. Hay tres
familias, y cada marca mezcla las tres:

| Familia | Quién inicia | Cómo | Ejemplos |
|---|---|---|---|
| **A. Depósito de fichero** | CineKey | Escribe el KDM en una carpeta (FTP / SMB / HTTP PUT) | Barco ICMP, Sony, Christie, cualquier TMS |
| **B. Control nativo** | El equipo | El equipo **tira** del fichero desde una URL que le das | GDC `INGEST_FILE`, Doremi KLV |
| **C. Nube** | El equipo | Consulta una URL y se baja sus claves | TKR (ISDCF), QubeWire, Gofilex |

**Consecuencia 1**: el 90 % de la compatibilidad se consigue con la familia A.
Una app que haga bien FTP/SMB y sepa leer certificados cubre todas las marcas.
Las familias B y C son mejoras, no requisitos.

**Consecuencia 2**: el KDM no es el problema; **el certificado sí**. Todo el
flujo depende de casar `Recipient/X509SerialNumber` + `X509SubjectName` con un
equipo físico y una sala. Ahí se gana o se pierde la automatización.

---

## 1. Matriz rápida

### 1.1 Entrega de KDM

| Fabricante | Modelos | Probado en CineKey | Transporte | Puerto |
|---|---|---|---|---|
| **Dolby / Doremi** | DCP-2000, ShowVault, IMS1000/2000/3000 | ✅ **probado en sala** | SOAP `sendLicense` (CineKey) · KLV binario · FTP | 8080 (CineKey) · 11730 |
| **GDC** | SX-2000/3000/4000, SR-1000/1100, SA-2100 | ✅ **probado en sala** | XML sobre TCP (pull FTP/SMB) | 49153 |
| **Barco** | ICMP, ICMP-X, Alchemy | ⚠️ configurado, **sin probar** | FTP (cuenta `ftpcontent`) · SOAP Commander | 43750 · 43758 |
| **Qube** | XP-D, XP-I, XP-S | ⚠️ configurado, **sin probar** | HTTP / FTP / CIFS · SOAP de estado | 8080 · 21 |
| **Sony** | SRX-R320/R515, XCT-M10/S10, LMT-300 | ⚠️ configurado, **sin probar** | FTP / CIFS, *hot folders* | 21 / 445 |
| **Christie** | IMB-S2/S3/S4, CineLife+ | ⚠️ configurado, **sin probar** | FTP / HTTP (carga desde la web del IMB) | 21 (IMB) · 2121 · 5000 (serie) |
| **TMS genérico** | — | ✅ probado (FTP) | FTP / SMB / HTTP | configurable |

### 1.2 Lectura del certificado (lo que hace posible la autoconfiguración)

| Fabricante | Método | Puerto | Estado en CineKey |
|---|---|---|---|
| Dolby / Doremi | SOAP `getSecurityManagerCertificate` · KLV `GetProductCertificate` | 8080 · 11730 | ✅ implementado y **probado en sala** (SOAP) |
| GDC | `GET_CERTIFICATES` / `GET_CERTIFICATE_CHAIN` | 49153 | ✅ implementado y **probado en sala** |
| Barco | Web Commander (descarga PEM) | 43758 · 80/443 | ⬜ manual (fichero o soporte) · serie y versión por SNMP `[OK]` |
| Qube | «Download Certificate Chain» en la página *Keys* · SOAP `GetDeviceCertificate` | 8080 | ⬜ manual · identidad y **certificado** por SOAP `[~]` (documentado en los scripts de descubrimiento, falta equipo) |
| Sony | Exportación desde la GUI del proyector | 443/80 | ⬜ manual |
| Christie | Web UI del IMB («Downloading a certificate») | 443 · 21 | ⬜ manual |
| Todos | El certificado suele venir en el correo del distribuidor | — | ✅ implementado |


### 1.3 Dolby CAT745: en proyección no recibe

Comprobado en sala el 23/11/2026: con el proyector **en proyección** el
CAT745 **no acepta** la KDM; **en reposo sí** (la guarda y se activa sola en
su fecha). Con la IMB sin alimentar, tampoco.

Por eso:
- El reintento automático hace el trabajo: se entrega en la siguiente pasada
  en que la sala esté en reposo.
- El aviso del proyector **solo** se añade al error cuando el fallo viene del
  equipo. Si el fallo es local (un XML que no está, un permiso, la red de
  este PC) no se añade, porque despista: no es un problema de la sala.

### 1.3 Puertos de identificación (descubrimiento)

| Puerto | Protocolo | Huella |
|---|---|---|
| 11730/tcp | Doremi KLV | cabecera `06 0E 2B 34 02 05 01 0A 0E 10` |
| 49153/tcp | GDC DSR | respuesta con `06 0E 2B 34 02 05 01 01 0F 15 01 11` |
| 43750/tcp | Barco FTP | banner `220` + login `ftpcontent` |
| 43758/tcp | Barco SOAP | HTTP/WSDL, TLS |
| 43748/tcp | Barco automatización | texto plano, sin login (solo macros) |
| 8080/tcp | Qube · Dolby SOAP | web UI / SOAP |
| 161/udp | SNMP | `sysDescr` (GDC, Barco, genérico) |
| 21/tcp | FTP genérico | banner `220` |
| 5000/tcp | Christie PIB | comandos entre paréntesis, p. ej. `(PWR?)` |
| 53595/tcp | Sony SRX | automatización, pide contraseña |
| 445/tcp | SMB | negociación SMB2 |
| 443/tcp | Web UI | TLS + `<title>` |

**Regla de oro**: nunca dar un equipo por «listo» solo porque un puerto esté
abierto. *Puerto abierto = candidato · handshake correcto = identificado ·
certificado leído = configurable.*

---

## 2. Fichas por fabricante

### 2.1 Dolby / Doremi

- **KLV (Doremi API)**: binario, cabecera fija de 13 bytes
  `06 0E 2B 34 02 05 01 0A 0E 10 01 01 01`, luego clave de mensaje de 3 bytes
  + longitud BER + 4 bytes de `request-id` + carga. Comandos útiles:
  `WhoAmI` (`0E0B00`), `GetProductInfo` (`050100`), `GetProductCertificate`
  (`050300`), `GetKDMList` (`020100`), `GetKDMInfo` (`020300`),
  `IngestAddJob` (`070F00`), `IngestGetJobStatus` (`071D00`).
- **Entrega**: por la API pública se puede **listar** KDMs, no cargarlos. Lo que
  hace CineKey es el SOAP `sendLicense` del 8080 (con confirmación
  `getLicenseLoadState`), que es la vía que usa el propio Dolby. Alternativa
  universal: FTP al servidor.
- **Trampa**: un mismo servidor puede tener **dos certificados** (MPEG2/H.264 y
  JPEG2000/SHA-256). Si el KDM va al equivocado, se ingesta con icono verde y
  falla en reproducción.

### 2.2 GDC

- **Protocolo**: «GDC DSR Network Control Protocol v2.2», XML sobre TCP 49153.
  Cabecera de petición `…0F 15 01 10…`, de respuesta `…0F 15 01 11…`, longitud
  BER `0x83` + 3 bytes big-endian. Un comando en vuelo por conexión; timeout
  10-30 s.
- **Entrega**: no hay «escribe estos bytes», hay **pull** con `INGEST_FILE`:
  `<source>` (raíz: `ftp://`, `smb://`, `http://`) y `<path>` (ruta absoluta
  **separada** de la raíz). Respuesta con `ingest_uuid`, seguimiento con
  `GET_INGEST_STATUS` (`queued`/`in_progress`/`completed`/`failed`/`cancelled`).
- **Credenciales**: mejor **embebidas en la URL** (`ftp://user:pass@host:21`);
  algunos firmwares ignoran `<username>`/`<password>`.
- **Origen en el SR-1000 probado**: solo monta **FTP** con las credenciales en
  la URL. Un `source` `http://` se rechaza en pocos segundos con `Failed to
  mount source location` y el equipo **no llega a hacer la petición HTTP**. El
  servidor HTTP local de CineKey queda como último recurso para otros
  firmwares; en el SR-1000 el camino real es el FTP intermedio de la sala.
- **Verificación obligatoria**: tras `completed`, buscar el `MessageId` en
  `GET_KDM_LIST`. GDC a veces borra el job de la lista, y «completado» no
  significa «instalado».
- **Identidad**: `GET_SERVER_INFO` → `model`, `serial_number`,
  `software_version`, `api_version`. `GET_SUPPORTED_COMMANDS` para negociar
  capacidades por firmware.
- **Borrado**: `DELETE_FILE` con `<file_type>kdm</file_type>` +
  `<file_uuid>`.

### 2.3 Barco (ICMP / ICMP-X / Alchemy)

- Familia A pura. Servidor FTP de contenido en **43750**:
  - `ftpcontent` / `icmp` → estructura de assets (todos los CPL de un DCP).
  - `ftpdcps` / `icmp` → DCP publishing (un DCP por CPL).
- Se sube el `.xml` del KDM a la raíz (o a la carpeta de ingest) en **modo
  binario** y el ICMP lo procesa.
- **43758**: SOAP del Web Commander (con login) → identidad y estado.
  **43748**: automatización, sin login, solo macros (no sirve para KDM).
  **80/443**: Web Commander (UI).
- **Trampa**: con Dolby Atmos, Barco usa **dos KDMs** (IMB y OMB/CP850). Con uno
  solo, el Atmos no suena. El certificado del OMB también se saca del
  Web Commander.

### 2.4 Qube

- Servidor web, UI/API HTTP en **8080**.
- Ingest de contenido y claves desde `http`, `ftp` o `CIFS/SMB` indicando URL +
  usuario + contraseña (página *Keys → Add Key*).
- Certificado: enlace «Download Certificate Chain» en la página *Keys*.
- Cada Qube acepta solo los KDMs dirigidos a él. No hay que preocuparse por
  duplicados entre salas.
- **QubeWire** (nube): API pública documentada (`qubecinema/wire-api`) y TKR.
- **El endpoint HTTP exacto de «Add Key» no está publicado**: no inventarlo; se
  usa el ingest de ficheros.

### 2.5 Sony

- Sin API de entrega pública. Se usa *hot folder* / compartición.
- **KDM Hot Folders**: el SMS Controller vigila dos carpetas designadas e
  ingesta lo que aparece.
- Ingest de red: **FTP** (recomendado desde 1.70) o CIFS/NFS, con una carpeta
  `KDM/` dentro del share.
- GUI remota: `http://<IP>/EvansGUI/run.html` (Chrome/Firefox; IE no vale).
- **Red**: el proyector necesita una IP en la subred del puerto CTRL (GUI) y
  otra en la del DATA (contenido). Si la app está solo en la red de gestión, no
  verá el share.
- Automatización del proyector: TCP 53595 con contraseña.

### 2.6 Christie

- FTP del IMB en **21**; del proyector en **2121** (manual IMB-S4).
- *Remote ingest*: solo lo inicia el IMB o un TMS con su API. En la práctica:
  dejar el fichero donde el IMB lo espera, o usar su web.
- **IMB-S4**: carga de KDMs desde la web (*Content → Keys → Load keys*). En
  modelos antiguos, USB en el puerto de ingest del IMB.
- Automatización del proyector: TCP 5000 (API serie sobre TCP, p. ej. `(PWR?)`).
- **Trampa**: con el proyector en standby el IMB no ingesta. Hay que activar
  «IMB Powered in Standby Mode».

### 2.7 Genérico / TMS

Cualquier TMS acepta FTP a una ruta configurable (lo más universal), SMB a una
carpeta compartida, o HTTP PUT/POST a un endpoint propio. **Es el fallback
universal**: si el fabricante no expone nada, siempre queda «dejar el fichero
donde el TMS lo recoja».

---

## 3. Estándares que sí existen

| Estándar | Qué es | Para qué sirve |
|---|---|---|
| SMPTE ST 430-1 | Formato del KDM | Parsear `MessageId`, `Recipient`, `CompositionPlaylistId` y validez |
| SMPTE ST 430-2 | Certificados D-cinema | Extraer `X509SerialNumber` y `X509SubjectName` |
| SMPTE ST 430-3 | ETM (sobre XML) | Envoltorio y firma |
| SMPTE ST 430-9 | KDM Bundle (KDMb) | Un `.tar` con `CATALOG` + `CONTENT/` |
| SMPTE ST 430-16 | E-FLM | Publicar los certificados del cine al distribuidor |
| ISDCF Doc 8 | Theatre Key Retrieval (TKR) | El equipo hace GET con el thumbprint de su certificado y recibe un `.tar` de KDMs |
| FLM-x | Facility List Message | Alternativa a TKR para pedir claves |

**TKR en dos líneas**: el CPL lleva en `<Issuer>` la URL base; el equipo añade el
thumbprint hex de su certificado, hace GET, recibe `application/tar`,
descomprime e ingesta. Con TKR, una app puede **pedir** claves, no solo
repartirlas.

---

## 4. Arquitectura de autoconfiguración

Objetivo: el operador introduce **una subred** y la app descubre los equipos,
los identifica, les saca el certificado y propone la configuración de entrega.
Cero tecleo de puertos.

```
1. Barrido de subred (ICMP + TCP a puertos conocidos)
2. Fingerprint de protocolo (handshake por puerto)  → fabricante + modelo
3. Identidad (serie, nombre, sala)
4. Certificado (lectura nativa o petición al operador) → serie X.509 + subject
5. Emparejamiento KDM ↔ equipo (X509SerialNumber / CN)
6. Elección automática del método (el más nativo que funcione)
7. Verificación (listar KDMs en el equipo y comparar)
```

**Puntuación de confianza** (evita entregar a ciegas):

| Evidencia | Puntos |
|---|---|
| Puerto abierto | 10 |
| Banner / handshake correcto | 40 |
| Identidad leída (serie + modelo) | 25 |
| Certificado leído | 25 |
| Confirmación manual del operador | 100 |

`< 50` cuarentena (no se le envía nada) · `≥ 75` propuesta automática ·
`100` activo.

**Selección del método**: API nativa si existe → si no, FTP/SMB → si no, TMS
intermedio → si nada, «requiere intervención» y aviso. **Nunca** caer de API
nativa a FTP en silencio: registrar el motivo.

**Contrato de adaptador** (equivalente Python del `IMediaServerAdapter`):

```
Probe(ip)            → ¿es de mi marca? ¿qué modelo?
Identity()           → modelo, serie, versión
Certificate()        → PEM del equipo
ListKdms()           → qué claves tiene dentro
Deliver(kdm)         → entregar, devolviendo un handle
Status(handle)       → cómo va
IsPresent(messageId) → ¿está ya dentro?
Delete(messageId)    → borrar (opcional)
```

Cada adaptador declara sus **capacidades**; la interfaz muestra lo que **no**
puede hacer y por qué («esto se hace en el servidor»).

---

## 5. Modelo de datos mínimo

Ya implementado en CineKey (tablas `screens`, `certificates`, `kdms`,
`deliveries`), con estas diferencias respecto al modelo ideal:

- Falta `capabilities` y `confidence` por equipo.
- Falta `Certificate.Source` explícito (`read` / `imported` / `email`).
- Falta `Kdm.RecipientSerialNumber` como columna (se usa el CN del certificado).
- Falta `DeliveryJob.NextAttemptAt` (hoy se calcula con la edad del intento).

Índices que importan: `Kdm.MessageId` (idempotencia), `Certificate.SerialNumber`,
`Device.Serial`.

---

## 6. Notas de implementación en Windows

- **Firewall**: el servidor FTP temporal (para GDC) necesita regla de entrada;
  en redes de proyección suele estar bloqueado. Detectarlo y avisar antes.
- **Hora**: los KDM son UTC. Usar siempre instantes con zona y validar contra la
  hora del equipo (los servidores tienen reloj seguro).
- **Antivirus**: escanea los `.xml` al escribirlos y puede romper la firma.
  Excluir la carpeta de staging.
- **Rutas largas**: activar `LongPathsEnabled`; los nombres de KDM son largos.
- **Codificación**: los KDM son UTF-8, a veces con BOM. **Nunca reescribir el
  fichero**: copiarlo byte a byte.
- **Secretos**: DPAPI (ya usado para contraseñas de correo y FTP).

---

## 7. Máquina de estados de una entrega

```
Received --parse ok--> Matched --target ok--> Queued
   |                      |
   |                      +-- sin destino --> Unmatched (avisa)
   +-- parse error --> Invalid (cuarentena)

Queued --> Running --ok--> Delivered --verify--> Verified
              |
              +-- error recuperable --> Retrying --> (vuelve a Running)
              +-- error permanente  --> Failed (avisa)
```

Reglas:

1. **Idempotencia por `MessageId`**: si ya está `Verified` en ese equipo, no se
   reenvía.
2. Antes de enviar, comprobar si el equipo ya lo tiene. Evita duplicados y
   detecta reingestas.
3. Reintento con espera creciente y un tope configurable.
4. **Ventana nocturna**: no marcar fallo a las 03:00 si el equipo está apagado;
   esperar a la mañana.
5. **Verificación separada del envío**: «enviado» no es «instalado».

---

## 8. Seguridad

- Un KDM lleva claves cifradas para un equipo concreto: no es secreto crítico,
  pero no debe filtrarse. No meterlo en logs.
- **Nunca** registrar el contenido del XML; solo metadatos (`MessageId`, CPL,
  fechas, destinatario).
- Validar que el `Recipient` coincide con el certificado del equipo destino
  **antes** de enviar. Es el error número 1 en producción.
- Rechazar certificados caducados al importarlos.
- Si el certificado del equipo **cambia** (cambio de media block), no
  sobrescribir: avisar. Todas las claves anteriores dejan de servir.

---

## 9. Estado de cada marca en CineKey

| Marca | Certificado | Entrega | Verificación | Notas |
|---|---|---|---|---|
| **Dolby / Doremi** | ✅ del equipo (SOAP 8080) + portal por serie | ✅ SOAP `sendLicense` | ✅ `getLicenseLoadState` | Probado en sala real (CAT745) |
| **GDC** | ✅ del equipo (49153) | ✅ `INGEST_FILE` + FTP/HTTP intermedio | ✅ `GET_KDM_LIST` | Probado en sala real (SR-1000) |
| **Barco** | ⬜ manual (la web da el PEM) · serie/versión por SNMP `[OK]` | ⚠️ FTP 43750 configurado, sin probar | ⬜ | Falta equipo para probar |
| **Qube** | ⚠️ SOAP `GetDeviceCertificate` (documentado, sin probar) · o «Download Certificate Chain» | ⚠️ FTP/HTTP configurado, sin probar | ⬜ | Falta equipo para probar |
| **Sony** | ⬜ manual | ⚠️ FTP/SMB *hot folder* configurado, sin probar | ⬜ | Falta equipo para probar |
| **Christie** | ⬜ manual | ⚠️ FTP 21 / web del IMB configurado, sin probar | ⬜ | Falta equipo para probar |
| **TMS genérico** | — | ✅ FTP | ⬜ (el TMS no siempre lo dice) | La vía universal |

**Cómo se completa esta tabla**: con un equipo real en cabina, o con un
**informe de diagnóstico** enviado por un usuario (ver §10).

---

## 10. Informe de diagnóstico (colaboración de usuarios)

Cuando una marca no funciona, el usuario pulsa **«Informar de un equipo que no
funciona»** en la ficha de la sala. CineKey recoge **solo lo necesario para
implementar esa marca** y lo guarda en un `.zip`:

- IP de la sala, marca y modelo según la ficha **y** según lo que contesta el
  equipo (SNMP: `sysDescr`, `sysName`, `sysObjectID`, ubicación, versión).
- Puertos abiertos de **ese** equipo y el banner de cada uno.
- Qué contestó a cada intento, con el mensaje de error real:
  - **Qube 8080**: SOAP `GetPlayerInfo` → fabricante, modelo, serie y versión.
  - **GDC 49153**: `HEARTBEAT`, `GET_SERVER_INFO`, `GET_SUPPORTED_COMMANDS`.
  - **Dolby 8080**: SOAP de estado.
  - **Doremi 11730**: si habla KLV.
  - **FTP de cada marca**: 21 (Christie IMB, Sony, TMS), 2121 (proyector
    Christie), 43750 (Barco ICMP), 990 (FTPS). Se prueba **sin contraseña**:
    lo que interesa es si el servidor contesta y qué banner da.
  - **Control por socket de cada marca**: 1173 / 43680 / 43728 (Barco S1/S2),
    43748 / 43758 (Barco ICMP), 49152 / 49153 / 49155 (GDC), 5000 (Christie
    serie · Qube), 53595 (Sony).
  - **Identidad por la MIB del fabricante**: serie, modelo y versión de GDC
    (`28713`) y Barco (`12612`) por SNMP.
  - **Su web** en 80, 443, 8080, 8081, 8088 y 8443: título, `Server:` y, si no
    hay título, el principio del HTML.
- Versión de CineKey, sistema operativo y método de entrega elegido.

**No incluye**: correos, contraseñas, certificados completos (solo CN y
validez), la base del cine ni la lista de salas. El `.zip` se abre para que el
usuario lo revise antes de enviarlo, y él decide si lo manda.

---

## 11. Fuentes

- «GDC DSR Server Network Control Protocol v2.2» (GDC Technology) y
  `github.com/1105821037/CineTMS` → `gdc_dosc.md`.
- WSDL del servicio SOAP de Dolby (`dcinema/ws/smi/v1`), usado por
  `app/core/player_certs.py` y `app/core/delivery.py`.
- Manuales: Barco ICMP/ICMP-X, Christie IMB-S2/S3/S4, Sony SRX/XCT, Qube XP.
- `jamiegau/cinema-nmap-scripts` — en concreto `cinema-qube-player-XPD.nse`
  (SOAP `GetPlayerInfo` en 8080, con `SOAPAction`
  `…/IStatusService/GetPlayerInfo`), `cinema-barco-player.nse` (SOAP 1.2 en
  HTTPS 43758) y `cinema-barco-projector.nse` (SNMP `12612` y REST
  `/rest/system/modelname` en SP2K/SP4K), `cinema-christie-projector.nse`
  (serie por TCP 5000) y `cinema-gdc-player.nse` (SNMP `28713`).
- Manuales consultados para el informe: Sony SRX-R515P (KDM por carpeta de red
  y *hot folder*), Qube XP-E (ingesta por http / ftp / CIFS y «Add Key»).
- `bdav-dev/kdm-finder`,
  `dolby-ims3000-ha`, `qubecinema/wire-api`.
- Referencia interna: `docs/referencia-kdm-sistemas-reales.md`.
