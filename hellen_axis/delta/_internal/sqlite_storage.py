"""SQLite-бэкенд: durable-снимок модели в одной базе.

Семантика — от `MemoryStorage` (ADR-0013): SQLite отвечает за durability,
а не за правила. Для v1 каждая успешная запись переписывает снимок в
транзакции; инкрементальные UPDATE и индексы — следующий шаг.
"""

from __future__ import annotations

import json
import sqlite3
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


class SqliteStorage(MemoryStorage):
    """MemoryStorage с durable-снимком в SQLite."""

    def __init__(self, path: Path | str, schema: StorageSchema | None = None) -> None:
        self._path = path
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
            target = str(path)
        else:
            target = path
        self._conn = sqlite3.connect(target)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._create()
        super().__init__(schema)
        if self._has_state():
            self._load()
        else:
            self._save()

    def _create_entities_table(self) -> None:
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS entities ("
            "archive_id TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL, "
            "PRIMARY KEY (archive_id, id))"
        )

    def _migrate_entities_table(self) -> None:
        old_rows = list(self._conn.execute("SELECT id, data FROM entities"))
        self._conn.execute("ALTER TABLE entities RENAME TO entities_legacy")
        self._create_entities_table()
        for _old_id, raw in old_rows:
            payload = json.loads(str(raw))
            if not isinstance(payload, dict):
                raise ValueError("entities.data must be a JSON object")
            if payload.get("archive_id") is None:
                payload["archive_id"] = DEFAULT_ARCHIVE_ID
            entity = entity_from_data(cast(Json, payload))
            self._conn.execute(
                "INSERT INTO entities (archive_id, id, data) VALUES (?, ?, ?)",
                (
                    entity.archive_id,
                    str(entity.id),
                    json.dumps(entity_to_data(entity), ensure_ascii=False),
                ),
            )
        self._conn.execute("DROP TABLE entities_legacy")

    def _create(self) -> None:
        with self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS artifacts ("
                "hash TEXT PRIMARY KEY, media_type TEXT NOT NULL, data BLOB NOT NULL)"
            )
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS adopted (hash TEXT PRIMARY KEY, data TEXT NOT NULL)"
            )
            columns = {
                str(row[1]) for row in self._conn.execute("PRAGMA table_info(entities)").fetchall()
            }
            if not columns:
                self._create_entities_table()
            elif "archive_id" not in columns:
                self._migrate_entities_table()

    def _has_state(self) -> bool:
        row = self._conn.execute("SELECT 1 FROM meta WHERE key = 'schema' LIMIT 1").fetchone()
        return row is not None

    def _load(self) -> None:
        row = self._conn.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()
        self._schema = (
            StorageSchema()
            if row is None
            else schema_from_data(cast(Json, json.loads(str(row[0]))))
        )

        self._entities = {}
        self._incoming = {}
        for data in self._conn.execute("SELECT data FROM entities ORDER BY archive_id, id"):
            self._index(None, entity_from_data(cast(Json, json.loads(str(data[0])))))

        self._artifacts = {}
        for content_hash, media_type, data in self._conn.execute(
            "SELECT hash, media_type, data FROM artifacts"
        ):
            self._artifacts[str(content_hash)] = Artifact(
                content_hash=str(content_hash),
                media_type=str(media_type),
                data=bytes(data),
            )

        self._adopted = {
            reference.content_hash: reference
            for reference in (
                artifact_ref_from_data(cast(Json, json.loads(str(data[0]))))
                for data in self._conn.execute("SELECT data FROM adopted")
            )
        }

    def _save(self) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM meta")
            self._conn.execute("DELETE FROM entities")
            self._conn.execute("DELETE FROM artifacts")
            self._conn.execute("DELETE FROM adopted")
            self._conn.execute(
                "INSERT INTO meta (key, value) VALUES ('schema', ?)",
                (json.dumps(schema_to_data(self._schema), ensure_ascii=False),),
            )
            for entity in sorted(
                self._entities.values(), key=lambda item: (item.archive_id, str(item.id))
            ):
                self._conn.execute(
                    "INSERT INTO entities (archive_id, id, data) VALUES (?, ?, ?)",
                    (
                        entity.archive_id,
                        str(entity.id),
                        json.dumps(entity_to_data(entity), ensure_ascii=False),
                    ),
                )
            for artifact in sorted(self._artifacts.values(), key=lambda item: item.content_hash):
                self._conn.execute(
                    "INSERT INTO artifacts (hash, media_type, data) VALUES (?, ?, ?)",
                    (artifact.content_hash, artifact.media_type, artifact.data),
                )
            for reference in sorted(self._adopted.values(), key=lambda item: item.content_hash):
                self._conn.execute(
                    "INSERT INTO adopted (hash, data) VALUES (?, ?)",
                    (
                        reference.content_hash,
                        json.dumps(artifact_ref_to_data(reference), ensure_ascii=False),
                    ),
                )

    def close(self) -> None:
        """Закрыть соединение."""
        self._conn.close()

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


__all__ = ["SqliteStorage"]
