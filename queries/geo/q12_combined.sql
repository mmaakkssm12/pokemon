-- q12_combined: радиус + фильтры (среда, редкость, уровень) + сортировка
-- по расстоянию + LIMIT.
-- Бизнес-вопрос: 15 ближайших к Печоре редких лесных покемонов уровня ≥ 30
-- в радиусе 120 км?
-- Ожидаемая размерность: не более top (top=15).
-- params: ('Печора', 120000, 'forest', 'rare', 30, 15)
WITH par AS (SELECT ? AS center, ? AS radius_m),
p AS (SELECT geom FROM place CROSS JOIN par WHERE name = center),
d AS (
    SELECT r.id, r.name_ru, h.name AS habitat, ry.name AS rarity, r.level,
           ST_Distance_Sphere(r.geom, p.geom) AS dist_m
    FROM record r
    JOIN habitat h ON h.id = r.habitat_id
    JOIN rarity ry ON ry.id = r.rarity_id
    CROSS JOIN p
    WHERE h.name = ? AND ry.name = ? AND r.level >= ?
)
SELECT id, name_ru, habitat, rarity, level,
       ROUND(dist_m / 1000.0, 3) AS distance_km
FROM d, par
WHERE d.dist_m <= par.radius_m
ORDER BY distance_km, id
LIMIT ?;
