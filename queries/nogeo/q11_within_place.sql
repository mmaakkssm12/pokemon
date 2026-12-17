-- q11_within_place: НП в радиусе и число привязанных записей.
-- Бизнес-вопрос: какие населённые пункты находятся в 80 км от Сыктывкара
-- и сколько покемонов к ним привязано?
-- Ожидаемая размерность: не более 26.
-- params: ('Сыктывкар', 80000)
WITH par AS (SELECT ? AS center, ? AS radius_m),
c AS (SELECT lat AS clat, lon AS clon
      FROM place CROSS JOIN par WHERE name = center),
near_places AS (
    SELECT p.id
    FROM place p CROSS JOIN c CROSS JOIN par
    WHERE 2 * 6371008.7714 * asin(sqrt(least(1.0, greatest(0.0,
              power(sin(radians(p.lat - c.clat) / 2), 2) +
              cos(radians(c.clat)) * cos(radians(p.lat)) *
              power(sin(radians(p.lon - c.clon) / 2), 2)
          )))) <= par.radius_m
)
SELECT p.name AS place, COUNT(r.id) AS records
FROM place p
JOIN record r ON r.place_id = p.id
WHERE p.id IN (SELECT id FROM near_places)
GROUP BY p.name
ORDER BY records DESC, p.name;
