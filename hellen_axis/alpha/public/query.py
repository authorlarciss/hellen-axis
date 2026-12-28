"""Запросы: AST-дерево и результат (ADR-0001, DOMAIN §4, §6)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from hellen_axis.alpha.public.ids import EntityId, validate_archive_id


class Operator(StrEnum):
    """Операторы фильтра.

    `!=` намеренно отсутствует: на мультизначной оси он неоднозначен,
    вместо него `none_of`.
    """

    CONTAINS = "contains"
    ANY_OF = "any_of"
    NONE_OF = "none_of"
    EXISTS = "exists"
    NOT_EXISTS = "not_exists"
    EQ = "eq"
    GT = "gt"
    LT = "lt"
    GTE = "gte"
    LTE = "lte"
    BETWEEN = "between"


#: Операторы без аргументов.
NULLARY_OPS: frozenset[Operator] = frozenset({Operator.EXISTS, Operator.NOT_EXISTS})

#: Операторы ровно с одним аргументом.
UNARY_OPS: frozenset[Operator] = frozenset(
    {
        Operator.CONTAINS,
        Operator.EQ,
        Operator.GT,
        Operator.LT,
        Operator.GTE,
        Operator.LTE,
    }
)

#: Операторы ровно с двумя аргументами.
BINARY_OPS: frozenset[Operator] = frozenset({Operator.BETWEEN})

#: Операторы с произвольным непустым набором аргументов.
MULTI_OPS: frozenset[Operator] = frozenset({Operator.ANY_OF, Operator.NONE_OF})

#: Числовые операторы: аргументы обязаны быть числами.
NUMERIC_OPS: frozenset[Operator] = frozenset(
    {
        Operator.EQ,
        Operator.GT,
        Operator.LT,
        Operator.GTE,
        Operator.LTE,
        Operator.BETWEEN,
    }
)


@dataclass(frozen=True, slots=True)
class Filter:
    """Одно условие по оси."""

    axis: str
    op: Operator
    values: tuple[str | int | float, ...] = ()

    def __post_init__(self) -> None:
        if not self.axis:
            raise ValueError("filter axis must be non-empty")
        count = len(self.values)
        if self.op in NULLARY_OPS and count:
            raise ValueError(f"operator {self.op.value!r} takes no values")
        if self.op in UNARY_OPS and count != 1:
            raise ValueError(f"operator {self.op.value!r} takes exactly 1 value")
        if self.op in BINARY_OPS and count != 2:
            raise ValueError(f"operator {self.op.value!r} takes exactly 2 values")
        if self.op in MULTI_OPS and count < 1:
            raise ValueError(f"operator {self.op.value!r} requires at least 1 value")
        if self.op in NUMERIC_OPS and not all(
            isinstance(value, int | float) and not isinstance(value, bool) for value in self.values
        ):
            raise ValueError(f"operator {self.op.value!r} requires numeric values")
        if self.op in MULTI_OPS and not all(
            isinstance(value, str | int | float) and not isinstance(value, bool)
            for value in self.values
        ):
            raise ValueError(f"operator {self.op.value!r} requires string or numeric values")


@dataclass(frozen=True, slots=True)
class Query:
    """Дерево фильтров. В v0 исполняется только `all` (конъюнкция).

    `any` и `not` зарезервированы в AST: запрос с ними не отвергается при
    разборе, но помечается как неподдерживаемый — движок обязан вернуть
    `UnsupportedQuery`, а не тихо проигнорировать.
    """

    all: tuple[Filter, ...] = ()
    any: tuple[Filter, ...] = ()
    not_: tuple[Filter, ...] = field(default=(), metadata={"alias": "not"})
    limit: int | None = None
    offset: int = 0
    archive_id: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "all", tuple(self.all))
        object.__setattr__(self, "any", tuple(self.any))
        object.__setattr__(self, "not_", tuple(self.not_))
        if self.limit is not None and (
            isinstance(self.limit, bool) or not isinstance(self.limit, int) or self.limit < 1
        ):
            raise ValueError("query.limit must be a positive integer or None")
        if isinstance(self.offset, bool) or not isinstance(self.offset, int) or self.offset < 0:
            raise ValueError("query.offset must be a non-negative integer")
        if self.archive_id is not None:
            object.__setattr__(self, "archive_id", validate_archive_id(self.archive_id))

    @property
    def requires_unsupported(self) -> bool:
        """Исполнение невозможно в v0 (`any`/`not` не поддержаны)."""
        return bool(self.any or self.not_)


@dataclass(frozen=True, slots=True)
class QueryResult:
    """Выдача запроса: только идентификаторы и метаданные пагинации."""

    ids: tuple[EntityId, ...] = ()
    total: int = 0
    limit: int | None = None
    offset: int = 0
    archive_id: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "ids", tuple(self.ids))
        if isinstance(self.total, bool) or not isinstance(self.total, int) or self.total < 0:
            raise ValueError("query result total must be a non-negative integer")
        if self.limit is not None and (
            isinstance(self.limit, bool) or not isinstance(self.limit, int) or self.limit < 1
        ):
            raise ValueError("query result limit must be a positive integer or None")
        if isinstance(self.offset, bool) or not isinstance(self.offset, int) or self.offset < 0:
            raise ValueError("query result offset must be a non-negative integer")


__all__ = [
    "BINARY_OPS",
    "MULTI_OPS",
    "NULLARY_OPS",
    "NUMERIC_OPS",
    "UNARY_OPS",
    "Filter",
    "Operator",
    "Query",
    "QueryResult",
]
