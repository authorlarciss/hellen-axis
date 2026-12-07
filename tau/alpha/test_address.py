"""tau/alpha: адреса объектов и артефактов модели."""

from __future__ import annotations

import pytest

from hellen_axis.psi.contracts.alpha import (
    Address,
    EntityId,
    artifact_address,
    entity_address,
)


def test_entity_address() -> None:
    address = entity_address(EntityId("e-1"))
    assert address == Address.parse("hellen://axis/entity/e-1")
    assert str(address) == "hellen://axis/entity/e-1"


def test_artifact_address() -> None:
    address = artifact_address("a" * 64)
    assert str(address) == f"hellen://axis/artifact/{'a' * 64}"


@pytest.mark.parametrize("entity_id", ["", "e/1", "e 1"])
def test_entity_address_rejects_bad_id(entity_id: str) -> None:
    with pytest.raises(ValueError):
        entity_address(EntityId(entity_id))
