"""tau/alpha: объект, провенанс, возможности и разреженные фасеты."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from hellen_axis.psi.contracts.alpha import (
    Actor,
    Capability,
    CategoricalValue,
    DateValue,
    Derivation,
    Entity,
    EntityId,
    FacetOwner,
    Kind,
    Provenance,
    ReferenceValue,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def provenance() -> Provenance:
    return Provenance(actor=Actor.USER, source="test", at=NOW)


def test_minimal_entity() -> None:
    entity = Entity(id=EntityId("e-1"), kind=Kind("note"), provenance=provenance())
    assert entity.rev == 0
    assert entity.capabilities == frozenset({Capability.READONLY})
    assert str(entity.address) == "hellen://axis/entity/e-1"
    assert not entity.is_deleted


def test_kind_is_coerced_to_alphabet_type() -> None:
    entity = Entity(id=EntityId("e-1"), kind="note", provenance=provenance())  # type: ignore[arg-type]
    assert entity.kind == Kind("note")
    assert isinstance(entity.kind, Kind)


def test_capabilities_are_parsed_and_conflicts_rejected() -> None:
    entity = Entity(
        id=EntityId("e-1"),
        kind=Kind("note"),
        provenance=provenance(),
        capabilities=frozenset({Capability.EDITABLE, Capability.ARTIFACTS}),
    )
    assert Capability.EDITABLE in entity.capabilities
    with pytest.raises(ValueError, match="взаимоисключающи"):
        Entity(
            id=EntityId("e-2"),
            kind=Kind("note"),
            provenance=provenance(),
            capabilities=frozenset({Capability.READONLY, Capability.EDITABLE}),
        )


def test_facets_and_owners() -> None:
    entity = Entity(
        id=EntityId("e-1"),
        kind=Kind("note"),
        provenance=provenance(),
        facets={
            "theme": (CategoricalValue(value="noir"),),
            "author": (ReferenceValue(target=EntityId("p-1")),),
            "created": (DateValue(value=1735689600000),),
        },
        owners={"theme": FacetOwner.SOURCE},
        derived_by={"theme": Derivation(plugin="analyzer", version="1", at=NOW)},
    )
    assert entity.facets["theme"][0] == CategoricalValue(value="noir")
    assert entity.facets["created"][0] == DateValue(value=1735689600000)
    assert entity.owners["theme"] is FacetOwner.SOURCE
    assert entity.derived_by["theme"].plugin == "analyzer"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"facets": {"kind": (CategoricalValue(value="note"),)}},
        {"facets": {"theme": ()}},
        {"owners": {"theme": FacetOwner.SOURCE}},
        {"derived_by": {"theme": Derivation(plugin="a", version="1", at=NOW)}},
        {"deleted_at": datetime(2026, 1, 1)},
        {"rev": -1},
    ],
)
def test_invalid_entity(kwargs: dict[str, object]) -> None:
    with pytest.raises((ValueError, TypeError)):
        Entity(
            id=EntityId("e-1"),
            kind=Kind("note"),
            provenance=provenance(),
            **kwargs,  # type: ignore[arg-type]
        )


def test_entity_rejects_wrong_provenance_type() -> None:
    with pytest.raises(TypeError, match="Provenance"):
        Entity(
            id=EntityId("e-1"),
            kind=Kind("note"),
            provenance="user",  # type: ignore[arg-type]
        )


def test_deleted_at_is_normalized_to_utc() -> None:
    at = datetime(2026, 1, 1, 3, tzinfo=timezone(timedelta(hours=3)))
    entity = Entity(
        id=EntityId("e-1"),
        kind=Kind("note"),
        provenance=provenance(),
        deleted_at=at,
    )
    assert entity.deleted_at is not None
    assert entity.deleted_at.utcoffset() == timedelta(0)
    assert entity.is_deleted
