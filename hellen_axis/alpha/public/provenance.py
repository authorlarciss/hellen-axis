"""Провенанс модели: происхождение объекта и производных фасетов.

Объектный провенанс — `Provenance` из алфавита (actor/source/at, устав I2).
`Derivation` — отдельное понятие: каким плагином и версией получен
производный фасет (ADR-0018). Их не надо смешивать: у объекта один
создатель, у фасета — один анализатор.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum


class FacetOwner(StrEnum):
    """Кто владеет фасетом: источник, человек или анализ (ADR-0018)."""

    SOURCE = "source"
    USER = "user"
    AGENT = "agent"
    TOOL = "tool"
    ANALYSIS = "analysis"


@dataclass(frozen=True, slots=True)
class Derivation:
    """Происхождение производного фасета: плагин, версия, время."""

    plugin: str
    version: str
    at: datetime

    def __post_init__(self) -> None:
        if not self.plugin.strip():
            raise ValueError("derivation.plugin must be non-empty")
        if not self.version.strip():
            raise ValueError("derivation.version must be non-empty")
        if self.at.tzinfo is None or self.at.utcoffset() is None:
            raise ValueError("derivation.at must be timezone-aware")
        object.__setattr__(self, "at", self.at.astimezone(UTC))


@dataclass(frozen=True, slots=True)
class Origin:
    """Происхождение объекта из источника: ключ и хэш содержимого.

    `key` — стабильный ключ (для файлового дерева — путь относительно корня
    источника); `source_id` не выводится из пути, иначе переименование
    папки проекта ломало бы идентичность (ADR-0016).
    """

    source_id: str
    key: str
    content_hash: str | None = None
    hash_algo: str | None = None

    def __post_init__(self) -> None:
        if not self.source_id.strip():
            raise ValueError("origin.source_id must be non-empty")
        if not self.key.strip():
            raise ValueError("origin.key must be non-empty")
        if (self.content_hash is None) != (self.hash_algo is None):
            raise ValueError("origin.content_hash and origin.hash_algo must be set together")
        if self.content_hash is not None and not self.content_hash.strip():
            raise ValueError("origin.content_hash must be non-empty")
        if self.hash_algo is not None and not self.hash_algo.strip():
            raise ValueError("origin.hash_algo must be non-empty")


__all__ = ["Derivation", "FacetOwner", "Origin"]
