"""tau/beta: разрешение фич клиента с fallback."""

from __future__ import annotations

from hellen_axis.psi.contracts.alpha import (
    ClientProfile,
    FeatureManifest,
    FeatureVariant,
)
from hellen_axis.psi.contracts.beta import fits, resolve_feature, resolve_features


def manifest(*variants: FeatureVariant) -> FeatureManifest:
    return FeatureManifest(provider="p", feature="entity.list", variants=variants)


def test_direct_match() -> None:
    profile = ClientProfile(name="ui", features=frozenset({"entity.list"}))
    resolution = resolve_feature("entity.list", profile, [manifest(FeatureVariant(name="table"))])
    assert resolution.resolved
    assert resolution.variant == "table"
    assert not resolution.fallback_used


def test_fallback_chain() -> None:
    profile = ClientProfile(
        name="ui",
        features=frozenset({"entity.list"}),
        variants=frozenset({"cards"}),
    )
    resolution = resolve_feature(
        "entity.list",
        profile,
        [manifest(FeatureVariant(name="table", fallback="cards"), FeatureVariant(name="cards"))],
    )
    assert resolution.variant == "cards"
    assert resolution.fallback_used


def test_cycle_is_reported() -> None:
    profile = ClientProfile(
        name="ui",
        features=frozenset({"entity.list"}),
        variants=frozenset({"other"}),
    )
    resolution = resolve_feature(
        "entity.list",
        profile,
        [
            manifest(
                FeatureVariant(name="a", fallback="b"),
                FeatureVariant(name="b", fallback="a"),
            )
        ],
    )
    assert not resolution.resolved
    assert "fallback cycle" in (resolution.reason or "")


def test_missing_feature_and_provider() -> None:
    profile = ClientProfile(name="ui", features=frozenset({"other"}))
    assert not resolve_feature("entity.list", profile, []).resolved
    requested = ClientProfile(name="ui", features=frozenset({"entity.list"}))
    assert not resolve_feature("entity.list", requested, []).resolved


def test_resolve_all_and_fits() -> None:
    profile = ClientProfile(
        name="ui",
        features=frozenset({"b", "a"}),
        variants=frozenset({"cards"}),
    )
    manifests = [
        FeatureManifest(provider="p", feature="a", variants=(FeatureVariant(name="cards"),)),
        FeatureManifest(provider="p", feature="b", variants=(FeatureVariant(name="cards"),)),
    ]
    resolutions = resolve_features(profile, manifests)
    assert [resolution.feature for resolution in resolutions] == ["a", "b"]
    assert all(resolution.resolved for resolution in resolutions)
    assert fits(profile, FeatureVariant(name="cards"))
    assert not fits(profile, FeatureVariant(name="table"))
    assert not fits(profile, FeatureVariant(name="cards", clients=frozenset({"cli"})))
