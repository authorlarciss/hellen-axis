"""Порты модели: хранилище, обратные ссылки, близость, источник, провайдер.

`delta` владеет понятием «хранилище» целиком: и портом, и эталонной
реализацией. Порт нужен для **внешних** реализаций (плагинов), которые
подключает продукт. `IProvider` — живой read-only источник, в отличие от
`IEntitySource`, который копирует данные в модель.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Sequence
from typing import BinaryIO

from hellen_axis.psi.contracts.alpha import (
    DEFAULT_ARCHIVE_ID,
    Artifact,
    ArtifactRef,
    ArtifactWrite,
    AxisDefinition,
    DomainError,
    Entity,
    EntityId,
    Query,
    QueryResult,
    ReferenceLink,
    SimilarHit,
    StorageCapability,
    StorageSchema,
)


class IStorageEngine(ABC):
    """Бэкенд хранения объектов в пространстве осей.

    Контракт один для всех бэкендов; поведение фиксирует
    `hellen_axis.iota.public.run_storage_contract`. Ошибки домена
    возвращаются значениями: пустой список означает успех.
    """

    @abstractmethod
    async def get_schema(self) -> StorageSchema:
        """Текущая схема хранилища."""

    @abstractmethod
    async def set_schema(self, schema: StorageSchema) -> list[DomainError]:
        """Сохранить схему целиком (результат миграции или правки).

        Существующие объекты обязаны оставаться валидными против новой
        схемы; иначе возвращаются ошибки и схема не меняется.
        """

    @abstractmethod
    async def add_axis(self, axis: AxisDefinition) -> list[DomainError]:
        """Добавить ось. Существующие объекты становятся разреженными (ADR-0010)."""

    @abstractmethod
    async def upsert(self, entity: Entity, *, expected_rev: int | None = None) -> list[DomainError]:
        """Вставить или заменить объект по `id`.

        `expected_rev` — оптимистичная блокировка (ADR-0024):
        `None` — без проверки; `0` — «должен быть создан»; `N > 0` —
        «изменяю ревизию N». Несовпадение — `CONFLICT`, и не пишется
        ничего. Ревизию ставит бэкенд: 1 при создании, `stored + 1` при
        обновлении; присланное клиентом значение `rev` игнорируется.
        """

    @abstractmethod
    async def bulk_upsert(self, entities: Sequence[Entity]) -> list[DomainError]:
        """Пакетная запись. Возвращает ошибки по всем объектам пачки.

        Порядок в пачке не важен: ссылка может указывать на любой объект
        этой же пачки. Пачка атомарна: при любой ошибке не пишется ничего.
        """

    @abstractmethod
    async def get(self, entity_id: EntityId, archive_id: str = DEFAULT_ARCHIVE_ID) -> Entity | None:
        """Объект по composite key `(archive_id, id)` или `None` (tombstone невидим)."""

    @abstractmethod
    async def fetch_many(
        self, ids: Sequence[EntityId], archive_id: str = DEFAULT_ARCHIVE_ID
    ) -> tuple[Entity, ...]:
        """Объекты по идентификаторам одного архива; отсутствующие пропускаются."""

    @abstractmethod
    async def delete(self, entity_id: EntityId, archive_id: str = DEFAULT_ARCHIVE_ID) -> bool:
        """Удалить объект из архива (hard delete) и обновить обратный индекс."""

    @abstractmethod
    async def exists(self, entity_id: EntityId, archive_id: str = DEFAULT_ARCHIVE_ID) -> bool:
        """Есть ли видимый объект по composite key."""

    @abstractmethod
    async def query(self, query: Query, *, archive_id: str | None = None) -> QueryResult:
        """Исполнить запрос в scope одного архива (default `legacy`).

        `Query.archive_id` или явный `archive_id` выбирает архив; виртуальный
        `Filter(axis="archive_id")` без scope работает как явный фильтр.
        Tombstone в выдачу не попадает.
        """

    @abstractmethod
    async def count(self, archive_id: str | None = DEFAULT_ARCHIVE_ID) -> int:
        """Количество видимых объектов архива (None — все архивы)."""

    @abstractmethod
    async def list_entities(
        self, include_deleted: bool = False, archive_id: str | None = DEFAULT_ARCHIVE_ID
    ) -> tuple[Entity, ...]:
        """Объекты в порядке `(archive_id, id)`; default scope — `legacy`.

        `archive_id=None` — все архивы. `include_deleted` — с tombstone.
        """

    @abstractmethod
    async def put_artifact(self, artifact: Artifact) -> list[DomainError]:
        """Положить артефакт по адресу (idempotent, дедупликация по хэшу)."""

    @abstractmethod
    async def adopt_artifact(self, reference: ArtifactRef) -> list[DomainError]:
        """Внести артефакт в каталог, не принимая байты (ADR-0028)."""

    @abstractmethod
    async def put_artifact_stream(
        self,
        stream: BinaryIO,
        media_type: str,
        *,
        size: int | None = None,
    ) -> ArtifactWrite:
        """Записать артефакт из потока, не поднимая байты в память (ADR-0027)."""

    @abstractmethod
    async def open_artifact(self, content_hash: str) -> BinaryIO | None:
        """Открыть байты артефакта потоком или `None`, если его нет."""

    @abstractmethod
    async def get_artifact(self, content_hash: str) -> Artifact | None:
        """Артефакт по адресу или `None`."""

    @abstractmethod
    async def list_artifacts(self) -> tuple[ArtifactRef, ...]:
        """Метаданные всех артефактов в порядке адреса (без байтов)."""

    @abstractmethod
    async def delete_artifact(self, content_hash: str) -> list[DomainError]:
        """Удалить артефакт, на который никто не ссылается."""

    @abstractmethod
    def capabilities(self) -> frozenset[StorageCapability]:
        """Возможности бэкенда (синхронно: это статическое свойство)."""


class IReferenceIndex(ABC):
    """Обратный индекс ссылок: кто указывает на объект (ADR-0021)."""

    @abstractmethod
    async def references_to(
        self,
        entity_id: EntityId,
        axes: Sequence[str] | None = None,
        *,
        include_deleted: bool = False,
        archive_id: str = DEFAULT_ARCHIVE_ID,
    ) -> tuple[ReferenceLink, ...]:
        """Входящие ссылки на объект в scope одного архива.

        Same-archive shorthand: цель и источники принадлежат `archive_id`;
        другой архив не смешивается. Порядок: по оси, затем по `id` источника.
        """


class ISimilarityIndex(ABC):
    """Поиск по близости — отдельный порт, а не оператор `Query` (ADR-0023)."""

    @abstractmethod
    async def similar_to(
        self,
        vector: Sequence[float],
        *,
        model: str,
        k: int = 10,
        min_score: float | None = None,
        where: Query | None = None,
        archive_id: str | None = DEFAULT_ARCHIVE_ID,
    ) -> tuple[SimilarHit, ...]:
        """`k` ближайших объектов в пространстве модели `model`.

        `model` — ключ `plugin@version`: векторы разных моделей не
        сравниваются. Default scope — `archive_id="legacy"`; явный
        `archive_id=None` означает все архивы. `where` фильтрует кандидатов
        до сравнения в том же archive scope; его `limit`/`offset` игнорируются.
        Порядок — `(-score, archive_id, id)`.
        """


class IEntitySource(ABC):
    """Источник объектов: внешние данные, приведённые к модели ядра.

    `scan` — асинхронный итератор: дерево может быть большим, и держать
    все объекты в памяти не нужно.
    """

    @abstractmethod
    def describe(self) -> str:
        """Человекочитаемое описание источника (путь, DSN, ...)."""

    @abstractmethod
    def scan(self) -> AsyncIterator[Entity]:
        """Отдать объекты источника. Повторный вызов даёт тот же набор `id`."""


class IProvider(ABC):
    """Живой read-only источник объектов (в отличие от копирующего `IEntitySource`).

    Провайдер не пишет в модель: он отдаёт схему и объекты по запросу.
    Обратные ссылки и близость — необязательные порты (`IReferenceIndex`,
    `ISimilarityIndex`), их наличие объявляется `capabilities()`.
    """

    @abstractmethod
    def describe(self) -> str:
        """Человекочитаемое описание провайдера."""

    @abstractmethod
    def capabilities(self) -> frozenset[StorageCapability]:
        """Что провайдер реально умеет."""

    @abstractmethod
    async def get_schema(self) -> StorageSchema:
        """Схема, в терминах которой провайдер отдаёт объекты."""

    @abstractmethod
    async def get(self, entity_id: EntityId) -> Entity | None:
        """Объект по идентификатору или `None`."""

    @abstractmethod
    async def fetch_many(self, ids: Sequence[EntityId]) -> tuple[Entity, ...]:
        """Объекты по идентификаторам; отсутствующие пропускаются."""

    @abstractmethod
    async def query(self, query: Query) -> QueryResult:
        """Исполнить запрос в пространстве провайдера."""


__all__ = [
    "IEntitySource",
    "IProvider",
    "IReferenceIndex",
    "ISimilarityIndex",
    "IStorageEngine",
]
