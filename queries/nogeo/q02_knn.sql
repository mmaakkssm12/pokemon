-- q02_knn: ближайшие k записей к точке.
-- Бизнес-вопрос: какие 10 покемонов находятся ближе всего к точке в Сыктывкаре?
-- Ожидаемая размерность: k строк (k=10).
-- Сортировка по гаверсинусу по всей таблице (последовательное сканирование —
-- ожидаемый результат для варианта nogeo, см. отчёт).
-- params: (61.6688, 50.8364, 10)
WITH q AS (SELECT ? AS qlat, ? AS qlon),
d AS (
    SELECT r.id, r.name_ru,
           2 * 6371008.7714 * asin(sqrt(
               power(sin(radians(r.lat - q.qlat) / 2), 2) +
               cos(radians(q.qlat)) * cos(radians(r.lat)) *
               power(sin(radians(r.lon - q.qlon) / 2), 2))) AS dist_m
    FROM record r CROSS JOIN q
)
SELECT id, name_ru, ROUND(dist_m, 3) AS distance_m
FROM d
ORDER BY dist_m, id
LIMIT ?;
