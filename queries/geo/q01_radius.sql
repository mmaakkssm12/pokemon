-- q01_radius: Записи в радиусе заданной точки.
-- Бизнес-вопрос: что находится в 10 км от центра Сыктывкара?
-- Ожидаемая размерность: 0…50000; в измерениях результат непустой.
-- params: ('Сыктывкар', 10000)
WITH par AS (SELECT ? AS center, ? AS radius_m),
p AS (SELECT geom FROM place CROSS JOIN par WHERE name = center),
d AS (
    SELECT r.id, r.name_ru, r.level,
           ST_Distance_Sphere(r.geom, p.geom) AS dist_m
    FROM record r CROSS JOIN p
)
SELECT id, name_ru, level, ROUND(dist_m / 1000.0, 3) AS distance_km
FROM d, par
WHERE d.dist_m <= par.radius_m
ORDER BY distance_km, id;
