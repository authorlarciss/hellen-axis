"""tau/psi: сборка соединяет модули."""

from __future__ import annotations

import pytest

from hellen_axis.psi.bootstrap import build_application


def test_build_returns_application(capsys: pytest.CaptureFixture[str]) -> None:
    application = build_application()
    assert application.run(["--version"]) == 0
    assert capsys.readouterr().out.strip()
