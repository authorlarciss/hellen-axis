"""In-memory бэкенд: словари и списки, никакого SQL (ADR-0013).

Эталон семантики: `run_storage_contract` проверяет его так же, как любой
внешний бэкенд-плагин.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import replace
from io import BytesIO
from typing import BinaryIO

from hellen_axis.delta.public.errors import StorageQueryError
from hellen_axis.delta.public.interfaces import IReferenceIndex, ISimilarityIndex, IStorageEngine
from hellen_axis.psi.contracts.alpha import (
    ARCHIVE_ID_AXIS_NAME,
    KIND_AXIS_NAME,
    Artifact,
    ArtifactRef,
    ArtifactWrite,
    AxisDefinition,
    CategoricalValue,
    DateValue,
    DomainError,
    Entity,
    EntityId,
    ErrorCode,
    FacetValue,
    Filter,
    MeasurableValue,
    Operator,
    Query,
    QueryResult,
    ReferenceLink,
    ReferenceValue,
    SimilarHit,
    StorageCapability,
    StorageSchema,
    TextValue,
    validate_archive_id,
)
from hellen_axis.psi.contracts.beta import (
    validate_artifact,
    validate_artifact_capability,
    validate_axis,
    validate_entity,
    validate_mutation,
    validate_query,
)
from hellen_axis.psi.contracts.iota import (
    EMBEDDING_ROLE,
    cosine_similarity,
    decode_embedding,
    model_key,
)

#: Размер куска при потоковой записи (ADR-0027): 1 МиБ.
_STREAM_CHUNK = 1 << 20

#: Всё, что умеет память: полный перебор всегда доступен, ссылки проверяемы.
MEMORY_CAPABILITIES: frozenset[StorageCapability] = frozenset(
    {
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
)


class MemoryStorage(IStorageEngine, IReferenceIndex, ISimilarityIndex):
    """Хранилище в оперативной памяти.

    Разреженность честная: отсутствующая ось не материализуется ни во что
    (ADR-0010). Порядок выдачи — по `id`, чтобы контрактные тесты не
    зависели от порядка вставки.

    Пока ключ остаётся raw `EntityId`; `archive_id` — metadata/query-фильтр.
    Composite key partition `(archive_id, EntityId)` — следующий срез.
    """

    def __init__(self, schema: StorageSchema | None = None) -> None:
        self._schema = schema or StorageSchema()
        self._entities: dict[EntityId, Entity] = {}
        self._artifacts: dict[str, Artifact] = {}
        #: Артефакты, чьи байты лежат вне движка (ADR-0028).
        self._adopted: dict[str, ArtifactRef] = {}
        #: Обратный индекс: цель -> ось -> источники (ADR-0021).
        self._incoming: dict[EntityId, dict[str, set[EntityId]]] = {}

    # ---------------------------------------------------------------- схема

    async def get_schema(self) -> StorageSchema:
        return self._schema

    async def set_schema(self, schema: StorageSchema) -> list[DomainError]:
        errors: list[DomainError] = []
        for entity in self._entities.values():
            errors.extend(
                validate_entity(
                    schema,
                    entity,
                    known_entities=self._entities,
                    known_artifacts={*self._artifacts, *self._adopted},
                    capabilities=self.capabilities(),
                )
            )
        if not errors:
            self._schema = schema
        return errors

    async def add_axis(self, axis: AxisDefinition) -> list[DomainError]:
        errors = validate_axis(self._schema, axis)
        if errors:
            return errors
        return await self.set_schema(self._schema.with_axis(axis))

    # --------------------------------------------------------------- запись

    async def upsert(self, entity: Entity, *, expected_rev: int | None = None) -> list[DomainError]:
        stored = self._entities.get(entity.id)
        conflict = _conflict(stored, expected_rev, entity.id)
        if conflict is not None:
            return [conflict]
        policy_errors = validate_mutation(self._schema, stored, entity)
        if policy_errors:
            return policy_errors
        stamped = replace(entity, rev=(stored.rev + 1) if stored else 1)
        known = {**self._entities, stamped.id: stamped}
        errors = validate_entity(
            self._schema,
            stamped,
            known_entities=known,
            known_artifacts={*self._artifacts, *self._adopted},
            capabilities=self.capabilities(),
        )
        if not errors:
            self._index(previous=stored, current=stamped)
        return errors

    async def bulk_upsert(self, entities: Sequence[Entity]) -> list[DomainError]:
        """Записать пачку: ссылки могут указывать на любой объект пачки.

        Проверка ссылок идёт по множеству «уже сохранённые + все `id` из
        пачки», поэтому порядок объектов в пачке не важен. Пачка атомарна:
        при любой ошибке не пишется ничего.
        """
        batch_ids = [entity.id for entity in entities]
        duplicates = sorted(
            {str(entity_id) for entity_id in batch_ids if batch_ids.count(entity_id) > 1}
        )
        if duplicates:
            return [
                DomainError(
                    code=ErrorCode.DUPLICATE_ENTITY,
                    detail=f"entity id appears in batch more than once: {', '.join(duplicates)}",
                    entity_id=EntityId(duplicates[0]),
                )
            ]

        known = {**self._entities, **{entity.id: entity for entity in entities}}
        errors: list[DomainError] = []
        for entity in entities:
            stored = self._entities.get(entity.id)
            errors.extend(validate_mutation(self._schema, stored, entity))
            errors.extend(
                validate_entity(
                    self._schema,
                    entity,
                    known_entities=known,
                    known_artifacts={*self._artifacts, *self._adopted},
                    capabilities=self.capabilities(),
                )
            )
        if errors:
            return errors
        for entity in entities:
            stored = self._entities.get(entity.id)
            stamped = replace(entity, rev=(stored.rev + 1) if stored else 1)
            self._index(previous=stored, current=stamped)
        return []

    # -------------------------------------------------------------- близость

    async def similar_to(
        self,
        vector: Sequence[float],
        *,
        model: str,
        k: int = 10,
        min_score: float | None = None,
        where: Query | None = None,
    ) -> tuple[SimilarHit, ...]:
        """Перебор по объектам с артефактом `embedding` (ADR-0023)."""
        if k < 1:
            raise ValueError("k must be at least 1")

        allowed: set[EntityId] | None = None
        if where is not None:
            filtered = await self.query(replace(where, limit=None, offset=0))
            allowed = set(filtered.ids)

        hits: list[SimilarHit] = []
        for entity_id in sorted(self._entities):
            entity = self._entities[entity_id]
            if not _visible(entity) or (allowed is not None and entity.id not in allowed):
                continue
            reference = entity.artifacts.get(EMBEDDING_ROLE)
            if reference is None or model_key(reference.derived_by) != model:
                continue
            artifact = self._artifacts.get(reference.content_hash)
            if artifact is None:  # принятый без байтов (ADR-0028)
                continue
            score = cosine_similarity(vector, decode_embedding(artifact.data))
            if min_score is not None and score < min_score:
                continue
            hits.append(SimilarHit(id=entity.id, score=score))

        hits.sort(key=lambda hit: (-hit.score, str(hit.id)))
        return tuple(hits[:k])

    # ------------------------------------------------------ обратные ссылки

    def _index(self, previous: Entity | None, current: Entity) -> None:
        """Заменить вклад объекта в обратный индекс (ADR-0021).

        Индекс строится по всем ссылкам, включая tombstone: видимость
        решается на чтении, иначе воскрешение объекта требовало бы
        переиндексации.
        """
        if previous is not None:
            self._unindex(previous)
        self._entities[current.id] = current
        for axis, values in current.facets.items():
            for value in values:
                if isinstance(value, ReferenceValue):
                    self._incoming.setdefault(value.target, {}).setdefault(axis, set()).add(
                        current.id
                    )

    def _unindex(self, entity: Entity) -> None:
        for axis, values in entity.facets.items():
            for value in values:
                if not isinstance(value, ReferenceValue):
                    continue
                by_axis = self._incoming.get(value.target)
                if by_axis is None:
                    continue
                sources = by_axis.get(axis)
                if sources is None:
                    continue
                sources.discard(entity.id)
                if not sources:
                    del by_axis[axis]
                if not by_axis:
                    del self._incoming[value.target]

    async def references_to(
        self,
        entity_id: EntityId,
        axes: Sequence[str] | None = None,
        *,
        include_deleted: bool = False,
    ) -> tuple[ReferenceLink, ...]:
        by_axis = self._incoming.get(entity_id, {})
        wanted = sorted(by_axis) if axes is None else sorted({*axes} & {*by_axis})
        links: list[ReferenceLink] = []
        for axis in wanted:
            for source in sorted(by_axis[axis]):
                if include_deleted or _visible(self._entities.get(source)):
                    links.append(ReferenceLink(axis=axis, entity_id=source))
        return tuple(links)

    # --------------------------------------------------------------- чтение

    async def get(self, entity_id: EntityId) -> Entity | None:
        entity = self._entities.get(entity_id)
        return entity if _visible(entity) else None

    async def fetch_many(self, ids: Sequence[EntityId]) -> tuple[Entity, ...]:
        found = (
            self._entities[entity_id]
            for entity_id in ids
            if entity_id in self._entities and _visible(self._entities[entity_id])
        )
        return tuple(found)

    async def count(self) -> int:
        return sum(1 for entity in self._entities.values() if _visible(entity))

    async def list_entities(
        self, include_deleted: bool = False, archive_id: str | None = None
    ) -> tuple[Entity, ...]:
        wanted_archive = validate_archive_id(archive_id) if archive_id is not None else None
        entities = (self._entities[entity_id] for entity_id in sorted(self._entities))
        return tuple(
            entity
            for entity in entities
            if (include_deleted or _visible(entity))
            and (wanted_archive is None or entity.archive_id == wanted_archive)
        )

    # --------------------------------------------------------------- запрос

    async def query(self, query: Query, *, archive_id: str | None = None) -> QueryResult:
        explicit_archive = validate_archive_id(archive_id) if archive_id is not None else None
        errors = validate_query(self._schema, query, self.capabilities())
        if errors:
            raise StorageQueryError(errors)

        matched = [
            entity_id
            for entity_id in sorted(self._entities)
            if _visible(self._entities[entity_id])
            and (
                explicit_archive is None or self._entities[entity_id].archive_id == explicit_archive
            )
            and (
                query.archive_id is None or self._entities[entity_id].archive_id == query.archive_id
            )
            and all(_matches(self._entities[entity_id], condition) for condition in query.all)
        ]
        total = len(matched)
        window = matched[query.offset :]
        if query.limit is not None:
            window = window[: query.limit]
        return QueryResult(ids=tuple(window), total=total, limit=query.limit, offset=query.offset)

    # ------------------------------------------------------------ артефакты

    async def put_artifact(self, artifact: Artifact) -> list[DomainError]:
        errors = validate_artifact(artifact, self.capabilities())
        if errors:
            return errors

        mismatch = self._media_type_mismatch(artifact.content_hash, artifact.media_type)
        if mismatch is not None:
            return [mismatch]
        self._artifacts[artifact.content_hash] = artifact
        self._adopted.pop(artifact.content_hash, None)
        return []

    async def adopt_artifact(self, reference: ArtifactRef) -> list[DomainError]:
        errors = validate_artifact_capability(self.capabilities())
        if errors:
            return errors
        mismatch = self._media_type_mismatch(reference.content_hash, reference.media_type)
        if mismatch is not None:
            return [mismatch]
        if reference.content_hash not in self._artifacts:
            self._adopted[reference.content_hash] = reference
        return []

    async def put_artifact_stream(
        self,
        stream: BinaryIO,
        media_type: str,
        *,
        size: int | None = None,
    ) -> ArtifactWrite:
        errors = validate_artifact_capability(self.capabilities())
        if errors:
            return ArtifactWrite.failed(*errors)

        digest = hashlib.sha256()
        chunks: list[bytes] = []
        total = 0
        while chunk := stream.read(_STREAM_CHUNK):
            digest.update(chunk)
            chunks.append(chunk)
            total += len(chunk)

        if size is not None and size != total:
            return ArtifactWrite.failed(
                DomainError(
                    code=ErrorCode.ARTIFACT_SIZE_MISMATCH,
                    detail=f"artifact stream is {total} bytes, expected {size}",
                )
            )

        content_hash = digest.hexdigest()
        mismatch = self._media_type_mismatch(content_hash, media_type)
        if mismatch is not None:
            return ArtifactWrite.failed(mismatch)

        # Память — эталон, а не файловое хранилище: байты всё равно в ней.
        self._artifacts[content_hash] = Artifact(
            content_hash=content_hash, media_type=media_type, data=b"".join(chunks)
        )
        self._adopted.pop(content_hash, None)
        return ArtifactWrite.stored(
            ArtifactRef(content_hash=content_hash, media_type=media_type, size=total)
        )

    async def open_artifact(self, content_hash: str) -> BinaryIO | None:
        artifact = self._artifacts.get(content_hash)
        if artifact is None:
            return None
        return BytesIO(artifact.data)

    async def get_artifact(self, content_hash: str) -> Artifact | None:
        return self._artifacts.get(content_hash)

    async def list_artifacts(self) -> tuple[ArtifactRef, ...]:
        merged = {
            content_hash: ArtifactRef(
                content_hash=artifact.content_hash,
                media_type=artifact.media_type,
                size=artifact.size,
            )
            for content_hash, artifact in self._artifacts.items()
        }
        merged.update(self._adopted)
        return tuple(merged[key] for key in sorted(merged))

    def _media_type_mismatch(self, content_hash: str, media_type: str) -> DomainError | None:
        """Одни байты — одно описание: другой `media_type` не перезаписывает."""
        stored = self._artifacts.get(content_hash)
        if stored is None or stored.media_type == media_type:
            return None
        return DomainError(
            code=ErrorCode.ARTIFACT_MISMATCH,
            detail=(
                f"artifact {content_hash!r} is already stored as "
                f"{stored.media_type!r}, not {media_type!r}"
            ),
        )

    async def delete_artifact(self, content_hash: str) -> list[DomainError]:
        users = sorted(
            str(entity.id)
            for entity in self._entities.values()
            if content_hash in {ref.content_hash for ref in entity.artifacts.values()}
        )
        if users:
            return [
                DomainError(
                    code=ErrorCode.ARTIFACT_IN_USE,
                    detail=(
                        f"artifact {content_hash!r} is referenced by "
                        f"{', '.join(users)}; remove the references first"
                    ),
                    entity_id=EntityId(users[0]),
                )
            ]
        self._artifacts.pop(content_hash, None)
        self._adopted.pop(content_hash, None)
        return []

    def capabilities(self) -> frozenset[StorageCapability]:
        return MEMORY_CAPABILITIES


def _conflict(
    stored: Entity | None, expected_rev: int | None, entity_id: EntityId
) -> DomainError | None:
    """Сверить ожидаемую ревизию (ADR-0024): `0` — создание, `N` — правка."""
    if expected_rev is None:
        return None
    current = stored.rev if stored is not None else 0
    if current == expected_rev:
        return None
    detail = (
        f"revision mismatch: expected {expected_rev}, current {current}"
        if stored is not None
        else f"revision mismatch: expected {expected_rev}, object does not exist"
    )
    return DomainError(code=ErrorCode.CONFLICT, detail=detail, entity_id=entity_id)


def _visible(entity: Entity | None) -> bool:
    """Объект есть и не помечен удалённым."""
    return entity is not None and not entity.is_deleted


def _matches(entity: Entity, condition: Filter) -> bool:
    """Один фильтр против объекта (DOMAIN §5).

    Отсутствие значения — false, кроме `none_of` и `not_exists`. Ось
    `kind` виртуальная: её значение — `Entity.kind`, а не фасет.
    """
    values: tuple[FacetValue, ...] | None
    if condition.axis == KIND_AXIS_NAME:
        values = (CategoricalValue(value=str(entity.kind)),)
    elif condition.axis == ARCHIVE_ID_AXIS_NAME:
        values = (CategoricalValue(value=entity.archive_id),)
    else:
        values = entity.facets.get(condition.axis)

    if condition.op is Operator.EXISTS:
        return bool(values)
    if condition.op is Operator.NOT_EXISTS:
        return not values
    if values is None:
        return condition.op is Operator.NONE_OF

    if condition.op is Operator.CONTAINS:
        candidate = condition.values[0]
        return any(_contains(value, candidate) for value in values)
    if condition.op is Operator.ANY_OF:
        return any(_equal(value, candidate) for value in values for candidate in condition.values)
    if condition.op is Operator.NONE_OF:
        return not any(
            _equal(value, candidate) for value in values for candidate in condition.values
        )

    numbers = [value.value for value in values if isinstance(value, MeasurableValue | DateValue)]
    if not numbers:
        return False
    return any(_compare(number, condition) for number in numbers)


def _equal(value: object, candidate: str | int | float) -> bool:
    if isinstance(value, MeasurableValue):
        return value.value == float(candidate)
    if isinstance(value, DateValue):
        return value.value == candidate
    if isinstance(value, ReferenceValue):
        return str(value.target) == candidate
    if isinstance(value, CategoricalValue | TextValue):
        return value.value == candidate
    return False  # pragma: no cover - защита от нового типа фасета


def _contains(value: object, candidate: str | int | float) -> bool:
    """`contains` для текста — вхождение, для остальных — равенство."""
    if isinstance(value, TextValue):
        return str(candidate) in value.value
    return _equal(value, candidate)


def _as_number(value: str | int | float) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value


def _compare(number: int | float, condition: Filter) -> bool:
    """Числовое/date сравнение; `between` — inclusive с двух сторон."""
    first = _as_number(condition.values[0])
    if first is None:
        return False
    if condition.op is Operator.EQ:
        return number == first
    if condition.op is Operator.GT:
        return number > first
    if condition.op is Operator.LT:
        return number < first
    if condition.op is Operator.GTE:
        return number >= first
    if condition.op is Operator.LTE:
        return number <= first
    if condition.op is Operator.BETWEEN:
        second = _as_number(condition.values[1])
        if second is None:
            return False
        low, high = sorted((first, second))
        return low <= number <= high
    return False  # pragma: no cover - защита от неверного оператора


__all__ = ["MEMORY_CAPABILITIES", "MemoryStorage"]
