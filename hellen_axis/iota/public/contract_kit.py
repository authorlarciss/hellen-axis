"""Контрактные наборы бэкендов и провайдеров.

Плагин хранилища обязан пройти `run_storage_contract` целиком. Набор
намеренно не зависит от pytest: авторы плагинов оборачивают его в свой
тест сами. Функции проверяют семантику модели, а не реализацию.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import UTC, datetime
from io import BytesIO

from hellen_alphabet.psi.contracts.alpha import Actor

from hellen_axis.iota.public.embeddings import (
    EMBEDDING_ROLE,
    make_embedding_artifact,
    model_key,
)
from hellen_axis.psi.contracts.alpha import (
    DEFAULT_ARCHIVE_ID,
    Artifact,
    ArtifactRef,
    AxisDefinition,
    AxisKind,
    CategoricalValue,
    DateValue,
    DeleteMode,
    Derivation,
    Entity,
    EntityId,
    ErrorCode,
    FacetValue,
    Filter,
    Kind,
    KindPolicy,
    MeasurableValue,
    MutationMode,
    Operator,
    Provenance,
    Query,
    QueryResult,
    ReferenceLink,
    ReferenceValue,
    StorageCapability,
    StorageSchema,
    TextValue,
    content_hash_of,
    make_artifact,
)
from hellen_axis.psi.contracts.delta import (
    IProvider,
    IReferenceIndex,
    ISimilarityIndex,
    IStorageEngine,
    StorageQueryError,
)

#: Схема, на которой проверяется бэкенд.
CONTRACT_SCHEMA = StorageSchema(
    axes=(
        AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL, multi=True),
        AxisDefinition(
            name="genre", kind=AxisKind.CATEGORICAL, strict=True, values=("noir", "epic")
        ),
        AxisDefinition(name="year", kind=AxisKind.MEASURABLE),
        AxisDefinition(name="author", kind=AxisKind.REFERENCE, target=Kind("edit")),
        AxisDefinition(name="title", kind=AxisKind.TEXT, sortable=True, searchable=True),
        AxisDefinition(name="created", kind=AxisKind.DATE, sortable=True, display_name="Created"),
    ),
)

POLICY_CONTRACT_SCHEMA = StorageSchema(
    axes=(AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL),),
    kind_policies=(
        KindPolicy(
            kind=Kind("append_only"),
            mutation=MutationMode.APPEND_ONLY,
            delete=DeleteMode.FORBID,
        ),
        KindPolicy(
            kind=Kind("immutable"),
            mutation=MutationMode.IMMUTABLE,
            delete=DeleteMode.TOMBSTONE,
        ),
        KindPolicy(
            kind=Kind("locked"),
            mutation=MutationMode.IMMUTABLE,
            delete=DeleteMode.FORBID,
        ),
    ),
)

_PROVENANCE = Provenance(
    actor=Actor.PLUGIN,
    source="contract-kit",
    at=datetime(2026, 1, 1, tzinfo=UTC),
)


def _entity(entity_id: str, *, kind: str = "edit", **facets: object) -> Entity:
    """Объект контракта: фиксированный провенанс и вид."""
    return Entity(
        id=EntityId(entity_id),
        kind=Kind(kind),
        provenance=_PROVENANCE,
        facets=facets,  # type: ignore[arg-type]
    )


def _entity_with_artifacts(
    entity_id: str, artifacts: dict[str, ArtifactRef], *, kind: str = "edit"
) -> Entity:
    """Объект с ссылками на артефакты (роли не входят в фасеты)."""
    return Entity(
        id=EntityId(entity_id),
        kind=Kind(kind),
        provenance=_PROVENANCE,
        artifacts=artifacts,
    )


#: Объекты контрактного набора: два с фасетами, один разреженный.
CONTRACT_ENTITIES: tuple[Entity, ...] = (
    Entity(
        id=EntityId("a-1"),
        kind=Kind("edit"),
        provenance=_PROVENANCE,
        facets={
            "title": (TextValue(value="Alpha"),),
            "theme": (CategoricalValue(value="cyberpunk"), CategoricalValue(value="noir")),
            "year": (MeasurableValue(value=2024.0),),
            "author": (ReferenceValue(target=EntityId("b-2")),),
            "created": (DateValue(value=1735689600000),),
        },
    ),
    Entity(
        id=EntityId("b-2"),
        kind=Kind("edit"),
        provenance=_PROVENANCE,
        facets={
            "title": (TextValue(value="Beta"),),
            "theme": (CategoricalValue(value="fantasy"),),
            "year": (MeasurableValue(value=2019.0),),
            "created": (DateValue(value=1735689600001),),
        },
    ),
    Entity(
        id=EntityId("c-3"),
        kind=Kind("note"),
        provenance=_PROVENANCE,
        facets={"title": (TextValue(value="Gamma"),)},
    ),
)

_BACKEND = Callable[[StorageSchema], IStorageEngine]


async def run_storage_contract(factory: _BACKEND, schema: StorageSchema | None = None) -> None:
    """Прогнать контрактный набор против фабрики бэкенда.

    Бросает `AssertionError` с описанием нарушения — пригодно и для pytest,
    и для самопроверки плагина скриптом.
    """
    schema = schema or CONTRACT_SCHEMA
    engine = factory(schema)
    await _check_schema(engine, schema)
    await _check_write(engine)
    await _check_query_result_refs(engine)
    await _check_missing_semantics(engine)
    await _check_facets(engine)
    await _check_sparsity(engine)
    await _check_pagination(engine)
    await _check_rejection(engine)
    await _check_tombstones(engine)
    await _check_artifacts(engine)
    await _check_artifact_streams(engine)
    await _check_revisions(factory(schema))
    await _check_schema_version(factory(schema))


async def _check_schema(engine: IStorageEngine, schema: StorageSchema) -> None:
    stored = await engine.get_schema()
    assert stored == schema, "get_schema must return the schema given to factory"
    assert stored.axis("kind") is not None, "schema must contain the built-in kind axis"
    assert await engine.count() == 0, "new backend must be empty"
    assert engine.capabilities(), "backend must declare storage capabilities"


async def _check_write(engine: IStorageEngine) -> None:
    errors = await engine.bulk_upsert(CONTRACT_ENTITIES)
    assert errors == [], f"bulk_upsert of valid entities failed: {errors}"
    assert await engine.count() == 3, "bulk_upsert must store all valid entities"

    fetched = await engine.get(EntityId("a-1"))
    assert fetched is not None and len(fetched.facets["theme"]) == 2, "multi-valued facet lost"
    assert fetched.provenance == _PROVENANCE, "object provenance must survive storage"

    assert await engine.fetch_many((EntityId("a-1"), EntityId("nope"))) == (fetched,), (
        "fetch_many must skip missing ids and keep order"
    )

    kind_edits = await engine.query(
        Query(all=(Filter(axis="kind", op=Operator.CONTAINS, values=("edit",)),))
    )
    assert _ids(kind_edits) == ["a-1", "b-2"], "kind must behave as a categorical axis"
    kind_notes = await engine.query(
        Query(all=(Filter(axis="kind", op=Operator.CONTAINS, values=("note",)),))
    )
    assert _ids(kind_notes) == ["c-3"], "kind query must find other kinds"


async def _check_query_result_refs(engine: IStorageEngine) -> None:
    result = await engine.query(
        Query(all=(Filter(axis="kind", op=Operator.CONTAINS, values=("edit",)),))
    )
    assert result.archive_id == DEFAULT_ARCHIVE_ID, "scoped query must populate archive_id"
    assert len(result.keys) == len(result.ids), "keys/ids parity"
    assert result.keys == tuple((DEFAULT_ARCHIVE_ID, entity_id) for entity_id in result.ids), (
        "keys must carry canonical (archive_id, id)"
    )
    all_result = await engine.query(
        Query(
            all=(
                Filter(
                    axis="archive_id",
                    op=Operator.CONTAINS,
                    values=(DEFAULT_ARCHIVE_ID,),
                ),
            )
        )
    )
    assert all_result.archive_id is None, "virtual archive filter has no single scope"
    assert all_result.keys == tuple(
        (DEFAULT_ARCHIVE_ID, entity_id) for entity_id in all_result.ids
    ), "all-archives query keys must stay canonical"


async def _check_revisions(engine: IStorageEngine) -> None:
    """Ревизии и оптимистичная блокировка (ADR-0024)."""
    entity = _entity("rev-1")
    assert await engine.upsert(entity, expected_rev=0) == [], "create with expected_rev=0"
    stored = await engine.get(EntityId("rev-1"))
    assert stored is not None and stored.rev == 1, "new object must start at rev 1"

    assert await engine.upsert(entity, expected_rev=1) == [], "update with matching rev"
    stored = await engine.get(EntityId("rev-1"))
    assert stored is not None and stored.rev == 2, "rev must grow on update"

    errors = await engine.upsert(entity, expected_rev=1)
    assert [error.code for error in errors] == [ErrorCode.CONFLICT], (
        "stale expected_rev must be reported as CONFLICT"
    )
    stored = await engine.get(EntityId("rev-1"))
    assert stored is not None and stored.rev == 2, "CONFLICT must not change the object"

    errors = await engine.upsert(_entity("rev-2"), expected_rev=3)
    assert [error.code for error in errors] == [ErrorCode.CONFLICT], (
        "expected_rev for missing object must be CONFLICT"
    )
    assert await engine.get(EntityId("rev-2")) is None, "CONFLICT must not create anything"


async def _check_missing_semantics(engine: IStorageEngine) -> None:
    """Обязательная таблица DOMAIN §5."""
    cases: tuple[tuple[Operator, str, tuple[str | float, ...], bool], ...] = (
        (Operator.CONTAINS, "theme", ("cyberpunk",), False),
        (Operator.ANY_OF, "theme", ("cyberpunk", "fantasy"), False),
        (Operator.NONE_OF, "theme", ("cyberpunk",), True),
        (Operator.EXISTS, "theme", (), False),
        (Operator.NOT_EXISTS, "theme", (), True),
        (Operator.EQ, "year", (2019,), False),
        (Operator.GT, "year", (1900,), False),
        (Operator.LT, "year", (9999,), False),
        (Operator.GTE, "year", (1900,), False),
        (Operator.LTE, "year", (9999,), False),
        (Operator.BETWEEN, "year", (1900, 9999), False),
    )
    for op, axis, values, expected in cases:
        result = await engine.query(Query(all=(Filter(axis=axis, op=op, values=values),)))
        present = "c-3" in _ids(result)
        assert present is expected, (
            f"missing-value semantics broken for {op.value} on {axis}: "
            f"expected {'present' if expected else 'absent'}"
        )


async def _check_facets(engine: IStorageEngine) -> None:
    contains = await engine.query(
        Query(all=(Filter(axis="theme", op=Operator.CONTAINS, values=("noir",)),))
    )
    assert _ids(contains) == ["a-1"], "contains must match a multi-valued facet"

    any_of = await engine.query(
        Query(all=(Filter(axis="theme", op=Operator.ANY_OF, values=("fantasy", "noir")),))
    )
    assert _ids(any_of) == ["a-1", "b-2"], "any_of must match objects with any listed value"

    none_of = await engine.query(
        Query(all=(Filter(axis="theme", op=Operator.NONE_OF, values=("noir",)),))
    )
    assert _ids(none_of) == ["b-2", "c-3"], "none_of must keep objects without the axis"

    between = await engine.query(
        Query(all=(Filter(axis="year", op=Operator.BETWEEN, values=(2019, 2024)),))
    )
    assert _ids(between) == ["a-1", "b-2"], "between must be inclusive"

    text = await engine.query(
        Query(all=(Filter(axis="title", op=Operator.CONTAINS, values=("Beta",)),))
    )
    assert _ids(text) == ["b-2"], "text contains must match exactly for a single word"

    date_range = await engine.query(
        Query(
            all=(
                Filter(
                    axis="created",
                    op=Operator.BETWEEN,
                    values=(1735689600000, 1735689600001),
                ),
            )
        )
    )
    assert _ids(date_range) == ["a-1", "b-2"], "date between must be inclusive"
    date_gt = await engine.query(
        Query(all=(Filter(axis="created", op=Operator.GT, values=(1735689600000,)),))
    )
    assert _ids(date_gt) == ["b-2"], "date gt must compare UTC milliseconds"
    date_missing = await engine.query(Query(all=(Filter(axis="created", op=Operator.NOT_EXISTS),)))
    assert _ids(date_missing) == ["c-3"], "date axis must remain sparse"


async def _check_sparsity(engine: IStorageEngine) -> None:
    before = await engine.count()
    errors = await engine.add_axis(AxisDefinition(name="language", kind=AxisKind.CATEGORICAL))
    assert errors == [], f"add_axis on fresh axis failed: {errors}"
    assert await engine.count() == before, "add_axis must not materialise values on old objects"

    present = await engine.query(Query(all=(Filter(axis="language", op=Operator.EXISTS),)))
    assert _ids(present) == [], "old objects must be sparse on a new axis"

    absent = await engine.query(Query(all=(Filter(axis="language", op=Operator.NOT_EXISTS),)))
    assert _ids(absent) == ["a-1", "b-2", "c-3"], "all old objects must be not_exists on new axis"

    duplicate = await engine.add_axis(AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL))
    assert {error.code for error in duplicate} == {ErrorCode.DUPLICATE_AXIS}, (
        "add_axis must reject duplicates"
    )


async def _check_pagination(engine: IStorageEngine) -> None:
    page = await engine.query(Query(limit=2, offset=1))
    assert _ids(page) == ["b-2", "c-3"], "pagination must be deterministic and ordered by id"
    assert page.total == 3 and page.limit == 2 and page.offset == 1, "pagination metadata broken"


async def _check_rejection(engine: IStorageEngine) -> None:
    errors = await engine.upsert(
        _entity("dangling", author=(ReferenceValue(target=EntityId("x")),))
    )
    assert {error.code for error in errors} == {ErrorCode.DANGLING_REFERENCE}, (
        "dangling reference must be rejected on write"
    )

    errors = await engine.upsert(
        _entity(
            "cardinality",
            year=(MeasurableValue(value=1), MeasurableValue(value=2)),
        )
    )
    assert {error.code for error in errors} == {ErrorCode.CARDINALITY_VIOLATION}, (
        "non-multi axis must reject several values"
    )

    errors = await engine.upsert(_entity("vocabulary", genre=(CategoricalValue(value="punk"),)))
    assert {error.code for error in errors} == {ErrorCode.UNKNOWN_CATEGORY}, (
        "strict vocabulary must be enforced"
    )

    errors = await engine.upsert(
        _entity("wrong-target", author=(ReferenceValue(target=EntityId("c-3")),))
    )
    assert {error.code for error in errors} == {ErrorCode.REFERENCE_KIND_MISMATCH}, (
        "reference target kind must be checked"
    )

    unsupported = Query(any=(Filter(axis="year", op=Operator.EXISTS),))
    try:
        await engine.query(unsupported)
    except StorageQueryError as error:
        assert {item.code for item in error.errors} == {ErrorCode.UNSUPPORTED_QUERY}, (
            "any/not must fail with UNSUPPORTED_QUERY"
        )
    else:  # pragma: no cover - защита от тихой деградации
        raise AssertionError("query with any/not must be rejected, not executed")


def _ids(result: QueryResult) -> list[str]:
    return [str(entity_id) for entity_id in result.ids]


async def _check_tombstones(engine: IStorageEngine) -> None:
    """Tombstone-семантика: объект скрыт из выдачи, но виден синхронизации."""
    target = EntityId("b-2")
    original = await engine.get(target)
    assert original is not None, "contract entity must exist before tombstone check"

    tombstone = _replace_deleted(original, datetime.now(UTC))
    errors = await engine.upsert(tombstone)
    assert errors == [], f"tombstone write failed: {errors}"

    assert await engine.get(target) is None, "tombstone must be invisible via get"
    assert await engine.count() == 2, "tombstone must not be counted"

    visible = {str(entity.id) for entity in await engine.list_entities()}
    assert str(target) not in visible, "tombstone must be invisible in list_entities()"
    assert len(visible) == 2, "list_entities() must return visible objects only"

    everything = {str(entity.id) for entity in await engine.list_entities(include_deleted=True)}
    assert str(target) in everything and len(everything) == 3, (
        "list_entities(include_deleted=True) must expose tombstones"
    )

    result = await engine.query(Query())
    assert str(target) not in [str(entity_id) for entity_id in result.ids], (
        "tombstone must not appear in query results"
    )
    assert result.total == 2, "query total must exclude tombstones"

    restored = _replace_deleted(original, None)
    assert await engine.upsert(restored) == [], "resurrect failed"
    assert await engine.count() == 3, "resurrect must bring the object back"


def _replace_deleted(entity: Entity, deleted_at: datetime | None) -> Entity:
    """Копия объекта с другим `deleted_at` (dataclass, не pydantic)."""
    from dataclasses import replace

    return replace(entity, deleted_at=deleted_at)


async def _check_artifacts(engine: IStorageEngine) -> None:
    """Артефакты: адресация по хэшу, дедупликация, ссылки, удаление."""
    artifact = make_artifact(b"contract-preview-bytes", "image/png")

    if StorageCapability.ARTIFACTS not in engine.capabilities():
        errors = await engine.put_artifact(artifact)
        assert {error.code for error in errors} == {ErrorCode.UNSUPPORTED_ARTIFACT}, (
            "backend without ARTIFACTS must reject put_artifact with UNSUPPORTED_ARTIFACT"
        )
        assert await engine.get_artifact(artifact.content_hash) is None, (
            "backend without ARTIFACTS must not return artifacts"
        )
        assert await engine.list_artifacts() == (), "backend without ARTIFACTS must list nothing"
        return

    assert await engine.put_artifact(artifact) == [], "put_artifact must accept a valid artifact"
    assert await engine.put_artifact(artifact) == [], "put_artifact must be idempotent"
    assert await engine.list_artifacts() == (
        ArtifactRef(
            content_hash=artifact.content_hash,
            media_type=artifact.media_type,
            size=artifact.size,
        ),
    ), "list_artifacts must report metadata of stored artifacts, deduplicated by hash"
    assert await engine.get_artifact(artifact.content_hash) == artifact, (
        "get_artifact must return the stored bytes"
    )

    same_bytes_other_type = Artifact(
        content_hash=artifact.content_hash, media_type="image/jpeg", data=artifact.data
    )
    mismatch = await engine.put_artifact(same_bytes_other_type)
    assert {error.code for error in mismatch} == {ErrorCode.ARTIFACT_MISMATCH}, (
        "same content hash with another media_type must be rejected"
    )

    reference = ArtifactRef(
        content_hash=artifact.content_hash,
        media_type=artifact.media_type,
        size=artifact.size,
    )
    holder = _entity_with_artifacts("art-1", {"preview": reference})
    assert await engine.upsert(holder) == [], "entity may reference a stored artifact"

    in_use = await engine.delete_artifact(artifact.content_hash)
    assert {error.code for error in in_use} == {ErrorCode.ARTIFACT_IN_USE}, (
        "artifact referenced by an object must not be deleted"
    )

    missing = ArtifactRef(content_hash="0" * 64, media_type="image/png", size=1)
    errors = await engine.upsert(_entity_with_artifacts("art-2", {"preview": missing}))
    assert {error.code for error in errors} == {ErrorCode.DANGLING_ARTIFACT}, (
        "reference to a missing artifact must be rejected"
    )

    assert await engine.upsert(_entity("art-1")) == [], "dropping the reference must succeed"
    assert await engine.delete_artifact(artifact.content_hash) == [], (
        "unreferenced artifact must be deletable"
    )
    assert await engine.get_artifact(artifact.content_hash) is None, "deleted artifact must be gone"


async def _check_artifact_streams(engine: IStorageEngine) -> None:
    """Потоковая запись и чтение (ADR-0027)."""
    payload = b"streamed-artifact-bytes" * 500
    content_hash = content_hash_of(payload)

    if StorageCapability.ARTIFACTS not in engine.capabilities():
        refused = await engine.put_artifact_stream(BytesIO(payload), "application/octet-stream")
        assert {error.code for error in refused.errors} == {ErrorCode.UNSUPPORTED_ARTIFACT}, (
            "backend without ARTIFACTS must reject put_artifact_stream"
        )
        assert refused.ref is None, "refused stream must not produce a reference"
        assert await engine.open_artifact(content_hash) is None, (
            "backend without ARTIFACTS must not open artifacts"
        )
        return

    written = await engine.put_artifact_stream(BytesIO(payload), "text/plain")
    assert written.errors == (), f"put_artifact_stream failed: {written.errors}"
    assert written.ref is not None and written.ok, "successful stream write must return a ref"
    assert written.ref.content_hash == content_hash, "stream hash must be sha256 of its bytes"
    assert written.ref.size == len(payload), "stream ref must report the real size"
    assert await engine.list_artifacts() == (written.ref,), (
        "streamed artifact must be listed exactly once"
    )

    stream = await engine.open_artifact(content_hash)
    assert stream is not None, "open_artifact must return the stored bytes"
    try:
        assert stream.read() == payload, "open_artifact must return the original bytes"
    finally:
        stream.close()

    again = await engine.put_artifact_stream(BytesIO(payload), "text/plain")
    assert again.ref == written.ref, "stream write must be idempotent and deduplicated"

    short = await engine.put_artifact_stream(BytesIO(payload), "text/plain", size=1)
    assert {error.code for error in short.errors} == {ErrorCode.ARTIFACT_SIZE_MISMATCH}, (
        "declared size different from the stream must be rejected"
    )
    assert short.ref is None, "rejected stream must not produce a reference"

    wrong_type = await engine.put_artifact_stream(BytesIO(payload), "text/html")
    assert {error.code for error in wrong_type.errors} == {ErrorCode.ARTIFACT_MISMATCH}, (
        "same bytes with another media_type must be rejected for streams too"
    )

    assert await engine.delete_artifact(content_hash) == [], "unreferenced stream must be deletable"
    assert await engine.open_artifact(content_hash) is None, "deleted stream must be gone"

    adopted_bytes = b"adopted-artifact-bytes"
    adopted = ArtifactRef(
        content_hash=content_hash_of(adopted_bytes),
        media_type="text/plain",
        size=len(adopted_bytes),
    )
    assert await engine.adopt_artifact(adopted) == [], "adopt_artifact must accept metadata"
    assert adopted in await engine.list_artifacts(), "adopted artifact must be listed"
    assert await engine.get_artifact(adopted.content_hash) is None, (
        "adopted artifact has no bytes inside the engine"
    )

    holder = _entity_with_artifacts("adopt-1", {"preview": adopted})
    assert await engine.upsert(holder) == [], "adopted artifact must satisfy reference checks"
    in_use = await engine.delete_artifact(adopted.content_hash)
    assert {error.code for error in in_use} == {ErrorCode.ARTIFACT_IN_USE}, (
        "adopted artifact referenced by an object must not be deleted"
    )
    assert await engine.upsert(_entity("adopt-1")) == []
    assert await engine.delete_artifact(adopted.content_hash) == [], (
        "unreferenced adopted artifact must be deletable"
    )
    assert adopted not in await engine.list_artifacts(), "deleted adopted artifact must be gone"


async def _check_schema_version(engine: IStorageEngine) -> None:
    """Схема — данные: версия и новая ось переживают `set_schema`."""
    original = await engine.get_schema()
    migrated = original.with_axis(
        AxisDefinition(name="language2", kind=AxisKind.CATEGORICAL)
    ).with_version(2)
    assert await engine.set_schema(migrated) == [], "set_schema of a compatible schema failed"
    stored = await engine.get_schema()
    assert stored.version == 2, "schema version must be persisted"
    assert stored.axis("language2") is not None, "schema axis must be persisted"

    assert (
        await engine.upsert(_entity("schema-holder", theme=(CategoricalValue(value="x"),))) == []
    ), "schema holder must be stored"
    broken = StorageSchema(version=3, axes=())
    errors = await engine.set_schema(broken)
    assert errors, "set_schema must reject a schema that invalidates existing objects"
    assert (await engine.get_schema()).version == 2, "failed set_schema must not change the schema"


# --------------------------------------------------------------- обратные ссылки

#: Схема для контракта обратных ссылок: две reference-оси и одна обычная.
REFERENCE_CONTRACT_SCHEMA = StorageSchema(
    axes=(
        AxisDefinition(name="links", kind=AxisKind.REFERENCE, multi=True, target=Kind("note")),
        AxisDefinition(name="mentions", kind=AxisKind.REFERENCE, multi=True, target=Kind("note")),
        AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL, multi=True),
    )
)


def _note(entity_id: str, **facets: object) -> Entity:
    """Объект вида «note» без скаляров: набору важны только ссылки."""
    return _entity(entity_id, kind="note", **facets)


async def run_policy_contract(factory: _BACKEND) -> None:
    """Проверить KindPolicy: mutation/delete и атомарность bulk."""
    engine = factory(POLICY_CONTRACT_SCHEMA)
    edited = _entity("edit-1", kind="edit")
    assert await engine.upsert(edited) == []
    changed_edit = _entity("edit-1", kind="edit", theme=(CategoricalValue(value="x"),))
    assert await engine.upsert(changed_edit) == [], "mutable kind must allow update"
    tombstone = _replace_deleted(changed_edit, datetime.now(UTC))
    assert await engine.upsert(tombstone) == [], "mutable+tombstone must allow delete"

    append_only = _entity("append-1", kind="append_only")
    assert await engine.upsert(append_only) == [], "append_only must allow create"
    append_update = _entity("append-1", kind="append_only", theme=(CategoricalValue(value="x"),))
    errors = await engine.upsert(append_update)
    assert {error.code for error in errors} == {ErrorCode.APPEND_ONLY_OBJECT}, (
        "append_only must reject updates"
    )
    errors = await engine.upsert(_replace_deleted(append_only, datetime.now(UTC)))
    assert {error.code for error in errors} == {ErrorCode.DELETE_FORBIDDEN}, (
        "append_only+forbid must reject tombstone"
    )

    immutable = _entity("imm-1", kind="immutable")
    assert await engine.upsert(immutable) == [], "immutable must allow create"
    immutable_update = _entity("imm-1", kind="immutable", theme=(CategoricalValue(value="x"),))
    errors = await engine.upsert(immutable_update)
    assert {error.code for error in errors} == {ErrorCode.IMMUTABLE_OBJECT}, (
        "immutable must reject update"
    )
    assert await engine.upsert(_replace_deleted(immutable, datetime.now(UTC))) == [], (
        "immutable+tombstone must allow tombstone"
    )

    locked = _entity("locked-1", kind="locked")
    assert await engine.upsert(locked) == [], "locked must allow create"
    errors = await engine.upsert(_replace_deleted(locked, datetime.now(UTC)))
    assert {error.code for error in errors} == {ErrorCode.DELETE_FORBIDDEN}, (
        "locked+forbid must reject tombstone"
    )

    bulk_errors = await engine.bulk_upsert(
        [
            _entity("append-1", kind="append_only", theme=(CategoricalValue(value="x"),)),
            _entity("new-in-batch", kind="edit"),
        ]
    )
    assert {error.code for error in bulk_errors} == {ErrorCode.APPEND_ONLY_OBJECT}, (
        "bulk policy errors must be reported"
    )
    assert await engine.get(EntityId("new-in-batch")) is None, (
        "bulk policy violation must be atomic"
    )


async def run_reference_index_contract(
    factory: _BACKEND, schema: StorageSchema | None = None
) -> None:
    """Прогнать контракт обратных ссылок (ADR-0021) против фабрики бэкенда."""
    engine = factory(schema or REFERENCE_CONTRACT_SCHEMA)
    assert isinstance(engine, IReferenceIndex), "backend must implement IReferenceIndex"
    assert StorageCapability.TRAVERSE_REFERENCES in engine.capabilities(), (
        "backend must declare TRAVERSE_REFERENCES"
    )
    await _check_reference_basics(engine)
    await _check_reference_axes_filter(engine)
    await _check_reference_replace(engine)
    await _check_reference_batch(engine)
    await _check_reference_tombstone(engine)
    await _check_reference_order(engine)


async def _check_reference_basics(engine: IStorageEngine) -> None:
    assert isinstance(engine, IReferenceIndex), "reference checks need the port"
    assert await engine.references_to(EntityId("nobody")) == (), (
        "empty store must have no incoming links"
    )
    await engine.bulk_upsert(
        [
            _note("src", links=(ReferenceValue(target=EntityId("dst")),)),
            _note("dst"),
        ]
    )
    assert await engine.references_to(EntityId("dst")) == (
        ReferenceLink(axis="links", entity_id=EntityId("src")),
    ), "incoming link must carry axis and source"

    await engine.upsert(_note("plain", theme=(CategoricalValue(value="x"),)))
    assert await engine.references_to(EntityId("plain")) == (), (
        "non-reference facets must not be indexed"
    )


async def _check_reference_axes_filter(engine: IStorageEngine) -> None:
    assert isinstance(engine, IReferenceIndex), "reference checks need the port"
    target = await engine.references_to(EntityId("dst"))
    assert [link.axis for link in target] == ["links"], "only the linking axis is reported"

    await engine.upsert(_note("mentions-src", mentions=(ReferenceValue(target=EntityId("dst")),)))
    both = await engine.references_to(EntityId("dst"))
    assert [link.axis for link in both] == ["links", "mentions"], "all axes by default"
    only = await engine.references_to(EntityId("dst"), ["mentions"])
    assert [link.axis for link in only] == ["mentions"], "axes filter must narrow the result"
    assert await engine.references_to(EntityId("dst"), []) == (), (
        "empty axes sequence means 'no axes', not 'all axes'"
    )
    assert await engine.references_to(EntityId("dst"), ["unknown-axis"]) == (), (
        "unknown axis yields nothing instead of an error"
    )


async def _check_reference_replace(engine: IStorageEngine) -> None:
    assert isinstance(engine, IReferenceIndex), "reference checks need the port"
    await engine.bulk_upsert([_note("mover"), _note("target-a"), _note("target-b")])
    await engine.upsert(_note("mover", links=(ReferenceValue(target=EntityId("target-a")),)))
    assert (await engine.references_to(EntityId("target-a")))[0].entity_id == EntityId("mover")

    await engine.upsert(_note("mover", links=(ReferenceValue(target=EntityId("target-b")),)))
    assert await engine.references_to(EntityId("target-a")) == (), (
        "re-upsert must drop the previous link"
    )
    assert (await engine.references_to(EntityId("target-b")))[0].entity_id == EntityId("mover")

    await engine.upsert(_note("mover"))
    assert await engine.references_to(EntityId("target-b")) == (), (
        "removing the facet must remove the link"
    )


async def _check_reference_batch(engine: IStorageEngine) -> None:
    assert isinstance(engine, IReferenceIndex), "reference checks need the port"
    errors = await engine.bulk_upsert(
        [
            _note("batch-a", links=(ReferenceValue(target=EntityId("batch-b")),)),
            _note("batch-b", links=(ReferenceValue(target=EntityId("batch-c")),)),
            _note("batch-c"),
        ]
    )
    assert errors == [], "batch references must validate across the whole batch"
    sources = await engine.references_to(EntityId("batch-c"))
    assert [str(link.entity_id) for link in sources] == ["batch-b"], (
        "batch must be visible in the reverse index"
    )


async def _check_reference_tombstone(engine: IStorageEngine) -> None:
    assert isinstance(engine, IReferenceIndex), "reference checks need the port"
    deleted = datetime(2026, 1, 1, tzinfo=UTC)
    await engine.bulk_upsert(
        [
            _note("ghost", links=(ReferenceValue(target=EntityId("alive")),)),
            _note("alive"),
        ]
    )
    await engine.upsert(
        _replace_deleted(
            _note("ghost", links=(ReferenceValue(target=EntityId("alive")),)),
            deleted,
        )
    )
    assert await engine.references_to(EntityId("alive")) == (), (
        "links from tombstone sources are hidden by default"
    )
    revived = await engine.references_to(EntityId("alive"), include_deleted=True)
    assert [str(link.entity_id) for link in revived] == ["ghost"], (
        "include_deleted=True must return tombstone sources"
    )


async def _check_reference_order(engine: IStorageEngine) -> None:
    assert isinstance(engine, IReferenceIndex), "reference checks need the port"
    await engine.bulk_upsert(
        [
            _note(
                "z",
                links=(
                    ReferenceValue(target=EntityId("hub")),
                    ReferenceValue(target=EntityId("hub")),
                ),
            ),
            _note("a", links=(ReferenceValue(target=EntityId("hub")),)),
            _note("m", mentions=(ReferenceValue(target=EntityId("hub")),)),
            _note("hub"),
        ]
    )
    links = await engine.references_to(EntityId("hub"))
    assert [(link.axis, str(link.entity_id)) for link in links] == [
        ("links", "a"),
        ("links", "z"),
        ("mentions", "m"),
    ], f"order must be deterministic (axis, then id), got {links}"


# --------------------------------------------------------------- близость

#: Схема для контрактного набора близости: фильтр `where` по теме.
SIMILARITY_CONTRACT_SCHEMA = StorageSchema(
    axes=(
        AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL, multi=True),
        AxisDefinition(name="title", kind=AxisKind.TEXT, sortable=True),
    ),
)

#: Происхождение тестовой модели: ключ `test-embedder@1.0`.
_SIMILARITY_DERIVATION = Derivation(
    plugin="test-embedder", version="1.0", at=datetime(2026, 1, 1, tzinfo=UTC)
)


async def run_similarity_index_contract(
    factory: _BACKEND, schema: StorageSchema | None = None
) -> None:
    """Прогнать контракт поиска по близости (ADR-0023) против фабрики."""
    engine = factory(schema or SIMILARITY_CONTRACT_SCHEMA)
    assert isinstance(engine, ISimilarityIndex), "backend must implement ISimilarityIndex"
    assert StorageCapability.SIMILARITY_SEARCH in engine.capabilities(), (
        "backend must declare SIMILARITY_SEARCH"
    )
    model = model_key(_SIMILARITY_DERIVATION)
    assert model == "test-embedder@1.0"
    assert await engine.similar_to([1.0, 0.0], model=model) == (), "empty store must have no hits"
    await _check_similarity_ranking(engine, model)
    await _check_similarity_filters(engine, model)
    await _check_similarity_model_isolation(engine, model)
    await _check_similarity_tombstone(engine, model)
    await _check_similarity_ties(engine, model)
    await _check_similarity_archive_scope(engine)
    await _check_similarity_chunks(engine)
    await _check_similarity_rejections(engine, model)


async def _embed(
    engine: IStorageEngine,
    entity_id: str,
    vector: tuple[float, ...],
    derivation: Derivation,
    *,
    facets: dict[str, tuple[FacetValue, ...]] | None = None,
    archive_id: str = DEFAULT_ARCHIVE_ID,
    role: str = EMBEDDING_ROLE,
) -> None:
    """Объект с артефактом `embedding[role]` и происхождением модели."""
    artifact = make_embedding_artifact(vector)
    errors = await engine.put_artifact(artifact)
    assert errors == [], f"put_artifact of embedding failed: {errors}"
    existing = await engine.get(EntityId(entity_id), archive_id=archive_id)
    base = existing or Entity(
        id=EntityId(entity_id),
        kind=Kind("edit"),
        archive_id=archive_id,
        provenance=_PROVENANCE,
        facets=facets or {},
    )
    reference = ArtifactRef(
        content_hash=artifact.content_hash,
        media_type=artifact.media_type,
        size=artifact.size,
        derived_by=derivation,
    )
    from dataclasses import replace

    stored = replace(base, artifacts={**base.artifacts, role: reference})
    errors = await engine.upsert(stored)
    assert errors == [], f"entity with embedding failed: {errors}"


async def _check_similarity_ranking(engine: IStorageEngine, model: str) -> None:
    assert isinstance(engine, ISimilarityIndex)
    derivation = _SIMILARITY_DERIVATION
    await _embed(engine, "sim-a", (1.0, 0.0), derivation)
    await _embed(engine, "sim-c", (0.6, 0.8), derivation)
    await _embed(engine, "sim-b", (0.0, 1.0), derivation)

    hits = await engine.similar_to([1.0, 0.0], model=model)
    assert [hit.id for hit in hits] == [EntityId("sim-a"), EntityId("sim-c"), EntityId("sim-b")], (
        "hits must be ordered by descending cosine"
    )
    assert math.isclose(hits[0].score, 1.0, abs_tol=1e-6), "identical direction must score 1.0"
    assert math.isclose(hits[2].score, 0.0, abs_tol=1e-6), "orthogonal vectors must score 0.0"

    top = await engine.similar_to([1.0, 0.0], model=model, k=2)
    assert [hit.id for hit in top] == [EntityId("sim-a"), EntityId("sim-c")], "k must truncate"


async def _check_similarity_filters(engine: IStorageEngine, model: str) -> None:
    assert isinstance(engine, ISimilarityIndex)
    await _embed(
        engine,
        "sim-dark",
        (0.9, 0.435),
        _SIMILARITY_DERIVATION,
        facets={"theme": (CategoricalValue(value="noir"),)},
    )

    where = Query(all=(Filter(axis="theme", op=Operator.CONTAINS, values=("noir",)),))
    hits = await engine.similar_to([1.0, 0.0], model=model, where=where)
    assert EntityId("sim-dark") in [hit.id for hit in hits], "where must not drop matching objects"
    assert EntityId("sim-a") not in [hit.id for hit in hits], (
        "where must filter candidates before comparison"
    )

    limited = await engine.similar_to([1.0, 0.0], model=model, min_score=0.95)
    assert [hit.id for hit in limited] == [EntityId("sim-a")], "min_score must keep only close hits"


async def _check_similarity_model_isolation(engine: IStorageEngine, model: str) -> None:
    assert isinstance(engine, ISimilarityIndex)
    other = Derivation(plugin="test-embedder", version="2.0", at=datetime(2026, 1, 1, tzinfo=UTC))
    await _embed(engine, "sim-other", (1.0, 0.0), other)

    hits = await engine.similar_to([1.0, 0.0], model=model)
    assert EntityId("sim-other") not in [hit.id for hit in hits], (
        "vectors of another model must not be compared"
    )
    other_hits = await engine.similar_to([1.0, 0.0], model=model_key(other) or "")
    assert [hit.id for hit in other_hits] == [EntityId("sim-other")], (
        "each model is a separate space"
    )


async def _check_similarity_tombstone(engine: IStorageEngine, model: str) -> None:
    assert isinstance(engine, ISimilarityIndex)
    stored = await engine.get(EntityId("sim-a"))
    assert stored is not None
    tombstone = _replace_deleted(stored, datetime.now(UTC))
    assert await engine.upsert(tombstone) == []

    hits = await engine.similar_to([1.0, 0.0], model=model)
    assert EntityId("sim-a") not in [hit.id for hit in hits], (
        "tombstone must not be returned as a similar object"
    )


async def _check_similarity_ties(engine: IStorageEngine, model: str) -> None:
    assert isinstance(engine, ISimilarityIndex)
    ties = Derivation(plugin="tie-embedder", version="1", at=datetime(2026, 1, 1, tzinfo=UTC))
    tie_model = model_key(ties) or ""
    await _embed(engine, "tie-b", (0.0, 2.0), ties)
    await _embed(engine, "tie-a", (0.0, 2.0), ties)

    hits = await engine.similar_to([0.0, 1.0], model=tie_model, k=2)
    assert [hit.id for hit in hits] == [EntityId("tie-a"), EntityId("tie-b")], (
        "equal scores must be ordered by id for determinism"
    )


async def _check_similarity_archive_scope(engine: IStorageEngine) -> None:
    assert isinstance(engine, ISimilarityIndex)
    deriv = Derivation(plugin="archive-embedder", version="1", at=datetime(2026, 1, 1, tzinfo=UTC))
    archive_model = model_key(deriv) or ""
    await _embed(engine, "sim-same", (1.0, 0.0), deriv)
    await _embed(
        engine,
        "sim-same",
        (1.0, 0.0),
        deriv,
        archive_id="archive-a",
    )

    legacy_hits = await engine.similar_to([1.0, 0.0], model=archive_model)
    assert [(hit.id, hit.archive_id) for hit in legacy_hits] == [
        (EntityId("sim-same"), "legacy")
    ], "default similar_to scope must be legacy"

    other_hits = await engine.similar_to([1.0, 0.0], model=archive_model, archive_id="archive-a")
    assert [(hit.id, hit.archive_id) for hit in other_hits] == [
        (EntityId("sim-same"), "archive-a")
    ], "archive scope must isolate same raw id"

    all_hits = await engine.similar_to([1.0, 0.0], model=archive_model, archive_id=None)
    assert [(hit.id, hit.archive_id) for hit in all_hits] == [
        (EntityId("sim-same"), "archive-a"),
        (EntityId("sim-same"), "legacy"),
    ], "all-archives hits must be ordered by (-score, archive_id, id)"

    assert (
        await engine.similar_to(
            [1.0, 0.0],
            model=archive_model,
            archive_id="archive-a",
            where=Query(archive_id="archive-b"),
        )
        == ()
    ), "where archive scope must not escape archive_id"
    scoped = await engine.similar_to(
        [1.0, 0.0],
        model=archive_model,
        archive_id="archive-a",
        where=Query(archive_id="archive-a"),
    )
    assert [(hit.id, hit.archive_id) for hit in scoped] == [(EntityId("sim-same"), "archive-a")]


async def _check_similarity_chunks(engine: IStorageEngine) -> None:
    assert isinstance(engine, ISimilarityIndex)
    deriv = Derivation(plugin="chunk-embedder", version="1", at=datetime(2026, 1, 1, tzinfo=UTC))
    chunk_model = model_key(deriv) or ""
    await _embed(engine, "chunk-one", (0.0, 1.0), deriv)
    await _embed(engine, "chunk-one", (1.0, 0.0), deriv, role=f"{EMBEDDING_ROLE}:chunk-1")
    await _embed(engine, "chunk-two", (0.6, 0.8), deriv, role=f"{EMBEDDING_ROLE}:chunk-1")
    await _embed(engine, "chunk-two", (0.0, 1.0), deriv, role=f"{EMBEDDING_ROLE}:chunk-2")
    await _embed(
        engine,
        "chunk-none",
        (1.0, 0.0),
        deriv,
        role="not-an-embedding",
    )
    other = Derivation(plugin="chunk-embedder", version="2", at=datetime(2026, 1, 1, tzinfo=UTC))
    await _embed(
        engine,
        "chunk-mixed",
        (1.0, 0.0),
        other,
        role=f"{EMBEDDING_ROLE}:other-model",
    )
    await _embed(engine, "chunk-mixed", (0.0, 1.0), deriv)
    no_embedding = _entity("chunk-no-embedding")
    assert await engine.upsert(no_embedding) == []

    hits = await engine.similar_to([1.0, 0.0], model=chunk_model)
    ids = [hit.id for hit in hits]
    assert ids.count(EntityId("chunk-one")) == 1, "multiple chunks must collapse to one hit"
    assert ids[:2] == [EntityId("chunk-one"), EntityId("chunk-two")], (
        "entity max chunk score must rank chunks by best cosine"
    )
    assert math.isclose(hits[0].score, 1.0, abs_tol=1e-6)
    assert math.isclose(hits[1].score, 0.6, abs_tol=1e-6)
    assert EntityId("chunk-none") not in ids, "non-embedding roles must be ignored"
    assert EntityId("chunk-no-embedding") not in ids, "entity without embeddings is ignored"

    mixed = [hit for hit in hits if hit.id == EntityId("chunk-mixed")]
    assert len(mixed) == 1 and math.isclose(mixed[0].score, 0.0, abs_tol=1e-6), (
        "different model chunk must not contribute to current model score"
    )
    other_hits = await engine.similar_to([1.0, 0.0], model=model_key(other) or "")
    assert [hit.id for hit in other_hits] == [EntityId("chunk-mixed")], (
        "chunk role with another model must be isolated"
    )


async def _check_similarity_rejections(engine: IStorageEngine, model: str) -> None:
    assert isinstance(engine, ISimilarityIndex)
    for bad_vector, bad_k, reason in (
        ([1.0, 0.0], 0, "k=0"),
        ([1.0, 0.0, 0.0], 10, "dimension mismatch"),
        ([0.0, 0.0], 10, "zero vector"),
    ):
        try:
            await engine.similar_to(bad_vector, model=model, k=bad_k)
        except ValueError:
            continue
        raise AssertionError(f"similar_to must reject {reason}")


# --------------------------------------------------------------- провайдер


async def run_provider_contract(
    factory: Callable[[], IProvider], schema: StorageSchema | None = None
) -> None:
    """Проверить живой read-only источник: схема, get, fetch_many, query.

    Провайдер не пишет в модель; набор проверяет согласованность чтения,
    а не реализацию хранилища.
    """
    provider = factory()
    assert provider.describe().strip(), "provider.describe() must be non-empty"
    assert provider.capabilities(), "provider must declare storage capabilities"
    stored_schema = await provider.get_schema()
    if schema is not None:
        assert stored_schema == schema, "provider schema must match the expected schema"
    assert stored_schema.axis("kind") is not None, "provider schema must have the kind axis"

    assert await provider.get(EntityId("missing")) is None, "missing entity must be None"
    assert await provider.fetch_many((EntityId("missing"),)) == (), (
        "fetch_many must skip missing ids"
    )

    everything = await provider.query(Query())
    assert everything.total == len(everything.ids), "query total must match ids"
    entities = await provider.fetch_many(everything.ids)
    assert {entity.id for entity in entities} == set(everything.ids), (
        "fetch_many must return every id from query"
    )
    for entity in entities:
        assert await provider.get(entity.id) == entity, "get and fetch_many must agree"

    if everything.ids:
        first = entities[0]
        by_kind = await provider.query(
            Query(all=(Filter(axis="kind", op=Operator.CONTAINS, values=(str(first.kind),)),))
        )
        assert first.id in by_kind.ids, "kind query must include an object of that kind"


__all__ = [
    "CONTRACT_ENTITIES",
    "CONTRACT_SCHEMA",
    "REFERENCE_CONTRACT_SCHEMA",
    "SIMILARITY_CONTRACT_SCHEMA",
    "run_provider_contract",
    "run_reference_index_contract",
    "run_similarity_index_contract",
    "run_storage_contract",
]
