"""Сборка ядра: хранилище + фасад. Никаких продуктовых решений."""

from __future__ import annotations

from hellen_axis.psi.application import Application
from hellen_axis.psi.context import Context
from hellen_axis.psi.contracts.delta import DeltaResolver, IStorageEngine
from hellen_axis.psi.contracts.sigma import LoggingConfig, setup_logging
from hellen_axis.psi.core import Core


def build_core(storage: IStorageEngine | None = None) -> Core:
    """Собрать ядро.

    `storage` позволяет подставить любой бэкенд (плагин) — ядро не знает,
    какой именно. По умолчанию — эталонное in-memory хранилище (ADR-0013):
    ядро обязано работать без файлов, сети и конфигурации.
    """
    return Core(storage=storage or DeltaResolver().make_memory_storage())


def build_application(level: str = "INFO") -> Application:
    """Собрать каркасное приложение: контекст и журналирование."""
    context = Context()
    setup_logging(LoggingConfig(level=level))
    return Application(context)


__all__ = ["build_application", "build_core"]
