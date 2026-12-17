#!/usr/bin/env python3
"""Загрузка данных в DuckDB (geo/nogeo), измерения 12 запросов и планы.

Протокол измерений (одинаков для обоих вариантов):
  1) параметры SQL-файла (строка ``-- params:``) подставляются в запрос;
  2) запрос готовится один раз через PREPARE;
  3) первый EXECUTE записывается как run=cold;
  4) два прогона-прогрева не записываются;
  5) пять EXECUTE замеряются time.perf_counter() (включая получение результата);
  6) план сохраняется через EXPLAIN ANALYZE EXECUTE.
Кэш не сбрасывается; run=cold — первый запуск после PREPARE, не «холодный» кэш.
"""
import argparse
import ast
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
HEADER = ['query_id', 'variant', 'run', 'time_ms', 'rows', 'plan_file']

RECORD_COLUMNS = ['id', 'record_type_id', 'place_id', 'rarity_id', 'habitat_id',
                  'image_id', 'name', 'name_ru', 'dex_no', 'description', 'level',
                  'hp', 'attack', 'defense', 'sp_atk', 'sp_def', 'speed',
                  'height_m', 'weight_kg', 'spawn_chance', 'generation',
                  'first_seen', 'lat', 'lon']
REFERENCE_COLUMNS = {
    'record_type': ['id', 'name'],
    'place': ['id', 'name', 'lat', 'lon'],
    'rarity': ['id', 'name'],
    'habitat': ['id', 'name'],
    'element_type': ['id', 'name'],
    'ability': ['id', 'name'],
    'image': ['id', 'filename', 'source_url'],
}


def dotenv():
    result = {}
    path = ROOT / '.env'
    if path.exists():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                result[key.strip()] = value.strip().strip('"').strip("'")
    return result


def read_csv(path):
    csv.field_size_limit(10 ** 9)
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    with Path(path).open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def atomic_json(path, value):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n',
                   encoding='utf-8')
    tmp.replace(path)


def temporary_dir():
    path = Path(tempfile.mkdtemp(prefix='pokemon_'))
    if str(path).isascii():
        return path
    shutil.rmtree(path)
    for base in (Path(os.environ.get('PUBLIC', 'C:/Users/Public')) / 'pokemon_tmp',
                 Path('C:/pokemon_tmp')):
        try:
            base.mkdir(parents=True, exist_ok=True)
            if str(base).isascii():
                return Path(tempfile.mkdtemp(prefix='run_', dir=str(base)))
        except OSError:
            continue
    raise SystemExit('Не удалось создать временную папку с ASCII-путём')


def parse_params(text):
    for line in text.splitlines():
        if line.startswith('-- params:'):
            value = ast.literal_eval(line[len('-- params:'):].strip())
            if not isinstance(value, tuple):
                raise ValueError(f'params должны быть кортежем: {line!r}')
            return value
    raise ValueError('в SQL-файле нет строки "-- params:"')


def render(sql, params):
    """Подстановка параметров до PREPARE (аналог --prepared в примере).

    Строки-комментарии не изменяются: вопросительные знаки в тексте
    бизнес-вопроса параметрами не являются.
    """
    out, it = [], iter(params)
    for line in sql.splitlines(keepends=True):
        if line.lstrip().startswith('--'):
            out.append(line)
            continue
        for ch in line:
            if ch == '?':
                v = next(it)
                if isinstance(v, str):
                    out.append("'" + v.replace("'", "''") + "'")
                else:
                    out.append(repr(v))
            else:
                out.append(ch)
    try:
        next(it)
    except StopIteration:
        return ''.join(out)
    raise ValueError('параметров в SQL меньше, чем в -- params:')


def connect(variant, db_path):
    import duckdb
    con = duckdb.connect(str(db_path))
    if variant == 'geo':
        con.execute('INSTALL spatial; LOAD spatial;')
        con.execute('SET geometry_always_xy = true;')
    return con


