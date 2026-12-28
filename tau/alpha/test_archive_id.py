"""tau/alpha: Entity.archive_id validation и legacy default."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from hellen_axis.psi.contracts.alpha import (
    DEFAULT_ARCHIVE_ID,
    Actor,
    Entity,
    EntityId,
    Filter,
    Kind,
    Operator,
    Provenance,
    Query,
    validate_archive_id,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)
PROVENANCE = Provenance(actor=Actor.USER, source="test", at=NOW)


def entity(**kwargs: object) -> Entity:
    return Entity(
        id=EntityId("e-1"),
        kind=Kind("note"),
        provenance=PROVENANCE,
        **kwargs,  # type: ignore[arg-type]
    )


def test_archive_id_defaults_to_legacy() -> None:
    assert DEFAULT_ARCHIVE_ID == "legacy"
    assert entity().archive_id == "legacy"


@pytest.mark.parametrize(
    "value",
    ["legacy", "a", "archive-1", "Acme_2:foo.bar-3", "a" * 128],
)
def test_archive_id_valid(value: str) -> None:
    assert entity(archive_id=value).archive_id == value
    assert validate_archive_id(value) == value


@pytest.mark.parametrize(
    "value",
    ["", " ", "a b", " архив", "a/b", ".a", "-a", "a\n", "a" * 129],
)
def test_archive_id_invalid(value: object) -> None:
    with pytest.raises(ValueError):
        entity(archive_id=value)
    with pytest.raises(ValueError):
        validate_archive_id(value)  # type: ignore[arg-type]


def test_query_archive_id_validation_and_virtual_filter() -> None:
    assert Query().archive_id is None
    assert Query(archive_id="archive-1").archive_id == "archive-1"
    with pytest.raises(ValueError):
        Query(archive_id="bad id")
    # Виртуальный фильтр по archive_id допустим в AST.
    condition = Filter(axis="archive_id", op=Operator.CONTAINS, values=("archive-1",))
    assert Query(all=(condition,)).all[0].axis == "archive_id"
