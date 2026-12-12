"""R5: el informe lleva la versión real, no «desconocida»."""

from app import VERSION
from app.core import diagnose


def test_app_version_is_not_unknown():
    assert diagnose._app_version() == VERSION
