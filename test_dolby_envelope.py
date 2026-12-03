"""Prueba: sobre SOAP de `sendLicense` y motivo real de los fallos.

Regresión del bug que rechazaba toda KDM en un CAT745:

  · el esquema de Dolby no fija `elementFormDefault`, así que
    `keyDeliveryMessage` va **sin** espacio de nombres. CineKey lo mandaba
    cualificado (`<v1:keyDeliveryMessage>`), el servidor no lo mapeaba, el
    campo llegaba a `null` y devolvía
    «java.lang.IllegalArgumentException: null or empty reason» en vez de
    entregar la KDM.

También comprueba que el motivo que ve el operador incluye el `<reason>`
concreto del `<detail>` («SAX error parsing key xml»), no solo el faultstring
genérico («sendLicense failure»).
"""

from __future__ import annotations

import io
import re
import urllib.error

from app.core import delivery

KDM = '<?xml version="1.0"?><KDM>hola &amp; adiós</KDM>'

DOLBY_BUSY = (
    "<env:Fault><faultcode>env:Server</faultcode>"
    "<faultstring>Could not send license</faultstring><detail>"
    "<ns1:fault xmlns='http://www.dolby.com/dcinema/ws/smi/v1/schemas/fault'"
    " xsi:type='BusyFailure'>"
    "<reason>A device/component required for this operation was busy</reason>"
    "<operationName>sendLicense</operationName></ns1:fault></detail></env:Fault>"
)

DOLBY_SAX = (
    "<env:Fault><faultcode>env:Server</faultcode>"
    "<faultstring>sendLicense failure</faultstring><detail>"
    "<ns1:fault xsi:type='OperationFailed'>"
    "<reason>SAX error parsing key xml </reason></ns1:fault></detail></env:Fault>"
)


class FakeResponse:
    def __init__(self, body: str) -> None:
        self._body = body.encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc) -> bool:
        return False


class Recorder:
    """Sustituye a `urlopen` y guarda el sobre que manda CineKey."""

    def __init__(self, reply) -> None:
        self.reply = reply
        self.envelopes: list[str] = []
        self.requests: list = []
        self.calls = 0

    def __call__(self, request, timeout=0):
        self.calls += 1
        self.envelopes.append(request.data.decode("utf-8"))
        self.requests.append(request)
        if isinstance(self.reply, Exception):
            raise self.reply
        if callable(self.reply):
            return self.reply(self.calls)
        return self.reply


def http_error(body: str) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "http://192.168.1.81:8080/x", 500, "Error Interno del Servidor",
        {}, io.BytesIO(body.encode("utf-8")),
    )


def raiser(body: str):
    """Crea una HTTPError **nueva** en cada intento.

    El cuerpo de un HTTPError vive en un BytesIO que se consume al leerlo:
    si se reutiliza la misma instancia, el segundo reintento llega vacío.
    """
    def _call(_attempt: int):
        raise http_error(body)
    return _call


