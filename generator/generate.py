#!/usr/bin/env python3
"""Генератор 50 000 записей «Покемоны на территории Коми».

Исходный датасет data/raw/pokemon.json (260 точек) сохраняется без изменений:
исходные ID, координаты и названия остаются как в источнике. Новые записи
продолжают нумерацию PKM-261…PKM-50000, координаты программно привязываются к
одному из 26 населённых пунктов (центр + нормальный шум σ∈[0.03, 0.08]°,
проверка по bounds и объединению муниципальных полигонов). Текстовые поля
создаются через API GigaChat (--text-source gigachat, ключ в .env) или
локальными шаблонами (--text-source local); координаты через API не создаются.

Seed (по умолчанию 20250115) фиксирует последовательность выбора атрибутов и
координат. Тексты GigaChat воспроизводятся из data/gigachat_cache.json.
"""
import argparse
import csv
import json
import math
import pathlib
import random
import sys
import time
from functools import lru_cache

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DATA = ROOT / "data"

SEED = 20250115
TOTAL = 50000
FIRST_SEEN = "2025-01-15"


def _safe_console():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass


from gigaChat_client import GigaChat, GigaChatFatalError, GigaChatRateLimit, env_get

from shapely import wkt
from shapely.geometry import Point
from shapely.ops import unary_union


# ---------------------------------------------------------------- справочники

def load_reference():
    ref_csv = DATA / "reference.csv"
    if not ref_csv.exists():
        script = ROOT / "generator" / "generate_reference.py"
        if not script.exists():
            raise SystemExit(f"Нет файла {ref_csv} — запустите generate_reference.py")
        import subprocess
        subprocess.run([sys.executable, str(script)], check=True)
    ref = {}
    for r in csv.DictReader(ref_csv.open(encoding="utf-8")):
        ref.setdefault(r["table"], []).append(r)
    return ref


def load_profile():
    path = RAW / "pokemon_profile.json"
    if not path.exists():
        script = ROOT / "generator" / "generate_reference.py"
        import subprocess
        subprocess.run([sys.executable, str(script)], check=True)
    return json.loads(path.read_text(encoding="utf-8"))


def load_source():
    data = json.loads((RAW / "pokemon.json").read_text(encoding="utf-8"))
    return data["features"], data["metadata"]


# ------------------------------------------------------- территория и координат

class Region:
    """Объединение 20 муниципальных полигонов — контрольный регион генерации."""

    def __init__(self, path):
        csv.field_size_limit(10 ** 9)
        with pathlib.Path(path).open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        geoms = []
        for row in rows:
            geom = wkt.loads(row["wkt"])
            if not geom.is_valid or geom.is_empty or geom.geom_type not in ("Polygon", "MultiPolygon"):
                raise ValueError("Некорректный полигон муниципалитета: " + row["name"])
            geoms.append(geom)
        if len(geoms) != 20:
            raise ValueError("Ожидалось 20 муниципалитетов")
        self.geometry = unary_union(geoms)
        if not self.geometry.is_valid:
            raise ValueError("Объединение муниципалитетов невалидно")

    def covers(self, lat, lon, bounds):
        if not (bounds["lon_min"] <= lon <= bounds["lon_max"]
                and bounds["lat_min"] <= lat <= bounds["lat_max"]):
            return False
        return self.geometry.covers(Point(lon, lat))


@lru_cache(maxsize=1)
def control_region():
    return Region(DATA / "municipality.csv")


def sample_coord(center, rng, bounds, region, max_attempts=100000):
    """Нормальный шум σ∈[0.03, 0.08]°; точка должна попасть в bounds и регион."""
    lat0, lon0 = center
    for _ in range(max_attempts):
        sigma = rng.uniform(0.03, 0.08)
        lat, lon = rng.gauss(lat0, sigma), rng.gauss(lon0, sigma)
        if region.covers(lat, lon, bounds):
            return round(lat, 6), round(lon, 6)
    raise ValueError(f"Не удалось сгенерировать координату около {center}")


# ------------------------------------------------------------- локальные тексты

