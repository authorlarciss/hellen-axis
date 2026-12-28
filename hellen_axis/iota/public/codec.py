"""Кодек модели: DTO ↔ JSON-совместимые словари.

Схема — данные (контракт 9), поэтому сериализация явная: никакого
`model_dump` и никакой магии. Кодек нужен JSON/SQLite-бэкендам и клиентам,
которые хранят объекты вне процесса.
"""

from __future__ import annotations

import base64
from datetime import datetime
from typing import Any, cast

from hellen_alphabet.psi.contracts.alpha import Actor, Capability, Kind, Provenance

from hellen_axis.psi.contracts.alpha import (
    DEFAULT_ARCHIVE_ID,
    Artifact,
    ArtifactRef,
    AxisDefinition,
    AxisKind,
    CategoricalValue,
    DateValue,
    DeleteMode,
    Derivation,
    Entity,
    EntityId,
    FacetOwner,
    FacetValue,
    KindPolicy,
    MeasurableValue,
    MutationMode,
    OnDelete,
    Origin,
    RefArchiveScope,
    RefClass,
    ReferenceValue,
    StorageSchema,
    TextValue,
)

Json = dict[str, Any]


def _str(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise ValueError(f"{key}: expected string, got {type(value).__name__}")
    return value


def _opt_str(data: dict[str, Any], key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{key}: expected string or null")
    return value


def _bool(data: dict[str, Any], key: str) -> bool:
    value = data.get(key)
    if not isinstance(value, bool):
        raise ValueError(f"{key}: expected bool")
    return value


def _dict(data: dict[str, Any], key: str) -> Json:
    value = data.get(key)
    if not isinstance(value, dict):
        raise ValueError(f"{key}: expected object")
    return cast(Json, value)


def _flag(data: dict[str, Any], key: str) -> bool:
    value = data.get(key, False)
    if not isinstance(value, bool):
        raise ValueError(f"{key}: expected bool")
    return value


def _flag_default(data: dict[str, Any], key: str, default: bool) -> bool:
    value = data.get(key, default)
    if not isinstance(value, bool):
        raise ValueError(f"{key}: expected bool")
    return value


def _list(data: dict[str, Any], key: str) -> list[Any]:
    value = data.get(key)
    if not isinstance(value, list):
        raise ValueError(f"{key}: expected list")
    return value


def _datetime(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"bad datetime {value!r}") from error


# ------------------------------------------------------------------ схема


def axis_to_data(axis: AxisDefinition) -> Json:
    return {
        "name": axis.name,
        "kind": axis.kind.value,
        "multi": axis.multi,
        "target": None if axis.target is None else str(axis.target),
        "strict": axis.strict,
        "values": list(axis.values),
        "sortable": axis.sortable,
        "searchable": axis.searchable,
        "description": axis.description,
        "display_name": axis.display_name,
        "display": axis.display,
        "required": axis.required,
        "unit": axis.unit,
        "ref_class": axis.ref_class.value,
        "ref_archive_scope": axis.ref_archive_scope.value,
        "on_delete": axis.on_delete.value,
    }


def axis_from_data(data: Json) -> AxisDefinition:
    target = _opt_str(data, "target")
    return AxisDefinition(
        name=_str(data, "name"),
        kind=AxisKind(_str(data, "kind")),
        multi=_bool(data, "multi"),
        target=None if target is None else Kind(target),
        strict=_bool(data, "strict"),
        values=tuple(str(value) for value in _list(data, "values")),
        sortable=_flag(data, "sortable"),
        searchable=_flag(data, "searchable"),
        description=_opt_str(data, "description"),
        display_name=_opt_str(data, "display_name"),
        display=_flag_default(data, "display", True),
        required=_flag_default(data, "required", False),
        unit=_opt_str(data, "unit"),
        ref_class=(
            RefClass.HARD
            if (raw_ref_class := _opt_str(data, "ref_class")) is None
            else RefClass(raw_ref_class)
        ),
        ref_archive_scope=(
            RefArchiveScope.SAME
            if (raw_ref_scope := _opt_str(data, "ref_archive_scope")) is None
            else RefArchiveScope(raw_ref_scope)
        ),
        on_delete=(
            OnDelete.RESTRICT
            if (raw_on_delete := _opt_str(data, "on_delete")) is None
            else OnDelete(raw_on_delete)
        ),
    )


def policy_to_data(policy: KindPolicy) -> Json:
    return {
        "kind": str(policy.kind),
        "mutation": policy.mutation.value,
        "delete": policy.delete.value,
    }


def policy_from_data(data: Json) -> KindPolicy:
    return KindPolicy(
        kind=Kind(_str(data, "kind")),
        mutation=MutationMode(_str(data, "mutation")),
        delete=DeleteMode(_str(data, "delete")),
    )


def schema_to_data(schema: StorageSchema) -> Json:
    return {
        "version": schema.version,
        "axes": [axis_to_data(axis) for axis in schema.user_axes],
        "kind_policies": [policy_to_data(policy) for policy in schema.kind_policies],
    }


def schema_from_data(data: Json) -> StorageSchema:
    version = data.get("version", 1)
    if not isinstance(version, int) or isinstance(version, bool):
        raise ValueError("schema.version: expected integer")
    raw_policies = data.get("kind_policies", [])
    if not isinstance(raw_policies, list):
        raise ValueError("schema.kind_policies: expected list")
    return StorageSchema(
        version=version,
        axes=tuple(axis_from_data(item) for item in _list(data, "axes")),
        kind_policies=tuple(policy_from_data(item) for item in raw_policies),
    )


# -------------------------------------------------------------- провенанс


def provenance_to_data(provenance: Provenance) -> Json:
    return {
        "actor": provenance.actor.value,
        "source": provenance.source,
        "at": provenance.at.isoformat(),
    }


def provenance_from_data(data: Json) -> Provenance:
    return Provenance(
        actor=Actor(_str(data, "actor")),
        source=_str(data, "source"),
        at=_datetime(_str(data, "at")),
    )


def derivation_to_data(derivation: Derivation) -> Json:
    return {
        "plugin": derivation.plugin,
        "version": derivation.version,
        "at": derivation.at.isoformat(),
    }


def derivation_from_data(data: Json) -> Derivation:
    return Derivation(
        plugin=_str(data, "plugin"),
        version=_str(data, "version"),
        at=_datetime(_str(data, "at")),
    )


def origin_to_data(origin: Origin) -> Json:
    return {
        "source_id": origin.source_id,
        "key": origin.key,
        "content_hash": origin.content_hash,
        "hash_algo": origin.hash_algo,
    }


def origin_from_data(data: Json) -> Origin:
    return Origin(
        source_id=_str(data, "source_id"),
        key=_str(data, "key"),
        content_hash=_opt_str(data, "content_hash"),
        hash_algo=_opt_str(data, "hash_algo"),
    )


# ---------------------------------------------------------------- фасеты


def facet_to_data(value: FacetValue) -> Json:
    if isinstance(value, CategoricalValue):
        return {"kind": "categorical", "value": value.value}
    if isinstance(value, MeasurableValue):
        return {"kind": "measurable", "value": value.value, "unit": value.unit}
    if isinstance(value, ReferenceValue):
        return {
            "kind": "reference",
            "target": str(value.target),
            "archive_id": value.archive_id,
        }
    if isinstance(value, DateValue):
        return {"kind": "date", "value": value.value}
    if isinstance(value, TextValue):
        return {"kind": "text", "value": value.value}
    raise TypeError(f"unsupported facet value {value!r}")


def facet_from_data(data: Json) -> FacetValue:
    kind = _str(data, "kind")
    if kind == "categorical":
        return CategoricalValue(value=_str(data, "value"))
    if kind == "measurable":
        value = data["value"]
        if not isinstance(value, int | float) or isinstance(value, bool):
            raise ValueError("measurable.value: expected number")
        return MeasurableValue(value=float(value), unit=_opt_str(data, "unit"))
    if kind == "reference":
        return ReferenceValue(
            target=EntityId(_str(data, "target")),
            archive_id=_opt_str(data, "archive_id"),
        )
    if kind == "date":
        value = data["value"]
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("date.value: expected integer UTC milliseconds")
        return DateValue(value=value)
    if kind == "text":
        return TextValue(value=_str(data, "value"))
    raise ValueError(f"unknown facet kind {kind!r}")


# --------------------------------------------------------------- артефакты


def artifact_ref_to_data(reference: ArtifactRef) -> Json:
    return {
        "content_hash": reference.content_hash,
        "media_type": reference.media_type,
        "size": reference.size,
        "derived_by": (
            None if reference.derived_by is None else derivation_to_data(reference.derived_by)
        ),
    }


def artifact_ref_from_data(data: Json) -> ArtifactRef:
    derived = data.get("derived_by")
    return ArtifactRef(
        content_hash=_str(data, "content_hash"),
        media_type=_str(data, "media_type"),
        size=int(data["size"]),
        derived_by=None if derived is None else derivation_from_data(cast(Json, derived)),
    )


def artifact_to_data(artifact: Artifact) -> Json:
    return {
        "content_hash": artifact.content_hash,
        "media_type": artifact.media_type,
        "data": base64.b64encode(artifact.data).decode("ascii"),
    }


def artifact_from_data(data: Json) -> Artifact:
    try:
        payload = base64.b64decode(_str(data, "data"), validate=True)
    except ValueError as error:
        raise ValueError("artifact.data: bad base64") from error
    return Artifact(
        content_hash=_str(data, "content_hash"),
        media_type=_str(data, "media_type"),
        data=payload,
    )


# ----------------------------------------------------------------- объект


def entity_to_data(entity: Entity) -> Json:
    return {
        "id": str(entity.id),
        "kind": str(entity.kind),
        "archive_id": entity.archive_id,
        "provenance": provenance_to_data(entity.provenance),
        "capabilities": sorted(capability.value for capability in entity.capabilities),
        "facets": {
            axis: [facet_to_data(value) for value in values]
            for axis, values in entity.facets.items()
        },
        "owners": {axis: owner.value for axis, owner in entity.owners.items()},
        "derived_by": {
            axis: derivation_to_data(derivation) for axis, derivation in entity.derived_by.items()
        },
        "artifacts": {
            role: artifact_ref_to_data(reference) for role, reference in entity.artifacts.items()
        },
        "origin": None if entity.origin is None else origin_to_data(entity.origin),
        "deleted_at": None if entity.deleted_at is None else entity.deleted_at.isoformat(),
        "rev": entity.rev,
    }


def _facets_from_data(data: Json) -> dict[str, tuple[FacetValue, ...]]:
    result: dict[str, tuple[FacetValue, ...]] = {}
    for axis, raw_values in _dict(data, "facets").items():
        if not isinstance(raw_values, list):
            raise ValueError(f"facet {axis!r}: expected list")
        result[str(axis)] = tuple(facet_from_data(cast(Json, item)) for item in raw_values)
    return result


def _capabilities_from_data(data: Json) -> frozenset[Capability]:
    raw = data.get("capabilities", ["readonly"])
    if not isinstance(raw, list):
        raise ValueError("capabilities: expected list")
    return frozenset(Capability(str(value)) for value in raw)


def entity_from_data(data: Json) -> Entity:
    deleted_raw = _opt_str(data, "deleted_at")
    origin_raw = data.get("origin")
    archive_raw = data.get("archive_id")
    if archive_raw is None:
        archive_id = DEFAULT_ARCHIVE_ID
    elif isinstance(archive_raw, str):
        archive_id = archive_raw
    else:
        raise ValueError("archive_id: expected string")
    return Entity(
        id=EntityId(_str(data, "id")),
        kind=Kind(_str(data, "kind")),
        archive_id=archive_id,
        provenance=provenance_from_data(_dict(data, "provenance")),
        capabilities=_capabilities_from_data(data),
        facets=_facets_from_data(data),
        owners={str(axis): FacetOwner(str(owner)) for axis, owner in _dict(data, "owners").items()},
        derived_by={
            str(axis): derivation_from_data(cast(Json, derivation))
            for axis, derivation in _dict(data, "derived_by").items()
        },
        artifacts={
            str(role): artifact_ref_from_data(cast(Json, reference))
            for role, reference in _dict(data, "artifacts").items()
        },
        origin=None if origin_raw is None else origin_from_data(cast(Json, origin_raw)),
        deleted_at=None if deleted_raw is None else _datetime(deleted_raw),
        rev=int(data.get("rev", 0)),
    )


__all__ = [
    "artifact_from_data",
    "artifact_ref_from_data",
    "artifact_ref_to_data",
    "artifact_to_data",
    "axis_from_data",
    "axis_to_data",
    "derivation_from_data",
    "derivation_to_data",
    "entity_from_data",
    "entity_to_data",
    "facet_from_data",
    "facet_to_data",
    "origin_from_data",
    "origin_to_data",
    "provenance_from_data",
    "policy_from_data",
    "policy_to_data",
    "provenance_to_data",
    "schema_from_data",
    "schema_to_data",
]
