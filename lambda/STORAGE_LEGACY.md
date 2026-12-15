# Legacy storage shim в hellen-axis

Физический storage выносится в отдельный проект `hellen-storage`.
В `hellen-axis` пока остаются:

- `hellen_axis.delta` (`IStorageEngine`, `MemoryStorage`, `JsonStorage`,
  `SqliteStorage`, `DeltaResolver`) — legacy-совместимость для текущих
  тестов и потребителей;
- `hellen_axis.iota.public.contract_kit` — legacy contract-kit;
- `hellen_axis.iota.public.embeddings` — пока используется storage.

Правила на время extraction:

- **не добавлять новый storage-код в `hellen-axis`**;
- **не импортировать `hellen_storage` из `hellen-axis`** — направление
  зависимостей только `hellen-storage -> hellen-axis`;
- после переключения `agora`/`runtime`/потребителей legacy-слой будет
  помечен deprecated и удалён;
- новые storage-порты, Memory/JSON/SQLite и contract-kit развиваются в
  `~/Projects/Hellenic/hellen-storage`.
