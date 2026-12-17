-- q10_type_radius: Число записей каждой редкости в радиусе.
-- Бизнес-вопрос: сколько покемонов каждого класса редкости находится в 150 км
-- от Воркуты?
-- Ожидаемая размерность: не более 5 (число значений rarity).
-- params: ('Воркута', 150000)
WITH par AS (SELECT ? AS center, ? AS radius_m),
p AS (SELECT geom FROM place CROSS JOIN par WHERE name = center),
d AS (
    SELECT ry.name AS rarity,
           ST_Distance_Sphere(r.geom, p.geom) AS dist_m
    FROM record r
    JOIN rarity ry ON ry.id = r.rarity_id
    CROSS JOIN p
)
SELECT rarity, COUNT(*) AS records
FROM d, par
WHERE d.dist_m <= par.radius_m
GROUP BY rarity
ORDER BY records DESC, rarity;
