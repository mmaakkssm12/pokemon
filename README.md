# Покемоны на территории Коми × DuckDB / Spatial

Учебный проект: расширение датасета № 2 «Покемоны на территории Коми» (GeoJSON)
до 50 000 записей, приведение схемы к 3НФ и сравнительный анализ
геопространственных и обычных запросов в двух вариантах базы DuckDB.

- Репозиторий: <https://github.com/mmaakkssm12/pokemon>

- Исходный датасет: `data/raw/pokemon.json`, 260 точек, 22 поля, 26 населённых пунктов.
- СУБД проекта: **DuckDB 2.0.1**; для варианта geo — расширение **spatial**
  (версия `37bff11aea`), для nogeo расширение не используется.
- Seed генерации: **20250115**.
- Поставляемый набор: 50 000 записей, 73 185 связей запись–элементарный тип,
  129 885 связей запись–способность.
- `db/geo.duckdb`: столбцы `geom GEOMETRY` (ST_Point), функции
  `ST_Distance_Sphere` / `ST_Intersects` / `ST_MakeEnvelope`.
- `db/nogeo.duckdb`: числовые `lat` / `lon`, гаверсинус, bbox-отборы,
  B-tree (ART) индексы по координатам и внешним ключам.

## Структура

```text
README.md
.env.example
ddl/geo_schema.sql
ddl/nogeo_schema.sql
generator/generate.py            генерация 50 000 записей + валидация
generator/generate_reference.py  справочники и профиль датасета
generator/gigaChat_client.py     клиент GigaChat API (ключи в .env)
generator/requirements.txt
data/raw/pokemon.json            выданный датасет (не изменяется)
data/raw/pokemon_profile.json    профиль датасета (сборщик справочников)
data/municipality.csv            20 полигонов границ (OpenStreetMap, ODbL)
data/records.csv                 50 000 записей
data/reference.csv               справочники (record_type, place, rarity,
                                 habitat, element_type, ability, image)
data/record_element_type.csv     M:N «запись ↔ элементарный тип»
data/record_ability.csv          M:N «запись ↔ способность»
queries/geo/                     12 SQL-файлов (пространственные функции)
queries/nogeo/                   12 SQL-файлов (координаты + гаверсинус)
tools/load_and_measure.py        загрузка, измерения, планы — один скрипт
results/                         measurements.csv, планы, настройки, журналы
ОТЧЁТ.md, report.pdf             отчёт
```

## Установка

Зависимости: Python 3.9+, пакеты из `generator/requirements.txt`
(duckdb, shapely, requests):

```bash
python -m pip install -r generator/requirements.txt
```

Расширение spatial DuckDB скачивается и загружается автоматически при первом
выполнении `INSTALL spatial; LOAD spatial;` — эту команду выполняет загрузчик
(для варианта geo). Сетевой доступ нужен один раз для скачивания расширения;
оно кэшируется в `~/.duckdb`.

Настройки и ключи хранятся в локальном `.env` (шаблон — `.env.example`);
файл `.env` исключён из Git:

```text
GIGACHAT_AUTH_KEY=               # только для генерации текстов через API
DUCKDB_GEO_PATH=db/geo.duckdb
DUCKDB_NOGEO_PATH=db/nogeo.duckdb
```

## Генерация данных

```bash
python generator/generate_reference.py    # справочники + профиль (выполняется автоматически)
python generator/generate.py --allow-original-outside
```

Параметры по умолчанию: `--total 50000`, `--seed 20250115`.

Что фиксирует seed: выбор атрибутов (шаблон-исходник, уровень, показатели,
изображение), слоты НП и координаты (центр НП + нормальный шум
σ∈[0.03, 0.08]°, проверка по bounds и объединению 20 муниципальных
полигонов). Повторная выборка координат вне региона использует отдельный
генератор `Random(f"{seed}:{id}")` и не сдвигает основной поток.

Текстовые поля (name, name_ru, description):

