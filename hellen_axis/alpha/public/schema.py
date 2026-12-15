"""Схема хранилища: оси и версия (DOMAIN §1, контракт 9).

Скаляров нет: текстовые поля — это `AxisKind.TEXT`, обычная ось с
флагами `sortable`/`searchable` (ADR-0003).
"""

from __future__ import annotations

from dataclasses import dataclass

from hellen_axis.alpha.public.axes import KIND_AXIS_NAME, AxisDefinition, AxisKind
from hellen_axis.alpha.public.policy import KindPolicy

#: Встроенная ось вида. Есть в любой схеме и не объявляется пользователем.
KIND_AXIS = AxisDefinition(
    name=KIND_AXIS_NAME,
    kind=AxisKind.CATEGORICAL,
    multi=False,
    description="Вид объекта (встроенная ось)",
)


@dataclass(frozen=True, slots=True)
class StorageSchema:
    """Набор измерений конкретного хранилища.

    `axes` всегда содержит встроенную ось `kind`; пользовательские оси
    лежат в `user_axes`. Версия схемы — часть данных: бэкенд обязан
    сохранять её и уметь мигрировать (контракт 9).
    """

    version: int = 1
    axes: tuple[AxisDefinition, ...] = ()
    kind_policies: tuple[KindPolicy, ...] = ()

    def __post_init__(self) -> None:
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version < 1:
            raise ValueError("schema.version must be a positive integer")
        if any(axis.name == KIND_AXIS_NAME for axis in self.axes):
            raise ValueError(f"axis {KIND_AXIS_NAME!r} is built-in and cannot be declared")
        policies = tuple(self.kind_policies)
        policy_kinds = [str(policy.kind) for policy in policies]
        duplicate_policies = sorted({kind for kind in policy_kinds if policy_kinds.count(kind) > 1})
        if duplicate_policies:
            raise ValueError(f"duplicate kind policies: {duplicate_policies}")

        axes = (KIND_AXIS, *self.axes)
        axis_names = [axis.name for axis in axes]
        duplicates = sorted({name for name in axis_names if axis_names.count(name) > 1})
        if duplicates:
            raise ValueError(f"duplicate axis names: {duplicates}")
        object.__setattr__(self, "axes", axes)
        object.__setattr__(self, "kind_policies", policies)

    @property
    def user_axes(self) -> tuple[AxisDefinition, ...]:
        """Пользовательские оси без встроенной `kind`."""
        return tuple(axis for axis in self.axes if axis.name != KIND_AXIS_NAME)

    def axis(self, name: str) -> AxisDefinition | None:
        """Определение оси по имени или `None`."""
        return next((axis for axis in self.axes if axis.name == name), None)

    def policy(self, kind: str) -> KindPolicy:
        """Политика kind; неизвестный kind получает MUTABLE/TOMBSTONE."""
        return next(
            (policy for policy in self.kind_policies if str(policy.kind) == kind),
            KindPolicy(kind=kind),  # type: ignore[arg-type]
        )

    def with_axis(self, axis: AxisDefinition) -> StorageSchema:
        """Копия схемы с добавленной осью (динамические оси, ADR-0010)."""
        if axis.name == KIND_AXIS_NAME:
            raise ValueError(f"axis {KIND_AXIS_NAME!r} is built-in")
        if self.axis(axis.name) is not None:
            raise ValueError(f"axis {axis.name!r} already exists")
        return StorageSchema(
            version=self.version,
            axes=(*self.user_axes, axis),
            kind_policies=self.kind_policies,
        )

    def with_policy(self, policy: KindPolicy) -> StorageSchema:
        """Копия схемы с добавленной/заменённой политикой kind."""
        if any(item.kind == policy.kind for item in self.kind_policies):
            raise ValueError(f"kind policy {policy.kind!r} already exists")
        return StorageSchema(
            version=self.version,
            axes=self.user_axes,
            kind_policies=(*self.kind_policies, policy),
        )

    def with_version(self, version: int) -> StorageSchema:
        """Копия схемы с другой версией (результат миграции)."""
        return StorageSchema(
            version=version,
            axes=self.user_axes,
            kind_policies=self.kind_policies,
        )


__all__ = ["KIND_AXIS", "StorageSchema"]
