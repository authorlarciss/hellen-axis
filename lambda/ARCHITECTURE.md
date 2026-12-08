# Архитектура hellen-axis

## Назначение

`hellen-axis` — модель объектов: оси, фасеты, ссылки, артефакты, запросы и
порты хранения. Она не знает ни одного продукта и зависит только от
`hellen-alphabet`. Контракт поверхности — **9**.

Ядро умеет:

1. описывать измерения (`AxisDefinition`) и схему
   (`StorageSchema`) как данные с версией;
2. проверять объекты и запросы против схемы (`beta`);
3. хранить объекты, артефакты и обратные ссылки через порты (`delta`);
4. собирать всё в `Core` (`psi`) и проверять бэкенды контрактными наборами
   (`iota`).

## Контракт 9: что изменилось

| Решение | Где |
|---|---|
| Объектный `provenance` (`actor/source/at`) из алфавита | `alpha/entities.py` |
| `kind` — `Kind` из алфавита и встроенная категориальная ось | `alpha/schema.py`, `delta/_internal/memory.py` |
| Схема — данные с `version`, `set_schema` и `migrate_schema` | `alpha/schema.py`, `beta/migrations.py` |
| Полный `Core`: `fetch_many`, `bulk_upsert`, `references_to`, `similar_to` | `psi/core.py` |
| `IProvider` — живой read-only источник | `delta/public/interfaces.py` |
| `Capability` объекта и `StorageCapability` бэкенда — разные словари | `alpha/capabilities.py` |
| Проверка `reference.target` против `kind` цели | `beta/validation.py` |
| DTO на dataclasses, без pydantic | все `alpha/public/*.py` |
| Скаляры убраны: текст — `AxisKind.TEXT` с флагами | `alpha/axes.py`, `alpha/facets.py` |

`kind` не дублируется фасетом: `Entity.kind` — единственное значение,
`Entity.facets["kind"]` запрещён. Ось `kind` есть в любой схеме и не может
быть объявлена пользователем.

## Модули

| Модуль | Роль |
|---|---|
| `alpha` | DTO: объект, оси, фасеты, схема, запросы, артефакты, ошибки, фичи |
| `beta` | правила: валидация, миграции схемы, разрешение фич |
| `gamma` | внешнее представление: CLI каркаса |
| `delta` | порты (`IStorageEngine`, `IProvider`, ...) и эталонный `MemoryStorage` |
| `epsilon` | независимые сервисы (каркас) |
| `iota` | контрактные наборы, эмбеддинги, детерминированные `id` |
| `mu` | `__version__`, `CONTRACT_VERSION = 9` |
| `sigma` | журналирование |
| `zeta` | эксперименты (каркас) |
| `psi` | контракты, `Core`, `build_core`, `build_application` |

Модули **независимы**: связи только через `psi/contracts/<module>.py`.
`iota` — контрактный набор, который по определению знает все порты; поэтому
он не входит в контракт «Модули независимы» (как и в легаси AxisLar).
`psi` — композиционный корень, его не импортирует никто.

## Объект

`Entity`:

- `id: EntityId` — непрозрачная строка; адрес — `hellen://axis/entity/<id>`;
- `kind: Kind` — вид из алфавита;
- `provenance: Provenance` — `actor`, `source`, tz-aware `at`;
- `capabilities: frozenset[Capability]` — по умолчанию `readonly`;
- `facets: dict[str, tuple[FacetValue, ...]]` — разреженный словарь;
  текстовые поля — `TextValue` на оси `TEXT`, а не отдельный скаляр;
- `owners: dict[str, FacetOwner]` — `source|user|analysis` (отсутствие = `user`);
- `derived_by: dict[str, Derivation]` — плагин/версия/время производного фасета;
- `artifacts: dict[str, ArtifactRef]` — ссылки на байты по sha256;
- `origin: Origin | None` — источник и ключ для синхронизации;
- `deleted_at: datetime | None` — tombstone;
- `rev: int` — ревизия, ставит бэкенд (ADR-0024).

`FacetValue` — union `CategoricalValue | MeasurableValue | ReferenceValue | TextValue`.
Ось `reference` объявляет `target: Kind`; валидация проверяет и
существование цели (`DanglingReference`), и её вид (`ReferenceKindMismatch`),
если бэкенд умеет `REFERENCE_CHECK`.

## Схема и миграции

`StorageSchema` содержит `version` и пользовательские `axes`; скаляров нет.
Встроенная `kind` добавляется конструктором. `set_schema` сохраняет схему
только если все существующие объекты остаются валидными. `migrate_schema`
применяет цепочку `SchemaMigration(from_version, to_version, transform)`;
понижение версии и разрыв цепочки — явные ошибки.

## Порты

- `IStorageEngine` — полный read/write-порт: схема, объекты, пачка,
  tombstone, артефакты, ревизии.
- `IReferenceIndex` — входящие ссылки; необязательный порт, наличие
  объявляется `StorageCapability.TRAVERSE_REFERENCES`.
- `ISimilarityIndex` — kNN по эмбеддингам; необязательный порт,
  `SIMILARITY_SEARCH`.
- `IEntitySource` — копирующий источник для синхронизации.
- `IProvider` — живой read-only источник: `describe`, `capabilities`,
  `get_schema`, `get`, `fetch_many`, `query`.

`Core` проверяет необязательные порты через `isinstance` и поднимает
`UnsupportedCapabilityError`, а не возвращает пустую выдачу.

## Запросы

`Query(all=(Filter(...), ...))`; `any`/`not` зарезервированы и дают
`UnsupportedQuery`. Операторы: `contains`, `any_of`, `none_of`, `exists`,
`not_exists`, `eq/gt/lt/gte/lte/between`. `!=` не вводится. Для текста
`contains` — вхождение, `any_of`/`none_of` — равенство.
`kind` участвует в запросах как обычная категориальная ось, но её значение
берётся из `Entity.kind`.

Семантика отсутствующих значений — таблица DOMAIN §5: `contains`/`any_of`
на отсутствующей оси дают `false`, `none_of` и `not_exists` — `true`,
числовые сравнения — `false`.

## Артефакты и близость

Артефакт адресуется sha256, дедуплицируется по хэшу и может быть принят в
каталог без байтов (`adopt_artifact`). Эмбеддинг — артефакт роли
`embedding` (float32 LE); модель — `Derivation(plugin, version)`, ключ
`plugin@version`. Близость — отдельный порт, не оператор `Query`.

## Бэкенды

`MemoryStorage` — эталон семантики. `JsonStorage` хранит снимок
(`store.json`) и байты артефактов файлами; `SqliteStorage` — таблицы
`meta`/`entities`/`artifacts`/`adopted`. Оба durable-бэкенда для v1
переписывают снимок в транзакции и наследуют правила у памяти (ADR-0013):
SQLite не выводит семантику из SQL. Контрактные наборы прогоняются против
всех трёх.

## Чего здесь пока нет

- `plan_sync`/`apply_plan`/`merge_entity` и `collect_dangling`.
- Явной операции `tombstone_entity` с проверкой входящих ссылок и каскада.
- Генератора белых списков import-linter: при добавлении контракта нового
  модуля `pyproject.toml` правится рукой.
- Инкрементальной записи durable-бэкендов: сейчас снимок целиком.

## Проверка

`hellen check .` прогоняет ruff, mypy strict, import-linter и pytest.
Контрактные наборы (`iota/public/contract_kit.py`) прогоняются против
`MemoryStorage`; новые бэкенды обязаны пройти те же наборы.
