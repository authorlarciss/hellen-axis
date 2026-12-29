"""tau/alpha: запросы, фильтры и результат."""

from __future__ import annotations

import pytest

from hellen_axis.psi.contracts.alpha import (
    EntityId,
    Filter,
    Operator,
    Query,
    QueryResult,
)


def test_filter_arity() -> None:
    assert Filter(axis="theme", op=Operator.CONTAINS, values=("noir",))
    with pytest.raises(ValueError):
        Filter(axis="theme", op=Operator.CONTAINS, values=("a", "b"))
    with pytest.raises(ValueError):
        Filter(axis="theme", op=Operator.EXISTS, values=("x",))
    with pytest.raises(ValueError):
        Filter(axis="year", op=Operator.BETWEEN, values=(1,))
    with pytest.raises(ValueError):
        Filter(axis="theme", op=Operator.ANY_OF, values=())
    with pytest.raises(ValueError):
        Filter(axis="year", op=Operator.GT, values=("nope",))


def test_query_unsupported_branches() -> None:
    plain = Query(all=(Filter(axis="theme", op=Operator.EXISTS),))
    assert not plain.requires_unsupported
    assert Query(any=(Filter(axis="theme", op=Operator.EXISTS),)).requires_unsupported
    assert Query(not_=(Filter(axis="theme", op=Operator.EXISTS),)).requires_unsupported


def test_query_limits() -> None:
    assert Query(limit=1, offset=0).limit == 1
    with pytest.raises(ValueError):
        Query(limit=0)
    with pytest.raises(ValueError):
        Query(offset=-1)


def test_query_result() -> None:
    result = QueryResult(ids=(EntityId("a"),), total=1)
    assert result.ids == (EntityId("a"),)
    assert result.keys == ()
    assert result.archive_id is None
    with pytest.raises(ValueError):
        QueryResult(total=-1)


def test_query_result_canonical_keys_and_scope() -> None:
    result = QueryResult(
        ids=(EntityId("a"),),
        keys=(("legacy", EntityId("a")),),
        archive_id="legacy",
        total=1,
    )
    assert result.keys == (("legacy", EntityId("a")),)
    assert result.archive_id == "legacy"

    with pytest.raises(ValueError):
        QueryResult(ids=(EntityId("a"),), keys=(("legacy", EntityId("a"), "extra"),))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"ids": (EntityId("a"),), "keys": (("legacy", EntityId("a")), ("legacy", EntityId("b")))},
        {"ids": (EntityId("a"),), "keys": (("legacy", EntityId("b")),)},
        {
            "ids": (EntityId("a"),),
            "keys": (("legacy", EntityId("a")),),
            "archive_id": "archive-a",
        },
        {"ids": (EntityId("a"),), "keys": (("bad id", EntityId("a")),)},
        {"ids": (EntityId("a"),), "keys": (("legacy",),)},
    ],
)
def test_query_result_keys_validation(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        QueryResult(**kwargs)  # type: ignore[arg-type]
