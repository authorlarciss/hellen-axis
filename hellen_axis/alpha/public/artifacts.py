"""Артефакты: тяжёлые производные данные, адресуемые содержимым.

Артефакт — байты (превью, эмбеддинг, транскрипт), которые не являются
фасетом: фасет отвечает на «какое значение по оси», артефакт — «где лежат
данные». Адресация по хэшу содержимого делает дедупликацию свойством
модели, а не оптимизацией хранилища (ADR-0019).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from hellen_axis.alpha.public.errors import DomainError
from hellen_axis.alpha.public.provenance import Derivation

#: Алгоритм адресации артефактов. Меняется только вместе с контрактом.
HASH_ALGO = "sha256"

HASH_RE = re.compile(r"[0-9a-f]{64}")


def content_hash_of(data: bytes) -> str:
    """Хэш байтов — адрес артефакта в хранилище."""
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True, slots=True)
class ArtifactRef:
    """Ссылка объекта на артефакт: адрес, метаданные и происхождение."""

    content_hash: str
    media_type: str
    size: int
    derived_by: Derivation | None = None

    def __post_init__(self) -> None:
        if HASH_RE.fullmatch(self.content_hash) is None:
            raise ValueError(f"artifact hash {self.content_hash!r}: ожидается sha256 hex")
        if not self.media_type.strip():
            raise ValueError("artifact media_type must be non-empty")
        if isinstance(self.size, bool) or not isinstance(self.size, int) or self.size < 0:
            raise ValueError("artifact size must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class Artifact:
    """Байты плюс минимальные метаданные. Инвариант: хэш соответствует данным."""

    content_hash: str
    media_type: str
    data: bytes = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.data, bytes):
            raise TypeError("artifact data must be bytes")
        if self.content_hash != content_hash_of(self.data):
            raise ValueError("artifact content_hash must be sha256 of its data")
        if not self.media_type.strip():
            raise ValueError("artifact media_type must be non-empty")

    @property
    def size(self) -> int:
        """Размер в байтах (выводится из данных, а не хранится рядом)."""
        return len(self.data)


def make_artifact(data: bytes, media_type: str) -> Artifact:
    """Собрать артефакт: адрес считается из данных."""
    return Artifact(content_hash=content_hash_of(data), media_type=media_type, data=data)


@dataclass(frozen=True, slots=True)
class ArtifactWrite:
    """Результат записи потока: ссылка при успехе, ошибки при отказе."""

    ref: ArtifactRef | None
    errors: tuple[DomainError, ...] = ()

    @property
    def ok(self) -> bool:
        """Запись состоялась."""
        return self.ref is not None

    @classmethod
    def failed(cls, *errors: DomainError) -> ArtifactWrite:
        """Отказ записи."""
        return cls(ref=None, errors=tuple(errors))

    @classmethod
    def stored(cls, ref: ArtifactRef) -> ArtifactWrite:
        """Успешная запись (в том числе дедуплицированная)."""
        return cls(ref=ref)


__all__ = [
    "HASH_ALGO",
    "HASH_RE",
    "Artifact",
    "ArtifactRef",
    "ArtifactWrite",
    "content_hash_of",
    "make_artifact",
]
