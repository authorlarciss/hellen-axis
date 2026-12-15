# hellen-axis

Многомерная модель экосистемы Hellenic: объект живёт не в папке, а в
пространстве осей. От него зависят летопись, шлюз и клиенты; сам он зависит
только от `hellen-alphabet`.

## Что здесь есть

| Понятие | Смысл |
|---|---|
| `Entity` | `id`, `kind`, объектный `provenance`, разреженные фасеты, ревизия |
| `AxisDefinition` | `categorical`, `measurable`, `reference`, `text`; `multi`, `strict`, `target`, `sortable`/`searchable` |
| `StorageSchema` | оси, версия схемы и `kind_policies`; `kind` — встроенная категориальная ось |
| `KindPolicy` | `MUTABLE` / `APPEND_ONLY` / `IMMUTABLE`; `TOMBSTONE` / `FORBID` |
| `Query` / `Filter` | дерево `all`, `any`/`not` зарезервированы; `none_of` вместо `!=` |
| `IStorageEngine` | порт хранения: объекты, артефакты, ревизии, схема |
| `IProvider` | живой read-only источник, в отличие от копирующего `IEntitySource` |
| `run_*_contract` | контрактные наборы для бэкендов, ссылок, близости и провайдеров |

Контракт поверхности — **11** (`CONTRACT_VERSION`). Текст — не скаляр, а `AxisKind.TEXT` (ADR-0003). `AxisKind.DATE` — UTC milliseconds int64. `kind` — открытая строка
из алфавита и одновременно категориальная ось: запрос `kind contains note`
не перебирает объекты вручную.

## Пример

```python
import asyncio
from datetime import UTC, datetime

from hellen_axis.psi.contracts.alpha import Actor, Entity, EntityId, Kind, Provenance
from hellen_axis.psi.bootstrap import build_core


async def main() -> None:
    core = build_core()  # эталонное in-memory хранилище
    entity = Entity(
        id=EntityId("e-1"),
        kind=Kind("note"),
        provenance=Provenance(actor=Actor.USER, source="ui", at=datetime.now(UTC)),
    )
    assert await core.upsert(entity) == []
    assert await core.get(EntityId("e-1")) is not None
    print(await core.schema())


asyncio.run(main())
```

## Legacy storage

Физический storage выносится в `hellen-storage`; `hellen_axis.delta` и
contract-kit пока остаются legacy-совместимостью. См.
[`lambda/STORAGE_LEGACY.md`](lambda/STORAGE_LEGACY.md).

## Границы

- DTO — `dataclasses` без pydantic: модель не тянет зависимость, которую
  алфавит сознательно не тянет (ADR-0002).
- `kind` не дублируется фасетом: `Entity.kind` — единственное значение,
  ось `kind` виртуальная.
- `Capability` из алфавита — про объект (`readonly`, `editable`, ...);
  `StorageCapability` — про бэкенд (`query_measurable`, `artifacts`, ...).
  Это разные словари и не смешиваются.
- Схема — данные: `StorageSchema.version`, `set_schema` и чистая
  `migrate_schema`; бэкенд обязан сохранять версию.
- `IProvider` — живой read-only источник; обратные ссылки и близость —
  отдельные необязательные порты.

## Бэкенды

Реализованы `MemoryStorage` (эталон), `JsonStorage` (снимок в каталоге,
байты артефактов — файлами) и `SqliteStorage` (durable-снимок в SQLite).
Все три проходят `run_storage_contract`, `run_reference_index_contract` и
`run_similarity_index_contract`. Фабрики — в `DeltaResolver`.

## Проверка

```bash
uv sync --extra dev
make check          # или: hellen check .
```

`mypy_path` включает `../hellen-alphabet`: во время разработки алфавит
подключён из соседнего каталога через `[tool.uv.sources]`.
