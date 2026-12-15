"""tau/alpha: DateValue — UTC milliseconds int64."""

from __future__ import annotations

import pytest

from hellen_axis.psi.contracts.alpha import DateValue


def test_date_value_accepts_int64_utc_ms() -> None:
    value = DateValue(value=1735689600000)
    assert value.kind == "date"
    assert value.value == 1735689600000


@pytest.mark.parametrize("value", [True, False, 1.0, "2025-01-01", 2**63, -(2**63) - 1])
def test_date_value_rejects_non_int_or_out_of_range(value: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        DateValue(value=value)  # type: ignore[arg-type]
