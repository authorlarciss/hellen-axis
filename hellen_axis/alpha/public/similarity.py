"""Близость: отдельный результат, а не `QueryResult` (ADR-0023)."""

from __future__ import annotations

import math
from dataclasses import dataclass

from hellen_axis.alpha.public.ids import (
    DEFAULT_ARCHIVE_ID,
    EntityId,
    validate_archive_id,
)


@dataclass(frozen=True, slots=True)
class SimilarHit:
    """Один результат поиска по близости: объект и его скор."""

    id: EntityId
    score: float
    archive_id: str = DEFAULT_ARCHIVE_ID

    def __post_init__(self) -> None:
        if not str(self.id):
            raise ValueError("similarity hit id must be non-empty")
        object.__setattr__(self, "archive_id", validate_archive_id(self.archive_id))
        if isinstance(self.score, bool) or not isinstance(self.score, int | float):
            raise TypeError("similarity score must be a number")
        score = float(self.score)
        if not math.isfinite(score):
            raise ValueError("similarity score must be finite")
        if not -1.0 <= score <= 1.0:
            raise ValueError("similarity score must be in [-1, 1]")
        object.__setattr__(self, "score", score)


__all__ = ["SimilarHit"]
