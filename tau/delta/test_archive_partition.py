"""tau/delta: composite archive partition (memory/json/sqlite) в axis."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from hellen_axis.delta._internal.json_storage import JsonStorage
from hellen_axis.delta._internal.memory import MemoryStorage
from hellen_axis.delta._internal.sqlite_storage import SqliteStorage
from hellen_axis.psi.contracts.alpha import (
    DEFAULT_ARCHIVE_ID,
    Actor,
    AxisDefinition,
    AxisKind,
    Entity,
    EntityId,
    Filter,
    Kind,
    Operator,
    Provenance,
    Query,
    ReferenceValue,
    StorageSchema,
)
from hellen_axis.psi.contracts.iota import entity_to_data, schema_to_data

NOW = datetime(2026, 1, 1, tzinfo=UTC)
PROVENANCE = Provenance(actor=Actor.USER, source="test", at=NOW)


def entity(entity_id: str, archive_id: str = DEFAULT_ARCHIVE_ID, **kwargs: Any) -> Entity:
    return Entity(
        id=EntityId(entity_id),
        kind=Kind("note"),
        archive_id=archive_id,
        provenance=PROVENANCE,
        **kwargs,
    )


def schema_with_reference() -> StorageSchema:
    return StorageSchema(
        axes=(AxisDefinition(name="ref", kind=AxisKind.REFERENCE, target=Kind("note")),)
    )


def make_store(kind: str, tmp_path: Path, schema: StorageSchema | None = None) -> Any:
    if kind == "memory":
        return MemoryStorage(schema)
    if kind == "json":
        return JsonStorage(tmp_path / "json", schema)
    return SqliteStorage(tmp_path / "sqlite.db", schema)


@pytest.fixture(params=["memory", "json", "sqlite"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


async def test_coexistence_get_fetch_delete_exists_defaults(kind: str, tmp_path: Path) -> None:
    storage = make_store(kind, tmp_path)
    try:
        assert await storage.upsert(entity("same", "legacy")) == []
        assert await storage.upsert(entity("same", "archive-a")) == []
        assert await storage.upsert(entity("other", "archive-a")) == []

        legacy = await storage.get(EntityId("same"))
        a = await storage.get(EntityId("same"), archive_id="archive-a")
        assert legacy is not None and legacy.archive_id == "legacy"
        assert a is not None and a.archive_id == "archive-a"

        assert [item.archive_id for item in await storage.fetch_many([EntityId("same")])] == [
            "legacy"
        ]
        assert [
            item.archive_id
            for item in await storage.fetch_many([EntityId("same")], archive_id="archive-a")
        ] == ["archive-a"]

        assert await storage.exists(EntityId("same")) is True
        assert await storage.exists(EntityId("same"), archive_id="archive-a") is True
        assert await storage.exists(EntityId("same"), archive_id="archive-b") is False

        assert [item.id for item in await storage.list_entities()] == [EntityId("same")]
        assert [item.id for item in await storage.list_entities(archive_id="archive-a")] == [
            EntityId("other"),
            EntityId("same"),
        ]
        assert len(await storage.list_entities(archive_id=None)) == 3
        assert await storage.count() == 1
        assert await storage.count(archive_id="archive-a") == 2
        assert await storage.count(archive_id=None) == 3

        assert (await storage.query(Query())).ids == (EntityId("same"),)
        assert (await storage.query(Query(archive_id="archive-a"))).ids == (
            EntityId("other"),
            EntityId("same"),
        )
        default_result = await storage.query(Query())
        assert default_result.archive_id == "legacy"
        assert default_result.keys == (("legacy", EntityId("same")),)

        by_filter = await storage.query(
            Query(all=(Filter(axis="archive_id", op=Operator.CONTAINS, values=("archive-a",)),))
        )
        assert by_filter.ids == (EntityId("other"), EntityId("same"))
        assert by_filter.archive_id is None
        assert by_filter.keys == (
            ("archive-a", EntityId("other")),
            ("archive-a", EntityId("same")),
        )

        all_result = await storage.query(
            Query(
                all=(
                    Filter(
                        axis="archive_id",
                        op=Operator.ANY_OF,
                        values=("legacy", "archive-a"),
                    ),
                )
            )
        )
        assert all_result.archive_id is None
        assert all_result.ids == (EntityId("other"), EntityId("same"), EntityId("same"))
        assert all_result.keys == (
            ("archive-a", EntityId("other")),
            ("archive-a", EntityId("same")),
            ("legacy", EntityId("same")),
        )

        assert await storage.delete(EntityId("same")) is True
        assert await storage.get(EntityId("same")) is None
        assert (await storage.get(EntityId("same"), archive_id="archive-a")) is not None
        assert await storage.delete(EntityId("same")) is False
        assert await storage.delete(EntityId("same"), archive_id="archive-a") is True
        assert await storage.exists(EntityId("same"), archive_id="archive-a") is False
        assert await storage.exists(EntityId("other"), archive_id="archive-a") is True

        if kind == "json":
            reopened = JsonStorage(tmp_path / "json")
            assert [item.id for item in await reopened.list_entities(archive_id="archive-a")] == [
                EntityId("other")
            ]
        if kind == "sqlite":
            storage.close()
            sqlite_reopened = SqliteStorage(tmp_path / "sqlite.db")
            assert [
                item.id for item in await sqlite_reopened.list_entities(archive_id="archive-a")
            ] == [EntityId("other")]
            sqlite_reopened.close()
    finally:
        if kind == "sqlite":
            storage.close()


async def test_references_scoped_to_archive(kind: str, tmp_path: Path) -> None:
    storage = make_store(kind, tmp_path, schema_with_reference())
    try:
        for archive in ("legacy", "archive-a", "archive-b"):
            assert await storage.upsert(entity("target", archive)) == []
            source = entity(
                "source",
                archive,
                facets={"ref": (ReferenceValue(target=EntityId("target")),)},
            )
            assert await storage.upsert(source) == []

        # Default scope — legacy; архивы не смешиваются.
        assert [link.entity_id for link in await storage.references_to(EntityId("target"))] == [
            EntityId("source")
        ]
        links_a = await storage.references_to(EntityId("target"), archive_id="archive-a")
        assert [link.entity_id for link in links_a] == [EntityId("source")]
        assert len(links_a) == 1
        assert len(await storage.references_to(EntityId("target"), archive_id="archive-b")) == 1

        assert await storage.delete(EntityId("source"), archive_id="archive-a") is True
        assert await storage.references_to(EntityId("target"), archive_id="archive-a") == ()
        assert len(await storage.references_to(EntityId("target"), archive_id="archive-b")) == 1
    finally:
        if kind == "sqlite":
            storage.close()


async def test_reference_to_missing_other_archive_is_dangling(kind: str, tmp_path: Path) -> None:
    storage = make_store(kind, tmp_path, schema_with_reference())
    try:
        assert await storage.upsert(entity("target", "archive-b")) == []
        source = entity(
            "source",
            "archive-a",
            facets={"ref": (ReferenceValue(target=EntityId("target")),)},
        )
        errors = await storage.upsert(source)
        assert [error.code.value for error in errors] == ["dangling_reference"]
        assert await storage.get(EntityId("source"), archive_id="archive-a") is None
    finally:
        if kind == "sqlite":
            storage.close()


async def test_legacy_json_payload_without_archive_id(kind: str, tmp_path: Path) -> None:
    if kind != "json":
        return
    root = tmp_path / "json"
    root.mkdir(parents=True)
    old = entity_to_data(entity("old", "legacy"))
    old.pop("archive_id")
    (root / "store.json").write_text(
        json.dumps(
            {
                "schema": schema_to_data(StorageSchema()),
                "entities": [old],
                "artifacts": [],
                "adopted": [],
            }
        ),
        encoding="utf-8",
    )
    storage = JsonStorage(root)
    restored = await storage.get(EntityId("old"))
    assert restored is not None and restored.archive_id == "legacy"
    assert await storage.exists(EntityId("old")) is True


async def test_legacy_sqlite_table_migration(kind: str, tmp_path: Path) -> None:
    if kind != "sqlite":
        return
    path = tmp_path / "sqlite.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.execute("CREATE TABLE entities (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
    conn.execute(
        "CREATE TABLE artifacts ("
        "hash TEXT PRIMARY KEY, media_type TEXT NOT NULL, data BLOB NOT NULL)"
    )
    conn.execute("CREATE TABLE adopted (hash TEXT PRIMARY KEY, data TEXT NOT NULL)")
    old = entity_to_data(entity("old", "legacy"))
    old.pop("archive_id")
    conn.execute(
        "INSERT INTO meta (key, value) VALUES ('schema', ?)",
        (json.dumps(schema_to_data(StorageSchema())),),
    )
    conn.execute(
        "INSERT INTO entities (id, data) VALUES (?, ?)",
        ("old", json.dumps(old)),
    )
    conn.commit()
    conn.close()

    storage = SqliteStorage(path)
    try:
        restored = await storage.get(EntityId("old"))
        assert restored is not None and restored.archive_id == "legacy"
        columns = {
            str(row[1]) for row in storage._conn.execute("PRAGMA table_info(entities)").fetchall()
        }
        assert "archive_id" in columns
        assert await storage.upsert(entity("old", "archive-a")) == []
        assert (await storage.get(EntityId("old"))).archive_id == "legacy"  # type: ignore[union-attr]
        assert (
            await storage.get(EntityId("old"), archive_id="archive-a")
        ).archive_id == "archive-a"  # type: ignore[union-attr]
    finally:
        storage.close()
