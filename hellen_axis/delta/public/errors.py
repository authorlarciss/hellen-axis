"""Ошибки модуля delta: исполнение запросов и отсутствующие порты."""

from __future__ import annotations

from collections.abc import Sequence

from hellen_axis.psi.contracts.alpha import DomainError, StorageCapability


class StorageQueryError(Exception):
    """Движок получил запрос, не прошедший валидацию.

    `DomainError` остаётся значением (DOMAIN §7): клиент получает их через
    `validate_query`. Исключение нужно, чтобы невалидированный запрос не
    вернул молча пустую выдачу.
    """

    def __init__(self, errors: Sequence[DomainError]) -> None:
        self.errors = tuple(errors)
        super().__init__("; ".join(str(error) for error in self.errors))


class UnsupportedCapabilityError(RuntimeError):
    """Запрошена операция, которой у бэкенда нет.

    Это не доменная ошибка значения, а отказ на границе порта: вызывающий
    выбрал операцию, не объявленную в `capabilities()`.
    """

    def __init__(self, capability: StorageCapability) -> None:
        self.capability = capability
        super().__init__(f"backend does not support {capability.value!r}")


__all__ = ["StorageQueryError", "UnsupportedCapabilityError"]
