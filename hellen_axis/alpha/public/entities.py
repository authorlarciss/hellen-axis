"""Объект модели: скаляры, разреженные фасеты, провенанс (DOMAIN §3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from hellen_alphabet.psi.contracts.alpha import (
    Address,
    Capability,
    Kind,
    Provenance,
    parse_capabilities,
)

from hellen_axis.alpha.public.artifacts import ArtifactRef
from hellen_axis.alpha.public.facets import (
    CategoricalValue,
    FacetValue,
    MeasurableValue,
    ReferenceValue,
)
from hellen_axis.alpha.public.ids import EntityId, entity_address
from hellen_axis.alpha.public.provenance import Derivation, FacetOwner, Origin


@dataclass(frozen=True, slots=True)
class Entity:
    """Универсальная единица данных: скаляры + разреженные фасеты.

    Инварианты уровня DTO: фасет непустой, владелец и производность
    указывают только на существующие фасеты, `kind` не дублируется
    фасетом. Проверки против схемы (тип оси, кардинальность, ссылки) —
    в `beta`.
    """

    id: EntityId
    kind: Kind
    provenance: Provenance
    capabilities: frozenset[Capability] = frozenset({Capability.READONLY})
    scalars: dict[str, str] = field(default_factory=dict)
    facets: dict[str, tuple[FacetValue, ...]] = field(default_factory=dict)
    owners: dict[str, FacetOwner] = field(default_factory=dict)
    derived_by: dict[str, Derivation] = field(default_factory=dict)
    artifacts: dict[str, ArtifactRef] = field(default_factory=dict)
    origin: Origin | None = None
    deleted_at: datetime | None = None
    rev: int = 0

    def __post_init__(self) -> None:
        if not str(self.id):
            raise ValueError("entity id must be non-empty")
        if not isinstance(self.kind, Kind):
            object.__setattr__(self, "kind", Kind(self.kind))
        if not isinstance(self.provenance, Provenance):
            raise TypeError("entity.provenance must be a Provenance")
        if isinstance(self.capabilities, str):
            raise TypeError("entity.capabilities must be an iterable of Capability")
        object.__setattr__(self, "capabilities", parse_capabilities(self.capabilities))

        for name, value in self.scalars.items():
            if not name:
                raise ValueError("scalar name must be non-empty")
            if not isinstance(value, str):
                raise TypeError(f"scalar {name!r} must be a string")

        facets: dict[str, tuple[FacetValue, ...]] = {}
        for name, values in self.facets.items():
            if not name:
                raise ValueError("facet axis name must be non-empty")
            if name == "kind":
                raise ValueError("facet 'kind' is reserved: use Entity.kind")
            if not values:
                raise ValueError(f"entity {self.id!r}: facet {name!r} has no values")
            for facet_value in values:
                if not isinstance(facet_value, CategoricalValue | MeasurableValue | ReferenceValue):
                    raise TypeError(f"facet {name!r}: unsupported value {facet_value!r}")
            facets[name] = tuple(values)
        object.__setattr__(self, "facets", facets)
        object.__setattr__(self, "scalars", dict(self.scalars))

        stray_owners = sorted(set(self.owners) - set(facets))
        if stray_owners:
            raise ValueError(f"entity {self.id!r}: owners refer to missing facets {stray_owners}")
        stray_derived = sorted(set(self.derived_by) - set(facets))
        if stray_derived:
            raise ValueError(
                f"entity {self.id!r}: derivation refers to missing facets {stray_derived}"
            )
        empty_roles = sorted(role for role in self.artifacts if not role.strip())
        if empty_roles:
            raise ValueError(f"entity {self.id!r}: artifact role must be non-empty")

        object.__setattr__(self, "owners", dict(self.owners))
        object.__setattr__(self, "derived_by", dict(self.derived_by))
        object.__setattr__(self, "artifacts", dict(self.artifacts))

        if self.deleted_at is not None:
            if self.deleted_at.tzinfo is None or self.deleted_at.utcoffset() is None:
                raise ValueError("entity.deleted_at must be timezone-aware")
            object.__setattr__(self, "deleted_at", self.deleted_at.astimezone(UTC))
        if isinstance(self.rev, bool) or not isinstance(self.rev, int) or self.rev < 0:
            raise ValueError("entity.rev must be a non-negative integer")
        if self.origin is not None and not isinstance(self.origin, Origin):
            raise TypeError("entity.origin must be an Origin")

    @property
    def address(self) -> Address:
        """Адрес объекта `hellen://axis/entity/<id>`."""
        return entity_address(self.id)

    @property
    def is_deleted(self) -> bool:
        """Объект — tombstone."""
        return self.deleted_at is not None


__all__ = ["Entity"]
