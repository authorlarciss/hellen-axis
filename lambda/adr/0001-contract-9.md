# ADR-0001: Контракт 9 — провенанс объекта, kind-ось, схема-данные, полный Core

**Статус:** принято
**Дата:** 2026-12-08

## Контекст

Легаси AxisLar 0.18.2 (контракт 8) дал рабочую модель, но у него не было
общего языка с новым алфавитом: `kind` был свободной строкой без оси,
провенанса объекта не существовало (только происхождение производных
фасетов), схема жила в памяти бэкенда без версии, `Core` не отдавал
`fetch_many`/`bulk_upsert`/`references_to`/`similar_to`, а `Capability`
смешивал возможности бэкенда и объекта. Устав (I1–I4, §5 шаг 2) требует
обратного. `hellen-alphabet` уже даёт `Address`, `Provenance`, `Kind`,
`Capability`.

## Решение

1. **Объектный провенанс.** `Entity.provenance: Provenance` из алфавита:
   `actor` (`user|agent|plugin|policy`), `source`, tz-aware `at`.
   `Derivation` (`plugin`, `version`, `at`) остаётся отдельным понятием для
   производных фасетов; два провенанса не смешиваются.
2. **`kind` — ось.** `Entity.kind: Kind`; `StorageSchema` всегда содержит
   встроенную категориальную ось `kind`, а `Entity.facets["kind"]`
   запрещён. Запрос по `kind` — обычный `contains`/`any_of`/`none_of`.
3. **Схема — данные.** `StorageSchema.version`, `set_schema` у порта,
   `migrate_schema` с цепочкой `SchemaMigration(from_version, to_version,
   transform)`. Понижение версии и разрыв цепочки — ошибки, а не «как-нибудь».
4. **Полный `Core`.** Добавлены `fetch_many`, `bulk_upsert`, `list_entities`,
   `set_schema`, `references_to`, `similar_to`; необязательные порты
   проверяются и поднимают `UnsupportedCapabilityError`, а не отдают пустую
   выдачу.
5. **`IProvider`.** Отдельный read-only порт (`describe`, `capabilities`,
   `get_schema`, `get`, `fetch_many`, `query`) — живой источник, в отличие
   от копирующего `IEntitySource`.
6. **Два словаря возможностей.** `Capability` из алфавита — про объект;
   `StorageCapability` — про бэкенд. Смешение запрещено: иначе UI начнёт
   рисовать правку по наличию `query_measurable`.
7. **Проверка цели ссылки.** Если у `reference`-оси задан `target`, запись
   ссылки на объект другого вида даёт `ReferenceKindMismatch` (при
   `StorageCapability.REFERENCE_CHECK`).
8. **Порты и эталон.** `IStorageEngine`, `IReferenceIndex`,
   `ISimilarityIndex`, `IEntitySource`, `IProvider`; эталон —
   `MemoryStorage`, контрактные наборы — `run_storage_contract`,
   `run_reference_index_contract`, `run_similarity_index_contract`,
   `run_provider_contract`.
9. **Версия.** `CONTRACT_VERSION = 9`; `ALPHABET_VERSION = 1` из алфавита.

## Последствия

Плюсы: модель говорит на языке алфавита; «все выжимки проекта» — запрос по
`kind`, а не перебор; схема переносима между бэкендами; провенанс и
возможности объекта нельзя забыть; сторонний бэкенд проверяется одним
набором.

Минусы: `Entity` стал больше (провенанс, возможности, `kind`-ось);
`set_schema` перевалидирует все объекты; `IProvider` пока не имеет
реализации в этом репозитории; durable-бэкенды для v1 переписывают снимок
целиком — это честная цена за правильную семантику до появления индексов.

## Альтернативы

- **Оставить `kind` строкой без оси.** Отклонено: запрос по виду
  превращается в перебор, а реестр видов — в ручную таблицу.
- **Один `Capability` на объект и бэкенд.** Отклонено: разные вопросы,
  разные потребители; смешение уже приводило к правке `readonly`-объектов.
- **Схема в памяти бэкенда.** Отклонено: «набор осей» каждый понимал бы
  по-своему, миграции невозможны.
- **`Core` без необязательных портов.** Отклонено: пустая выдача
  неотличима от «не умею», а это тихая деградация.
- **Проверять `reference.target` только документацией.** Отклонено:
  непроверяемое утверждение — баг (AGENTS §4).

## Проверка

- `tau/alpha/test_entity.py` — провенанс, возможности, `kind`, фасеты.
- `tau/alpha/test_axes_schema.py` — встроенная `kind`-ось, версия схемы.
- `tau/beta/test_validation.py` — тип, кардинальность, словарь, ссылки,
  `ReferenceKindMismatch`, `any/not`.
- `tau/beta/test_migrations.py` — цепочка, разрыв, понижение, overshoot.
- `tau/delta/test_memory.py` — контракт хранения, ревизии, tombstone,
  `set_schema`.
- `tau/delta/test_json.py`, `tau/delta/test_sqlite.py` — те же контракты
  против durable-бэкендов и переживание переоткрытия.
- `tau/iota/test_contract_kit.py` — storage/reference/similarity/provider
  контракты.
- `tau/psi/test_core.py` — полный фасад и необязательные порты.

Проверено: `hellen check .` в этом репозитории.
