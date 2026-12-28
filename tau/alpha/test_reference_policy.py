"""tau/alpha: reference policy metadata в AxisDefinition."""

from __future__ import annotations

import pytest

from hellen_axis.psi.contracts.alpha import (
    AxisDefinition,
    AxisKind,
    Kind,
    OnDelete,
    RefArchiveScope,
    RefClass,
)


def reference_axis(**kwargs: object) -> AxisDefinition:
    return AxisDefinition(
        name="ref",
        kind=AxisKind.REFERENCE,
        target=Kind("note"),
        **kwargs,  # type: ignore[arg-type]
    )


def test_reference_policy_enums_and_defaults() -> None:
    assert {item.value for item in RefClass} == {"hard", "soft"}
    assert {item.value for item in RefArchiveScope} == {"same", "any"}
    assert {item.value for item in OnDelete} == {"restrict", "cascade", "set_null", "retain"}

    axis = reference_axis()
    assert axis.ref_class is RefClass.HARD
    assert axis.ref_archive_scope is RefArchiveScope.SAME
    assert axis.on_delete is OnDelete.RESTRICT


def test_reference_policy_custom_and_string_coercion() -> None:
    axis = reference_axis(
        ref_class="soft",
        ref_archive_scope="any",
        on_delete="cascade",
    )
    assert axis.ref_class is RefClass.SOFT
    assert axis.ref_archive_scope is RefArchiveScope.ANY
    assert axis.on_delete is OnDelete.CASCADE
    all_on_delete = {
        axis.on_delete for axis in (reference_axis(on_delete=value.value) for value in OnDelete)
    }
    assert all_on_delete == set(OnDelete)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"ref_class": "soft"},
        {"ref_archive_scope": "any"},
        {"on_delete": "cascade"},
    ],
)
def test_reference_policy_rejected_on_non_reference_axis(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        AxisDefinition(
            name="title",
            kind=AxisKind.TEXT,
            **kwargs,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"ref_class": "invalid"},
        {"ref_archive_scope": "list"},
        {"on_delete": "nullify"},
    ],
)
def test_reference_policy_rejects_invalid_values(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        reference_axis(**kwargs)
