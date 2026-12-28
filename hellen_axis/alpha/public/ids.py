"""Идентификаторы и адреса объектов модели."""

from __future__ import annotations

import re
from typing import NewType

from hellen_alphabet.psi.contracts.alpha import Address

#: Идентификатор объекта в хранилище модели.
EntityId = NewType("EntityId", str)

#: Authority модели в схеме `hellen://`.
AXIS_AUTHORITY = "axis"

#: Archive id по умолчанию для legacy-данных (ADR-0013 Stage 1).
DEFAULT_ARCHIVE_ID = "legacy"

#: Максимальная длина opaque archive id.
ARCHIVE_ID_MAX_LENGTH = 128

#: ASCII opaque archive id: старт alphanumeric, далее letters/digits/._:-.
ARCHIVE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")

#: Виртуальная ось/фильтр archive_id (не входит в StorageSchema).
ARCHIVE_ID_AXIS_NAME = "archive_id"

#: Composite storage key: (archive_id, EntityId). Opaque partition key.
EntityKey = tuple[str, EntityId]


def validate_archive_id(value: str) -> str:
    """Проверить non-empty ASCII opaque archive_id."""
    if not isinstance(value, str):
        raise ValueError("archive_id must be a string")
    if value != value.strip():
        raise ValueError("archive_id must not contain leading/trailing whitespace")
    if ARCHIVE_ID_RE.fullmatch(value) is None:
        raise ValueError(
            "archive_id must start with alphanumeric and contain only letters, "
            "digits, '.', '_', ':' or '-'"
        )
    if len(value) > ARCHIVE_ID_MAX_LENGTH:
        raise ValueError(f"archive_id is too long (max {ARCHIVE_ID_MAX_LENGTH})")
    return value


def entity_address(entity_id: EntityId) -> Address:
    """Адрес объекта: `hellen://axis/entity/<id>`."""
    return Address(authority=AXIS_AUTHORITY, type="entity", id=str(entity_id))


def artifact_address(content_hash: str) -> Address:
    """Адрес артефакта: `hellen://axis/artifact/<sha256>`."""
    return Address(authority=AXIS_AUTHORITY, type="artifact", id=content_hash)


__all__ = [
    "ARCHIVE_ID_AXIS_NAME",
    "ARCHIVE_ID_MAX_LENGTH",
    "ARCHIVE_ID_RE",
    "AXIS_AUTHORITY",
    "DEFAULT_ARCHIVE_ID",
    "EntityId",
    "EntityKey",
    "artifact_address",
    "entity_address",
    "validate_archive_id",
]
