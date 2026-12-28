"""Проверки модели: объект, ось, запрос против схемы (контракт 9).

Скаляров нет: текстовые поля — `AxisKind.TEXT`, обычные фасеты. Чистые
функции без состояния: возвращают список `DomainError`, ничего не бросают.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping

from hellen_axis.psi.contracts.alpha import (
    ARCHIVE_ID_AXIS_NAME,
    Artifact,
    AxisDefinition,
    AxisKind,
    CategoricalValue,
    DeleteMode,
    DomainError,
    Entity,
    EntityId,
    ErrorCode,
    Filter,
    MutationMode,
    Operator,
    Query,
    RefArchiveScope,
    RefClass,
    ReferenceValue,
    StorageCapability,
    StorageSchema,
)

#: Числовые операторы: только для измеримых осей.
NUMERIC_OPERATORS: frozenset[Operator] = frozenset(
    {
        Operator.EQ,
        Operator.GT,
        Operator.LT,
        Operator.GTE,
        Operator.LTE,
        Operator.BETWEEN,
    }
)

#: Операторы по множеству значений: категориальные, ссылочные и текстовые оси.
SET_OPERATORS: frozenset[Operator] = frozenset(
    {Operator.CONTAINS, Operator.ANY_OF, Operator.NONE_OF}
)

#: Существование значения: любая ось.
EXISTENCE_OPERATORS: frozenset[Operator] = frozenset({Operator.EXISTS, Operator.NOT_EXISTS})

#: Какую возможность бэкенда требует тип оси.
KIND_CAPABILITY: dict[AxisKind, StorageCapability] = {
    AxisKind.CATEGORICAL: StorageCapability.QUERY_CATEGORICAL,
    AxisKind.MEASURABLE: StorageCapability.QUERY_MEASURABLE,
    AxisKind.REFERENCE: StorageCapability.QUERY_REFERENCE,
    AxisKind.DATE: StorageCapability.QUERY_DATE,
    AxisKind.TEXT: StorageCapability.QUERY_CATEGORICAL,
}

#: Оси с числовым порядком: диапазоны и сравнения.
ORDERED_KINDS = frozenset({AxisKind.MEASURABLE, AxisKind.DATE})


def validate_axis(schema: StorageSchema, axis: AxisDefinition) -> list[DomainError]:
    """Можно ли добавить ось в схему (A1, A4)."""
    if schema.axis(axis.name) is not None:
        return [
            DomainError(
                code=ErrorCode.DUPLICATE_AXIS,
                detail="axis already exists",
                axis=axis.name,
            )
        ]
    return []


def validate_mutation(
    schema: StorageSchema,
    existing: Entity | None,
    incoming: Entity,
) -> list[DomainError]:
    """Проверить KindPolicy перед записью (контракт 11).

    Mutation отвечает за изменение существующего объекта; delete — за
    переход в tombstone. Tombstone разрешён только при TOMBSTONE policy,
    даже если mutation=APPEND_ONLY/IMMUTABLE.
    """
    policy = schema.policy(incoming.kind)
    if existing is None:
        if incoming.deleted_at is not None and policy.delete is DeleteMode.FORBID:
            return [
                DomainError(
                    code=ErrorCode.DELETE_FORBIDDEN,
                    detail=f"kind {str(incoming.kind)!r} does not allow deletion",
                    entity_id=incoming.id,
                )
            ]
        return []

    delete_requested = incoming.deleted_at is not None and existing.deleted_at is None
    if delete_requested:
        if policy.delete is DeleteMode.FORBID:
            return [
                DomainError(
                    code=ErrorCode.DELETE_FORBIDDEN,
                    detail=f"kind {str(incoming.kind)!r} does not allow deletion",
                    entity_id=incoming.id,
                )
            ]
        return []

    if policy.mutation is MutationMode.IMMUTABLE:
        return [
            DomainError(
                code=ErrorCode.IMMUTABLE_OBJECT,
                detail=f"kind {str(incoming.kind)!r} is immutable",
                entity_id=incoming.id,
            )
        ]
    if policy.mutation is MutationMode.APPEND_ONLY:
        return [
            DomainError(
                code=ErrorCode.APPEND_ONLY_OBJECT,
                detail=f"kind {str(incoming.kind)!r} is append-only",
                entity_id=incoming.id,
            )
        ]
    return []


def validate_entity(
    schema: StorageSchema,
    entity: Entity,
    *,
    known_entities: Mapping[EntityId, Entity] | None = None,
    known_entities_by_archive: Mapping[str, Mapping[EntityId, Entity]] | None = None,
    known_artifacts: Collection[str] | None = None,
    capabilities: frozenset[StorageCapability] = frozenset(),
) -> list[DomainError]:
    """Проверить объект против схемы (E2–E7, контракт 9).

    `known_entities=None` означает «проверку ссылок не выполнять»; иначе
    ссылка на отсутствующий объект даёт `DanglingReference`, а ссылка на
    объект другого вида — `ReferenceKindMismatch`. Обе проверки возможны
    только если бэкенд объявил `StorageCapability.REFERENCE_CHECK`.
    """
    errors: list[DomainError] = []
    check_references = (
        known_entities is not None or known_entities_by_archive is not None
    ) and StorageCapability.REFERENCE_CHECK in capabilities
    check_artifacts = known_artifacts is not None and StorageCapability.ARTIFACTS in capabilities

    for axis_name, values in entity.facets.items():
        axis = schema.axis(axis_name)
        if axis is None:
            errors.append(
                DomainError(
                    code=ErrorCode.UNKNOWN_AXIS,
                    detail="axis is not declared in schema",
                    axis=axis_name,
                    entity_id=entity.id,
                )
            )
            continue

        if not axis.multi and len(values) > 1:
            errors.append(
                DomainError(
                    code=ErrorCode.CARDINALITY_VIOLATION,
                    detail=f"axis accepts a single value, got {len(values)}",
                    axis=axis_name,
                    entity_id=entity.id,
                )
            )

        for value in values:
            if value.kind != axis.kind.value:
                errors.append(
                    DomainError(
                        code=ErrorCode.TYPE_MISMATCH,
                        detail=f"axis expects {axis.kind.value} value, got {value.kind}",
                        axis=axis_name,
                        entity_id=entity.id,
                    )
                )
                continue

            if (
                axis.strict
                and isinstance(value, CategoricalValue)
                and value.value not in axis.values
            ):
                errors.append(
                    DomainError(
                        code=ErrorCode.UNKNOWN_CATEGORY,
                        detail=f"value is not in the axis vocabulary: {value.value!r}",
                        axis=axis_name,
                        entity_id=entity.id,
                    )
                )

            if (
                isinstance(value, ReferenceValue)
                and check_references
                and (known_entities is not None or known_entities_by_archive is not None)
            ):
                source_archive = entity.archive_id
                effective_archive = (
                    value.archive_id if value.archive_id is not None else source_archive
                )
                if (
                    value.archive_id is not None
                    and value.archive_id != source_archive
                    and axis.ref_archive_scope is not RefArchiveScope.ANY
                ):
                    errors.append(
                        DomainError(
                            code=ErrorCode.REFERENCE_SCOPE_VIOLATION,
                            detail=(
                                f"cross-archive reference {source_archive!r} -> "
                                f"{effective_archive!r} requires ref_archive_scope=any"
                            ),
                            axis=axis_name,
                            entity_id=entity.id,
                        )
                    )
                    continue
                if known_entities_by_archive is not None:
                    target = known_entities_by_archive.get(effective_archive, {}).get(value.target)
                else:
                    target = (
                        known_entities.get(value.target)
                        if known_entities is not None and effective_archive == source_archive
                        else None
                    )
                if target is None:
                    if axis.ref_class is RefClass.SOFT:
                        continue
                    errors.append(
                        DomainError(
                            code=ErrorCode.DANGLING_REFERENCE,
                            detail=(
                                f"referenced entity does not exist: "
                                f"{effective_archive}/{value.target}"
                            ),
                            axis=axis_name,
                            entity_id=entity.id,
                        )
                    )
                elif axis.target is not None and target.kind != axis.target:
                    errors.append(
                        DomainError(
                            code=ErrorCode.REFERENCE_KIND_MISMATCH,
                            detail=(
                                f"axis targets kind {str(axis.target)!r}, "
                                f"but {str(value.target)!r} has kind {str(target.kind)!r}"
                            ),
                            axis=axis_name,
                            entity_id=entity.id,
                        )
                    )

    if check_artifacts and known_artifacts is not None:
        for role, reference in entity.artifacts.items():
            if reference.content_hash not in known_artifacts:
                errors.append(
                    DomainError(
                        code=ErrorCode.DANGLING_ARTIFACT,
                        detail=(f"artifact {role!r} is not stored: {reference.content_hash!r}"),
                        entity_id=entity.id,
                    )
                )

    return errors


def validate_artifact_capability(
    capabilities: frozenset[StorageCapability] = frozenset(),
) -> list[DomainError]:
    """Проверить, что бэкенд умеет хранить артефакты."""
    if StorageCapability.ARTIFACTS not in capabilities:
        return [
            DomainError(
                code=ErrorCode.UNSUPPORTED_ARTIFACT,
                detail="backend does not support artifacts",
            )
        ]
    return []


def validate_artifact(
    artifact: Artifact,
    capabilities: frozenset[StorageCapability] = frozenset(),
) -> list[DomainError]:
    """Проверить совместимость артефакта с возможностями хранилища."""
    del artifact  # хэш и размер уже проверены DTO
    return validate_artifact_capability(capabilities)


def validate_query(
    schema: StorageSchema,
    query: Query,
    capabilities: frozenset[StorageCapability] = frozenset(),
) -> list[DomainError]:
    """Проверить запрос против схемы и возможностей бэкенда (ADR-0012)."""
    errors: list[DomainError] = []
    if query.requires_unsupported:
        errors.append(
            DomainError(
                code=ErrorCode.UNSUPPORTED_QUERY,
                detail="any/not are reserved in AST and not supported in v0",
            )
        )
    for condition in query.all:
        errors.extend(_check_condition(schema, capabilities, condition))
    return errors


def _check_condition(
    schema: StorageSchema,
    capabilities: frozenset[StorageCapability],
    condition: Filter,
) -> list[DomainError]:
    errors: list[DomainError] = []
    if condition.axis == ARCHIVE_ID_AXIS_NAME:
        if condition.op in NUMERIC_OPERATORS:
            return [
                DomainError(
                    code=ErrorCode.TYPE_MISMATCH,
                    detail=(
                        "archive_id is a virtual categorical axis; numeric operators are invalid"
                    ),
                    axis=condition.axis,
                )
            ]
        return []

    axis = schema.axis(condition.axis)
    if axis is None:
        return [
            DomainError(
                code=ErrorCode.UNKNOWN_AXIS,
                detail="axis is not declared in schema",
                axis=condition.axis,
            )
        ]

    if condition.op in NUMERIC_OPERATORS and axis.kind not in ORDERED_KINDS:
        errors.append(
            DomainError(
                code=ErrorCode.TYPE_MISMATCH,
                detail=f"operator {condition.op.value!r} requires a measurable axis",
                axis=axis.name,
            )
        )
    elif condition.op in SET_OPERATORS and axis.kind in {
        AxisKind.MEASURABLE,
        AxisKind.DATE,
    }:
        errors.append(
            DomainError(
                code=ErrorCode.TYPE_MISMATCH,
                detail=(
                    f"operator {condition.op.value!r} cannot be used on a {axis.kind.value} axis"
                ),
                axis=axis.name,
            )
        )

    if (
        axis.kind is AxisKind.DATE
        and condition.op in NUMERIC_OPERATORS
        and any(isinstance(value, bool) or not isinstance(value, int) for value in condition.values)
    ):
        errors.append(
            DomainError(
                code=ErrorCode.TYPE_MISMATCH,
                detail="date query values must be integer UTC milliseconds",
                axis=axis.name,
            )
        )

    if condition.op not in EXISTENCE_OPERATORS:
        required = KIND_CAPABILITY[axis.kind]
        if required not in capabilities:
            errors.append(
                DomainError(
                    code=ErrorCode.UNSUPPORTED_QUERY,
                    detail=f"backend lacks capability {required.value!r}",
                    axis=axis.name,
                )
            )

    if axis.kind is AxisKind.CATEGORICAL and axis.strict:
        unknown = [
            value
            for value in condition.values
            if isinstance(value, str) and value not in axis.values
        ]
        if unknown:
            errors.append(
                DomainError(
                    code=ErrorCode.UNKNOWN_CATEGORY,
                    detail=f"values are not in the axis vocabulary: {sorted(unknown)}",
                    axis=axis.name,
                )
            )
    return errors


__all__ = [
    "EXISTENCE_OPERATORS",
    "KIND_CAPABILITY",
    "NUMERIC_OPERATORS",
    "ORDERED_KINDS",
    "SET_OPERATORS",
    "validate_artifact",
    "validate_artifact_capability",
    "validate_axis",
    "validate_entity",
    "validate_mutation",
    "validate_query",
]
