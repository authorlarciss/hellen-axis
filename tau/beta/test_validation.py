"""tau/beta: проверки объекта и запроса против схемы."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from hellen_axis.psi.contracts.alpha import (
    Actor,
    ArtifactRef,
    AxisDefinition,
    AxisKind,
    Capability,
    CategoricalValue,
    DateValue,
    DeleteMode,
    DomainError,
    Entity,
    EntityId,
    ErrorCode,
    Filter,
    Kind,
    KindPolicy,
    MeasurableValue,
    MutationMode,
    Operator,
    Provenance,
    Query,
    RefArchiveScope,
    RefClass,
    ReferenceValue,
    StorageCapability,
    StorageSchema,
    TextValue,
    make_artifact,
)
from hellen_axis.psi.contracts.beta import (
    validate_artifact,
    validate_artifact_capability,
    validate_axis,
    validate_entity,
    validate_mutation,
    validate_query,
)

SCHEMA = StorageSchema(
    axes=(
        AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL, multi=True),
        AxisDefinition(
            name="genre", kind=AxisKind.CATEGORICAL, strict=True, values=("noir", "epic")
        ),
        AxisDefinition(name="year", kind=AxisKind.MEASURABLE),
        AxisDefinition(name="author", kind=AxisKind.REFERENCE, target=Kind("edit")),
        AxisDefinition(name="title", kind=AxisKind.TEXT, sortable=True, searchable=True),
        AxisDefinition(name="created", kind=AxisKind.DATE, sortable=True),
    ),
)

CAPS = frozenset(
    {
        StorageCapability.QUERY_CATEGORICAL,
        StorageCapability.QUERY_MEASURABLE,
        StorageCapability.QUERY_REFERENCE,
        StorageCapability.QUERY_DATE,
        StorageCapability.REFERENCE_CHECK,
        StorageCapability.ARTIFACTS,
    }
)

PROVENANCE = Provenance(actor=Actor.USER, source="test", at=datetime(2026, 1, 1, tzinfo=UTC))


def entity(entity_id: str = "e-1", *, kind: str = "edit", **facets: object) -> Entity:
    return Entity(
        id=EntityId(entity_id),
        kind=Kind(kind),
        provenance=PROVENANCE,
        facets=facets,  # type: ignore[arg-type]
    )


def codes(errors: Sequence[DomainError]) -> set[ErrorCode]:
    return {error.code for error in errors}


def test_valid_entity() -> None:
    assert (
        validate_entity(
            SCHEMA,
            entity(
                theme=(CategoricalValue(value="noir"),),
                title=(TextValue(value="Alpha"),),
                created=(DateValue(value=1735689600000),),
            ),
            capabilities=CAPS,
        )
        == []
    )


def test_unknown_axis() -> None:
    errors = validate_entity(
        SCHEMA,
        entity(unknown=(CategoricalValue(value="x"),)),
        capabilities=CAPS,
    )
    assert codes(errors) == {ErrorCode.UNKNOWN_AXIS}


def test_type_and_cardinality() -> None:
    errors = validate_entity(
        SCHEMA,
        entity(theme=(MeasurableValue(value=1.0),)),
        capabilities=CAPS,
    )
    assert codes(errors) == {ErrorCode.TYPE_MISMATCH}

    errors = validate_entity(
        SCHEMA,
        entity(year=(MeasurableValue(value=1), MeasurableValue(value=2))),
        capabilities=CAPS,
    )
    assert codes(errors) == {ErrorCode.CARDINALITY_VIOLATION}


def test_text_on_categorical_rejected() -> None:
    errors = validate_entity(
        SCHEMA,
        entity(theme=(TextValue(value="noir"),)),
        capabilities=CAPS,
    )
    assert codes(errors) == {ErrorCode.TYPE_MISMATCH}


def test_strict_vocabulary() -> None:
    errors = validate_entity(
        SCHEMA,
        entity(genre=(CategoricalValue(value="punk"),)),
        capabilities=CAPS,
    )
    assert codes(errors) == {ErrorCode.UNKNOWN_CATEGORY}


def test_reference_check_requires_capability() -> None:
    reference = entity(author=(ReferenceValue(target=EntityId("missing")),))
    assert (
        validate_entity(
            SCHEMA,
            reference,
            known_entities={},
            capabilities=frozenset(),
        )
        == []
    )
    errors = validate_entity(
        SCHEMA,
        reference,
        known_entities={},
        capabilities=CAPS,
    )
    assert codes(errors) == {ErrorCode.DANGLING_REFERENCE}


def test_reference_target_kind() -> None:
    target = entity("target", kind="note")
    errors = validate_entity(
        SCHEMA,
        entity(author=(ReferenceValue(target=EntityId("target")),)),
        known_entities={EntityId("target"): target},
        capabilities=CAPS,
    )
    assert codes(errors) == {ErrorCode.REFERENCE_KIND_MISMATCH}


def test_soft_reference_allows_missing_target_but_checks_resolved_kind() -> None:
    schema = StorageSchema(
        axes=(
            AxisDefinition(
                name="soft_ref",
                kind=AxisKind.REFERENCE,
                target=Kind("edit"),
                ref_class=RefClass.SOFT,
                ref_archive_scope=RefArchiveScope.ANY,
            ),
        )
    )
    missing = entity(soft_ref=(ReferenceValue(target=EntityId("missing")),))
    assert validate_entity(schema, missing, known_entities={}, capabilities=CAPS) == []

    wrong_kind = entity("target", kind="note")
    errors = validate_entity(
        schema,
        entity(soft_ref=(ReferenceValue(target=EntityId("target")),)),
        known_entities={EntityId("target"): wrong_kind},
        capabilities=CAPS,
    )
    assert codes(errors) == {ErrorCode.REFERENCE_KIND_MISMATCH}

    right_kind = entity("target", kind="edit")
    assert (
        validate_entity(
            schema,
            entity(soft_ref=(ReferenceValue(target=EntityId("target")),)),
            known_entities={EntityId("target"): right_kind},
            capabilities=CAPS,
        )
        == []
    )


def test_hard_reference_still_rejects_missing_target() -> None:
    errors = validate_entity(
        SCHEMA,
        entity(author=(ReferenceValue(target=EntityId("missing")),)),
        known_entities={},
        capabilities=CAPS,
    )
    assert codes(errors) == {ErrorCode.DANGLING_REFERENCE}


def test_artifact_check_requires_capability() -> None:
    holder = Entity(
        id=EntityId("art"),
        kind=Kind("edit"),
        provenance=PROVENANCE,
        artifacts={"preview": ArtifactRef(content_hash="a" * 64, media_type="text/plain", size=1)},
    )
    assert validate_entity(SCHEMA, holder, known_artifacts=set(), capabilities=frozenset()) == []
    errors = validate_entity(SCHEMA, holder, known_artifacts=set(), capabilities=CAPS)
    assert codes(errors) == {ErrorCode.DANGLING_ARTIFACT}


def test_artifact_capability() -> None:
    assert validate_artifact_capability(CAPS) == []
    errors = validate_artifact_capability(frozenset())
    assert codes(errors) == {ErrorCode.UNSUPPORTED_ARTIFACT}
    assert codes(validate_artifact(make_artifact(b"x", "text/plain"), frozenset())) == {
        ErrorCode.UNSUPPORTED_ARTIFACT
    }


def test_validate_axis() -> None:
    axis = AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL)
    assert codes(validate_axis(SCHEMA, axis)) == {ErrorCode.DUPLICATE_AXIS}
    assert validate_axis(SCHEMA, AxisDefinition(name="language", kind=AxisKind.CATEGORICAL)) == []


def test_query_valid() -> None:
    query = Query(
        all=(
            Filter(axis="theme", op=Operator.CONTAINS, values=("noir",)),
            Filter(axis="year", op=Operator.GTE, values=(2020,)),
            Filter(axis="title", op=Operator.CONTAINS, values=("Beta",)),
            Filter(axis="created", op=Operator.BETWEEN, values=(1, 1735689600000)),
            Filter(axis="kind", op=Operator.CONTAINS, values=("edit",)),
        )
    )
    assert validate_query(SCHEMA, query, CAPS) == []


def test_query_rejections() -> None:
    cases: tuple[tuple[Filter, ErrorCode], ...] = (
        (Filter(axis="missing", op=Operator.EXISTS), ErrorCode.UNKNOWN_AXIS),
        (Filter(axis="theme", op=Operator.GT, values=(1,)), ErrorCode.TYPE_MISMATCH),
        (Filter(axis="year", op=Operator.CONTAINS, values=("x",)), ErrorCode.TYPE_MISMATCH),
        (Filter(axis="title", op=Operator.GT, values=(1,)), ErrorCode.TYPE_MISMATCH),
        (Filter(axis="genre", op=Operator.CONTAINS, values=("punk",)), ErrorCode.UNKNOWN_CATEGORY),
        (Filter(axis="created", op=Operator.CONTAINS, values=(1,)), ErrorCode.TYPE_MISMATCH),
        (Filter(axis="created", op=Operator.GT, values=(1.5,)), ErrorCode.TYPE_MISMATCH),
    )
    for condition, expected in cases:
        errors = validate_query(SCHEMA, Query(all=(condition,)), CAPS)
        assert expected in codes(errors), (condition, errors)


def test_query_requires_capabilities() -> None:
    for condition in (
        Filter(axis="theme", op=Operator.CONTAINS, values=("noir",)),
        Filter(axis="title", op=Operator.CONTAINS, values=("x",)),
        Filter(axis="author", op=Operator.CONTAINS, values=("e",)),
        Filter(axis="created", op=Operator.GTE, values=(1,)),
    ):
        errors = validate_query(SCHEMA, Query(all=(condition,)), frozenset())
        assert codes(errors) == {ErrorCode.UNSUPPORTED_QUERY}, condition


def test_query_any_not_unsupported() -> None:
    errors = validate_query(
        SCHEMA,
        Query(any=(Filter(axis="theme", op=Operator.EXISTS),)),
        CAPS,
    )
    assert codes(errors) == {ErrorCode.UNSUPPORTED_QUERY}


def test_kind_axis_query_needs_categorical_capability() -> None:
    errors = validate_query(
        SCHEMA,
        Query(all=(Filter(axis="kind", op=Operator.CONTAINS, values=("edit",)),)),
        frozenset(),
    )
    assert codes(errors) == {ErrorCode.UNSUPPORTED_QUERY}


@pytest.mark.parametrize("capability", list(Capability))
def test_entity_capabilities_are_alphabet_values(capability: Capability) -> None:
    stored = Entity(
        id=EntityId("e"),
        kind=Kind("note"),
        provenance=PROVENANCE,
        capabilities=frozenset({capability}),
    )
    assert capability in stored.capabilities


def policy_entity(entity_id: str, kind: str, *, deleted: bool = False) -> Entity:
    return Entity(
        id=EntityId(entity_id),
        kind=Kind(kind),
        provenance=PROVENANCE,
        facets={"theme": (CategoricalValue(value="x"),)},
        deleted_at=datetime(2026, 1, 1, tzinfo=UTC) if deleted else None,
    )


def test_validate_mutation_policies() -> None:
    schema = StorageSchema(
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
    existing = policy_entity("e-1", "edit")
    assert validate_mutation(schema, existing, existing) == []
    append = policy_entity("a-1", "append_only")
    assert codes(validate_mutation(schema, append, append)) == {ErrorCode.APPEND_ONLY_OBJECT}
    immutable = policy_entity("i-1", "immutable")
    assert codes(validate_mutation(schema, immutable, immutable)) == {ErrorCode.IMMUTABLE_OBJECT}
    assert (
        validate_mutation(schema, immutable, policy_entity("i-1", "immutable", deleted=True)) == []
    )
    locked = policy_entity("l-1", "locked")
    assert codes(
        validate_mutation(schema, locked, policy_entity("l-1", "locked", deleted=True))
    ) == {ErrorCode.DELETE_FORBIDDEN}
    assert codes(validate_mutation(schema, None, policy_entity("new", "locked", deleted=True))) == {
        ErrorCode.DELETE_FORBIDDEN
    }
