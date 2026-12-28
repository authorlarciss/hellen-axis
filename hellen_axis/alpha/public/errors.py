"""Доменные ошибки как значения (DOMAIN §7).

Ошибка — не исключение на границе API, а значение: клиент обязан
различать «нет данных» и «запрос невалиден».
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from hellen_axis.alpha.public.ids import EntityId


class ErrorCode(StrEnum):
    """Код доменной ошибки."""

    UNKNOWN_AXIS = "unknown_axis"
    TYPE_MISMATCH = "type_mismatch"
    CARDINALITY_VIOLATION = "cardinality_violation"
    DANGLING_REFERENCE = "dangling_reference"
    REFERENCE_KIND_MISMATCH = "reference_kind_mismatch"
    REFERENCE_SCOPE_VIOLATION = "reference_scope_violation"
    UNKNOWN_CATEGORY = "unknown_category"
    UNSUPPORTED_QUERY = "unsupported_query"
    DUPLICATE_AXIS = "duplicate_axis"
    DUPLICATE_ENTITY = "duplicate_entity"
    UNSUPPORTED_ARTIFACT = "unsupported_artifact"
    DANGLING_ARTIFACT = "dangling_artifact"
    ARTIFACT_MISMATCH = "artifact_mismatch"
    ARTIFACT_SIZE_MISMATCH = "artifact_size_mismatch"
    ARTIFACT_IN_USE = "artifact_in_use"
    CONFLICT = "conflict"
    REFERENCE_IN_USE = "reference_in_use"
    UNSUPPORTED_CAPABILITY = "unsupported_capability"
    UNKNOWN_SCHEMA_VERSION = "unknown_schema_version"
    SCHEMA_MIGRATION = "schema_migration"
    IMMUTABLE_OBJECT = "immutable_object"
    APPEND_ONLY_OBJECT = "append_only_object"
    DELETE_FORBIDDEN = "delete_forbidden"


@dataclass(frozen=True, slots=True)
class DomainError:
    """Одна доменная ошибка: код, пояснение и контекст."""

    code: ErrorCode
    detail: str
    axis: str | None = None
    entity_id: EntityId | None = None

    def __str__(self) -> str:
        context = ", ".join(
            f"{name}={value}"
            for name, value in (
                ("axis", self.axis),
                ("entity", self.entity_id),
            )
            if value is not None
        )
        suffix = f" ({context})" if context else ""
        return f"{self.code}: {self.detail}{suffix}"


__all__ = ["DomainError", "ErrorCode"]
