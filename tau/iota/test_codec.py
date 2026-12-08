"""tau/iota: кодек модели — DTO ↔ JSON-совместимые словари."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from hellen_axis.psi.contracts.alpha import (
    Actor,
    ArtifactRef,
    AxisDefinition,
    AxisKind,
    Capability,
    CategoricalValue,
    Derivation,
    Entity,
    EntityId,
    FacetOwner,
    Kind,
    MeasurableValue,
    Origin,
    Provenance,
    ReferenceValue,
    StorageSchema,
    TextValue,
    make_artifact,
)
from hellen_axis.psi.contracts.iota import (
    artifact_from_data,
    artifact_to_data,
    entity_from_data,
    entity_to_data,
    schema_from_data,
    schema_to_data,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def rich_entity() -> Entity:
    return Entity(
        id=EntityId("e-1"),
        kind=Kind("note"),
        provenance=Provenance(actor=Actor.AGENT, source="runtime", at=NOW),
        capabilities=frozenset({Capability.EDITABLE, Capability.ARTIFACTS}),
        facets={
            "title": (TextValue(value="Alpha"),),
            "theme": (CategoricalValue(value="noir"),),
            "year": (MeasurableValue(value=2024, unit="year"),),
            "author": (ReferenceValue(target=EntityId("p-1")),),
        },
        owners={"theme": FacetOwner.SOURCE},
        derived_by={"theme": Derivation(plugin="analyzer", version="1", at=NOW)},
        artifacts={
            "preview": ArtifactRef(
                content_hash="a" * 64,
                media_type="text/plain",
                size=3,
                derived_by=Derivation(plugin="render", version="1", at=NOW),
            )
        },
        origin=Origin(source_id="src", key="a/b", content_hash="b" * 64, hash_algo="sha256"),
        deleted_at=NOW,
        rev=7,
    )


def test_schema_roundtrip() -> None:
    schema = StorageSchema(
        version=2,
        axes=(
            AxisDefinition(name="theme", kind=AxisKind.CATEGORICAL, multi=True),
            AxisDefinition(name="title", kind=AxisKind.TEXT, sortable=True, searchable=True),
        ),
    )
    assert schema_from_data(schema_to_data(schema)) == schema


def test_entity_roundtrip() -> None:
    entity = rich_entity()
    assert entity_from_data(entity_to_data(entity)) == entity


def test_artifact_roundtrip() -> None:
    artifact = make_artifact(b"bytes", "text/plain")
    assert artifact_from_data(artifact_to_data(artifact)) == artifact


def test_codec_rejects_bad_data() -> None:
    with pytest.raises(ValueError):
        entity_from_data({"id": "e", "kind": "note"})
    with pytest.raises(ValueError):
        artifact_from_data(
            {"content_hash": "a" * 64, "media_type": "text/plain", "data": "not-base64!"}
        )
