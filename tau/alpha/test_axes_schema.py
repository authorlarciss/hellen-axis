"""tau/alpha: оси, скаляры и схема с встроенной осью вида."""

from __future__ import annotations

import pytest

from hellen_axis.psi.contracts.alpha import (
    KIND_AXIS,
    KIND_AXIS_NAME,
    AxisDefinition,
    AxisKind,
    Kind,
    ScalarDefinition,
    StorageSchema,
)


def test_valid_axes() -> None:
    categorical = AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL, multi=True)
    reference = AxisDefinition(name="author", kind=AxisKind.REFERENCE, target=Kind("person"))
    assert categorical.multi
    assert reference.target == Kind("person")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"name": "x", "kind": AxisKind.CATEGORICAL, "target": Kind("person")},
        {"name": "x", "kind": AxisKind.MEASURABLE, "strict": True},
        {"name": "x", "kind": AxisKind.MEASURABLE, "values": ("a",)},
        {"name": "x", "kind": AxisKind.CATEGORICAL, "strict": True},
        {"name": "x", "kind": AxisKind.CATEGORICAL, "values": ("a", "a")},
        {"name": "X", "kind": AxisKind.CATEGORICAL},
        {"name": "1x", "kind": AxisKind.CATEGORICAL},
    ],
)
def test_invalid_axes(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        AxisDefinition(**kwargs)  # type: ignore[arg-type]


def test_scalar_name_is_checked() -> None:
    assert ScalarDefinition(name="title").name == "title"
    with pytest.raises(ValueError):
        ScalarDefinition(name="Title")


def test_schema_has_builtin_kind_axis() -> None:
    schema = StorageSchema()
    assert schema.axes == (KIND_AXIS,)
    assert schema.axis(KIND_AXIS_NAME) == KIND_AXIS
    assert schema.user_axes == ()


def test_schema_rejects_user_kind_axis() -> None:
    with pytest.raises(ValueError, match="built-in"):
        StorageSchema(axes=(AxisDefinition(name=KIND_AXIS_NAME, kind=AxisKind.CATEGORICAL),))


def test_schema_rejects_duplicates_and_clashes() -> None:
    with pytest.raises(ValueError, match="duplicate axis"):
        StorageSchema(
            axes=(
                AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL),
                AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL),
            )
        )
    with pytest.raises(ValueError, match="both axis and scalar"):
        StorageSchema(
            axes=(AxisDefinition(name="title", kind=AxisKind.CATEGORICAL),),
            scalars=(ScalarDefinition(name="title"),),
        )


def test_schema_derives_new_versions() -> None:
    schema = StorageSchema()
    with_axis = schema.with_axis(AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL))
    assert schema.axis("theme") is None
    assert with_axis.axis("theme") is not None
    assert with_axis.version == schema.version

    with_scalar = with_axis.with_scalar(ScalarDefinition(name="title"))
    assert with_scalar.scalar("title") is not None

    versioned = with_scalar.with_version(2)
    assert versioned.version == 2
    assert versioned.axis("theme") is not None

    with pytest.raises(ValueError):
        schema.with_axis(AxisDefinition(name="kind", kind=AxisKind.CATEGORICAL))
