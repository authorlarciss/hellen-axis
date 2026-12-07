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
    DomainError,
    Entity,
    EntityId,
    ErrorCode,
    Filter,
    Kind,
    MeasurableValue,
    Operator,
    Provenance,
    Query,
    ReferenceValue,
    ScalarDefinition,
    StorageCapability,
    StorageSchema,
    make_artifact,
)
from hellen_axis.psi.contracts.beta import (
    validate_artifact,
    validate_artifact_capability,
    validate_axis,
    validate_entity,
    validate_query,
    validate_scalar,
)

SCHEMA = StorageSchema(
    axes=(
        AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL, multi=True),
        AxisDefinition(
            name="genre", kind=AxisKind.CATEGORICAL, strict=True, values=("noir", "epic")
        ),
        AxisDefinition(name="year", kind=AxisKind.MEASURABLE),
        AxisDefinition(name="author", kind=AxisKind.REFERENCE, target=Kind("edit")),
    ),
    scalars=(ScalarDefinition(name="title"),),
)

CAPS = frozenset(
    {
        StorageCapability.QUERY_CATEGORICAL,
        StorageCapability.QUERY_MEASURABLE,
        StorageCapability.QUERY_REFERENCE,
        StorageCapability.SCALAR_SEARCH,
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
            entity(theme=(CategoricalValue(value="noir"),)),
            capabilities=CAPS,
        )
        == []
    )


def test_unknown_axis_and_scalar() -> None:
    errors = validate_entity(
        SCHEMA,
        entity(unknown=(CategoricalValue(value="x"),)),
        capabilities=CAPS,
    )
    assert codes(errors) == {ErrorCode.UNKNOWN_AXIS}

    errors = validate_entity(
        SCHEMA,
        Entity(
            id=EntityId("e-2"),
            kind=Kind("edit"),
            provenance=PROVENANCE,
            scalars={"unknown": "x"},
        ),
        capabilities=CAPS,
    )
    assert codes(errors) == {ErrorCode.UNKNOWN_SCALAR}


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


def test_validate_axis_and_scalar() -> None:
    axis = AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL)
    assert codes(validate_axis(SCHEMA, axis)) == {ErrorCode.DUPLICATE_AXIS}
    assert codes(
        validate_axis(SCHEMA, AxisDefinition(name="title", kind=AxisKind.CATEGORICAL))
    ) == {ErrorCode.DUPLICATE_AXIS}
    assert validate_axis(SCHEMA, AxisDefinition(name="language", kind=AxisKind.CATEGORICAL)) == []

    scalar = ScalarDefinition(name="title")
    assert codes(validate_scalar(SCHEMA, scalar)) == {ErrorCode.DUPLICATE_SCALAR}
    assert codes(validate_scalar(SCHEMA, ScalarDefinition(name="theme"))) == {
        ErrorCode.DUPLICATE_SCALAR
    }
    assert validate_scalar(SCHEMA, ScalarDefinition(name="subtitle")) == []


def test_query_valid() -> None:
    query = Query(
        all=(
            Filter(axis="theme", op=Operator.CONTAINS, values=("noir",)),
            Filter(axis="year", op=Operator.GTE, values=(2020,)),
            Filter(axis="title", op=Operator.SCALAR_EQ, values=("Beta",)),
            Filter(axis="kind", op=Operator.CONTAINS, values=("edit",)),
        )
    )
    assert validate_query(SCHEMA, query, CAPS) == []


def test_query_rejections() -> None:
    cases: tuple[tuple[Filter, ErrorCode], ...] = (
        (Filter(axis="missing", op=Operator.EXISTS), ErrorCode.UNKNOWN_AXIS),
        (Filter(axis="missing", op=Operator.SCALAR_EQ, values=("x",)), ErrorCode.UNKNOWN_SCALAR),
        (Filter(axis="theme", op=Operator.GT, values=(1,)), ErrorCode.TYPE_MISMATCH),
        (Filter(axis="year", op=Operator.CONTAINS, values=("x",)), ErrorCode.TYPE_MISMATCH),
        (Filter(axis="genre", op=Operator.CONTAINS, values=("punk",)), ErrorCode.UNKNOWN_CATEGORY),
    )
    for condition, expected in cases:
        errors = validate_query(SCHEMA, Query(all=(condition,)), CAPS)
        assert expected in codes(errors), (condition, errors)


def test_query_requires_capabilities() -> None:
    errors = validate_query(
        SCHEMA,
        Query(all=(Filter(axis="theme", op=Operator.CONTAINS, values=("noir",)),)),
        frozenset(),
    )
    assert codes(errors) == {ErrorCode.UNSUPPORTED_QUERY}

    errors = validate_query(
        SCHEMA,
        Query(all=(Filter(axis="title", op=Operator.SCALAR_EQ, values=("x",)),)),
        frozenset(),
    )
    assert codes(errors) == {ErrorCode.UNSUPPORTED_QUERY}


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
