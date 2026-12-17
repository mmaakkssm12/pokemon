-- q09_municipality_join: Число записей в каждом муниципалитете.
-- Бизнес-вопрос: сколько покемонов приходится на каждый муниципальный округ
-- (пространственный join точек с полигонами границ)?
-- Ожидаемая размерность: 20 (число муниципалитетов).
-- params: ()
SELECT m.name AS municipality, COUNT(r.id) AS records
FROM municipality m
LEFT JOIN record r ON ST_Intersects(r.geom, m.geom)
GROUP BY m.name
ORDER BY records DESC, m.name;
