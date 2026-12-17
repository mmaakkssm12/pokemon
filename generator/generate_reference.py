#!/usr/bin/env python3
"""Сборка справочников data/reference.csv и профиля data/raw/pokemon_profile.json.

Источник — выданный датасет data/raw/pokemon.json (GeoJSON FeatureCollection).
Отдельно задаётся канонический список из 26 населённых пунктов Республики Коми
(единый для всех датасетов курса): каждая исходная точка привязывается к
ближайшему НП, привязка сохраняется в профиле (place_by_id).
"""
import collections
import csv
import json
import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "reference.csv"
PROFILE = RAW / "pokemon_profile.json"

# 26 населённых пунктов Республики Коми (координаты центров).
PLACES = [
    ("Айкино", 62.23375, 49.99587),
    ("Благоево", 63.43537, 47.95205),
    ("Ветью", 63.30271, 51.05293),
    ("Визинга", 61.08521, 50.0793),
    ("Воркута", 67.50237, 64.03012),
    ("Вуктыл", 63.86216, 57.30283),
    ("Емва", 62.5947, 50.86218),
    ("Ижма", 65.03315, 53.91461),
    ("Инта", 66.03647, 60.12775),
    ("Койгородок", 60.00149, 51.00149),
    ("Корткерос", 61.81099, 51.56825),
    ("Кослан", 63.43982, 48.90537),
    ("Летка", 59.60216, 49.42138),
    ("Микунь", 62.34562, 50.06337),
    ("Объячево", 60.33583, 49.63622),
    ("Печора", 65.1513, 57.21906),
    ("Сосногорск", 63.60002, 53.8812),
    ("Сторожевск", 62.25271, 52.81372),
    ("Сыктывкар", 61.67042, 50.83648),
    ("Троицко-Печорск", 62.71828, 56.20149),
    ("Усинск", 65.99291, 57.5328),
    ("Усогорск", 63.45304, 48.9106),
    ("Усть-Вымь", 62.24233, 50.41684),
    ("Усть-Кулом", 61.69126, 53.69472),
    ("Усть-Цильма", 65.99893, 56.70388),
    ("Ухта", 63.56761, 53.70036),
]

RARITY_ORDER = ["common", "uncommon", "rare", "legendary", "mythical"]
HABITAT_ORDER = ["cave", "forest", "grassland", "mountain", "urban", "water"]


def hav_m(lat1, lon1, lat2, lon2):
    """Великий круг, метры (средний радиус Земли как в запросах проекта)."""
    r = 6371008.7714
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(a))


def nearest_place(lat, lon):
    best, best_d = None, None
    for i, (name, plat, plon) in enumerate(PLACES, 1):
        d = hav_m(lat, lon, plat, plon)
        if best_d is None or d < best_d:
            best, best_d = i, d
    return best, best_d


def build_canon(values):
    """Каноническое написание значения: чаще встречающийся вариант регистра."""
    variants = collections.defaultdict(collections.Counter)
    for row in values:
        for part in row:
            variants[part.strip().lower()][part.strip()] += 1
    canon = {}
    for low, cnt in variants.items():
        top = max(cnt.values())
        ties = [k for k, n in cnt.items() if n == top]
        canon[low] = max(ties, key=lambda x: (x[0].isupper(), x))
    return canon