def info(con, variant, db_path):
    import duckdb
    result = {
        'variant': variant,
        'duckdb': duckdb.__version__,
        'records': con.execute('SELECT count(*) FROM record').fetchone()[0],
        'record_element_type': con.execute('SELECT count(*) FROM record_element_type').fetchone()[0],
        'record_ability': con.execute('SELECT count(*) FROM record_ability').fetchone()[0],
        'place': con.execute('SELECT count(*) FROM place').fetchone()[0],
        'municipality': con.execute('SELECT count(*) FROM municipality').fetchone()[0],
        'db_size_bytes': os.path.getsize(db_path),
        'geometry_always_xy': (con.execute("SELECT current_setting('geometry_always_xy')")
                               .fetchone()[0]) if variant == 'geo' else 'n/a',
    }
    if variant == 'geo':
        ext = con.execute("SELECT extension_version, installed, loaded FROM duckdb_extensions() "
                          "WHERE extension_name='spatial'").fetchone()
        result['spatial'] = {'extension_version': ext[0], 'installed': ext[1],
                             'loaded': ext[2]}
    return result


def validate_db(con, variant, expected_links):
    """Последственная проверка после загрузки (не входит во время загрузки)."""
    errs = []
    checks = [
        ('record', 50000),
        ('record_element_type', expected_links['element']),
        ('record_ability', expected_links['ability']),
        ('place', 26),
        ('municipality', 20),
        ('record_type', 1),
        ('rarity', 5),
        ('habitat', 6),
        ('element_type', 18),
        ('image', 260),
    ]
    for table, want in checks:
        got = con.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
        if got != want:
            errs.append(f'{table}: {got} строк вместо {want}')
    orphans = [
        ('record.place_id', 'SELECT count(*) FROM record r LEFT JOIN place p ON p.id=r.place_id WHERE p.id IS NULL'),
        ('record.rarity_id', 'SELECT count(*) FROM record r LEFT JOIN rarity x ON x.id=r.rarity_id WHERE x.id IS NULL'),
        ('record.habitat_id', 'SELECT count(*) FROM record r LEFT JOIN habitat x ON x.id=r.habitat_id WHERE x.id IS NULL'),
        ('record.image_id', 'SELECT count(*) FROM record r LEFT JOIN image x ON x.id=r.image_id WHERE x.id IS NULL'),
        ('record_element_type', 'SELECT count(*) FROM record_element_type a LEFT JOIN record r ON r.id=a.record_id WHERE r.id IS NULL'),
        ('record_ability', 'SELECT count(*) FROM record_ability a LEFT JOIN record r ON r.id=a.record_id WHERE r.id IS NULL'),
    ]
    for name, sql in orphans:
        n = con.execute(sql).fetchone()[0]
        if n:
            errs.append(f'{name}: {n} осиротевших ссылок')
    min_place = con.execute('SELECT min(c) FROM (SELECT place_id, count(*) c FROM record GROUP BY 1)').fetchone()[0]
    if min_place < 100:
        errs.append(f'на одном из НП {min_place} записей < 100')
    if variant == 'geo':
        null_geom = con.execute('SELECT count(*) FROM record WHERE geom IS NULL').fetchone()[0]
        bad_geom = con.execute('SELECT count(*) FROM record WHERE geom != ST_Point(lon, lat)').fetchone()[0]
        null_place = con.execute('SELECT count(*) FROM place WHERE geom IS NULL').fetchone()[0]
        if null_geom or bad_geom or null_place:
            errs.append(f'geom: null={null_geom}, расхождение с lat/lon={bad_geom}, null у place={null_place}')
    return errs


