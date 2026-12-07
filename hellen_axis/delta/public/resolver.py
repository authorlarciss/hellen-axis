"""Публичный резолвер модуля delta: фабрика эталонного хранилища."""

from __future__ import annotations

from pathlib import Path

from hellen_axis.delta.public.interfaces import IStorageEngine
from hellen_axis.psi.contracts.alpha import StorageSchema


class DeltaResolver:
    """Фабрика бэкендов модуля delta."""

    def make_memory_storage(self, schema: StorageSchema | None = None) -> IStorageEngine:
        """Эталонный in-memory бэкенд (ADR-0013)."""
        # Lazy import: psi не должен тянуть реализацию при импорте контрактов.
        from hellen_axis.delta._internal.memory import MemoryStorage

        return MemoryStorage(schema=schema)

    def make_json_storage(
        self, root: Path | str, schema: StorageSchema | None = None
    ) -> IStorageEngine:
        """JSON-снимок в каталоге; байты артефактов — файлами."""
        from hellen_axis.delta._internal.json_storage import JsonStorage

        return JsonStorage(root, schema=schema)

    def make_sqlite_storage(
        self, path: Path | str, schema: StorageSchema | None = None
    ) -> IStorageEngine:
        """Durable-снимок в SQLite."""
        from hellen_axis.delta._internal.sqlite_storage import SqliteStorage

        return SqliteStorage(path, schema=schema)


__all__ = ["DeltaResolver"]
