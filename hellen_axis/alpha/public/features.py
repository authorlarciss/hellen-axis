"""Клиенты и фичи: язык договора «кто что умеет» (ADR-0020).

Здесь только DTO: сам выбор — в `beta` (`resolve_feature`).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class ClientProfile:
    """Кто потребляет: имя клиента, его фичи и поддерживаемые варианты.

    Пустой `variants` означает «любой вариант, который даст провайдер».
    """

    name: str
    features: frozenset[str] = field(default_factory=frozenset)
    variants: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("client name must be non-empty")
        for item in (*self.features, *self.variants):
            if not item.strip():
                raise ValueError(f"client {self.name!r}: empty feature or variant name")


@dataclass(frozen=True, slots=True)
class FeatureVariant:
    """Один вариант фичи у одного провайдера."""

    name: str
    clients: frozenset[str] = field(default_factory=frozenset)
    fallback: str | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("variant name must be non-empty")
        if self.fallback is not None:
            if not self.fallback.strip():
                raise ValueError("fallback must be a non-empty variant name")
            if self.fallback == self.name:
                raise ValueError(f"variant {self.name!r}: fallback cannot point to itself")
        for client in self.clients:
            if not client.strip():
                raise ValueError(f"variant {self.name!r}: empty client name")


@dataclass(frozen=True, slots=True)
class FeatureManifest:
    """Что провайдер предоставляет по одной фиче (ADR-0020)."""

    provider: str
    feature: str
    variants: tuple[FeatureVariant, ...]

    def __post_init__(self) -> None:
        if not self.provider.strip():
            raise ValueError("manifest provider must be non-empty")
        if not self.feature.strip():
            raise ValueError("manifest feature must be non-empty")
        if not self.variants:
            raise ValueError(f"manifest {self.provider!r}: feature needs at least one variant")
        names = [variant.name for variant in self.variants]
        if len(set(names)) != len(names):
            raise ValueError(f"manifest {self.provider!r}: duplicate variant names {names}")
        object.__setattr__(self, "variants", tuple(self.variants))


__all__ = ["ClientProfile", "FeatureManifest", "FeatureVariant"]
