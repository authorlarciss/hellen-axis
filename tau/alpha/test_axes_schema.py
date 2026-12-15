"""tau/alpha: оси и схема с встроенной осью вида; текст — фасет."""

from __future__ import annotations

import pytest

from hellen_axis.psi.contracts.alpha import (
    KIND_AXIS,
    KIND_AXIS_NAME,
    AxisDefinition,
    AxisKind,
    Kind,
    StorageSchema,
)


def test_valid_axes() -> None:
    categorical = AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL, multi=True)
    reference = AxisDefinition(name="author", kind=AxisKind.REFERENCE, target=Kind("person"))
    text = AxisDefinition(name="title", kind=AxisKind.TEXT, sortable=True, searchable=True)
    date = AxisDefinition(
        name="agent.created_at",
        kind=AxisKind.DATE,
        sortable=True,
        display_name="Created",
        display=True,
        required=True,
    )
    measurable = AxisDefinition(name="video.duration", kind=AxisKind.MEASURABLE, unit="ms")
    assert categorical.multi
    assert reference.target == Kind("person")
    assert text.sortable and text.searchable
    assert date.kind is AxisKind.DATE
    assert date.display_name == "Created" and date.required and date.display
    assert measurable.unit == "ms"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"name": "x", "kind": AxisKind.CATEGORICAL, "target": Kind("person")},
        {"name": "x", "kind": AxisKind.MEASURABLE, "strict": True},
        {"name": "x", "kind": AxisKind.MEASURABLE, "values": ("a",)},
        {"name": "x", "kind": AxisKind.CATEGORICAL, "strict": True},
        {"name": "x", "kind": AxisKind.CATEGORICAL, "values": ("a", "a")},
        {"name": "x", "kind": AxisKind.CATEGORICAL, "sortable": True},
        {"name": "x", "kind": AxisKind.TEXT, "searchable": True, "values": ("a",)},
        {"name": "x", "kind": AxisKind.TEXT, "unit": "ms"},
        {"name": "x", "kind": AxisKind.DATE, "searchable": True},
        {"name": "x", "kind": AxisKind.CATEGORICAL, "display_name": " "},
        {"name": "x", "kind": AxisKind.CATEGORICAL, "display": "yes"},
        {"name": "x", "kind": AxisKind.CATEGORICAL, "required": 1},
        {"name": "x", "kind": AxisKind.CATEGORICAL, "multi": "yes"},
        {"name": "X", "kind": AxisKind.CATEGORICAL},
        {"name": "1x", "kind": AxisKind.CATEGORICAL},
        {"name": "agent..title", "kind": AxisKind.CATEGORICAL},
    ],
)
def test_invalid_axes(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        AxisDefinition(**kwargs)  # type: ignore[arg-type]


def test_schema_has_builtin_kind_axis() -> None:
    schema = StorageSchema()
    assert schema.axes == (KIND_AXIS,)
    assert schema.axis(KIND_AXIS_NAME) == KIND_AXIS
    assert schema.user_axes == ()


def test_schema_rejects_user_kind_axis() -> None:
    with pytest.raises(ValueError, match="built-in"):
        StorageSchema(axes=(AxisDefinition(name=KIND_AXIS_NAME, kind=AxisKind.CATEGORICAL),))


def test_schema_rejects_duplicates() -> None:
    with pytest.raises(ValueError, match="duplicate axis"):
        StorageSchema(
            axes=(
                AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL),
                AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL),
            )
        )


def test_schema_derives_new_versions() -> None:
    schema = StorageSchema()
    with_axis = schema.with_axis(AxisDefinition(name="title", kind=AxisKind.TEXT, sortable=True))
    assert schema.axis("title") is None
    assert with_axis.axis("title") is not None
    assert with_axis.version == schema.version

    versioned = with_axis.with_version(2)
    assert versioned.version == 2
    assert versioned.axis("title") is not None

    with pytest.raises(ValueError):
        schema.with_axis(AxisDefinition(name="kind", kind=AxisKind.CATEGORICAL))
