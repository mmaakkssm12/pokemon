-- q05_agg_radius: Число записей и средний уровень по средам обитания в радиусе.
-- Бизнес-вопрос: сколько покемонов каждой среды обитания находится в 100 км
-- от Сыктывкара и каков их средний уровень?
-- Ожидаемая размерность: не более 6 (число значений habitat).
-- params: ('Сыктывкар', 100000)
WITH par AS (SELECT ? AS center, ? AS radius_m),
p AS (SELECT geom FROM place CROSS JOIN par WHERE name = center),
d AS (
    SELECT h.name AS habitat, r.level,
           ST_Distance_Sphere(r.geom, p.geom) AS dist_m
    FROM record r
    JOIN habitat h ON h.id = r.habitat_id
    CROSS JOIN p
)
SELECT habitat, COUNT(*) AS records, ROUND(AVG(level), 3) AS avg_level
FROM d, par
WHERE d.dist_m <= par.radius_m
GROUP BY habitat
ORDER BY records DESC, habitat;
