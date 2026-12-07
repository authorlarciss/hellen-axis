"""Оси и скаляры: измерения схемы хранилища (ADR-0001, DOMAIN §1)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from hellen_alphabet.psi.contracts.alpha import Kind

#: Имя оси/скаляра: строчная латиница, цифры, подчёркивание.
NAME_RE = re.compile(r"[a-z][a-z0-9_]*")

#: Имя встроенной оси вида: она есть в любой схеме и не объявляется рукой.
KIND_AXIS_NAME = "kind"


class AxisKind(StrEnum):
    """Тип значения оси."""

    CATEGORICAL = "categorical"
    MEASURABLE = "measurable"
    REFERENCE = "reference"


@dataclass(frozen=True, slots=True)
class AxisDefinition:
    """Именованное измерение схемы.

    Инварианты A1–A5 (DOMAIN §1): имя непустое и уникально в схеме
    (уникальность проверяет `StorageSchema`), `target` — только у
    `reference`, `strict` и `values` — только у `categorical`,
    `strict` требует непустого словаря значений.
    """

    name: str
    kind: AxisKind
    multi: bool = False
    target: Kind | None = None
    strict: bool = False
    values: tuple[str, ...] = ()
    description: str | None = None

    def __post_init__(self) -> None:
        if NAME_RE.fullmatch(self.name) is None:
            raise ValueError(f"axis {self.name!r}: нужна строчная латиница, цифры и `_`")
        if self.kind is not AxisKind.REFERENCE and self.target is not None:
            raise ValueError(f"axis {self.name!r}: target разрешён только для reference")
        if self.kind is not AxisKind.CATEGORICAL and self.strict:
            raise ValueError(f"axis {self.name!r}: strict разрешён только для categorical")
        if self.kind is not AxisKind.CATEGORICAL and self.values:
            raise ValueError(f"axis {self.name!r}: values разрешены только для categorical")
        if self.strict and not self.values:
            raise ValueError(f"axis {self.name!r}: strict требует непустого словаря")
        if len(set(self.values)) != len(self.values):
            raise ValueError(f"axis {self.name!r}: дубликаты в словаре значений")
        if self.target is not None and not isinstance(self.target, Kind):
            object.__setattr__(self, "target", Kind(self.target))
        object.__setattr__(self, "values", tuple(self.values))


@dataclass(frozen=True, slots=True)
class ScalarDefinition:
    """Текстовое поле объекта: для показа и поиска, не для аналитики."""

    name: str
    description: str | None = None

    def __post_init__(self) -> None:
        if NAME_RE.fullmatch(self.name) is None:
            raise ValueError(f"scalar {self.name!r}: нужна строчная латиница, цифры и `_`")


__all__ = [
    "KIND_AXIS_NAME",
    "NAME_RE",
    "AxisDefinition",
    "AxisKind",
    "ScalarDefinition",
]
