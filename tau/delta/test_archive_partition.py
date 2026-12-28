"""tau/delta: archive_id в storage axis (memory/json/sqlite)."""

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
    Actor,
    Entity,
    EntityId,
    Filter,
    Kind,
    Operator,
    Provenance,
    Query,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)
PROVENANCE = Provenance(actor=Actor.USER, source="test", at=NOW)


def entity(entity_id: str, archive_id: str = "legacy", **kwargs: Any) -> Entity:
    return Entity(
        id=EntityId(entity_id),
        kind=Kind("note"),
        archive_id=archive_id,
        provenance=PROVENANCE,
        **kwargs,
    )


async def make_store(kind: str, tmp_path: Path) -> Any:
    if kind == "memory":
        return MemoryStorage()
    if kind == "json":
        return JsonStorage(tmp_path / "json")
    return SqliteStorage(tmp_path / "sqlite.db")


@pytest.fixture(params=["memory", "json", "sqlite"])
def kind(request: pytest.FixtureRequest) -> str:
    return str(request.param)


async def test_archive_roundtrip_filter_and_query(kind: str, tmp_path: Path) -> None:
    storage = await make_store(kind, tmp_path)
    try:
        assert await storage.upsert(entity("e-1", "archive-a")) == []
        assert await storage.upsert(entity("e-2", "archive-b")) == []
        assert await storage.upsert(entity("e-3", "archive-a")) == []

        assert [item.id for item in await storage.list_entities(archive_id="archive-a")] == [
            EntityId("e-1"),
            EntityId("e-3"),
        ]
        assert [item.id for item in await storage.list_entities()] == [
            EntityId("e-1"),
            EntityId("e-2"),
            EntityId("e-3"),
        ]

        by_field = await storage.query(Query(archive_id="archive-a"))
        assert by_field.ids == (EntityId("e-1"), EntityId("e-3"))
        explicit = await storage.query(Query(), archive_id="archive-b")
        assert explicit.ids == (EntityId("e-2"),)
        virtual = await storage.query(
            Query(all=(Filter(axis="archive_id", op=Operator.CONTAINS, values=("archive-a",)),))
        )
        assert virtual.ids == (EntityId("e-1"), EntityId("e-3"))

        if kind == "json":
            json_reopened = JsonStorage(tmp_path / "json")
            restored = await json_reopened.get(EntityId("e-1"))
            assert restored is not None and restored.archive_id == "archive-a"
        if kind == "sqlite":
            storage.close()
            sqlite_reopened = SqliteStorage(tmp_path / "sqlite.db")
            restored = await sqlite_reopened.get(EntityId("e-1"))
            assert restored is not None and restored.archive_id == "archive-a"
            sqlite_reopened.close()
    finally:
        if kind == "sqlite":
            storage.close()


async def test_cross_archive_same_raw_id_collides_until_composite_key_slice(
    kind: str, tmp_path: Path
) -> None:
    storage = await make_store(kind, tmp_path)
    try:
        assert await storage.upsert(entity("same", "archive-a")) == []
        assert await storage.upsert(entity("same", "archive-b")) == []
        stored = await storage.get(EntityId("same"))
        assert stored is not None
        assert stored.archive_id == "archive-b"
        assert stored.rev == 2
        assert await storage.list_entities(archive_id="archive-a") == ()
        assert [item.id for item in await storage.list_entities(archive_id="archive-b")] == [
            EntityId("same")
        ]
    finally:
        if kind == "sqlite":
            storage.close()


async def test_legacy_json_and_sqlite_without_archive_id(kind: str, tmp_path: Path) -> None:
    if kind == "json":
        json_store = JsonStorage(tmp_path / "json")
        assert await json_store.upsert(entity("old", "legacy")) == []
        path = tmp_path / "json" / "store.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["entities"][0].pop("archive_id")
        path.write_text(json.dumps(payload), encoding="utf-8")
        json_reopened = JsonStorage(tmp_path / "json")
        restored = await json_reopened.get(EntityId("old"))
        assert restored is not None and restored.archive_id == "legacy"
    elif kind == "sqlite":
        db_path = tmp_path / "sqlite.db"
        sqlite_store = SqliteStorage(db_path)
        assert await sqlite_store.upsert(entity("old", "legacy")) == []
        sqlite_store.close()
        conn = sqlite3.connect(db_path)
        with conn:
            raw = conn.execute("SELECT data FROM entities WHERE id = 'old'").fetchone()
            assert raw is not None
            data = json.loads(raw[0])
            data.pop("archive_id")
            conn.execute("UPDATE entities SET data = ? WHERE id = 'old'", (json.dumps(data),))
        conn.close()
        sqlite_reopened = SqliteStorage(db_path)
        restored = await sqlite_reopened.get(EntityId("old"))
        assert restored is not None and restored.archive_id == "legacy"
        sqlite_reopened.close()
