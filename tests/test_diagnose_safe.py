"""R2: el informe conserva ftp_tls y sigue sin llevar credenciales."""

from app.core import diagnose


def test_safe_screen_keeps_ftp_tls_and_drops_password():
    safe = diagnose.safe_screen(
        {"name": "Sala 1", "ftp_tls": 1, "ftp_password": "secreto"}
    )
    assert safe["ftp_tls"] == 1
    assert "ftp_password" not in safe
