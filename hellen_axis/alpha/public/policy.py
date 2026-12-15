"""Политики вида объекта: mutation и delete (контракт 11).

Политика — данные схемы, а не параметр вызова: её нельзя обойти,
передав режим в `upsert`. Неизвестный kind получает MUTABLE/TOMBSTONE.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from hellen_alphabet.psi.contracts.alpha import Kind


class MutationMode(StrEnum):
    """Что разрешено делать с существующим объектом."""

    MUTABLE = "mutable"
    APPEND_ONLY = "append_only"
    IMMUTABLE = "immutable"


class DeleteMode(StrEnum):
    """Как можно удалять объект."""

    TOMBSTONE = "tombstone"
    FORBID = "forbid"


@dataclass(frozen=True, slots=True)
class KindPolicy:
    """Политика конкретного kind."""

    kind: Kind
    mutation: MutationMode = MutationMode.MUTABLE
    delete: DeleteMode = DeleteMode.TOMBSTONE

    def __post_init__(self) -> None:
        if not isinstance(self.kind, Kind):
            object.__setattr__(self, "kind", Kind(self.kind))
        if not isinstance(self.mutation, MutationMode):
            object.__setattr__(self, "mutation", MutationMode(self.mutation))
        if not isinstance(self.delete, DeleteMode):
            object.__setattr__(self, "delete", DeleteMode(self.delete))


__all__ = ["DeleteMode", "KindPolicy", "MutationMode"]