TYPE_ADJ_RU = {
    "Fire": "Огненный", "Water": "Водяной", "Grass": "Травяной", "Electric": "Электрический",
    "Psychic": "Психический", "Ice": "Ледяной", "Dragon": "Драконий", "Dark": "Тёмный",
    "Fairy": "Волшебный", "Fighting": "Боевой", "Ground": "Земляной", "Flying": "Летучий",
    "Poison": "Ядовитый", "Bug": "Жуковый", "Rock": "Каменный", "Ghost": "Призрачный",
    "Steel": "Стальной", "Normal": "Обычный",
}
HAB_ADJ_RU = {"cave": "Пещерный", "forest": "Лесной", "grassland": "Степной",
              "mountain": "Горный", "urban": "Городской", "water": "Водный"}
HABITAT_RU = {"cave": "пещерах", "forest": "лесах", "grassland": "степях",
              "mountain": "горах", "urban": "городской застройке", "water": "водоёмах"}
RARITY_RU = {"common": "обычный", "uncommon": "необычный", "rare": "редкий",
             "legendary": "легендарный", "mythical": "мифический"}
NOUNS_RU = ["Волк", "Лис", "Медведь", "Дракон", "Змей", "Орёл", "Бык", "Конь",
            "Кот", "Пёс", "Ящер", "Жаба", "Угорь", "Краб", "Заяц", "Лось",
            "Бобр", "Ёж", "Сова", "Ворон", "Клык", "Щитень", "Рогач", "Плывун",
            "Хохлат", "Копытень", "Жеребец", "Тушкан", "Синиц", "Гадюка",
            "Варан", "Утюг", "Хомяк", "Барс", "Филин", "Крот", "Скарабей",
            "Журавль", "Белка", "Хорёк", "Дятел", "Кабан", "Суслик", "Иволга",
            "Кузнечик", "Стриж", "Пятно", "Комета", "Вихрь", "Молот"]
RANK_ADJ = ["Древний", "Малый", "Великий", "Сумрачный", "Северный", "Первый"]
LAT_PREFIX = {
    "Fire": ["Pyro", "Flar"], "Water": ["Aqua", "Hydro"], "Grass": ["Flora", "Herb"],
    "Electric": ["Volt", "Spark"], "Psychic": ["Psycho", "Mento"], "Ice": ["Cryo", "Frost"],
    "Dragon": ["Draco", "Wyrm"], "Dark": ["Umbra", "Nox"], "Fairy": ["Fae", "Pixie"],
    "Fighting": ["Combat", "Brawl"], "Ground": ["Terra", "Geo"], "Flying": ["Aero", "Gale"],
    "Poison": ["Toxi", "Venom"], "Bug": ["Insecto", "Bug"], "Rock": ["Petro", "Litho"],
    "Ghost": ["Spectro", "Phanto"], "Steel": ["Ferro", "Chrome"], "Normal": ["Norma", "Blanc"],
}
LAT_SUFFIX = ["saur", "don", "wing", "horn", "claw", "fang", "tail", "paw", "shell",
              "stone", "leaf", "bloom", "strike", "burst", "mane", "back", "fin",
              "beast", "viper", "lynx", "bear", "wolf", "bird", "fish", "crab",
              "bat", "mole", "stag", "ram", "toad", "newt", "slug", "moth", "wasp",
              "eel", "ape", "drake", "wyrm", "raptor", "golem"]

DESC_TEMPLATES = [
    "Типы: {types}. Обитает в: {habitat}. Уровень: {level}. Встречается в окрестностях: {place}.",
    "Стихийный боец ({types}) из {habitat}. Наблюдается у НП {place}, уровень {level}.",
    "Покемон типа {types}, редкость — {rarity}. Держится в {habitat} близ посёлка {place}.",
    "Представитель вида {types}; уровень {level}, среда обитания — {habitat}.",
    "Встречается в {habitat} рядом с {place}. Типы: {types}, уровень {level}.",
    "Один из обитателей {habitat} у НП {place}: типы {types}, уровень {level}.",
    "Редкость: {rarity}. Типы: {types}. Путь пролегает через {habitat} близ {place}.",
    "Наблюдение у НП {place}: {types}, уровень {level}, типичная среда — {habitat}.",
]


