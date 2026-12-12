# CineKey - gestión de KDM para cines digitales.
# Copyright (C) 2026  CineKey authors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Casado de un KDM con una sala: por CN (certificado) y por texto del correo.

Orden de preferencia:
  1. CN del certificado destino (X509SubjectName) — el método fiable.
  2. Número de serie de la sala mencionado en el asunto/cuerpo del correo.
  3. Nombre de la sala mencionado como palabra entera (solo si es inequívoco).

Los métodos 2 y 3 solo se usan si coinciden con **una única** sala.
"""

from __future__ import annotations

import re

from app.db import Database

_SPLIT = re.compile(r"[^A-Za-z0-9]+")


def _serial_variants(serial: str) -> list[str]:
    """'CAT745-7306' → ['CAT745-7306', '7306'] (la cola si tiene 4+ dígitos)."""
    serial = (serial or "").strip()
    if not serial:
        return []
    variants = [serial]
    tail = [p for p in _SPLIT.split(serial) if p][-1] if _SPLIT.split(serial) else ""
    if len(tail) >= 4 and tail.upper() != serial.upper():
        variants.append(tail)
    return variants


def _unique_screen(candidates: list) -> object | None:
    if len(candidates) == 1:
        return candidates[0]
    return None


def _same_dnq(stored_pem: str, target_dnq: str) -> bool:
    """¿El dnQualifier del KDM es el del certificado guardado de la sala?"""
    from app.core import certs  # noqa: PLC0415 - import perezoso

    target = (target_dnq or "").strip()
    if not target:
        return False
    stored = certs.dn_qualifier_from_pem(stored_pem)
    return bool(stored) and stored.upper() == target.upper()


def find_screen_by_dnq(db: Database, target_dnq: str):
    """Sala cuyo certificado guardado tiene ese dnQualifier (si es única)."""
    target = (target_dnq or "").strip()
    if not target:
        return None
    hits = [
        screen for screen in db.list_screens()
        if _same_dnq(str(screen["cert_pem"] or ""), target)
    ]
    return _unique_screen(hits)


def find_screen_by_text(db: Database, text: str):
    """Busca la sala por serie/nombre en el texto del correo (si es inequívoca)."""
    text = (text or "").strip()
    if not text:
        return None
    up = text.upper()

    # 1) número de serie completo o su cola (p. ej. '7306')
    hits: list = []
    for screen in db.list_screens(enabled_only=True):
        for variant in _serial_variants(str(screen["serial"] or "")):
            if variant.upper() in up:
                hits.append(screen)
                break
    unique = _unique_screen(hits)
    if unique is not None:
        return unique
    if hits:
        return None  # ambiguo: dos salas mencionadas o serie repetida

    # 2) nombre de la sala como palabra entera (mínimo 4 caracteres)
    hits = []
    for screen in db.list_screens(enabled_only=True):
        name = str(screen["name"] or "").strip()
        if len(name) >= 4 and re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE):
            hits.append(screen)
    # Solo si el nombre apunta a una única sala: dos nombres presentes en el
    # mismo correo no permiten decidir y es mejor dejarlo sin casar.
    return _unique_screen(hits)


def match_screen(db: Database, target_cn: str, mail_text: str,
                 target_dnq: str = ""):
    """Devuelve (sala, método) con ('cn'|'dnq'|'text'|None).

    El método **no** dice a qué equipo hay que entregar: un KDM puede traer el
    CN de otro equipo (el distribuidor copió el certificado de la sala de al
    lado) y el CN casa con una sala que no es la suya. Para entregar se usa
    `delivery_screen()`, que manda lo que dice el propio KDM.
    """
    screen = db.find_screen_by_cn(target_cn)
    if screen is not None:
        return screen, "cn"
    screen = find_screen_by_dnq(db, target_dnq)
    if screen is not None:
        return screen, "dnq"
    screen = find_screen_by_text(db, mail_text)
    if screen is not None:
        return screen, "text"
    return None, None


#: Marcas que se entregan por el protocolo del equipo, no por carpeta.
NATIVE_VENDORS = ("dolby", "doremi", "gdc")


def _is_native(screen) -> bool:
    vendor = str(screen["vendor"] or "").lower()
    return any(name in vendor for name in NATIVE_VENDORS)


def _same_cn(a: str, b: str) -> bool:
    """¿Son el mismo CN? Los separadores pueden variar entre correos y equipos."""
    def norm(value: str) -> str:
        return re.sub(r"[^A-Z0-9]", "", (value or "").upper())
    return bool(norm(a)) and norm(a) == norm(b)


def _certificados_que_tiene_el_equipo(screen) -> list[str]:
    """Todos los CN que el equipo de esa sala declara como suyos."""
    from app.core import cert_sources  # noqa: PLC0415 - import perezoso

    try:
        result = cert_sources.from_player(
            screen["vendor"], screen["ip"],
            auditorium=str(screen["auditorium"] or ""),
        )
    except Exception:  # noqa: BLE001 - si no se puede leer, no se adivina
        return []
    cns = [str(result.cn or "").strip()]
    cns += [str(cn or "").strip() for cn in (result.all_cns or [])]
    return [cn for cn in cns if cn]


def delivery_screen(db: Database, kdm_row, matched_screen):
    """Sala **a la que de verdad** se entrega el KDM.

    Devuelve `(sala, aviso)`:

    · Si el KDM ya trae `target_screen_id`, se usa esa sala.
    · Si no, y la sala casada es nativa (Dolby/Doremi/GDC), se lee del equipo
      de esa sala el CN de su certificado. Si no coincide con el del KDM, el
      KDM **no es de esa sala**: se busca la sala cuyo CN sí coincide y se
      entrega a esa. Si ninguna coincide, no se entrega (y se avisa).
    · Si la sala casada es de carpeta/FTP (Barco, Sony, TMS…), se entrega a
      ella: ahí el certificado no dice a qué equipo va.

    El segundo valor es el aviso para el registro (vacío si todo cuadra).
    """
    def field(name: str) -> str:
        """Un campo de la fila, si la fila lo trae (bases antiguas, sin migrar)."""
        try:
            return str(kdm_row[name] or "") if kdm_row is not None else ""
        except (IndexError, KeyError):
            return ""

    if field("target_screen_id").isdigit():
        screen = db.get_screen(int(field("target_screen_id")))
        if screen is not None:
            return screen, ""

    target_cn = field("target_cn").strip()
    target_dnq = field("target_dnq").strip()
    if matched_screen is None:
        return None, ""

    if not target_cn or not _is_native(matched_screen):
        return matched_screen, ""

    # La sala casada entrega por protocolo: el CN del KDM tiene que ser uno de
    # los del equipo. Ojo: un Dolby (CAT745) tiene **dos** certificados —el del
    # Security Manager y el del Show Store— y el KDM puede venir con
    # cualquiera de los dos; mirar solo el primero daba falsos positivos.
    own_cns = _certificados_que_tiene_el_equipo(matched_screen)
    if not own_cns or any(_same_cn(cn, target_cn) for cn in own_cns):
        return matched_screen, ""
    # Mismo equipo con otro CN (renombrado o renovado): el dnQualifier del
    # certificado guardado lo identifica sin depender del CN.
    if _same_dnq(str(matched_screen["cert_pem"] or ""), target_dnq):
        return matched_screen, ""
    own_cn = own_cns[0]

    # El KDM no es de esta sala. ¿De cuál?
    other = db.find_screen_by_cn(target_cn)
    if other is None:
        other = find_screen_by_dnq(db, target_dnq)
    if other is not None and other["id"] != matched_screen["id"]:
        return other, (
            f"El KDM trae el certificado de «{other['name']}», no el de "
            f"«{matched_screen['name']}»: se entrega a «{other['name']}»."
        )

    return None, (
        f"El KDM trae el certificado de otro equipo: «{target_cn}» no es el "
        f"de «{matched_screen['name']}» (que es «{own_cn}»). No se entrega "
        "hasta asignarlo a su sala."
    )
