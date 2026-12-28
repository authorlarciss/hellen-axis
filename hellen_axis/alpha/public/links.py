"""Обратные ссылки: кто указывает на объект (ADR-0021)."""

from __future__ import annotations

from dataclasses import dataclass

from hellen_axis.alpha.public.ids import DEFAULT_ARCHIVE_ID, EntityId, validate_archive_id


@dataclass(frozen=True, slots=True)
class ReferenceLink:
    """Входящая ссылка: ось, по которой на объект сослались, и кто сослался."""

    axis: str
    entity_id: EntityId
    archive_id: str = DEFAULT_ARCHIVE_ID

    def __post_init__(self) -> None:
        if not self.axis:
            raise ValueError("reference link axis must be non-empty")
        if not str(self.entity_id):
            raise ValueError("reference link entity_id must be non-empty")
        object.__setattr__(self, "archive_id", validate_archive_id(self.archive_id))

    @property
    def source_archive_id(self) -> str:
        """Архив источника ссылки."""
        return self.archive_id


__all__ = ["ReferenceLink"]
