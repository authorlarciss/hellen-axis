"""tau/delta: JSON-бэкенд и его durable-снимок."""

from __future__ import annotations

import json
from pathlib import Path

from hellen_axis.delta._internal.json_storage import JsonStorage
from hellen_axis.psi.contracts.alpha import (
    AxisDefinition,
    AxisKind,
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


def root(base: Path) -> Path:
    global _counter
    _counter += 1
    return base / f"store-{_counter}"


async def test_storage_contract(tmp_path: Path) -> None:
    await run_storage_contract(lambda schema: JsonStorage(root(tmp_path), schema))


async def test_reference_contract(tmp_path: Path) -> None:
    await run_reference_index_contract(lambda schema: JsonStorage(root(tmp_path), schema))


async def test_similarity_contract(tmp_path: Path) -> None:
    await run_similarity_index_contract(lambda schema: JsonStorage(root(tmp_path), schema))


async def test_policy_contract(tmp_path: Path) -> None:
    await run_policy_contract(lambda schema: JsonStorage(root(tmp_path), schema))


async def test_state_survives_reopen(tmp_path: Path) -> None:
    path = root(tmp_path)
    storage = JsonStorage(path, CONTRACT_SCHEMA)
    assert await storage.bulk_upsert(CONTRACT_ENTITIES) == []
    artifact = make_artifact(b"json-bytes", "text/plain")
    assert await storage.put_artifact(artifact) == []

    again = JsonStorage(path)
    assert await again.count() == 3
    fetched = await again.get(EntityId("a-1"))
    assert fetched is not None
    assert fetched.rev == 1
    assert fetched.provenance.source == "contract-kit"
    assert (await again.get_schema()).axis("kind") is not None
    assert await again.get_artifact(artifact.content_hash) == artifact


async def test_revision_survives_reopen(tmp_path: Path) -> None:
    path = root(tmp_path)
    storage = JsonStorage(path, CONTRACT_SCHEMA)
    entity = CONTRACT_ENTITIES[2]
    assert await storage.upsert(entity) == []
    assert await storage.upsert(entity) == []

    again = JsonStorage(path)
    fetched = await again.get(entity.id)
    assert fetched is not None and fetched.rev == 2


async def test_schema_version_survives_reopen(tmp_path: Path) -> None:
    path = root(tmp_path)
    storage = JsonStorage(path)
    migrated = (
        (await storage.get_schema())
        .with_axis(AxisDefinition(name="language", kind=AxisKind.CATEGORICAL))
        .with_version(2)
    )
    assert await storage.set_schema(migrated) == []

    again = JsonStorage(path)
    schema = await again.get_schema()
    assert schema.version == 2
    assert schema.axis("language") is not None


async def test_artifact_files_are_written(tmp_path: Path) -> None:
    path = root(tmp_path)
    storage = JsonStorage(path, StorageSchema())
    artifact = make_artifact(b"file-bytes", "application/octet-stream")
    assert await storage.put_artifact(artifact) == []
    assert (path / "artifacts" / artifact.content_hash).read_bytes() == artifact.data


async def test_old_snapshot_without_new_axis_fields_loads(tmp_path: Path) -> None:
    path = root(tmp_path)
    path.mkdir(parents=True)
    (path / "store.json").write_text(
        json.dumps(
            {
                "schema": {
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
                },
                "entities": [],
                "artifacts": [],
                "adopted": [],
            }
        ),
        encoding="utf-8",
    )
    storage = JsonStorage(path)
    axis = (await storage.get_schema()).axis("title")
    assert axis is not None
    assert axis.display_name is None
    assert axis.display is True
    assert axis.required is False
    assert axis.unit is None
    assert (await storage.get_schema()).kind_policies == ()


async def test_policy_survives_reopen(tmp_path: Path) -> None:
    path = root(tmp_path)
    policy = KindPolicy(
        kind=Kind("agent.turn"),
        mutation=MutationMode.APPEND_ONLY,
        delete=DeleteMode.FORBID,
    )
    storage = JsonStorage(path, StorageSchema(kind_policies=(policy,)))
    if hasattr(storage, "close"):
        storage.close()
    again = JsonStorage(path)
    assert (await again.get_schema()).kind_policies == (policy,)
    if hasattr(again, "close"):
        again.close()
