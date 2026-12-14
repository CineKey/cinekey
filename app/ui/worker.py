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
"""Utilidad: ejecutar trabajo lento fuera del hilo de la interfaz."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QThread, Signal


class Worker(QThread):
    """Ejecuta una función en segundo plano y devuelve su resultado.

    Si la función acepta un argumento, se le pasa un «reporter» con el que
    puede ir publicando progreso visible en la interfaz (señal `progress`).
    """

    done = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, fn: Callable[..., Any], parent=None) -> None:
        super().__init__(parent)
        self._fn = fn
        try:
            # ¿acepta al menos un parámetro? → se le pasa el reporter
            params = [
                p for p in inspect.signature(fn).parameters.values()
                if p.kind
                in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL)
            ]
            self._wants_progress = bool(params)
        except (TypeError, ValueError):
            self._wants_progress = False

    def run(self) -> None:  # noqa: D102 - hilo de trabajo
        try:
            if self._wants_progress:
                result = self._fn(self.progress.emit)
            else:
                result = self._fn()
        except Exception as exc:  # noqa: BLE001 - se emite a la UI
            self.failed.emit(str(exc))
            return
        self.done.emit(result)


def launch(parent, fn: Callable[..., Any], on_done: Callable[[Any], None],
           on_error: Callable[[str], None] | None = None,
           on_progress: Callable[[str], None] | None = None) -> Worker:
    """Lanza `fn` en un hilo y conecta los callbacks. Devuelve el worker."""
    worker = Worker(fn, parent)
    worker.done.connect(on_done)
    if on_error:
        worker.failed.connect(on_error)
    if on_progress:
        worker.progress.connect(on_progress)

    # Se guardan referencias para que los hilos no se recojan mientras trabajan
    pool: list = getattr(parent, "_workers", None)
    if pool is None:
        pool = []
        parent._workers = pool
    pool.append(worker)
    worker.finished.connect(lambda w=worker: pool.remove(w) if w in pool else None)

    worker.start()
    return worker
