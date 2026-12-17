-- q11_within_place: НП в радиусе и число привязанных записей.
-- Бизнес-вопрос: какие населённые пункты находятся в 80 км от Сыктывкара
-- и сколько покемонов к ним привязано?
-- Ожидаемая размерность: не более 26.
-- params: ('Сыктывкар', 80000)
WITH par AS (SELECT ? AS center, ? AS radius_m),
c AS (SELECT geom FROM place CROSS JOIN par WHERE name = center)
SELECT p.name AS place, COUNT(r.id) AS records
FROM place p
JOIN record r ON r.place_id = p.id
CROSS JOIN c CROSS JOIN par
WHERE ST_Distance_Sphere(p.geom, c.geom) <= par.radius_m
GROUP BY p.name
ORDER BY records DESC, p.name;
