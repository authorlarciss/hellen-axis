"""Точка входа."""

from __future__ import annotations

from hellen_axis.psi.bootstrap import build_application


def main() -> None:
    """Запустить приложение."""
    build_application().run()


if __name__ == "__main__":
    main()