- `--text-source gigachat` — через API GigaChat (ключ `GIGACHAT_AUTH_KEY`
  в `.env`, ответы кэшируются в `data/gigachat_cache.json`); ключ в
  репозиторий не попадает. **Использован в поставляемом `data/records.csv`**:
  все 50 000 текстов (name, name_ru, description) получены через API;
- `--text-source local` — запасной режим: локальные детерминированные
  шаблоны (нужен, если ключа API нет);
- `--text-source auto` (по умолчанию) — gigachat при наличии ключа, иначе local.

Координаты через API не создаются — только программно.

Контроль качества (генератор завершается ошибкой при нарушении):

- исходные 260 записей сохраняются с исходными ID, координатами и названиями;
- новые ID `PKM-261…PKM-50000` уникальны, `dex_no` 1…50000 уникален;
- все координаты внутри bounds датасета
  (lat 59.5845…67.5212, lon 48.6812…64.0512 — фактические по точкам;
  в metadata объявлен maxlon 64.0467, что меньше фактического);
- новые точки внутри объединения муниципальных полигонов;
- на каждом из 26 НП не менее 100 записей (фактически 260…5787);
- списки `types` и `abilities` разложены в таблицы связи, а не хранятся строкой;
- ссылки FK, диапазоны level/spawn_chance/generation проверяются.

Исключения, сохранённые без изменения (35 исходных точек вне контрольного
региона — согласуются флагом `--allow-original-outside`): PKM-119, PKM-121,
PKM-201…PKM-233. НП Благоево (47.95205°E) лежит западнее bounds точек
(48.6812°E): для генерации используется центр, отражённый внутрь bounds,
координаты НП в справочнике — фактические.

## Схема

3НФ: справочники отделены от `record`, списки `types`/`abilities` вынесены в
`record_element_type` и `record_ability`, поля-ссылки (rarity, habitat,
place, image, record_type) — внешние ключи. Определены PK, FK, NOT NULL,
UNIQUE (id, name, dex_no) и CHECK (bounds координат, level 1…100,
spawn_chance ∈ (0;1], generation 1…3).

В geo столбцы `geom` таблиц record и place заполняются при загрузке
выражением `ST_Point(lon, lat)`. DuckDB не поддерживает STORED generated
columns, поэтому вычисляемого аналога `GENERATED ALWAYS` нет — геометрия
выводится из lat/lon при импорте, расхождение исключается проверкой после
загрузки. R-tree/GiST в DuckDB Spatial не предусмотрены: `CREATE INDEX` на
GEOMETRY создаёт ART по сериализованному представлению и не используется
планировщиком для ST_*-предикатов (проверено EXPLAIN — см. отчёт), поэтому
пространственный индекс в geo не создаётся.

В nogeo координаты — `DOUBLE`; индексы `idx_record_lat`, `idx_record_lon`,
составной `idx_record_lat_lon`, индексы по внешним ключам и полям
фильтрации. Муниципалитеты — bbox (`lon_min/lon_max/lat_min/lat_max`).

## Загрузка

Первоначальная загрузка выполняется в новые (не существующие) файлы баз:

```bash
python tools/load_and_measure.py --variant geo
python tools/load_and_measure.py --variant nogeo
```

Скрипт применяет `ddl/<variant>_schema.sql`, импортирует CSV, заполняет
geom (geo), прогоняет проверки ссылок/границ/объёмов, выполняет ANALYZE и
фиксирует время загрузки (`results/load_<variant>.txt`) и размер файла базы.

Повторный запуск на уже заполненной базе пропускает загрузку и выполняет
только измерения. Полная перезагрузка: удалите файл `db/<variant>.duckdb`.

```bash
# измерения без загрузки
python tools/load_and_measure.py --variant geo --skip-load
# только планы (measurements.csv не меняется)
python tools/load_and_measure.py --variant nogeo --plans-only
```

## Измерения

Протокол одинаков для обоих вариантов (см. `results/measurements_meta_*.json`):

