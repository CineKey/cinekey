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
"""Parser de KDM (SMPTE 430-3 e interop Digicine).

Extrae los datos que necesitamos para casar el KDM con una sala:
  · CPL-UUID, título de la película, validez (desde/hasta)
  · CN del certificado destino (X509SubjectName)

Es deliberadamente tolerante: recorre todos los elementos del XML y se queda
con el primero de cada nombre local, sin depender del namespace concreto.
"""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from app.core.certs import dn_qualifier_from_subject


@dataclass
class KdmInfo:
    kdm_uuid: str = ""
    cpl_uuid: str = ""
    title: str = ""
    issue_date: str = ""
    valid_from: str = ""
    valid_to: str = ""
    target_cn: str = ""
    target_dnq: str = ""
    parse_ok: bool = False
    error: str = ""


_URN = re.compile(r"urn:uuid:([0-9a-fA-F-]{36})", re.I)
_CN = re.compile(r"(?:^|,)\s*CN\s*=\s*([^,]+)", re.I)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _clean_uuid(value: str) -> str:
    value = (value or "").strip()
    m = _URN.search(value)
    if m:
        return m.group(1).lower()
    if re.fullmatch(r"[0-9a-fA-F-]{36}", value):
        return value.lower()
    return ""


def _cn_from_subject(subject: str) -> str:
    subject = (subject or "").strip()
    if not subject:
        return ""
    m = _CN.search(subject)
    if m:
        return m.group(1).strip().strip('"')
    if subject.upper().startswith("CN="):
        return subject[3:].strip()
    # A veces el CN es el valor completo sin prefijo
    return subject


def looks_like_kdm(xml_bytes: bytes) -> bool:
    """Comprobación rápida de que el XML es un KDM."""
    head = xml_bytes[:4096].decode("utf-8", errors="ignore").lower()
    if "keydeliverymessage" in head:
        return True
    if "contentkeydata" in head and "recipient" in head:
        return True
    # Un KDM puede venir como raíz <KDM> en variantes antiguas
    return "<kdm" in head


def parse_kdm(xml_bytes: bytes, fallback_filename: str = "") -> KdmInfo:
    info = KdmInfo()
    if not xml_bytes or not xml_bytes.strip():
        info.error = "Fichero vacío"
        return info

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        info.error = f"XML no válido: {exc}"
        return info

    found: dict[str, str] = {}
    cn_subject = ""
    for elem in root.iter():
        name = _local(elem.tag)
        # Las fechas vienen como NotValidBefore/NotValidAfter (SMPTE) o como
        # ContentKeysNotValidBefore/ContentKeysNotValidAfter (variantes reales).
        if name.endswith("NotValidBefore"):
            key = "NotValidBefore"
        elif name.endswith("NotValidAfter"):
            key = "NotValidAfter"
        else:
            key = name
        if key in (
            "CompositionPlaylistId", "CompositionPlaylistTitleText", "ContentTitleText",
            "IssueDate", "NotValidBefore", "NotValidAfter", "Id", "X509SubjectName",
        ):
            text = (elem.text or "").strip()
            if not text:
                continue
            if name == "X509SubjectName" and not cn_subject:
                cn_subject = text
            elif key not in found:
                found[key] = text

    info.cpl_uuid = _clean_uuid(found.get("CompositionPlaylistId", ""))
    info.kdm_uuid = _clean_uuid(found.get("Id", ""))
    info.title = found.get("CompositionPlaylistTitleText") or found.get("ContentTitleText", "")
    info.issue_date = found.get("IssueDate", "")
    info.valid_from = found.get("NotValidBefore", "")
    info.valid_to = found.get("NotValidAfter", "")
    info.target_cn = _cn_from_subject(cn_subject)
    info.target_dnq = dn_qualifier_from_subject(cn_subject)

    if not info.cpl_uuid and not info.target_cn:
        info.error = "No se encontró CPL ni certificado destino: ¿es un KDM?"
        return info

    if not info.kdm_uuid:
        # Identificador estable para poder deduplicar: sale de los datos del
        # propio KDM, nunca del nombre del fichero (ese cambia en cada pase).
        seed = "|".join([info.cpl_uuid, info.target_cn, info.valid_from,
                         info.valid_to]).encode("utf-8", errors="ignore")
        info.kdm_uuid = hashlib.sha1(seed).hexdigest()

    info.parse_ok = True
    return info