def _unique(candidates, used, fallback_prefix):
    for c in candidates:
        if c and c not in used:
            used.add(c)
            return c
    n = 1
    while f"{fallback_prefix} {n}" in used:
        n += 1
    name = f"{fallback_prefix} {n}"
    used.add(name)
    return name


def local_texts(props, place_name, rng, used_en, used_ru):
    """Локальная замена GigaChat: детерминированные шаблоны (см. README)."""
    t1 = props["types"][0]
    types = "/".join(props["types"])
    hab = props["habitat"]
    adj = TYPE_ADJ_RU[t1]
    noun = rng.choice(NOUNS_RU)
    hab_adj = HAB_ADJ_RU[hab]
    rank = rng.choice(RANK_ADJ)
    name_ru = _unique([f"{adj} {noun}", f"{adj} {noun} {hab_adj}",
                       f"{rank} {adj.lower()[0].upper() + adj[1:]} {noun.lower()}",
                       f"{adj} {noun} {rank.lower()}"],
                      used_ru, f"{adj} {noun}")
    pref = rng.choice(LAT_PREFIX[t1])
    suf = rng.choice(LAT_SUFFIX)
    base = pref + suf
    name_en = _unique([base, base + "ix", base + "o", base + "us", base + "a"],
                      used_en, base)
    tpl = rng.choice(DESC_TEMPLATES)
    desc = tpl.format(types=types, habitat=HABITAT_RU[hab], level=props["level"],
                      place=place_name, rarity=RARITY_RU[props["rarity"]])
    return name_en, name_ru, desc


# ------------------------------------------------------------------ генерация

