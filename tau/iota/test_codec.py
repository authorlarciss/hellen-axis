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
    DateValue,
    DeleteMode,
    Derivation,
    Entity,
    EntityId,
    FacetOwner,
    Kind,
    KindPolicy,
    MeasurableValue,
    MutationMode,
    OnDelete,
    Origin,
    Provenance,
    RefArchiveScope,
    RefClass,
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
    facet_from_data,
    facet_to_data,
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
            "created": (DateValue(value=1735689600000),),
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
            AxisDefinition(
                name="title",
                kind=AxisKind.TEXT,
                sortable=True,
                searchable=True,
                display_name="Заголовок",
                required=True,
            ),
            AxisDefinition(name="created", kind=AxisKind.DATE, sortable=True),
            AxisDefinition(name="duration", kind=AxisKind.MEASURABLE, unit="ms"),
        ),
        kind_policies=(
            KindPolicy(
                kind=Kind("agent.turn"),
                mutation=MutationMode.APPEND_ONLY,
                delete=DeleteMode.FORBID,
            ),
        ),
    )
    assert schema_from_data(schema_to_data(schema)) == schema


def test_legacy_axis_data_defaults_new_fields() -> None:
    schema = schema_from_data(
        {
            "version": 1,
            "axes": [
                {
                    "name": "title",
                    "kind": "text",
                    "multi": False,
                    "target": None,
                    "strict": False,
                    "values": [],
                    "sortable": True,
                    "searchable": True,
                    "description": None,
                }
            ],
        }
    )
    axis = schema.axis("title")
    assert axis is not None
    assert axis.display_name is None
    assert axis.display is True
    assert axis.required is False
    assert axis.unit is None
    assert axis.ref_class is RefClass.HARD
    assert axis.ref_archive_scope is RefArchiveScope.SAME
    assert axis.on_delete is OnDelete.RESTRICT
    assert schema.kind_policies == ()


def test_reference_policy_schema_roundtrip() -> None:
    schema = StorageSchema(
        axes=(
            AxisDefinition(
                name="ref",
                kind=AxisKind.REFERENCE,
                target=Kind("note"),
                ref_class=RefClass.SOFT,
                ref_archive_scope=RefArchiveScope.ANY,
                on_delete=OnDelete.CASCADE,
            ),
        )
    )
    restored = schema_from_data(schema_to_data(schema))
    axis = restored.axis("ref")
    assert axis is not None
    assert axis.ref_class is RefClass.SOFT
    assert axis.ref_archive_scope is RefArchiveScope.ANY
    assert axis.on_delete is OnDelete.CASCADE


def test_entity_roundtrip() -> None:
    entity = rich_entity()
    assert entity_from_data(entity_to_data(entity)) == entity


def test_reference_facet_archive_id_roundtrip_and_legacy() -> None:
    value = ReferenceValue(target=EntityId("t-1"), archive_id="archive-b")
    payload = facet_to_data(value)
    assert payload == {
        "kind": "reference",
        "target": "t-1",
        "archive_id": "archive-b",
    }
    assert facet_from_data(payload) == value

    legacy = facet_from_data({"kind": "reference", "target": "t-1"})
    assert legacy == ReferenceValue(target=EntityId("t-1"))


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
