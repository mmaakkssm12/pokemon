-- q10_type_radius: Число записей каждой редкости в радиусе.
-- Бизнес-вопрос: сколько покемонов каждого класса редкости находится в 150 км
-- от Воркуты?
-- Ожидаемая размерность: не более 5 (число значений rarity).
-- params: ('Воркута', 150000)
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
    SELECT ry.name AS rarity, r.lat, r.lon,
           b.plat, b.plon, b.radius_m
    FROM record r
    JOIN rarity ry ON ry.id = r.rarity_id
    CROSS JOIN box b
    WHERE r.lat BETWEEN b.plat - b.dlat AND b.plat + b.dlat
      AND r.lon BETWEEN b.plon - b.dlon AND b.plon + b.dlon
),
d AS (
    SELECT rarity, radius_m,
           2 * 6371008.7714 * asin(sqrt(
               power(sin(radians(lat - plat) / 2), 2) +
               cos(radians(plat)) * cos(radians(lat)) *
               power(sin(radians(lon - plon) / 2), 2))) AS dist_m
    FROM cand
)
SELECT rarity, COUNT(*) AS records
FROM d
WHERE dist_m <= radius_m
GROUP BY rarity
ORDER BY records DESC, rarity;