def generate(total, seed, text_source, gc):
    rng = random.Random(seed)
    features, metadata = load_source()
    ref = load_reference()
    profile = load_profile()
    region = control_region()

    bounds = profile["bounds"]                     # точные границы точек датасета
    place_rows = [(int(r["id"]), r["name"], float(r["lat"]), float(r["lon"]))
                  for r in ref["place"]]
    place_geo = {pid: (lat, lon) for pid, _, lat, lon in place_rows}
    # НП Благоево (47.95°E) выходит за западную границу bounds датасета (48.68°E):
    # для генерации координат используется центр, отражённый внутрь bounds,
    # фактические координаты НП в справочнике сохраняются.
    gen_center = {}
    for pid, _, lat, lon in place_rows:
        gen_center[pid] = (
            min(max(lat, bounds["lat_min"] + 0.03), bounds["lat_max"] - 0.03),
            min(max(lon, bounds["lon_min"] + 0.03), bounds["lon_max"] - 0.03))
    place_name = {pid: name for pid, name, _, _ in place_rows}
    rarity_id = {r["name"]: int(r["id"]) for r in ref["rarity"]}
    habitat_id = {r["name"]: int(r["id"]) for r in ref["habitat"]}
    element_id = {r["name"]: int(r["id"]) for r in ref["element_type"]}
    ability_rows = {r["name"]: int(r["id"]) for r in ref["ability"]}
    ability_canon = {name.lower(): name for name in ability_rows}
    image_ids = [int(r["id"]) for r in ref["image"]]

    if len(place_rows) != 26:
        raise SystemExit("Ожидалось 26 населённых пунктов")
    if len(image_ids) != 260:
        raise SystemExit("Ожидалось 260 изображений")

    records, rec_el, rec_ab = [], [], []
    place_by_id = {k: int(v) for k, v in profile["place_by_id"].items()}

    def add_links(rid, types, abilities):
        for t in types:
            rec_el.append((rid, element_id[t]))
        seen = set()
        for a in abilities:
            canon = ability_canon.get(a.strip().lower())
            if canon and canon not in seen:
                seen.add(canon)
                rec_ab.append((rid, ability_rows[canon]))

    # --- исходные 260 записей: сохраняются как есть + описание ---
    for i, ft in enumerate(features, 1):
        p = ft["properties"]
        lon, lat = ft["geometry"]["coordinates"]
        rid = p["id"]
        records.append({
            "id": rid, "record_type_id": 1,
            "place_id": place_by_id[rid],
            "rarity_id": rarity_id[p["rarity"]], "habitat_id": habitat_id[p["habitat"]],
            "image_id": i, "name": p["name"], "name_ru": p["name_ru"],
            "dex_no": p["number"], "description": "", "level": p["level"],
            "hp": p["hp"], "attack": p["attack"], "defense": p["defense"],
            "sp_atk": p["sp_atk"], "sp_def": p["sp_def"], "speed": p["speed"],
            "height_m": p["height_m"], "weight_kg": p["weight_kg"],
            "spawn_chance": p["spawn_chance"], "generation": p["generation"],
            "first_seen": FIRST_SEEN, "lat": lat, "lon": lon,
        })
        add_links(rid, p["types"], p["abilities"])

    # --- слоты по НП: не менее 100 записей на каждый из 26 НП ---
    by_place_orig = {}
    for r in records:
        by_place_orig[r["place_id"]] = by_place_orig.get(r["place_id"], 0) + 1
    n_new = total - len(records)
    need_slots = []
    for pid, _, _, _ in place_rows:
        need_slots += [pid] * max(0, 100 - by_place_orig.get(pid, 0))
    rest = n_new - len(need_slots)
    if rest < 0:
        raise SystemExit("Исходных записей и обязательных слотов больше, чем --total")
    pool = []
    for pid, _, _, _ in place_rows:
        pool += [pid] * max(1, by_place_orig.get(pid, 0))
    need_slots += [rng.choice(pool) for _ in range(rest)]
    rng.shuffle(need_slots)

    # --- новые записи ---
    new_rows = []
    num = 261
    for i in range(n_new):
        rid = f"PKM-{num:03d}"
        num += 1
        pid = need_slots[i]
        lat, lon = sample_coord(gen_center[pid], rng, bounds, region)
        if not region.covers(lat, lon, bounds):
            # повторная выборка не меняет поток атрибутов
            lat, lon = sample_coord(gen_center[pid], random.Random(f"{seed}:{rid}"),
                                    bounds, region)
        tpl = rng.choice(features)["properties"]
        level = max(1, min(70, tpl["level"] + rng.randint(-3, 3)))

        def jstat(v):
            return max(1, min(255, int(round(v + rng.gauss(0, 5)))))

        new_rows.append(dict(
            id=rid, record_type_id=1, place_id=pid,
            rarity_id=rarity_id[tpl["rarity"]], habitat_id=habitat_id[tpl["habitat"]],
            image_id=rng.choice(image_ids), name="", name_ru="",
            dex_no=num - 1, description="", level=level,
            hp=jstat(tpl["hp"]), attack=jstat(tpl["attack"]), defense=jstat(tpl["defense"]),
            sp_atk=jstat(tpl["sp_atk"]), sp_def=jstat(tpl["sp_def"]), speed=jstat(tpl["speed"]),
            height_m=round(max(0.1, tpl["height_m"] * math.exp(rng.gauss(0, 0.1))), 2),
            weight_kg=round(max(0.1, tpl["weight_kg"] * math.exp(rng.gauss(0, 0.15))), 1),
            spawn_chance=tpl["spawn_chance"], generation=tpl["generation"],
            first_seen=FIRST_SEEN, lat=lat, lon=lon,
            _types=list(tpl["types"]), _abilities=list(tpl["abilities"]),
            _place=place_name[pid], _props=tpl,
        ))

    # --- тексты: GigaChat или локальные шаблоны ---
    stats = {"source": None, "gc_done": 0, "gc_missing": 0, "gc_failed": 0,
             "gc_error": None, "n_api": 0}
    use_gc = text_source == "gigachat" or (text_source == "auto" and gc is not None and gc.available)

    if use_gc:
        if gc is None or not gc.available:
            raise SystemExit("GigaChat недоступен: проверьте GIGACHAT_AUTH_KEY в .env "
                             "и pip install -r generator/requirements.txt")
        stats["source"] = "gigachat"
        cache_path = DATA / "gigachat_cache.json"
        if cache_path.exists():
            try:
                cache = json.loads(cache_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                raise SystemExit(
                    f"кэш {cache_path} повреждён ({e}) — выполните:\n"
                    f"    python tools/fix_gigachat_cache.py\n"
                    f"и запустите генерацию заново")
        else:
            cache = {}

        def save_cache():
            """Атомарная запись: файл не может оборваться при сбое процесса."""
            tmp = cache_path.with_suffix(".json.tmp")
            with tmp.open("w", encoding="utf-8") as fh:
                json.dump(cache, fh, ensure_ascii=False, indent=0)
            tmp.replace(cache_path)

        batch_size = max(1, int(env_get("GIGACHAT_BATCH") or 20))
        max_retries = max(0, int(env_get("GIGACHAT_RETRIES") or 3))

        def ask(items):
            key = json.dumps(items, ensure_ascii=False)
            if key in cache:
                return cache[key]
            last = None
            got = None
            for attempt in range(max_retries + 1):
                try:
                    got = gc.batch(items)
                    if all(got):
                        cache[key] = got
                        return got
                    last = "частичный ответ API"
                except GigaChatRateLimit as e:
                    last = str(e)
                    time.sleep(min(60.0, (e.retry_after or 0) or 5.0))
                except GigaChatFatalError:
                    raise
                except Exception as e:
                    last = str(e)
                    time.sleep(1.0 * (attempt + 1))
            # батч не собран целиком — дособираем недостающие строки по одной
            if got is not None:
                for i in range(len(items)):
                    if got[i] is not None:
                        continue
                    one = None
                    for attempt in range(max_retries + 1):
                        try:
                            one = gc.batch([items[i]])
                            if one and all(one):
                                break
                            one = None
                            last = "частичный ответ API (одиночный запрос)"
                        except GigaChatRateLimit as e:
                            last = str(e)
                            time.sleep(min(60.0, (e.retry_after or 0) or 5.0))
                        except GigaChatFatalError:
                            raise
                        except Exception as e:
                            last = str(e)
                            time.sleep(1.0 * (attempt + 1))
                    if one and one[0]:
                        got[i] = one[0]
                if all(got):
                    cache[key] = got
                    return got
            raise GigaChatFatalError(f"батч не получен: {last}")

        def item_for(props, place):
            return (props["types"][0], props["habitat"], props["rarity"], place)

        # 1) новые записи: имя, русское имя, описание
        items_new = [item_for(r["_props"], r["_place"]) for r in new_rows]
        n_batches = (len(items_new) + batch_size - 1) // batch_size
        print(f"[GigaChat] новых записей: {len(items_new)}, батчей: {n_batches} "
              f"по {batch_size}; первый ответ — до минуты, прогресс — каждые "
              f"{batch_size * 10} записей", file=sys.stderr)
        done = 0
        t0 = time.time()
        for s in range(0, len(items_new), batch_size):
            batch_items = items_new[s:s + batch_size]
            got = ask(batch_items)
            for r, triple in zip(new_rows[s:s + batch_size], got):
                r["name"], r["name_ru"], r["description"] = triple
            done += len(batch_items)
            if done <= 5 * batch_size or done % (batch_size * 10) == 0 \
                    or done == len(items_new):
                save_cache()
                print(f"[GigaChat] новые записи {done}/{len(items_new)} "
                      f"({time.time() - t0:.0f} c)", file=sys.stderr)
        # 2) исходные записи: только описание (названия не меняем!)
        items_orig = [item_for(ft["properties"], place_name[place_by_id[ft["properties"]["id"]]])
                      for ft in features]
        print(f"[GigaChat] описания исходных записей: {len(items_orig)} "
              f"({(len(items_orig) + batch_size - 1) // batch_size} батчей)",
              file=sys.stderr)
        for s in range(0, len(items_orig), batch_size):
            got = ask(items_orig[s:s + batch_size])
            for rec, triple in zip(records[s:s + batch_size], got):
                rec["description"] = triple[2]
            print(f"[GigaChat] исходные {min(s + batch_size, len(items_orig))}"
                  f"/{len(items_orig)}", file=sys.stderr)
        save_cache()
        stats["gc_done"] = sum(1 for r in new_rows if r.get("name")) \
            + sum(1 for r in records if r.get("description"))
        stats["n_api"] = len(items_new) + len(items_orig)
    else:
        stats["source"] = "local"
        if text_source == "auto":
            print("[тексты] GigaChat-ключ не задан — используются локальные шаблоны "
                  "(--text-source gigachat включает API; ключ в .env)", file=sys.stderr)
        used_en, used_ru = set(), set()
        for ft in features:                       # названия исходных уже заняты
            used_en.add(ft["properties"]["name"])
            used_ru.add(ft["properties"]["name_ru"])
        place_by_feat = {ft["properties"]["id"]: place_name[place_by_id[ft["properties"]["id"]]]
                         for ft in features}
        for ft in features:
            rid = ft["properties"]["id"]
            _, _, desc = local_texts(ft["properties"], place_by_feat[rid], rng, used_en, used_ru)
            next(r for r in records if r["id"] == rid)["description"] = desc
        for r in new_rows:
            r["name"], r["name_ru"], r["description"] = local_texts(
                r["_props"], r["_place"], rng, used_en, used_ru)

    # --- сборка итоговых списков ---
    for r in new_rows:
        records.append({k: r[k] for k in (
            "id", "record_type_id", "place_id", "rarity_id", "habitat_id", "image_id",
            "name", "name_ru", "dex_no", "description", "level", "hp", "attack",
            "defense", "sp_atk", "sp_def", "speed", "height_m", "weight_kg",
            "spawn_chance", "generation", "first_seen", "lat", "lon")})
        add_links(r["id"], r["_types"], r["_abilities"])

    return records, rec_el, rec_ab, ref, stats


# ------------------------------------------------------------------ валидация

def validate(records, rec_el, rec_ab, ref, allow_original_outside):
    errs = []
    features, _ = load_source()
    profile = load_profile()
    bounds = profile["bounds"]
    region = control_region()
    place_ids = {int(r["id"]) for r in ref["place"]}
    rarity_ids = {int(r["id"]) for r in ref["rarity"]}
    habitat_ids = {int(r["id"]) for r in ref["habitat"]}
    element_ids = {int(r["id"]) for r in ref["element_type"]}
    ability_ids = {int(r["id"]) for r in ref["ability"]}
    image_ids = {int(r["id"]) for r in ref["image"]}
    type_ids = {int(r["id"]) for r in ref["record_type"]}

    src = {ft["properties"]["id"]: ft for ft in features}
    seen, by_place, dex = set(), {}, set()
    for r in records:
        rid = r["id"]
        if rid in seen:
            errs.append(f"дубль id: {rid}")
        seen.add(rid)
        for key, ids in (("record_type_id", type_ids), ("place_id", place_ids),
                         ("rarity_id", rarity_ids), ("habitat_id", habitat_ids),
                         ("image_id", image_ids)):
            if r[key] not in ids:
                errs.append(f"{rid}: {key}={r[key]} отсутствует в справочнике")
        if not (bounds["lat_min"] <= r["lat"] <= bounds["lat_max"]):
            errs.append(f"{rid}: lat={r['lat']} вне bounds")
        if not (bounds["lon_min"] <= r["lon"] <= bounds["lon_max"]):
            errs.append(f"{rid}: lon={r['lon']} вне bounds")
        if not (1 <= r["level"] <= 100):
            errs.append(f"{rid}: level={r['level']} вне 1..100")
        if not (0 < r["spawn_chance"] <= 1):
            errs.append(f"{rid}: spawn_chance={r['spawn_chance']} вне (0..1]")
        if r["dex_no"] in dex:
            errs.append(f"дубль dex_no: {r['dex_no']}")
        dex.add(r["dex_no"])
        if not r["name"] or not r["name_ru"] or not r["description"]:
            errs.append(f"{rid}: пустой текст (name/name_ru/description)")
        if rid in src:                            # исходные не изменяются
            p = src[rid]["properties"]
            lon, lat = src[rid]["geometry"]["coordinates"]
            if (r["lat"], r["lon"], r["name"], r["name_ru"]) != (lat, lon, p["name"], p["name_ru"]):
                errs.append(f"{rid}: исходная запись изменена")
        elif not region.covers(r["lat"], r["lon"], bounds):
            errs.append(f"{rid}: новая точка вне контрольного региона")
        by_place[r["place_id"]] = by_place.get(r["place_id"], 0) + 1
        if len(errs) > 60:
            break

    rec_ids = {r["id"] for r in records}
    for rid, eid in rec_el:
        if rid not in rec_ids:
            errs.append(f"record_element_type: record_id={rid} нет в record")
        if eid not in element_ids:
            errs.append(f"record_element_type: element_type_id={eid} нет в element_type")
    for rid, aid in rec_ab:
        if rid not in rec_ids:
            errs.append(f"record_ability: record_id={rid} нет в record")
        if aid not in ability_ids:
            errs.append(f"record_ability: ability_id={aid} нет в ability")
        if len(errs) > 100:
            break
    if len({(r, e) for r, e in rec_el}) != len(rec_el):
        errs.append("дубли в record_element_type")
    if len({(r, a) for r, a in rec_ab}) != len(rec_ab):
        errs.append("дубли в record_ability")

    for pid in place_ids:
        if by_place.get(pid, 0) < 100:
            errs.append(f"place_id={pid}: записей {by_place.get(pid, 0)} < 100")

    if not allow_original_outside:
        outside = [ft["properties"]["id"] for ft in features
                   if not region.covers(ft["geometry"]["coordinates"][1],
                                        ft["geometry"]["coordinates"][0], bounds)]
        if outside:
            errs.append(f"исходных точек вне контрольного региона: {len(outside)} "
                        f"({', '.join(outside[:5])}…) — согласуйте --allow-original-outside")
    return errs


# ----------------------------------------------------------------------- main

def main():
    _safe_console()
    ap = argparse.ArgumentParser(
        description="Генерация 50 000 записей «Покемоны на территории Коми». "
                    "Тексты: GigaChat API (--text-source gigachat) или локальные шаблоны.")
    ap.add_argument("--total", type=int, default=TOTAL)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--allow-original-outside", action="store_true",
                    help="сохранить исходные точки вне контрольного региона (35 шт.)")
    ap.add_argument("--text-source", choices=["auto", "gigachat", "local"], default="auto",
                    help="auto: gigachat при наличии ключа, иначе локальные шаблоны")
    a = ap.parse_args()

    features, _ = load_source()
    region = control_region()
    bounds = load_profile()["bounds"]
    outside = [ft["properties"]["id"] for ft in features
               if not region.covers(ft["geometry"]["coordinates"][1],
                                    ft["geometry"]["coordinates"][0], bounds)]
    if outside:
        print("Исходные точки вне контрольного региона:", ", ".join(outside))
        if not a.allow_original_outside:
            raise SystemExit("Согласуйте сохранение исходных исключений; "
                             "затем используйте --allow-original-outside")

    gc = GigaChat() if a.text_source in ("auto", "gigachat") else None
    if a.text_source == "gigachat" and gc is not None:
        problem = gc.key_problem()
        if problem:
            raise SystemExit(f"GigaChat недоступен: {problem}")
        print(f"[GigaChat] модель: {gc.model_name()}", file=sys.stderr)

    records, rec_el, rec_ab, ref, st = generate(a.total, a.seed, a.text_source, gc)
    errs = validate(records, rec_el, rec_ab, ref, a.allow_original_outside)

    print(f"Тексты: {st['source']}"
          + (f", через GigaChat: {st['gc_done']}/{st['n_api']}" if st["source"] == "gigachat" else ""))
    print(f"Записей: {len(records)}, связей element_type: {len(rec_el)}, "
          f"связей ability: {len(rec_ab)}")
    print(f"Валидация: {'ОК, ошибок нет' if not errs else f'{len(errs)} ошибок'}")
    for e in errs[:20]:
        print("  ", e)

    if not a.no_write and not errs:
        FIELDS = ["id", "record_type_id", "place_id", "rarity_id", "habitat_id", "image_id",
                  "name", "name_ru", "dex_no", "description", "level", "hp", "attack",
                  "defense", "sp_atk", "sp_def", "speed", "height_m", "weight_kg",
                  "spawn_chance", "generation", "first_seen", "lat", "lon"]
        with (DATA / "records.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(records)
        with (DATA / "record_element_type.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["record_id", "element_type_id"])
            w.writerows(rec_el)
        with (DATA / "record_ability.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["record_id", "ability_id"])
            w.writerows(rec_ab)
        print("Записано: data/records.csv, data/record_element_type.csv, data/record_ability.csv")

    if errs:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
