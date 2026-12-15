"""Оси: измерения схемы хранилища (ADR-0001, ADR-0003, DOMAIN §1).

Все поля — фасеты: `AxisKind.TEXT` — обычная ось, а не скаляр.
`AxisKind.DATE` хранит UTC milliseconds since epoch (int64).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from hellen_alphabet.psi.contracts.alpha import Kind

#: Имя оси: dot-сегменты из строчной латиницы, цифр и подчёркивания.
NAME_RE = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*")

#: Имя встроенной оси вида: она есть в любой схеме и не объявляется рукой.
KIND_AXIS_NAME = "kind"


class AxisKind(StrEnum):
    """Тип значения оси."""

    CATEGORICAL = "categorical"
    MEASURABLE = "measurable"
    REFERENCE = "reference"
    DATE = "date"
    TEXT = "text"


@dataclass(frozen=True, slots=True)
class AxisDefinition:
    """Именованное измерение схемы.

    Инварианты A1–A5 (DOMAIN §1): имя непустое и уникально в схеме
    (уникальность проверяет `StorageSchema`), `target` — только у
    `reference`, `strict` и `values` — только у `categorical`,
    `sortable`/`searchable` — только у `text`.
    """

    name: str
    kind: AxisKind
    multi: bool = False
    target: Kind | None = None
    strict: bool = False
    values: tuple[str, ...] = ()
    sortable: bool = False
    searchable: bool = False
    description: str | None = None
    display_name: str | None = None
    display: bool = True
    required: bool = False
    unit: str | None = None

    def __post_init__(self) -> None:
        if NAME_RE.fullmatch(self.name) is None:
            raise ValueError(
                f"axis {self.name!r}: нужны строчные dot-сегменты из латиницы, цифр и `_`"
            )
        if not isinstance(self.kind, AxisKind):
            object.__setattr__(self, "kind", AxisKind(self.kind))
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
        if self.sortable and self.kind not in {
            AxisKind.TEXT,
            AxisKind.DATE,
            AxisKind.MEASURABLE,
        }:
            raise ValueError(
                f"axis {self.name!r}: sortable разрешён только для text/date/measurable"
            )
        if self.searchable and self.kind not in {AxisKind.TEXT, AxisKind.CATEGORICAL}:
            raise ValueError(f"axis {self.name!r}: searchable разрешён только для text/categorical")
        if self.unit is not None:
            if self.kind is not AxisKind.MEASURABLE:
                raise ValueError(f"axis {self.name!r}: unit разрешён только для measurable")
            if not self.unit.strip():
                raise ValueError(f"axis {self.name!r}: unit не может быть пустым")
        if self.display_name is not None and not self.display_name.strip():
            raise ValueError(f"axis {self.name!r}: display_name не может быть пустым")
        if not isinstance(self.display, bool):
            raise ValueError(f"axis {self.name!r}: display должен быть bool")
        if not isinstance(self.required, bool):
            raise ValueError(f"axis {self.name!r}: required должен быть bool")
        if not isinstance(self.multi, bool):
            raise ValueError(f"axis {self.name!r}: multi должен быть bool")
        if not isinstance(self.sortable, bool) or not isinstance(self.searchable, bool):
            raise ValueError(f"axis {self.name!r}: sortable/searchable должны быть bool")
        if self.target is not None and not isinstance(self.target, Kind):
            object.__setattr__(self, "target", Kind(self.target))
        object.__setattr__(self, "values", tuple(self.values))


__all__ = ["KIND_AXIS_NAME", "NAME_RE", "AxisDefinition", "AxisKind"]
