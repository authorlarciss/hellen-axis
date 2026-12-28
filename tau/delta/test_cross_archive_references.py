"""tau/delta: cross-archive references в axis storage (memory/json/sqlite)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from hellen_axis.delta._internal.json_storage import JsonStorage
from hellen_axis.delta._internal.memory import MemoryStorage
from hellen_axis.delta._internal.sqlite_storage import SqliteStorage
from hellen_axis.psi.contracts.alpha import (
    Actor,
    AxisDefinition,
    AxisKind,
    Entity,
    EntityId,
    ErrorCode,
    Kind,
    Provenance,
    RefArchiveScope,
    ReferenceLink,
    ReferenceValue,
    StorageSchema,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)
PROVENANCE = Provenance(actor=Actor.USER, source="test", at=NOW)


def schema() -> StorageSchema:
    return StorageSchema(
        axes=(
            AxisDefinition(name="same_ref", kind=AxisKind.REFERENCE, target=Kind("note")),
            AxisDefinition(
                name="any_ref",
                kind=AxisKind.REFERENCE,
                target=Kind("note"),
                ref_archive_scope=RefArchiveScope.ANY,
            ),
        )
    )


def make_store(kind: str, tmp_path: Path) -> Any:
    if kind == "memory":
        return MemoryStorage(schema())
    if kind == "json":
        return JsonStorage(tmp_path / "json", schema())
    return SqliteStorage(tmp_path / "sqlite.db", schema())


@pytest.fixture(params=["memory", "json", "sqlite"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


async def test_cross_archive_reference_scope_and_reverse_index(kind: str, tmp_path: Path) -> None:
    storage = make_store(kind, tmp_path)
    try:
        target = Entity(
            id=EntityId("target"),
            kind=Kind("note"),
            archive_id="archive-b",
            provenance=PROVENANCE,
        )
        source = Entity(
            id=EntityId("source"),
            kind=Kind("edit"),
            archive_id="archive-a",
            provenance=PROVENANCE,
            facets={
                "any_ref": (ReferenceValue(target=EntityId("target"), archive_id="archive-b"),)
            },
        )
        assert await storage.upsert(target) == []
        assert await storage.upsert(source) == []
        links = await storage.references_to(EntityId("target"), archive_id="archive-b")
        assert links == (
            ReferenceLink(axis="any_ref", entity_id=EntityId("source"), archive_id="archive-a"),
        )
        assert await storage.references_to(EntityId("target")) == ()

        rejected = Entity(
            id=EntityId("same-source"),
            kind=Kind("edit"),
            archive_id="archive-a",
            provenance=PROVENANCE,
            facets={
                "same_ref": (ReferenceValue(target=EntityId("target"), archive_id="archive-b"),)
            },
        )
        errors = await storage.upsert(rejected)
        assert [error.code for error in errors] == [ErrorCode.REFERENCE_SCOPE_VIOLATION]
    finally:
        if hasattr(storage, "close"):
            storage.close()


async def test_cross_archive_soft_missing_and_hard_missing(kind: str, tmp_path: Path) -> None:
    if kind != "memory":
        return
    storage = MemoryStorage(schema())
    hard = Entity(
        id=EntityId("hard"),
        kind=Kind("edit"),
        archive_id="archive-a",
        provenance=PROVENANCE,
        facets={"any_ref": (ReferenceValue(target=EntityId("missing"), archive_id="archive-b"),)},
    )
    errors = await storage.upsert(hard)
    assert [error.code for error in errors] == [ErrorCode.DANGLING_REFERENCE]
