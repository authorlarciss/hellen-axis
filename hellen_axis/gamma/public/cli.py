"""Внешнее представление: командная строка. Логики здесь нет."""

from __future__ import annotations

import sys

from hellen_axis.psi.contracts.mu import __version__


def main(argv: list[str] | None = None) -> int:
    """Напечатать версию проекта."""
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] in {"-v", "--version"}:
        print(__version__)
        return 0
    print("использование: hellen-axis --version")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
