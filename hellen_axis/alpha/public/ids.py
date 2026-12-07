"""Идентификаторы и адреса объектов модели."""

from __future__ import annotations

from typing import NewType

from hellen_alphabet.psi.contracts.alpha import Address

#: Идентификатор объекта в хранилище модели.
EntityId = NewType("EntityId", str)

#: Authority модели в схеме `hellen://`.
AXIS_AUTHORITY = "axis"


def entity_address(entity_id: EntityId) -> Address:
    """Адрес объекта: `hellen://axis/entity/<id>`."""
    return Address(authority=AXIS_AUTHORITY, type="entity", id=str(entity_id))


def artifact_address(content_hash: str) -> Address:
    """Адрес артефакта: `hellen://axis/artifact/<sha256>`."""
    return Address(authority=AXIS_AUTHORITY, type="artifact", id=content_hash)


__all__ = ["AXIS_AUTHORITY", "EntityId", "artifact_address", "entity_address"]