def main() -> int:
    problems: list[str] = []
    screen = {"ip": "192.168.1.81"}
    original_urlopen = delivery.urllib.request.urlopen
    original_retries = delivery.RETRIES

    # --- 1. la forma del sobre -------------------------------------------
    rec = Recorder(FakeResponse(
        "<env:Envelope><env:Body><ns2:sendLicenseResponse>"
        "<licenseId>urn:uuid:f0d3ce88-2310-400a-a72b-92e74e41cb70</licenseId>"
        "</ns2:sendLicenseResponse></env:Body></env:Envelope>"
    ))
    delivery.urllib.request.urlopen = rec
    try:
        detail = delivery._dolby_send_license(screen, KDM)
    finally:
        delivery.urllib.request.urlopen = original_urlopen

    if "licenseId urn:uuid:f0d3ce88" not in detail:
        problems.append(f"no se devuelve el licenseId: {detail}")

    env = rec.envelopes[0]
    if "<v1:sendLicenseRequest>" not in env:
        problems.append("la raíz no va cualificada con v1: (namespace v1_1)")
    if "<v1:keyDeliveryMessage>" in env:
        problems.append(
            "keyDeliveryMessage sigue cualificado: el equipo lo ignora y "
            "responde «null or empty reason»"
        )
    if not re.search(r"<keyDeliveryMessage><!\[CDATA\[", env):
        problems.append("el KDM no va dentro de un CDATA")
    if "hola &amp; adiós" not in env:
        problems.append("el contenido del KDM se corrompió")
    if "xmlns:v1=\"http://www.dolby.com/dcinema/ws/smi/v1_1\"" not in env:
        problems.append("falta el namespace v1_1 de la raíz")

    req = rec.requests[0]
    if not req.full_url.endswith(
        "/dcinema/ws/smi/v1/LicenseManagementService"
    ):
        problems.append(f"URL equivocada: {req.full_url}")
    print(f"  cabeceras: {req.headers}")
    action = req.get_header("SOAPAction") or req.headers.get("Soapaction")
    if action != f'"{delivery.SOAP_SEND_ACTION}"':
        problems.append(f"SOAPAction equivocada: {action!r}")
    print(f"detalle: {detail}")

    # --- 2. un `]]>` literal no rompe el CDATA ---------------------------
    rec2 = Recorder(FakeResponse("<r><licenseId>u</licenseId></r>"))
    delivery.urllib.request.urlopen = rec2
    try:
        delivery._dolby_send_license(screen, "<a>]]> </b>")
    finally:
        delivery.urllib.request.urlopen = original_urlopen
    if "]]]]><![CDATA[>" not in rec2.envelopes[0]:
        problems.append("no se escapa el `]]>` dentro del CDATA")

    # --- 3. motivo real de la fault de Dolby ------------------------------
    got = delivery._soap_fault_reason(DOLBY_SAX)
    print(f"fault Dolby: {got}")
    if "SAX error parsing key xml" not in got:
        problems.append(f"no se ve el motivo concreto: {got!r}")
    if "sendLicense failure" not in got:
        problems.append(f"se pierde el faultstring genérico: {got!r}")

    err = http_error(DOLBY_SAX)
    text = delivery._soap_error_text(err)
    print(f"HTTP 500  : {text}")
    if "SAX error parsing key xml" not in text:
        problems.append(f"_soap_error_text no saca el reason: {text!r}")
    if "500" not in text:
        problems.append(f"_soap_error_text pierde el código HTTP: {text!r}")

    # --- 4. un fault genérico de otro fabricante sigue leyéndose ---------
    plain = "<Fault><faultstring>server busy</faultstring></Fault>"
    if "server busy" not in delivery._soap_fault_reason(plain):
        problems.append("no se lee un faultstring sin <reason>")

    # --- 5. «busy» se reintenta; un error de parseo no -------------------
    delivery.RETRIES = 2
    rec3 = Recorder(raiser(DOLBY_BUSY))
    delivery.urllib.request.urlopen = rec3
    try:
        try:
            delivery._dolby_send_license(screen, KDM)
            problems.append("un BusyFailure debe lanzar error")
        except RuntimeError as exc:
            print(f"busy      : {exc}")
            if "busy" not in str(exc).lower():
                problems.append(f"el detalle no conserva «busy»: {exc}")
            if rec3.calls != 2:
                problems.append(f"BusyFailure debe reintentarse ({rec3.calls})")
    finally:
        delivery.urllib.request.urlopen = original_urlopen
        delivery.RETRIES = original_retries

    delivery.RETRIES = 1
    rec4 = Recorder(raiser(DOLBY_SAX))
    delivery.urllib.request.urlopen = rec4
    try:
        try:
            delivery._dolby_send_license(screen, KDM)
            problems.append("un SAX error debe lanzar error")
        except RuntimeError:
            if rec4.calls != 1:
                problems.append(
                    f"un error de parseo no debe reintentarse ({rec4.calls})"
                )
    finally:
        delivery.urllib.request.urlopen = original_urlopen
        delivery.RETRIES = original_retries

    # --- 6. el fallo opaco de siempre queda explicado --------------------
    opaque = (
        "<env:Fault><faultcode>env:Server</faultcode>"
        "<faultstring>java.lang.IllegalArgumentException: null or empty reason"
        "</faultstring></env:Fault>"
    )
    print(f"opaco     : {delivery._soap_error_text(http_error(opaque))}")

    if problems:
        for p in problems:
            print(f"FALLO: {p}")
        return 1
    print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
