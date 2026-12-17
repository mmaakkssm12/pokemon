-- q06_nearest_place_lateral: ближайший населённый пункт для каждой записи.
-- Бизнес-вопрос: к какому НП привязан каждый из 50 000 покемонов фактически
-- (по координатам) и каково расстояние до него?
-- Ожидаемая размерность: 50000.
-- params: ()
SELECT r.id, r.name_ru, p.id AS nearest_place_id, p.name AS nearest_place,
       ROUND(p.dist_m, 3) AS distance_m
FROM record r
CROSS JOIN LATERAL (
    SELECT x.id, x.name, ST_Distance_Sphere(x.geom, r.geom) AS dist_m
    FROM place x
    ORDER BY dist_m, x.id
    LIMIT 1
) p
ORDER BY r.id;
