"""tau/mu: версия пакета читается из контракта и с корня пакета."""

from __future__ import annotations

import hellen_axis
from hellen_axis.psi.contracts.mu import CONTRACT_VERSION, __version__


def test_version() -> None:
    assert __version__


def test_contract_version() -> None:
    assert CONTRACT_VERSION == 10


def test_package_root_exports_version() -> None:
    assert hellen_axis.__version__ == __version__
