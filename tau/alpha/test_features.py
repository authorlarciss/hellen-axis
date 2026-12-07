"""tau/alpha: DTO клиентских профилей и фич."""

from __future__ import annotations

import pytest

from hellen_axis.psi.contracts.alpha import (
    ClientProfile,
    FeatureManifest,
    FeatureVariant,
)


def test_profile_and_variant() -> None:
    profile = ClientProfile(name="ui", features=frozenset({"entity.list"}))
    variant = FeatureVariant(name="cards", clients=frozenset({"ui"}))
    assert "entity.list" in profile.features
    assert variant.fallback is None


@pytest.mark.parametrize(
    "factory",
    [
        lambda: ClientProfile(name=" "),
        lambda: ClientProfile(name="ui", features=frozenset({" "})),
        lambda: FeatureVariant(name="cards", fallback="cards"),
        lambda: FeatureVariant(name="cards", fallback=" "),
        lambda: FeatureManifest(provider="p", feature="f", variants=()),
        lambda: FeatureManifest(
            provider="p",
            feature="f",
            variants=(FeatureVariant(name="a"), FeatureVariant(name="a")),
        ),
    ],
)
def test_invalid_feature_dtos(factory: object) -> None:
    with pytest.raises(ValueError):
        factory()  # type: ignore[operator]
