"""Обратные ссылки: кто указывает на объект (ADR-0021)."""

from __future__ import annotations

from dataclasses import dataclass

from hellen_axis.alpha.public.ids import EntityId


@dataclass(frozen=True, slots=True)
class ReferenceLink:
    """Входящая ссылка: ось, по которой на объект сослались, и кто сослался."""

    axis: str
    entity_id: EntityId

    def __post_init__(self) -> None:
        if not self.axis:
            raise ValueError("reference link axis must be non-empty")
        if not str(self.entity_id):
            raise ValueError("reference link entity_id must be non-empty")


__all__ = ["ReferenceLink"]
