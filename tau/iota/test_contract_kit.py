"""tau/iota: контрактные наборы, эмбеддинги и идентификаторы."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from hellen_axis.psi.contracts.alpha import (
    Derivation,
    Entity,
    EntityId,
    Query,
    QueryResult,
    StorageCapability,
    StorageSchema,
)
from hellen_axis.psi.contracts.delta import DeltaResolver, IProvider, IStorageEngine
from hellen_axis.psi.contracts.iota import (
    CONTRACT_ENTITIES,
    CONTRACT_SCHEMA,
    EMBEDDING_MEDIA_TYPE,
    EMBEDDING_ROLE,
    cosine_similarity,
    decode_embedding,
    encode_embedding,
    entity_id_for,
    make_embedding_artifact,
    model_key,
    run_policy_contract,
    run_provider_contract,
    run_reference_index_contract,
    run_similarity_index_contract,
    run_storage_contract,
)


def storage(schema: StorageSchema | None = None) -> IStorageEngine:
    return DeltaResolver().make_memory_storage(schema)


async def test_storage_contract() -> None:
    await run_storage_contract(storage)


async def test_reference_contract() -> None:
    await run_reference_index_contract(storage)


async def test_policy_contract() -> None:
    await run_policy_contract(storage)


async def test_similarity_contract() -> None:
    await run_similarity_index_contract(storage)


class MemoryProvider(IProvider):
    """Read-only провайдер поверх MemoryStorage — для контракта."""

    def __init__(self, inner: IStorageEngine) -> None:
        self._inner = inner

    def describe(self) -> str:
        return "memory"

    def capabilities(self) -> frozenset[StorageCapability]:
        return self._inner.capabilities()

    async def get_schema(self) -> StorageSchema:
        return await self._inner.get_schema()

    async def get(self, entity_id: EntityId) -> Entity | None:
        return await self._inner.get(entity_id)

    async def fetch_many(self, ids: Sequence[EntityId]) -> tuple[Entity, ...]:
        return await self._inner.fetch_many(ids)

    async def query(self, query: Query) -> QueryResult:
        return await self._inner.query(query)


async def test_provider_contract() -> None:
    inner = storage(CONTRACT_SCHEMA)
    assert await inner.bulk_upsert(CONTRACT_ENTITIES) == []
    provider = MemoryProvider(inner)
    await run_provider_contract(lambda: provider, CONTRACT_SCHEMA)


def test_embedding_roundtrip() -> None:
    data = encode_embedding([1.0, -2.5, 0.0])
    assert decode_embedding(data) == (1.0, -2.5, 0.0)
    artifact = make_embedding_artifact([1.0, 0.0])
    assert artifact.media_type == EMBEDDING_MEDIA_TYPE
    assert EMBEDDING_ROLE == "embedding"


def test_embedding_rejects_bad_values() -> None:
    with pytest.raises(ValueError):
        encode_embedding([])
    with pytest.raises(ValueError):
        encode_embedding([float("nan")])
    with pytest.raises(ValueError):
        decode_embedding(b"\x00")


def test_cosine() -> None:
    assert math.isclose(cosine_similarity([1.0, 0.0], [1.0, 0.0]), 1.0)
    assert math.isclose(cosine_similarity([1.0, 0.0], [0.0, 1.0]), 0.0)
    with pytest.raises(ValueError):
        cosine_similarity([1.0], [1.0, 0.0])
    with pytest.raises(ValueError):
        cosine_similarity([0.0, 0.0], [1.0, 0.0])


def test_model_key() -> None:
    derivation = Derivation(plugin="p", version="1", at=datetime(2026, 1, 1, tzinfo=UTC))
    assert model_key(derivation) == "p@1"
    assert model_key(None) is None


def test_entity_id_for_is_deterministic() -> None:
    first = entity_id_for("source", "key")
    second = entity_id_for("source", "key")
    other = entity_id_for("source", "other")
    assert first == second
    assert first != other
    with pytest.raises(ValueError):
        entity_id_for("", "key")
