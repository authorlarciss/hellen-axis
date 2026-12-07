"""Миграции схемы как данные и чистая функция (контракт 9).

Миграция — шаг `from_version → to_version` с функцией преобразования.
Функция чистая: не читает и не пишет; бэкенд сохраняет результат через
`set_schema`. Неизвестный шаг — явная ошибка, а не «оставим как есть».
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from hellen_axis.psi.contracts.alpha import StorageSchema


@dataclass(frozen=True, slots=True)
class SchemaMigration:
    """Один шаг миграции схемы."""

    from_version: int
    to_version: int
    transform: Callable[[StorageSchema], StorageSchema]

    def __post_init__(self) -> None:
        if self.from_version < 1 or self.to_version <= self.from_version:
            raise ValueError("schema migration must move to a higher positive version")


class SchemaMigrationError(ValueError):
    """Цепочка миграций не покрывает запрошенную версию."""


def migrate_schema(
    schema: StorageSchema,
    target_version: int,
    migrations: Iterable[SchemaMigration],
) -> StorageSchema:
    """Применить цепочку миграций от `schema.version` до `target_version`.

    Понижение версии не поддерживается: это отдельное решение, а не
    случайная операция. Каждый шаг обязан вернуть схему своей версии;
    иначе цепочка считается противоречивой.
    """
    if isinstance(target_version, bool) or not isinstance(target_version, int):
        raise TypeError("target_version must be an integer")
    if target_version < schema.version:
        raise SchemaMigrationError(
            f"cannot downgrade schema from {schema.version} to {target_version}"
        )

    steps: dict[int, SchemaMigration] = {}
    for migration in migrations:
        if migration.from_version in steps:
            raise SchemaMigrationError(f"duplicate migration from version {migration.from_version}")
        steps[migration.from_version] = migration

    current = schema
    while current.version < target_version:
        step = steps.get(current.version)
        if step is None:
            raise SchemaMigrationError(f"no migration from version {current.version}")
        migrated = step.transform(current)
        if migrated.version != step.to_version:
            raise SchemaMigrationError(
                f"migration {step.from_version}->{step.to_version} returned "
                f"version {migrated.version}"
            )
        if migrated.version > target_version:
            raise SchemaMigrationError(
                f"migration {step.from_version}->{step.to_version} overshoots "
                f"target {target_version}"
            )
        current = migrated

    return current


__all__ = ["SchemaMigration", "SchemaMigrationError", "migrate_schema"]
