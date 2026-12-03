"""Test: la confirmación de Dolby no puede dar por entregada una KDM que no
está en el equipo.

Origen del fallo (unas KDM de una sala): `sendLicense` devolvía un
`licenseId`, pero la lectura de confirmación recibía una página HTML del
propio servidor (HTTP 200, «Welcome to JBoss»). El código buscaba el
`licenseId` en ese HTML, no lo encontraba, y en el último intento seguía
adelante con un estado «—» que se tomaba como correcto: verde sin haber
comprobado nada.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.core import delivery  # noqa: E402

FALLOS: list[str] = []

HTML_JBOSS = """<html xmlns="http://www.w3.org/1999/xhtml"><head>
<title>Welcome to JBoss&trade;</title></head><body>JBoss Online
Resources</body></html>"""

SOAP_SIN_ESTADO = """<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
<soap:Body><ns:getLicenseInfosResponse
xmlns:ns="http://www.dolby.com/dcinema/ws/smi/v1_0">
<licenseInfo><licenseId>urn:uuid:AAAA</licenseId></licenseInfo>
</ns:getLicenseInfosResponse></soap:Body></soap:Envelope>"""

SOAP_OK = """<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
<soap:Body><ns:getLicenseInfosResponse
xmlns:ns="http://www.dolby.com/dcinema/ws/smi/v1_0">
<licenseInfo><licenseId>urn:uuid:AAAA</licenseId>
<licenseStatus>OK</licenseStatus></licenseInfo>
</ns:getLicenseInfosResponse></soap:Body></soap:Envelope>"""

SOAP_FUTURE = SOAP_OK.replace("<licenseStatus>OK", "<licenseStatus>FUTURE")

SCREEN = {"ip": "10.0.0.99", "name": "Sala de pruebas"}


class _Respuesta:
    def __init__(self, texto: str) -> None:
        self._texto = texto

    def read(self) -> bytes:
        return self._texto.encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


def _confirmar(cuerpo: str) -> tuple[bool, str]:
    """Llama a `_dolby_confirm` con esa respuesta. (ok, motivo)."""
    with mock.patch.object(delivery.urllib.request, "urlopen",
                           return_value=_Respuesta(cuerpo)), \
            mock.patch.object(delivery.time, "sleep", lambda _s: None):
        try:
            return True, delivery._dolby_confirm(SCREEN, "urn:uuid:AAAA")
        except RuntimeError as exc:
            return False, str(exc)


def main() -> int:
    # 1. HTML en vez de SOAP: nunca se da por entregada.
    ok, motivo = _confirmar(HTML_JBOSS)
    if ok:
        FALLOS.append("una página HTML se tomó como confirmación")
    elif "no se pudo confirmar" not in motivo:
        FALLOS.append(f"motivo poco claro para el HTML: {motivo}")
    print("  HTML de JBoss → fallo claro:", "sí" if not ok else "NO")

    # 2. SOAP que no trae el estado: tampoco.
    ok, motivo = _confirmar(SOAP_SIN_ESTADO)
    if ok:
        FALLOS.append("una respuesta SOAP sin estado se tomó como entregada")
    elif "no devolvió el estado" not in motivo:
        FALLOS.append(f"motivo poco claro sin estado: {motivo}")
    print("  SOAP sin licenseStatus → fallo:", "sí" if not ok else "NO")

    # 3. SOAP correcto: se confirma.
    ok, motivo = _confirmar(SOAP_OK)
    if not ok or "licenseStatus OK" not in motivo:
        FALLOS.append(f"una KDM correcta no se confirmó: {motivo}")
    print("  SOAP con licenseStatus OK → confirmada:", "sí" if ok else "NO")

    # 4. FUTURE sigue contando como entregada (se activa sola).
    ok, motivo = _confirmar(SOAP_FUTURE)
    if not ok or delivery.FUTURE_MARK not in motivo:
        FALLOS.append(f"FUTURE debería confirmarse como futura: {motivo}")
    print("  licenseStatus FUTURE → confirmada como futura:", "sí" if ok else "NO")

    if FALLOS:
        print("\nFALLOS:")
        for f in FALLOS:
            print("  -", f)
        return 1
    print("\nRESULTADO: OK (confirmación de Dolby sin falsos verdes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