def main():
    features = json.loads((RAW / "pokemon.json").read_text(encoding="utf-8"))["features"]

    # --- привязка исходных точек к НП ---
    place_by_id = {}
    dist_m = []
    for ft in features:
        lon, lat = ft["geometry"]["coordinates"]
        pid, d = nearest_place(lat, lon)
        place_by_id[ft["properties"]["id"]] = pid
        dist_m.append(d)

    # --- канонические справочники по исходным данным ---
    abilities_canon = build_canon(ft["properties"]["abilities"] for ft in features)
    element_types = sorted({t for ft in features for t in ft["properties"]["types"]})
    abilities = sorted(abilities_canon.values())
    habitats = sorted({ft["properties"]["habitat"] for ft in features})
    rarities = [r for r in RARITY_ORDER
                if r in {ft["properties"]["rarity"] for ft in features}]

    element_id = {n: i for i, n in enumerate(element_types, 1)}
    ability_id = {n: i for i, n in enumerate(abilities, 1)}
    habitat_id = {n: i for i, n in enumerate(habitats, 1)}
    rarity_id = {n: i for i, n in enumerate(rarities, 1)}

    rows = []

    def emit(table, idx, name="", lat="", lon="", filename="", source_url=""):
        rows.append(dict(table=table, id=idx, name=name, lat=lat, lon=lon,
                         filename=filename, source_url=source_url))

    emit("record_type", 1, "покемон")
    for i, (name, lat, lon) in enumerate(PLACES, 1):
        emit("place", i, name, f"{lat:.6f}", f"{lon:.6f}")
    for i, name in enumerate(rarities, 1):
        emit("rarity", i, name)
    for i, name in enumerate(habitats, 1):
        emit("habitat", i, name)
    for i, name in enumerate(element_types, 1):
        emit("element_type", i, name)
    for i, name in enumerate(abilities, 1):
        emit("ability", i, name)
    for i, ft in enumerate(features, 1):          # изображения: 1:1 с исходными записями
        url = ft["properties"]["image_url"]
        emit("image", i, filename=url.rsplit("/", 1)[-1], source_url=url)

    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["table", "id", "name", "lat", "lon",
                                          "filename", "source_url"])
        w.writeheader()
        w.writerows(rows)

    # --- профиль датасета для генератора ---
    def counter(getter):
        return dict(sorted(collections.Counter(getter(ft) for ft in features).items(),
                           key=lambda kv: str(kv[0])))

    lats = [ft["geometry"]["coordinates"][1] for ft in features]
    lons = [ft["geometry"]["coordinates"][0] for ft in features]
    profile = {
        "total": len(features),
        "bounds": {"lat_min": min(lats), "lat_max": max(lats),
                   "lon_min": min(lons), "lon_max": max(lons)},
        "metadata_bounds": json.loads((RAW / "pokemon.json").read_text(encoding="utf-8"))["metadata"]["bounds"],
        "place_by_id": place_by_id,
        "by_place": dict(sorted(collections.Counter(place_by_id.values()).items())),
        "place_centroid_dist_m": {"median": round(sorted(dist_m)[len(dist_m) // 2], 1),
                                  "max": round(max(dist_m), 1)},
        "by_rarity": counter(lambda ft: ft["properties"]["rarity"]),
        "by_habitat": counter(lambda ft: ft["properties"]["habitat"]),
        "by_generation": counter(lambda ft: ft["properties"]["generation"]),
        "by_level": counter(lambda ft: ft["properties"]["level"]),
        "element_type_freq": dict(sorted(collections.Counter(
            t for ft in features for t in ft["properties"]["types"]).items())),
        "ability_freq": dict(sorted(collections.Counter(
            a for ft in features for a in ft["properties"]["abilities"]).items())),
        "element_id": element_id,
        "ability_id": {abilities_canon.get(a.strip().lower(), a.strip()): i
                       for i, a in enumerate(abilities, 1)},
        "habitat_id": habitat_id,
        "rarity_id": rarity_id,
    }
    PROFILE.write_text(json.dumps(profile, ensure_ascii=False, indent=1) + "\n",
                       encoding="utf-8")
    print(f"Записано: {OUT.relative_to(ROOT)} ({len(rows)} строк справочников), "
          f"{PROFILE.relative_to(ROOT)}")
    print(f"Привязка к НП: медиана {profile['place_centroid_dist_m']['median']} м, "
          f"максимум {profile['place_centroid_dist_m']['max']} м")


if __name__ == "__main__":
    main()
