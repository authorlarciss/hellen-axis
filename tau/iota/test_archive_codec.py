"""tau/iota: аддитивная сериализация Entity.archive_id."""

from __future__ import annotations

from datetime import UTC, datetime

from hellen_axis.psi.contracts.alpha import (
    Actor,
    Entity,
    EntityId,
    Kind,
    Provenance,
)
from hellen_axis.psi.contracts.iota import entity_from_data, entity_to_data

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def make_entity(archive_id: str = "legacy") -> Entity:
    return Entity(
        id=EntityId("e-1"),
        kind=Kind("note"),
        archive_id=archive_id,
        provenance=Provenance(actor=Actor.USER, source="test", at=NOW),
    )


def test_archive_id_roundtrip() -> None:
    entity = make_entity("archive-1")
    payload = entity_to_data(entity)
    assert payload["archive_id"] == "archive-1"
    assert entity_from_data(payload) == entity


def test_legacy_payload_without_archive_id_defaults_to_legacy() -> None:
    payload = entity_to_data(make_entity())
    payload.pop("archive_id")
    restored = entity_from_data(payload)
    assert restored.archive_id == "legacy"
    assert restored == make_entity()
