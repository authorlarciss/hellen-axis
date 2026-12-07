"""tau/beta: миграции схемы как цепочка чистых шагов."""

from __future__ import annotations

import pytest

from hellen_axis.psi.contracts.alpha import AxisDefinition, AxisKind, StorageSchema
from hellen_axis.psi.contracts.beta import (
    SchemaMigration,
    SchemaMigrationError,
    migrate_schema,
)


def _add_axis(version: int, name: str) -> SchemaMigration:
    def transform(schema: StorageSchema) -> StorageSchema:
        return schema.with_axis(AxisDefinition(name=name, kind=AxisKind.CATEGORICAL)).with_version(
            version
        )

    return SchemaMigration(
        from_version=version - 1,
        to_version=version,
        transform=transform,
    )


def test_chain_is_applied_in_order() -> None:
    schema = StorageSchema()
    migrated = migrate_schema(schema, 3, [_add_axis(2, "a"), _add_axis(3, "b")])
    assert migrated.version == 3
    assert migrated.axis("a") is not None
    assert migrated.axis("b") is not None


def test_same_version_is_noop() -> None:
    schema = StorageSchema(version=2)
    assert migrate_schema(schema, 2, []) is schema


def test_downgrade_is_rejected() -> None:
    with pytest.raises(SchemaMigrationError, match="downgrade"):
        migrate_schema(StorageSchema(version=2), 1, [])


def test_missing_step_is_rejected() -> None:
    with pytest.raises(SchemaMigrationError, match="no migration"):
        migrate_schema(StorageSchema(), 2, [])


def test_duplicate_step_is_rejected() -> None:
    step = _add_axis(2, "a")
    with pytest.raises(SchemaMigrationError, match="duplicate"):
        migrate_schema(StorageSchema(), 2, [step, step])


def test_wrong_result_version_is_rejected() -> None:
    def transform(schema: StorageSchema) -> StorageSchema:
        return schema.with_version(3)

    step = SchemaMigration(from_version=1, to_version=2, transform=transform)
    with pytest.raises(SchemaMigrationError, match="returned version"):
        migrate_schema(StorageSchema(), 2, [step])


def test_overshoot_is_rejected() -> None:
    step = SchemaMigration(
        from_version=1,
        to_version=3,
        transform=lambda schema: schema.with_version(3),
    )
    with pytest.raises(SchemaMigrationError, match="overshoots"):
        migrate_schema(StorageSchema(), 2, [step])


def test_migration_rejects_bad_versions() -> None:
    with pytest.raises(ValueError):
        SchemaMigration(
            from_version=2,
            to_version=2,
            transform=lambda schema: schema,
        )