1. параметры из строки `-- params:` SQL-файла подставляются в запрос;
2. запрос готовится один раз (`PREPARE`), последующие запуски — `EXECUTE`
   (время не включает разбор SQL);
3. первый запуск записывается как `run=cold`, два прогона-прогрева не
   записываются, затем 5 замеров `time.perf_counter()` вместе с получением
   результата;
4. план — `EXPLAIN ANALYZE EXECUTE` в `results/plans/<variant>__<query>.txt`;
5. кэш не сбрасывается, `run=cold` — первый запуск после PREPARE, а не
   «холодный» кэш; кэш операционной системы не очищался.

Все запросы возвращают непустой результат; число строк geo и nogeo
совпадает во всех запросах, кроме q09 (см. отчёт). `SELECT *` не
используется. Результат — `results/measurements.csv`:
`query_id, variant, run, time_ms, rows, plan_file`.

## Запросы

| № | Задача | Параметры по умолчанию | Строк |
|---|---|---|---|
| q01 | Радиусный поиск | Сыктывкар, 10 км | 2987 |
| q02 | Ближайшие k записей | (61.6688; 50.8364), k=10 | 10 |
| q03 | Прямоугольник карты | 53.55…53.85°E, 63.45…63.70°N | 2703 |
| q04 | KNN по элементарному типу | Fire, k=20 | 20 |
| q05 | Агрегация по средам обитания в радиусе | Сыктывкар, 100 км | 6 |
| q06 | Ближайший НП для каждой записи | — | 50000 |
| q07 | Плотность по сетке | шаг 0.5°, top=20 | 20 |
| q08 | Топ НП по числу записей | top=10 | 10 |
| q09 | Число записей по муниципалитетам | — | 20 |
| q10 | Число записей по редкости в радиусе | Воркута, 150 км | 5 |
| q11 | НП в радиусе и число записей | Сыктывкар, 80 км | 5 |
| q12 | Радиус + фильтры + сортировка + LIMIT | Печора, 120 км, forest, rare, level≥30, top=15 | 15 |

geo использует `ST_Distance_Sphere` (сфера R=6371008.7714 м, как
гаверсинус в nogeo — модели совмещены, чтобы числа строк были
сопоставимы), `ST_Intersects`, `ST_MakeEnvelope`, `ST_Point`, `ST_X/ST_Y`,
`LATERAL`. nogeo — bbox-предотбор + формула гаверсинуса, `BETWEEN`,
`floor(lat/cell)`, bbox-join муниципалитетов.

## Настройки СУБД (фактические, сохранены в results/settings_*.json)

| Параметр | Значение |
|---|---|
| duckdb | 2.0.1 |
| spatial (geo) | 37bff11aea (installed, loaded) |
| memory_limit | 1.4 GiB |
| threads | 2 |
| preserve_insertion_order | true |
| geometry_always_xy (geo) | true |
| temp_directory | db/<variant>.duckdb.tmp |

`geometry_always_xy=true` обязателен в DuckDB 2.0 для функций
`ST_Distance_Sphere`/`ST_Distance_Spheroid` с осями [lon, lat]; в DuckDB 2.1
станет значением по умолчанию. Настройки обоих вариантов совпадают.

## Выходные файлы

- `results/measurements.csv` — query_id, variant, run, time_ms, rows, plan_file;
- `results/plans/<variant>__<query>.txt` — EXPLAIN ANALYZE (24 файла);
- `results/current_<variant>.json` — версии, объёмы, размер базы;
- `results/settings_<variant>.json` — все настройки DuckDB;
- `results/load_<variant>.txt` — время и объём первоначальной загрузки;
- `results/measurements_meta_<variant>.json` — методика и SHA-256 SQL.

Итоговые таблицы min/median/max и разбор планов — в `ОТЧЁТ.md`; PDF-версия —
`report.pdf` (пересборка: `python3 tools/md2pdf.py ОТЧЁТ.md report.pdf`).
