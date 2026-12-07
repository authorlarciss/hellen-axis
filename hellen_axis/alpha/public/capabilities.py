"""Возможности бэкенда хранения — не путать с возможностями объекта.

`Capability` из алфавита отвечает на вопрос «что можно делать с объектом»
(`readonly`, `editable`, ...). `StorageCapability` — что умеет движок:
какие запросы он исполняет, проверяет ли ссылки, держит ли артефакты.
Это разные словари, и смешивать их нельзя: иначе UI начнёт рисовать
правку по наличию `query_measurable`.
"""

from __future__ import annotations

from enum import StrEnum


class StorageCapability(StrEnum):
    """Что бэкенд хранения реально умеет."""

    QUERY_CATEGORICAL = "query_categorical"
    QUERY_MEASURABLE = "query_measurable"
    QUERY_REFERENCE = "query_reference"
    SCALAR_SEARCH = "scalar_search"
    REFERENCE_CHECK = "reference_check"
    WRITE_BULK = "write_bulk"
    DYNAMIC_AXES = "dynamic_axes"
    ARTIFACTS = "artifacts"
    TRAVERSE_REFERENCES = "traverse_references"
    SIMILARITY_SEARCH = "similarity_search"


__all__ = ["StorageCapability"]
