"""Ядро как объект: единственный вход для продукта и клиентов.

Продукт не собирает движок сам — он получает `Core` и работает через
него. Внутри `Core` нет бизнес-логики: это фасад над портом хранилища и
проверками `beta`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import BinaryIO

from hellen_axis.psi.contracts.alpha import (
    DEFAULT_ARCHIVE_ID,
    Artifact,
    ArtifactRef,
    ArtifactWrite,
    AxisDefinition,
    DomainError,
    Entity,
    EntityId,
    Query,
    QueryResult,
    ReferenceLink,
    SimilarHit,
    StorageCapability,
    StorageSchema,
)
from hellen_axis.psi.contracts.beta import validate_query
from hellen_axis.psi.contracts.delta import (
    IReferenceIndex,
    ISimilarityIndex,
    IStorageEngine,
    UnsupportedCapabilityError,
)


@dataclass(frozen=True, slots=True)
class Core:
    """Многомерное ядро поверх конкретного хранилища."""

    storage: IStorageEngine

    async def schema(self) -> StorageSchema:
        return await self.storage.get_schema()

    async def set_schema(self, schema: StorageSchema) -> list[DomainError]:
        return await self.storage.set_schema(schema)

    async def add_axis(self, axis: AxisDefinition) -> list[DomainError]:
        return await self.storage.add_axis(axis)

    async def upsert(self, entity: Entity, *, expected_rev: int | None = None) -> list[DomainError]:
        return await self.storage.upsert(entity, expected_rev=expected_rev)

    async def bulk_upsert(self, entities: Sequence[Entity]) -> list[DomainError]:
        return await self.storage.bulk_upsert(entities)

    async def get(self, entity_id: EntityId, archive_id: str = DEFAULT_ARCHIVE_ID) -> Entity | None:
        return await self.storage.get(entity_id, archive_id=archive_id)

    async def fetch_many(
        self, ids: Sequence[EntityId], archive_id: str = DEFAULT_ARCHIVE_ID
    ) -> tuple[Entity, ...]:
        return await self.storage.fetch_many(ids, archive_id=archive_id)

    async def delete(self, entity_id: EntityId, archive_id: str = DEFAULT_ARCHIVE_ID) -> bool:
        return await self.storage.delete(entity_id, archive_id=archive_id)

    async def exists(self, entity_id: EntityId, archive_id: str = DEFAULT_ARCHIVE_ID) -> bool:
        return await self.storage.exists(entity_id, archive_id=archive_id)

    async def list_entities(
        self, include_deleted: bool = False, archive_id: str | None = DEFAULT_ARCHIVE_ID
    ) -> tuple[Entity, ...]:
        return await self.storage.list_entities(
            include_deleted=include_deleted, archive_id=archive_id
        )

    async def query(self, query: Query, *, archive_id: str | None = None) -> QueryResult:
        return await self.storage.query(query, archive_id=archive_id)

    async def count(self, archive_id: str | None = DEFAULT_ARCHIVE_ID) -> int:
        return await self.storage.count(archive_id=archive_id)

    async def put_artifact(self, artifact: Artifact) -> list[DomainError]:
        return await self.storage.put_artifact(artifact)

    async def adopt_artifact(self, reference: ArtifactRef) -> list[DomainError]:
        return await self.storage.adopt_artifact(reference)

    async def put_artifact_stream(
        self,
        stream: BinaryIO,
        media_type: str,
        *,
        size: int | None = None,
    ) -> ArtifactWrite:
        return await self.storage.put_artifact_stream(stream, media_type, size=size)

    async def open_artifact(self, content_hash: str) -> BinaryIO | None:
        return await self.storage.open_artifact(content_hash)

    async def get_artifact(self, content_hash: str) -> Artifact | None:
        return await self.storage.get_artifact(content_hash)

    async def list_artifacts(self) -> tuple[ArtifactRef, ...]:
        return await self.storage.list_artifacts()

    async def delete_artifact(self, content_hash: str) -> list[DomainError]:
        return await self.storage.delete_artifact(content_hash)

    async def references_to(
        self,
        entity_id: EntityId,
        axes: Sequence[str] | None = None,
        *,
        include_deleted: bool = False,
        archive_id: str = DEFAULT_ARCHIVE_ID,
    ) -> tuple[ReferenceLink, ...]:
        """Входящие ссылки; бэкенд обязан реализовать `IReferenceIndex`."""
        if not isinstance(self.storage, IReferenceIndex):
            raise UnsupportedCapabilityError(StorageCapability.TRAVERSE_REFERENCES)
        return await self.storage.references_to(
            entity_id,
            axes=axes,
            include_deleted=include_deleted,
            archive_id=archive_id,
        )

    async def similar_to(
        self,
        vector: Sequence[float],
        *,
        model: str,
        k: int = 10,
        min_score: float | None = None,
        where: Query | None = None,
        archive_id: str | None = DEFAULT_ARCHIVE_ID,
    ) -> tuple[SimilarHit, ...]:
        """Близость; бэкенд обязан реализовать `ISimilarityIndex`."""
        if not isinstance(self.storage, ISimilarityIndex):
            raise UnsupportedCapabilityError(StorageCapability.SIMILARITY_SEARCH)
        return await self.storage.similar_to(
            vector,
            model=model,
            k=k,
            min_score=min_score,
            where=where,
            archive_id=archive_id,
        )

    def capabilities(self) -> frozenset[StorageCapability]:
        return self.storage.capabilities()

    async def check_query(self, query: Query) -> list[DomainError]:
        """Проверить запрос, не исполняя его (ошибки — значениями)."""
        return validate_query(await self.storage.get_schema(), query, self.capabilities())


__all__ = ["Core"]
