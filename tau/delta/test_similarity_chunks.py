"""tau/delta: source model/dimension/zero validation для chunk embeddings."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from hellen_axis.delta._internal.memory import MemoryStorage
from hellen_axis.iota.public.embeddings import EMBEDDING_ROLE, make_embedding_artifact
from hellen_axis.psi.contracts.alpha import (
    Actor,
    ArtifactRef,
    Derivation,
    Entity,
    EntityId,
    Kind,
    Provenance,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)
PROVENANCE = Provenance(actor=Actor.USER, source="test", at=NOW)
DERIVATION = Derivation(plugin="chunk-embedder", version="1", at=NOW)
MODEL = "chunk-embedder@1"


async def add(storage: MemoryStorage, entity_id: str, values: tuple[float, ...]) -> None:
    artifact = make_embedding_artifact(values)
    assert await storage.put_artifact(artifact) == []
    reference = ArtifactRef(
        content_hash=artifact.content_hash,
        media_type=artifact.media_type,
        size=artifact.size,
        derived_by=DERIVATION,
    )
    entity = Entity(
        id=EntityId(entity_id),
        kind=Kind("edit"),
        provenance=PROVENANCE,
        artifacts={f"{EMBEDDING_ROLE}:chunk": reference},
    )
    assert await storage.upsert(entity) == []


async def test_chunk_source_dimension_and_zero_fail_closed() -> None:
    storage = MemoryStorage()
    await add(storage, "bad-dim", (1.0, 0.0, 0.0))
    with pytest.raises(ValueError):
        await storage.similar_to([1.0, 0.0], model=MODEL)

    assert await storage.delete(EntityId("bad-dim")) is True
    await add(storage, "bad-zero", (0.0, 0.0))
    with pytest.raises(ValueError):
        await storage.similar_to([1.0, 0.0], model=MODEL)
