"""Политика идентичности объектов источника (ADR-0016).

`id = UUIDv5(source_id, key)` — детерминированный: повторный импорт не
создаёт дублей, а переименование проекта не меняет `id`, пока не меняется
`source_id`. Адаптеры обязаны пользоваться этой функцией.
"""

from __future__ import annotations

from uuid import UUID, uuid5

from hellen_axis.psi.contracts.alpha import EntityId

#: Пространство имён Hellenic для детерминированных идентификаторов.
ENTITY_ID_NAMESPACE = UUID("6b3f9a2c-8d41-4f7e-9c1a-2e5b7d0f4a63")


def entity_id_for(source_id: str, key: str) -> EntityId:
    """Детерминированный `id` объекта источника."""
    if not source_id:
        raise ValueError("source_id must be non-empty")
    if not key:
        raise ValueError("key must be non-empty")
    return EntityId(str(uuid5(ENTITY_ID_NAMESPACE, f"{source_id}\x00{key}")))


__all__ = ["ENTITY_ID_NAMESPACE", "entity_id_for"]