def load(variant, db_path):
    data = ROOT / 'data'
    # Первоначальная загрузка — только в новую (несуществующую) базу.
    if db_path.exists():
        probe = connect(variant, db_path)
        try:
            exists = probe.execute(
                "SELECT count(*) FROM duckdb_tables() WHERE table_name='record'").fetchone()[0]
            if exists:
                n = probe.execute('SELECT count(*) FROM record').fetchone()[0]
                if n:
                    print(f'[load] в базе {n} записей; загрузка пропущена')
                    return None
                raise SystemExit('Обнаружена существующая пустая схема. '
                                 'Для первоначальной загрузки удалите файл базы.')
        finally:
            probe.close()

    refs = read_csv(data / 'reference.csv')
    records = read_csv(data / 'records.csv')
    el = read_csv(data / 'record_element_type.csv')
    ab = read_csv(data / 'record_ability.csv')
    mun = read_csv(data / 'municipality.csv')
    if len(records) != 50000 or len({r['id'] for r in records}) != 50000:
        raise SystemExit('Ожидается 50000 уникальных записей в records.csv')

    tmp = temporary_dir()
    try:
        for table, cols in REFERENCE_COLUMNS.items():
            write_csv(tmp / (table + '.csv'),
                      [r for r in refs if r['table'] == table], cols)
        write_csv(tmp / 'record.csv', records, RECORD_COLUMNS)
        write_csv(tmp / 'record_element_type.csv', el,
                  ['record_id', 'element_type_id'])
        write_csv(tmp / 'record_ability.csv', ab, ['record_id', 'ability_id'])
        write_csv(tmp / 'municipality.csv', mun,
                  ['id', 'name', 'osm_id', 'wkt', 'lat_min', 'lat_max',
                   'lon_min', 'lon_max'])

        def path_of(name):
            return (tmp / name).as_posix().replace("'", "''")

        con = connect(variant, db_path)
        start = time.perf_counter()
        try:
            con.execute((ROOT / 'ddl' / f'{variant}_schema.sql').read_text(encoding='utf-8'))
            for table in REFERENCE_COLUMNS:
                cols = REFERENCE_COLUMNS[table]
                rows = []
                for r in refs:
                    if r['table'] != table:
                        continue
                    row = [int(r['id']), r['name']]
                    if table == 'place':
                        row += [float(r['lat']), float(r['lon'])]
                    if table == 'image':
                        row = [int(r['id']), r['filename'], r['source_url']]
                    rows.append(row)
                ph = ', '.join('?' * len(cols))
                if table == 'place' and variant == 'geo':
                    con.executemany(
                        f"INSERT INTO place (id, name, lat, lon, geom) "
                        f"VALUES (?, ?, ?, ?, ST_Point(?, ?))",
                        [tuple(r) + (r[3], r[2]) for r in rows])
                else:
                    con.executemany(
                        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({ph})",
                        rows)

            rec_select = """
                SELECT id, CAST(record_type_id AS SMALLINT), CAST(place_id AS SMALLINT),
                       CAST(rarity_id AS SMALLINT), CAST(habitat_id AS SMALLINT),
                       CAST(image_id AS SMALLINT), name, name_ru,
                       CAST(dex_no AS INTEGER), description,
                       CAST(level AS SMALLINT), CAST(hp AS SMALLINT),
                       CAST(attack AS SMALLINT), CAST(defense AS SMALLINT),
                       CAST(sp_atk AS SMALLINT), CAST(sp_def AS SMALLINT),
                       CAST(speed AS SMALLINT), height_m, weight_kg, spawn_chance,
                       CAST(generation AS SMALLINT), CAST(first_seen AS DATE),
                       lat, lon
            """
            if variant == 'geo':
                rec_select += ", ST_Point(lon, lat)"
                geom_col = ", geom"
            else:
                geom_col = ""
            con.execute(f"""
                INSERT INTO record ({', '.join(RECORD_COLUMNS)}{geom_col})
                {rec_select}
                FROM read_csv_auto('{path_of("record.csv")}', sample_size=-1)
            """)
            con.execute(f"""
                INSERT INTO record_element_type
                SELECT record_id, CAST(element_type_id AS SMALLINT)
                FROM read_csv_auto('{path_of("record_element_type.csv")}', sample_size=-1)
            """)
            con.execute(f"""
                INSERT INTO record_ability
                SELECT record_id, CAST(ability_id AS SMALLINT)
                FROM read_csv_auto('{path_of("record_ability.csv")}', sample_size=-1)
            """)
            if variant == 'geo':
                con.execute(f"""
                    INSERT INTO municipality
                    SELECT CAST(id AS SMALLINT), name, CAST(osm_id AS BIGINT),
                           ST_GeomFromText(wkt)
                    FROM read_csv_auto('{path_of("municipality.csv")}', sample_size=-1)
                """)
            else:
                con.execute(f"""
                    INSERT INTO municipality
                    SELECT CAST(id AS SMALLINT), name, CAST(osm_id AS BIGINT),
                           lon_min, lon_max, lat_min, lat_max
                    FROM read_csv_auto('{path_of("municipality.csv")}', sample_size=-1)
                """)
            for table in ('record', 'record_element_type', 'record_ability',
                          'place', 'municipality'):
                con.execute(f'ANALYZE {table}')
        finally:
            con.close()  # фиксация файла базы входит во время загрузки
        elapsed = time.perf_counter() - start
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    con = connect(variant, db_path)
    try:
        errs = validate_db(con, variant,
                           {'element': len(el), 'ability': len(ab)})
        result = info(con, variant, db_path)
    finally:
        con.close()
    result['load_seconds'] = f'{elapsed:.6f}'
    result['load_scope'] = ('connection, spatial extension (geo), DDL with indexes, '
                            'CSV import incl. ST_Point population, ANALYZE, close; '
                            'excludes validation and CSV preparation')
    if errs:
        raise SystemExit('Валидация после загрузки не пройдена:\n  ' + '\n  '.join(errs))
    return result


