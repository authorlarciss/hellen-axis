"""JSON-бэкенд: снимок модели в каталоге, байты артефактов — файлами.

Семантика — от `MemoryStorage` (ADR-0013): JSON отвечает за durability, а
не за правила. Каждая успешная запись сохраняет снимок целиком; это
достаточно для v1 и честно меняется на инкрементальную запись позже.
"""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any, BinaryIO, cast

from hellen_axis.delta._internal.memory import MemoryStorage
from hellen_axis.psi.contracts.alpha import (
    DEFAULT_ARCHIVE_ID,
    Artifact,
    ArtifactRef,
    ArtifactWrite,
    AxisDefinition,
    DomainError,
    Entity,
    EntityId,
    StorageSchema,
)
from hellen_axis.psi.contracts.iota import (
    artifact_ref_from_data,
    artifact_ref_to_data,
    entity_from_data,
    entity_to_data,
    schema_from_data,
    schema_to_data,
)

Json = dict[str, Any]


class JsonStorage(MemoryStorage):
    """MemoryStorage с JSON-снимком на диске."""

    def __init__(self, root: Path | str, schema: StorageSchema | None = None) -> None:
        self._root = Path(root)
        self._store_path = self._root / "store.json"
        self._artifacts_dir = self._root / "artifacts"
        self._root.mkdir(parents=True, exist_ok=True)
        self._artifacts_dir.mkdir(parents=True, exist_ok=True)
        super().__init__(schema)
        if self._store_path.is_file():
            self._load()
        else:
            self._save()

    # ------------------------------------------------------------- disk

    def _load(self) -> None:
        data = cast(Json, json.loads(self._store_path.read_text(encoding="utf-8")))
        raw_schema = data.get("schema")
        self._schema = (
            StorageSchema() if raw_schema is None else schema_from_data(cast(Json, raw_schema))
        )

        entities = [entity_from_data(cast(Json, item)) for item in data.get("entities", [])]
        self._entities = {}
        self._incoming = {}
        for entity in entities:
            self._index(None, entity)

        self._artifacts = {}
        for item in data.get("artifacts", []):
            metadata = cast(Json, item)
            content_hash = str(metadata["content_hash"])
            path = self._artifacts_dir / content_hash
            if path.is_file():
                self._artifacts[content_hash] = Artifact(
                    content_hash=content_hash,
                    media_type=str(metadata["media_type"]),
                    data=path.read_bytes(),
                )

        self._adopted = {
            reference.content_hash: reference
            for reference in (
                artifact_ref_from_data(cast(Json, item)) for item in data.get("adopted", [])
            )
        }

    def _save(self) -> None:
        payload: Json = {
            "schema": schema_to_data(self._schema),
            "entities": [
                entity_to_data(entity)
                for entity in sorted(
                    self._entities.values(),
                    key=lambda item: (item.archive_id, str(item.id)),
                )
            ],
            "artifacts": [
                {"content_hash": artifact.content_hash, "media_type": artifact.media_type}
                for artifact in sorted(self._artifacts.values(), key=lambda item: item.content_hash)
            ],
            "adopted": [
                artifact_ref_to_data(reference)
                for reference in sorted(self._adopted.values(), key=lambda item: item.content_hash)
            ],
        }
        temp = self._store_path.with_name(self._store_path.name + ".tmp")
        temp.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        os.replace(temp, self._store_path)

        for artifact in self._artifacts.values():
            path = self._artifacts_dir / artifact.content_hash
            if path.is_file():
                continue
            temp_artifact = path.with_name(path.name + ".tmp")
            temp_artifact.write_bytes(artifact.data)
            os.replace(temp_artifact, path)

        for path in self._artifacts_dir.iterdir():
            if path.is_file() and path.name not in self._artifacts:
                path.unlink()

    # --------------------------------------------------------- mutations

    async def set_schema(self, schema: StorageSchema) -> list[DomainError]:
        errors = await super().set_schema(schema)
        if not errors:
            self._save()
        return errors

    async def add_axis(self, axis: AxisDefinition) -> list[DomainError]:
        errors = await super().add_axis(axis)
        if not errors:
            self._save()
        return errors

    async def upsert(self, entity: Entity, *, expected_rev: int | None = None) -> list[DomainError]:
        errors = await super().upsert(entity, expected_rev=expected_rev)
        if not errors:
            self._save()
        return errors

    async def bulk_upsert(self, entities: Sequence[Entity]) -> list[DomainError]:
        errors = await super().bulk_upsert(entities)
        if not errors:
            self._save()
        return errors

    async def delete(self, entity_id: EntityId, archive_id: str = DEFAULT_ARCHIVE_ID) -> bool:
        deleted = await super().delete(entity_id, archive_id=archive_id)
        if deleted:
            self._save()
        return deleted

    async def put_artifact(self, artifact: Artifact) -> list[DomainError]:
        errors = await super().put_artifact(artifact)
        if not errors:
            self._save()
        return errors

    async def adopt_artifact(self, reference: ArtifactRef) -> list[DomainError]:
        errors = await super().adopt_artifact(reference)
        if not errors:
            self._save()
        return errors

    async def put_artifact_stream(
        self,
        stream: BinaryIO,
        media_type: str,
        *,
        size: int | None = None,
    ) -> ArtifactWrite:
        written = await super().put_artifact_stream(stream, media_type, size=size)
        if written.ok:
            self._save()
        return written

    async def delete_artifact(self, content_hash: str) -> list[DomainError]:
        errors = await super().delete_artifact(content_hash)
        if not errors:
            self._save()
        return errors


__all__ = ["JsonStorage"]
