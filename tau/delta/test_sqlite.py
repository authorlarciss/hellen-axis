"""tau/delta: SQLite-бэкенд и его durable-снимок."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from hellen_axis.delta._internal.sqlite_storage import SqliteStorage
from hellen_axis.psi.contracts.alpha import (
    DeleteMode,
    EntityId,
    Kind,
    KindPolicy,
    MutationMode,
    StorageSchema,
    make_artifact,
)
from hellen_axis.psi.contracts.iota import (
    CONTRACT_ENTITIES,
    CONTRACT_SCHEMA,
    run_policy_contract,
    run_reference_index_contract,
    run_similarity_index_contract,
    run_storage_contract,
)

_counter = 0


def db(base: Path) -> Path:
    global _counter
    _counter += 1
    return base / f"store-{_counter}.db"


async def test_storage_contract(tmp_path: Path) -> None:
    await run_storage_contract(lambda schema: SqliteStorage(db(tmp_path), schema))


async def test_reference_contract(tmp_path: Path) -> None:
    await run_reference_index_contract(lambda schema: SqliteStorage(db(tmp_path), schema))


async def test_similarity_contract(tmp_path: Path) -> None:
    await run_similarity_index_contract(lambda schema: SqliteStorage(db(tmp_path), schema))


async def test_policy_contract(tmp_path: Path) -> None:
    await run_policy_contract(lambda schema: SqliteStorage(db(tmp_path), schema))


async def test_state_survives_reopen(tmp_path: Path) -> None:
    path = db(tmp_path)
    storage = SqliteStorage(path, CONTRACT_SCHEMA)
    assert await storage.bulk_upsert(CONTRACT_ENTITIES) == []
    artifact = make_artifact(b"sqlite-bytes", "text/plain")
    assert await storage.put_artifact(artifact) == []
    storage.close()

    again = SqliteStorage(path)
    assert await again.count() == 3
    fetched = await again.get(EntityId("a-1"))
    assert fetched is not None
    assert fetched.rev == 1
    assert fetched.provenance.source == "contract-kit"
    assert await again.get_artifact(artifact.content_hash) == artifact
    again.close()


async def test_revision_survives_reopen(tmp_path: Path) -> None:
    path = db(tmp_path)
    storage = SqliteStorage(path, CONTRACT_SCHEMA)
    entity = CONTRACT_ENTITIES[2]
    assert await storage.upsert(entity) == []
    assert await storage.upsert(entity) == []
    storage.close()

    again = SqliteStorage(path)
    fetched = await again.get(entity.id)
    assert fetched is not None and fetched.rev == 2
    again.close()


async def test_schema_version_survives_reopen(tmp_path: Path) -> None:
    path = db(tmp_path)
    storage = SqliteStorage(path)
    from hellen_axis.psi.contracts.alpha import AxisDefinition, AxisKind

    migrated = (
        (await storage.get_schema())
        .with_axis(AxisDefinition(name="language", kind=AxisKind.CATEGORICAL))
        .with_version(2)
    )
    assert await storage.set_schema(migrated) == []
    storage.close()

    again = SqliteStorage(path)
    schema = await again.get_schema()
    assert schema.version == 2
    assert schema.axis("language") is not None
    again.close()


async def test_old_snapshot_without_new_axis_fields_loads(tmp_path: Path) -> None:
    path = db(tmp_path)
    storage = SqliteStorage(path)
    storage.close()
    old_schema = {
        "version": 1,
        "axes": [
            {
                "name": "title",
                "kind": "text",
                "multi": False,
                "target": None,
                "strict": False,
                "values": [],
                "sortable": True,
                "searchable": True,
                "description": None,
            }
        ],
    }
    conn = sqlite3.connect(path)
    conn.execute(
        "UPDATE meta SET value = ? WHERE key = 'schema'",
        (json.dumps(old_schema),),
    )
    conn.commit()
    conn.close()

    again = SqliteStorage(path)
    axis = (await again.get_schema()).axis("title")
    assert axis is not None
    assert axis.display_name is None
    assert axis.display is True
    assert axis.required is False
    assert axis.unit is None
    assert (await again.get_schema()).kind_policies == ()
    again.close()


async def test_policy_survives_reopen(tmp_path: Path) -> None:
    path = db(tmp_path)
    policy = KindPolicy(
        kind=Kind("agent.turn"),
        mutation=MutationMode.APPEND_ONLY,
        delete=DeleteMode.FORBID,
    )
    storage = SqliteStorage(path, StorageSchema(kind_policies=(policy,)))
    if hasattr(storage, "close"):
        storage.close()
    again = SqliteStorage(path)
    assert (await again.get_schema()).kind_policies == (policy,)
    if hasattr(again, "close"):
        again.close()
