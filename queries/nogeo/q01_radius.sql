-- q01_radius: Записи в радиусе заданной точки.
-- Бизнес-вопрос: что находится в 10 км от центра Сыктывкара?
-- Ожидаемая размерность: 0…50000; в измерениях результат непустой.
-- bbox-предотбор по индексу (lat, lon) + формула гаверсинуса.
-- params: ('Сыктывкар', 10000)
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
    SELECT r.id, r.name_ru, r.level, r.lat, r.lon,
           b.plat, b.plon, b.radius_m
    FROM record r CROSS JOIN box b
    WHERE r.lat BETWEEN b.plat - b.dlat AND b.plat + b.dlat
      AND r.lon BETWEEN b.plon - b.dlon AND b.plon + b.dlon
),
d AS (
    SELECT id, name_ru, level, radius_m,
           2 * 6371008.7714 * asin(sqrt(
               power(sin(radians(lat - plat) / 2), 2) +
               cos(radians(plat)) * cos(radians(lat)) *
               power(sin(radians(lon - plon) / 2), 2))) AS dist_m
    FROM cand
)
SELECT id, name_ru, level, ROUND(dist_m / 1000.0, 3) AS distance_km
FROM d
WHERE dist_m <= radius_m
ORDER BY distance_km, id;
