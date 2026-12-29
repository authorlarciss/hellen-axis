"""In-memory бэкенд: словари и списки, никакого SQL (ADR-0013).

Эталон семантики: `run_storage_contract` проверяет его так же, как любой
внешний бэкенд-плагин.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import replace
from io import BytesIO
from typing import BinaryIO

from hellen_axis.delta.public.errors import StorageQueryError
from hellen_axis.delta.public.interfaces import IReferenceIndex, ISimilarityIndex, IStorageEngine
from hellen_axis.psi.contracts.alpha import (
    ARCHIVE_ID_AXIS_NAME,
    DEFAULT_ARCHIVE_ID,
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
    EntityKey,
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
        #: Composite key partition: (archive_id, EntityId).
        self._entities: dict[EntityKey, Entity] = {}
        self._artifacts: dict[str, Artifact] = {}
        #: Артефакты, чьи байты лежат вне движка (ADR-0028).
        self._adopted: dict[str, ArtifactRef] = {}
        #: Обратный индекс: (archive, target) -> ось -> {(archive, source)}.
        self._incoming: dict[EntityKey, dict[str, set[EntityKey]]] = {}

    # ---------------------------------------------------------------- схема

    async def get_schema(self) -> StorageSchema:
        return self._schema

    def _known_by_archive(
        self, extra: Mapping[EntityKey, Entity] | None = None
    ) -> dict[str, dict[EntityId, Entity]]:
        known: dict[str, dict[EntityId, Entity]] = {}
        for (archive, entity_id), entity in self._entities.items():
            known.setdefault(archive, {})[entity_id] = entity
        if extra is not None:
            for (archive, entity_id), entity in extra.items():
                known.setdefault(archive, {})[entity_id] = entity
        return known

    async def set_schema(self, schema: StorageSchema) -> list[DomainError]:
        errors: list[DomainError] = []
        for entity in self._entities.values():
            errors.extend(
                validate_entity(
                    schema,
                    entity,
                    known_entities_by_archive=self._known_by_archive(),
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
        key: EntityKey = (validate_archive_id(entity.archive_id), entity.id)
        stored = self._entities.get(key)
        conflict = _conflict(stored, expected_rev, entity.id)
        if conflict is not None:
            return [conflict]
        policy_errors = validate_mutation(self._schema, stored, entity)
        if policy_errors:
            return policy_errors
        stamped = replace(entity, rev=(stored.rev + 1) if stored else 1)
        known = self._known_by_archive({key: stamped})
        errors = validate_entity(
            self._schema,
            stamped,
            known_entities_by_archive=known,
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
        batch_keys = [(validate_archive_id(entity.archive_id), entity.id) for entity in entities]
        duplicates = sorted(
            {f"{key[0]}/{key[1]}" for key in batch_keys if batch_keys.count(key) > 1}
        )
        if duplicates:
            return [
                DomainError(
                    code=ErrorCode.DUPLICATE_ENTITY,
                    detail=(
                        "entity id appears in batch more than once "
                        f"within archive: {', '.join(duplicates)}"
                    ),
                    entity_id=EntityId(duplicates[0].split("/", 1)[1]),
                )
            ]

        known_by_archive = self._known_by_archive(
            {key: entity for entity, key in zip(entities, batch_keys, strict=True)}
        )

        errors: list[DomainError] = []
        for entity, key in zip(entities, batch_keys, strict=True):
            stored = self._entities.get(key)
            errors.extend(validate_mutation(self._schema, stored, entity))
            errors.extend(
                validate_entity(
                    self._schema,
                    entity,
                    known_entities_by_archive=known_by_archive,
                    known_artifacts={*self._artifacts, *self._adopted},
                    capabilities=self.capabilities(),
                )
            )
        if errors:
            return errors
        for entity, key in zip(entities, batch_keys, strict=True):
            stored = self._entities.get(key)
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
        archive_id: str | None = DEFAULT_ARCHIVE_ID,
    ) -> tuple[SimilarHit, ...]:
        """Перебор по объектам с артефактом `embedding` в archive scope (ADR-0023)."""
        if k < 1:
            raise ValueError("k must be at least 1")
        scope = validate_archive_id(archive_id) if archive_id is not None else None
        if where is not None:
            errors = validate_query(self._schema, where, self.capabilities())
            if errors:
                raise StorageQueryError(errors)

        hits: list[SimilarHit] = []
        for key in sorted(self._entities):
            if scope is not None and key[0] != scope:
                continue
            if where is not None and where.archive_id is not None and key[0] != where.archive_id:
                continue
            entity = self._entities[key]
            if not _visible(entity):
                continue
            if where is not None and not all(
                _matches(entity, condition) for condition in where.all
            ):
                continue
            best_score: float | None = None
            for role in sorted(entity.artifacts):
                if role != EMBEDDING_ROLE and not role.startswith(f"{EMBEDDING_ROLE}:"):
                    continue
                reference = entity.artifacts[role]
                if model_key(reference.derived_by) != model:
                    continue
                artifact = self._artifacts.get(reference.content_hash)
                if artifact is None:  # принятый без байтов (ADR-0028)
                    continue
                score = cosine_similarity(vector, decode_embedding(artifact.data))
                if best_score is None or score > best_score:
                    best_score = score
            if best_score is None:
                continue
            if min_score is not None and best_score < min_score:
                continue
            hits.append(SimilarHit(id=entity.id, score=best_score, archive_id=key[0]))

        hits.sort(key=lambda hit: (-hit.score, hit.archive_id, str(hit.id)))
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
        current_key: EntityKey = (current.archive_id, current.id)
        self._entities[current_key] = current
        for axis, values in current.facets.items():
            for value in values:
                if isinstance(value, ReferenceValue):
                    target_archive = (
                        value.archive_id if value.archive_id is not None else current.archive_id
                    )
                    target_key: EntityKey = (target_archive, value.target)
                    self._incoming.setdefault(target_key, {}).setdefault(axis, set()).add(
                        current_key
                    )

    def _unindex(self, entity: Entity) -> None:
        source_key: EntityKey = (entity.archive_id, entity.id)
        for axis, values in entity.facets.items():
            for value in values:
                if not isinstance(value, ReferenceValue):
                    continue
                target_archive = (
                    value.archive_id if value.archive_id is not None else entity.archive_id
                )
                target_key: EntityKey = (target_archive, value.target)
                by_axis = self._incoming.get(target_key)
                if by_axis is None:
                    continue
                sources = by_axis.get(axis)
                if sources is None:
                    continue
                sources.discard(source_key)
                if not sources:
                    del by_axis[axis]
                if not by_axis:
                    del self._incoming[target_key]

    async def references_to(
        self,
        entity_id: EntityId,
        axes: Sequence[str] | None = None,
        *,
        include_deleted: bool = False,
        archive_id: str = DEFAULT_ARCHIVE_ID,
    ) -> tuple[ReferenceLink, ...]:
        archive = validate_archive_id(archive_id)
        target_key: EntityKey = (archive, entity_id)
        by_axis = self._incoming.get(target_key, {})
        wanted = sorted(by_axis) if axes is None else sorted({*axes} & {*by_axis})
        links: list[ReferenceLink] = []
        for axis in wanted:
            for source_key in sorted(by_axis[axis]):
                if include_deleted or _visible(self._entities.get(source_key)):
                    links.append(
                        ReferenceLink(
                            axis=axis,
                            entity_id=source_key[1],
                            archive_id=source_key[0],
                        )
                    )
        return tuple(links)

    # --------------------------------------------------------------- чтение

    async def get(self, entity_id: EntityId, archive_id: str = DEFAULT_ARCHIVE_ID) -> Entity | None:
        archive = validate_archive_id(archive_id)
        entity = self._entities.get((archive, entity_id))
        return entity if _visible(entity) else None

    async def fetch_many(
        self, ids: Sequence[EntityId], archive_id: str = DEFAULT_ARCHIVE_ID
    ) -> tuple[Entity, ...]:
        archive = validate_archive_id(archive_id)
        found = (
            self._entities[(archive, entity_id)]
            for entity_id in ids
            if (archive, entity_id) in self._entities
            and _visible(self._entities[(archive, entity_id)])
        )
        return tuple(found)

    async def delete(self, entity_id: EntityId, archive_id: str = DEFAULT_ARCHIVE_ID) -> bool:
        archive = validate_archive_id(archive_id)
        key: EntityKey = (archive, entity_id)
        entity = self._entities.pop(key, None)
        if entity is None:
            return False
        self._unindex(entity)
        return True

    async def exists(self, entity_id: EntityId, archive_id: str = DEFAULT_ARCHIVE_ID) -> bool:
        return await self.get(entity_id, archive_id=archive_id) is not None

    async def count(self, archive_id: str | None = DEFAULT_ARCHIVE_ID) -> int:
        wanted_archive = validate_archive_id(archive_id) if archive_id is not None else None
        return sum(
            1
            for (archive, _), entity in self._entities.items()
            if _visible(entity) and (wanted_archive is None or archive == wanted_archive)
        )

    async def list_entities(
        self, include_deleted: bool = False, archive_id: str | None = DEFAULT_ARCHIVE_ID
    ) -> tuple[Entity, ...]:
        wanted_archive = validate_archive_id(archive_id) if archive_id is not None else None
        return tuple(
            self._entities[key]
            for key in sorted(self._entities)
            if (include_deleted or _visible(self._entities[key]))
            and (wanted_archive is None or key[0] == wanted_archive)
        )

    # --------------------------------------------------------------- запрос

    async def query(self, query: Query, *, archive_id: str | None = None) -> QueryResult:
        explicit_archive = validate_archive_id(archive_id) if archive_id is not None else None
        errors = validate_query(self._schema, query, self.capabilities())
        if errors:
            raise StorageQueryError(errors)

        has_archive_filter = any(condition.axis == ARCHIVE_ID_AXIS_NAME for condition in query.all)
        if explicit_archive is not None:
            scope = explicit_archive
        elif query.archive_id is not None:
            scope = query.archive_id
        elif has_archive_filter:
            scope = None
        else:
            scope = DEFAULT_ARCHIVE_ID

        matched = [
            key
            for key in sorted(self._entities)
            if _visible(self._entities[key])
            and (scope is None or key[0] == scope)
            and all(_matches(self._entities[key], condition) for condition in query.all)
        ]
        total = len(matched)
        window_keys = matched[query.offset :]
        if query.limit is not None:
            window_keys = window_keys[: query.limit]
        return QueryResult(
            ids=tuple(key[1] for key in window_keys),
            keys=tuple(window_keys),
            archive_id=scope,
            total=total,
            limit=query.limit,
            offset=query.offset,
        )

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
