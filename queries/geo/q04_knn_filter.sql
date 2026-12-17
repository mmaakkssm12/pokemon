-- q04_knn_filter: ближайшие k записей выбранного элементарного типа.
-- Бизнес-вопрос: какие 20 покемонов типа Fire (Огонь) ближе всего к точке
-- в Сыктывкаре?
-- Ожидаемая размерность: не более k (k=20).
-- params: (61.6688, 50.8364, 'Fire', 20)
WITH q AS (SELECT ? AS lat, ? AS lon),
d AS (
    SELECT r.id, r.name_ru, et.name AS element_type,
           ST_Distance_Sphere(r.geom, ST_Point(q.lon, q.lat)) AS dist_m
    FROM record r
    JOIN record_element_type ret ON ret.record_id = r.id
    JOIN element_type et ON et.id = ret.element_type_id
    CROSS JOIN q
    WHERE et.name = ?
)
SELECT id, name_ru, element_type, ROUND(dist_m, 3) AS distance_m
FROM d
ORDER BY dist_m, id
LIMIT ?;
