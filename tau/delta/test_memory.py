"""tau/delta: эталонное хранилище и контракт 9."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from hellen_axis.psi.contracts.alpha import (
    Actor,
    AxisDefinition,
    AxisKind,
    CategoricalValue,
    Entity,
    EntityId,
    ErrorCode,
    Filter,
    Kind,
    MeasurableValue,
    Operator,
    Provenance,
    Query,
    StorageCapability,
    StorageSchema,
)
from hellen_axis.psi.contracts.delta import (
    DeltaResolver,
    StorageQueryError,
    UnsupportedCapabilityError,
)
from hellen_axis.psi.contracts.iota import (
    run_policy_contract,
    run_reference_index_contract,
    run_similarity_index_contract,
    run_storage_contract,
)

PROVENANCE = Provenance(actor=Actor.USER, source="test", at=datetime(2026, 1, 1, tzinfo=UTC))


def entity(entity_id: str = "e-1", *, kind: str = "note", **facets: object) -> Entity:
    return Entity(
        id=EntityId(entity_id),
        kind=Kind(kind),
        provenance=PROVENANCE,
        facets=facets,  # type: ignore[arg-type]
    )


def resolver() -> DeltaResolver:
    return DeltaResolver()


async def test_storage_contract() -> None:
    await run_storage_contract(lambda schema: resolver().make_memory_storage(schema))


async def test_reference_contract() -> None:
    await run_reference_index_contract(lambda schema: resolver().make_memory_storage(schema))


async def test_similarity_contract() -> None:
    await run_similarity_index_contract(lambda schema: resolver().make_memory_storage(schema))


async def test_policy_contract() -> None:
    await run_policy_contract(lambda schema: resolver().make_memory_storage(schema))


async def test_provenance_and_kind_survive() -> None:
    storage = resolver().make_memory_storage()
    stored = entity()
    assert await storage.upsert(stored) == []
    fetched = await storage.get(stored.id)
    assert fetched is not None
    assert fetched.provenance == PROVENANCE
    assert fetched.kind == Kind("note")
    assert str(fetched.address) == "hellen://axis/entity/e-1"


async def test_duplicate_ids_in_bulk_are_rejected_atomically() -> None:
    storage = resolver().make_memory_storage()
    errors = await storage.bulk_upsert([entity("same"), entity("same")])
    assert {error.code for error in errors} == {ErrorCode.DUPLICATE_ENTITY}
    assert await storage.count() == 0


async def test_bulk_is_atomic_on_validation_error() -> None:
    schema = StorageSchema(axes=(AxisDefinition(name="year", kind=AxisKind.MEASURABLE),))
    storage = resolver().make_memory_storage(schema)
    good = entity("good", year=(MeasurableValue(value=1),))
    bad = entity("bad", year=(CategoricalValue(value="x"),))
    errors = await storage.bulk_upsert([good, bad])
    assert errors
    assert await storage.count() == 0


async def test_set_schema_persists_and_rejects_invalid() -> None:
    schema = StorageSchema(axes=(AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL),))
    storage = resolver().make_memory_storage(schema)
    assert await storage.upsert(entity("e-1", theme=(CategoricalValue(value="x"),))) == []
    schema = await storage.get_schema()
    migrated = schema.with_axis(
        AxisDefinition(name="language", kind=AxisKind.CATEGORICAL)
    ).with_version(2)
    assert await storage.set_schema(migrated) == []
    assert (await storage.get_schema()).version == 2

    broken = StorageSchema(version=3, axes=())
    errors = await storage.set_schema(broken)
    assert errors
    assert (await storage.get_schema()).version == 2


async def test_invalid_query_is_rejected() -> None:
    storage = resolver().make_memory_storage()
    with pytest.raises(StorageQueryError):
        await storage.query(Query(all=(Filter(axis="missing", op=Operator.EXISTS),)))


async def test_tombstone_is_hidden_but_listed() -> None:
    storage = resolver().make_memory_storage()
    original = entity("e-1")
    assert await storage.upsert(original) == []
    from dataclasses import replace

    assert await storage.upsert(replace(original, deleted_at=datetime.now(UTC))) == []
    assert await storage.get(original.id) is None
    assert await storage.count() == 0
    assert await storage.list_entities() == ()
    assert len(await storage.list_entities(include_deleted=True)) == 1


def test_memory_declares_full_capabilities() -> None:
    storage = resolver().make_memory_storage()
    expected = {
        StorageCapability.QUERY_CATEGORICAL,
        StorageCapability.QUERY_MEASURABLE,
        StorageCapability.QUERY_DATE,
        StorageCapability.QUERY_REFERENCE,
        StorageCapability.REFERENCE_CHECK,
        StorageCapability.WRITE_BULK,
        StorageCapability.DYNAMIC_AXES,
        StorageCapability.ARTIFACTS,
        StorageCapability.TRAVERSE_REFERENCES,
        StorageCapability.SIMILARITY_SEARCH,
    }
    assert expected <= storage.capabilities()


def test_unsupported_capability_error_carries_capability() -> None:
    error = UnsupportedCapabilityError(StorageCapability.SIMILARITY_SEARCH)
    assert error.capability is StorageCapability.SIMILARITY_SEARCH
