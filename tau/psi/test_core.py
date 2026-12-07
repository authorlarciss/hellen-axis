"""tau/psi: фасад Core и сборка ядра."""

from __future__ import annotations

from typing import cast

import pytest

from hellen_axis.psi.bootstrap import build_core
from hellen_axis.psi.contracts.alpha import (
    AxisDefinition,
    AxisKind,
    EntityId,
    ErrorCode,
    Filter,
    Operator,
    Query,
    StorageCapability,
    StorageSchema,
)
from hellen_axis.psi.contracts.delta import (
    DeltaResolver,
    IStorageEngine,
    UnsupportedCapabilityError,
)
from hellen_axis.psi.contracts.iota import CONTRACT_ENTITIES, CONTRACT_SCHEMA
from hellen_axis.psi.core import Core


def core_with_contract() -> Core:
    return build_core(DeltaResolver().make_memory_storage(CONTRACT_SCHEMA))


async def test_build_core_defaults_to_memory() -> None:
    core = build_core()
    assert isinstance(core, Core)
    schema = await core.schema()
    assert schema.axis("kind") is not None
    assert await core.count() == 0


async def test_facade_reads_and_writes() -> None:
    core = core_with_contract()
    assert await core.bulk_upsert(CONTRACT_ENTITIES) == []
    assert await core.count() == 3

    fetched = await core.get(EntityId("a-1"))
    assert fetched is not None
    assert fetched.provenance is not None
    assert len(await core.fetch_many((EntityId("a-1"), EntityId("missing")))) == 1

    result = await core.query(
        Query(all=(Filter(axis="kind", op=Operator.CONTAINS, values=("edit",)),))
    )
    assert [str(entity_id) for entity_id in result.ids] == ["a-1", "b-2"]

    links = await core.references_to(EntityId("b-2"))
    assert [str(link.entity_id) for link in links] == ["a-1"]
    assert await core.similar_to([1.0, 0.0], model="none@1") == ()


async def test_check_query_returns_values() -> None:
    core = build_core()
    errors = await core.check_query(Query(all=(Filter(axis="missing", op=Operator.EXISTS),)))
    assert {error.code for error in errors} == {ErrorCode.UNKNOWN_AXIS}


async def test_set_schema_through_facade() -> None:
    core = core_with_contract()
    schema = await core.schema()
    migrated = schema.with_axis(
        AxisDefinition(name="language", kind=AxisKind.CATEGORICAL)
    ).with_version(2)
    assert await core.set_schema(migrated) == []
    assert (await core.schema()).version == 2


class StorageOnly(IStorageEngine):
    """Бэкенд без необязательных портов: только IStorageEngine."""

    def __init__(self, inner: IStorageEngine) -> None:
        self._inner = inner

    def __getattr__(self, name: str) -> object:
        return getattr(self._inner, name)

    def capabilities(self) -> frozenset[StorageCapability]:
        return self._inner.capabilities()


StorageOnly.__abstractmethods__ = frozenset()


async def test_optional_ports_are_checked() -> None:
    inner = DeltaResolver().make_memory_storage()
    core = Core(storage=cast(IStorageEngine, StorageOnly(inner)))  # type: ignore[abstract]
    assert StorageCapability.TRAVERSE_REFERENCES in core.capabilities()

    with pytest.raises(UnsupportedCapabilityError) as references:
        await core.references_to(EntityId("x"))
    assert references.value.capability is StorageCapability.TRAVERSE_REFERENCES

    with pytest.raises(UnsupportedCapabilityError) as similarity:
        await core.similar_to([1.0], model="m")
    assert similarity.value.capability is StorageCapability.SIMILARITY_SEARCH


async def test_schema_type_is_reported() -> None:
    core = build_core()
    schema: StorageSchema = await core.schema()
    assert schema.version == 1
