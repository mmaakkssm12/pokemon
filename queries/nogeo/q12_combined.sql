-- q12_combined: радиус + фильтры (среда, редкость, уровень) + сортировка
-- по расстоянию + LIMIT.
-- Бизнес-вопрос: 15 ближайших к Печоре редких лесных покемонов уровня ≥ 30
-- в радиусе 120 км?
-- Ожидаемая размерность: не более top (top=15).
-- params: ('Печора', 120000, 'forest', 'rare', 30, 15)
WITH par AS (SELECT ? AS center, ? AS radius_m),
p AS (SELECT lat AS plat, lon AS plon, radius_m
      FROM place CROSS JOIN par WHERE name = center),
box AS (
    SELECT plat, plon, radius_m,
           degrees(radius_m * 1.001 / 6371008.7714) AS dlat,
           degrees(asin(least(1.0, sin(radius_m / 6371008.7714)
                                  / cos(radians(plat))))) * 1.001 AS dlon
    FROM p
),
cand AS (
    SELECT r.id, r.name_ru, h.name AS habitat, ry.name AS rarity, r.level,
           r.lat, r.lon, b.plat, b.plon, b.radius_m
    FROM record r
    JOIN habitat h ON h.id = r.habitat_id
    JOIN rarity ry ON ry.id = r.rarity_id
    CROSS JOIN box b
    WHERE h.name = ? AND ry.name = ? AND r.level >= ?
      AND r.lat BETWEEN b.plat - b.dlat AND b.plat + b.dlat
      AND r.lon BETWEEN b.plon - b.dlon AND b.plon + b.dlon
),
d AS (
    SELECT id, name_ru, habitat, rarity, level, radius_m,
           2 * 6371008.7714 * asin(sqrt(
               power(sin(radians(lat - plat) / 2), 2) +
               cos(radians(plat)) * cos(radians(lat)) *
               power(sin(radians(lon - plon) / 2), 2))) AS dist_m
    FROM cand
)
SELECT id, name_ru, habitat, rarity, level,
       ROUND(dist_m / 1000.0, 3) AS distance_km
FROM d
WHERE dist_m <= radius_m
ORDER BY distance_km, id
LIMIT ?;