def export_plan(con, path, variant, output, params):
    rendered = render(path.read_text(encoding='utf-8'), params)
    plan = con.execute('EXPLAIN ANALYZE ' + rendered).fetchall()
    text = '\n'.join(f'{row[0]}\n{row[1]}' for row in plan)
    relative = f'plans/{variant}__{path.stem}.txt'
    target = output / relative
    target.write_text(text + '\n', encoding='utf-8')
    return relative


def measure(con, variant, output, runs, warmups):
    rows = []
    for path in sorted((ROOT / 'queries' / variant).glob('q*.sql')):
        text = path.read_text(encoding='utf-8')
        params = parse_params(text)
        prepared = render(text, params)
        con.execute(f'PREPARE bench AS {prepared}')
        try:
            t0 = time.perf_counter()
            first_rows = con.execute('EXECUTE bench').fetchall()
            first = (time.perf_counter() - t0) * 1000
            if not first_rows:
                raise SystemExit(path.name + ': пустой результат')
            for _ in range(warmups):
                con.execute('EXECUTE bench').fetchall()
            times = []
            for _ in range(runs):
                t0 = time.perf_counter()
                con.execute('EXECUTE bench').fetchall()
                times.append((time.perf_counter() - t0) * 1000)
            plan_file = export_plan(con, path, variant, output, params)
        finally:
            con.execute('DEALLOCATE bench')
        nrows = len(first_rows)
        for run, value in [('cold', first)] + [(str(i), t) for i, t in enumerate(times, 1)]:
            rows.append(dict(query_id=path.stem, variant=variant, run=run,
                             time_ms=f'{value:.3f}', rows=nrows, plan_file=plan_file))
        print(f'  {path.stem}: строк {nrows}, cold {first:.3f} мс, '
              f'медиана {statistics.median(times):.3f} мс', flush=True)
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--variant', choices=['geo', 'nogeo'], required=True)
    ap.add_argument('--db', type=Path, help='путь к файлу .duckdb')
    ap.add_argument('--skip-load', action='store_true')
    ap.add_argument('--plans-only', action='store_true',
                    help='сохранить планы без изменения measurements.csv')
    ap.add_argument('--runs', type=int, default=5)
    ap.add_argument('--warmups', type=int, default=2)
    ap.add_argument('--results-dir', type=Path, default=ROOT / 'results')
    a = ap.parse_args()
    env = dotenv()
    if a.db:
        db_path = a.db
    else:
        key = f'DUCKDB_{a.variant.upper()}_PATH'
        db_path = Path(os.environ.get(key) or env.get(key)
                       or ROOT / 'db' / f'{a.variant}.duckdb')
    if a.runs < 1 or a.warmups < 0:
        raise SystemExit('Некорректное число повторов')
    db_path.parent.mkdir(parents=True, exist_ok=True)
    output = a.results_dir
    output.mkdir(parents=True, exist_ok=True)
    (output / 'plans').mkdir(exist_ok=True)

    print('[db]', db_path)
    if not a.skip_load and not a.plans_only:
        loaded = load(a.variant, db_path)
        if loaded is not None:
            (output / f'load_{a.variant}.txt').write_text(
                ''.join(f'{k}={v}\n' for k, v in loaded.items()), encoding='utf-8')

    con = connect(a.variant, db_path)
    try:
        current = info(con, a.variant, db_path)
        atomic_json(output / f'current_{a.variant}.json', current)
        settings = [dict(zip(('name', 'value', 'description', 'input_type'), row))
                    for row in con.execute(
                        'SELECT name, value, description, input_type '
                        'FROM duckdb_settings() ORDER BY name').fetchall()]
        atomic_json(output / f'settings_{a.variant}.json', settings)
        query_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in sorted((ROOT / 'queries' / a.variant).glob('q*.sql'))}
        if a.plans_only:
            for path in sorted((ROOT / 'queries' / a.variant).glob('q*.sql')):
                params = parse_params(path.read_text(encoding='utf-8'))
                print(export_plan(con, path, a.variant, output, params))
            atomic_json(output / f'plans_meta_{a.variant}.json',
                        dict(query_sha256=query_hashes))
            print('Планы сохранены; measurements.csv не изменён')
            return
        rows = measure(con, a.variant, output, a.runs, a.warmups)
    finally:
        con.close()

    path = output / 'measurements.csv'
    previous = read_csv(path) if path.exists() else []
    if previous and set(previous[0]) != set(HEADER):
        raise SystemExit('Неизвестный формат measurements.csv; файл не перезаписан')
    previous = [r for r in previous if r['variant'] != a.variant]
    all_rows = previous + rows
    all_rows.sort(key=lambda r: (r['variant'], r['query_id'],
                                 0 if r['run'] == 'cold' else int(r['run'])))
    tmp = output / 'measurements.csv.tmp'
    write_csv(tmp, all_rows, HEADER)
    tmp.replace(path)
    atomic_json(output / f'measurements_meta_{a.variant}.json', dict(
        method='PREPARE once + EXECUTE, time.perf_counter incl. fetch',
        runs=a.runs, warmups=a.warmups, cache_reset=False,
        params_inline_before_prepare=True, query_sha256=query_hashes,
        database=str(db_path)))
    other = output / f'measurements_meta_{"nogeo" if a.variant == "geo" else "geo"}.json'
    if previous and other.exists():
        m = json.loads(other.read_text(encoding='utf-8'))
        if any(m.get(k) != {'method': 'PREPARE once + EXECUTE, time.perf_counter incl. fetch',
                            'runs': a.runs, 'warmups': a.warmups}.get(k)
               for k in ('method', 'runs', 'warmups')):
            print('ВНИМАНИЕ: методика измерений двух вариантов различается.')
    print(f'OK: {path} — {len(rows)} строк {a.variant} (всего {len(all_rows)})')


if __name__ == '__main__':
    main()
