-- q05_agg_radius: Число записей и средний уровень по средам обитания в радиусе.
-- Бизнес-вопрос: сколько покемонов каждой среды обитания находится в 100 км
-- от Сыктывкара и каков их средний уровень?
-- Ожидаемая размерность: не более 6 (число значений habitat).
-- params: ('Сыктывкар', 100000)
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
    SELECT h.name AS habitat, r.level, r.lat, r.lon,
           b.plat, b.plon, b.radius_m
    FROM record r
    JOIN habitat h ON h.id = r.habitat_id
    CROSS JOIN box b
    WHERE r.lat BETWEEN b.plat - b.dlat AND b.plat + b.dlat
      AND r.lon BETWEEN b.plon - b.dlon AND b.plon + b.dlon
),
d AS (
    SELECT habitat, level, radius_m,
           2 * 6371008.7714 * asin(sqrt(
               power(sin(radians(lat - plat) / 2), 2) +
               cos(radians(plat)) * cos(radians(lat)) *
               power(sin(radians(lon - plon) / 2), 2))) AS dist_m
    FROM cand
)
SELECT habitat, COUNT(*) AS records, ROUND(AVG(level), 3) AS avg_level
FROM d
WHERE dist_m <= radius_m
GROUP BY habitat
ORDER BY records DESC, habitat;
