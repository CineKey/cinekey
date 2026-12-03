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
"""Avisos por correo (SMTP) desde la aplicación."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage

from app.config import Settings, decrypt


def smtp_configured(settings: Settings) -> bool:
    return bool(str(settings.get("smtp_host", "")).strip())


def send(settings: Settings, subject: str, body: str,
         to_address: str = "") -> str:
    """Envía un aviso. Devuelve '' si va bien o el error.

    No lanza excepción: los avisos nunca deben romper la entrega de KDM.
    """
    host = str(settings.get("smtp_host", "")).strip()
    if not host:
        return ""
    port = int(settings.get("smtp_port", 587))
    user = str(settings.get("smtp_username", "")).strip()
    token = str(settings.get("smtp_password", ""))
    password = decrypt(token) if token.startswith(("dpapi:", "xor:")) else token
    use_tls = bool(settings.get("smtp_ssl", True))
    sender = str(settings.get("smtp_from", "")).strip() or user
    recipient = (to_address or "").strip() or sender

    if not recipient:
        return "Sin destinatario (configure Remitente o el contacto de la sala)"

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=20) as smtp:
                if user:
                    smtp.login(user, password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as smtp:
                if use_tls:
                    smtp.starttls()
                if user:
                    smtp.login(user, password)
                smtp.send_message(msg)
    except Exception as exc:  # noqa: BLE001 - los avisos no deben tumbar nada
        return str(exc)
    return ""
