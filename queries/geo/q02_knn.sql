-- q02_knn: ближайшие k записей к точке.
-- Бизнес-вопрос: какие 10 покемонов находятся ближе всего к точке в Сыктывкаре?
-- Ожидаемая размерность: k строк (k=10).
-- params: (61.6688, 50.8364, 10)
WITH q AS (SELECT ? AS lat, ? AS lon),
d AS (
    SELECT r.id, r.name_ru,
           ST_Distance_Sphere(r.geom, ST_Point(q.lon, q.lat)) AS dist_m
    FROM record r CROSS JOIN q
)
SELECT id, name_ru, ROUND(dist_m, 3) AS distance_m
FROM d
ORDER BY dist_m, id
LIMIT ?;
