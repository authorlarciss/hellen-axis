"""Значения фасетов: дискриминированный union по типу оси (ADR-0001)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from hellen_axis.alpha.public.ids import EntityId, validate_archive_id


@dataclass(frozen=True, slots=True)
class CategoricalValue:
    """Значение категориальной оси."""

    value: str

    def __post_init__(self) -> None:
        if not self.value or not self.value.strip():
            raise ValueError("categorical value must be non-empty")

    @property
    def kind(self) -> Literal["categorical"]:
        return "categorical"


@dataclass(frozen=True, slots=True)
class MeasurableValue:
    """Значение измеримой оси. Единица опциональна: 2024 и 12.5 kg."""

    value: float
    unit: str | None = None

    def __post_init__(self) -> None:
        if isinstance(self.value, bool) or not isinstance(self.value, int | float):
            raise TypeError("measurable value must be a number")
        number = float(self.value)
        if not math.isfinite(number):
            raise ValueError("measurable value must be finite")
        object.__setattr__(self, "value", number)
        if self.unit is not None and not self.unit.strip():
            raise ValueError("measurable unit must be non-empty when given")

    @property
    def kind(self) -> Literal["measurable"]:
        return "measurable"


@dataclass(frozen=True, slots=True)
class DateValue:
    """UTC instant as int64 milliseconds since Unix epoch."""

    value: int

    def __post_init__(self) -> None:
        if isinstance(self.value, bool) or not isinstance(self.value, int):
            raise TypeError("date value must be an integer UTC milliseconds")
        if not -(2**63) <= self.value < 2**63:
            raise ValueError("date value must fit int64")

    @property
    def kind(self) -> Literal["date"]:
        return "date"


@dataclass(frozen=True, slots=True)
class TextValue:
    """Значение текстовой оси: строка; сортировка/поиск — флаги оси."""

    value: str

    def __post_init__(self) -> None:
        if not self.value or not self.value.strip():
            raise ValueError("text value must be non-empty")

    @property
    def kind(self) -> Literal["text"]:
        return "text"


@dataclass(frozen=True, slots=True)
class ReferenceValue:
    """Значение ссылочной оси: идентификатор другого объекта.

    `archive_id=None` означает archive источника (same-archive shorthand).
    Явный `archive_id` — cross-archive ссылка (только для axis с ANY).
    """

    target: EntityId
    archive_id: str | None = None

    def __post_init__(self) -> None:
        if not str(self.target):
            raise ValueError("reference target must be non-empty")
        if self.archive_id is not None:
            object.__setattr__(self, "archive_id", validate_archive_id(self.archive_id))

    @property
    def kind(self) -> Literal["reference"]:
        return "reference"


#: Любое значение фасета. Тег `kind` — единственный способ различения.
type FacetValue = CategoricalValue | DateValue | MeasurableValue | ReferenceValue | TextValue

__all__ = [
    "CategoricalValue",
    "DateValue",
    "FacetValue",
    "MeasurableValue",
    "ReferenceValue",
    "TextValue",
]
