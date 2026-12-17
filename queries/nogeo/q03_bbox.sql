-- q03_bbox: Записи в прямоугольнике карты (viewport у Ухты).
-- Бизнес-вопрос: какие записи попадают в прямоугольник 53.55…53.85°E,
-- 63.45…63.70°N (окрестности Ухты)?
-- Ожидаемая размерность: 0…50000; в измерениях результат непустой.
-- Отбор по составному индексу (lat, lon).
-- params: (53.55, 53.85, 63.45, 63.70)
WITH bb AS (SELECT ? AS lon_min, ? AS lon_max, ? AS lat_min, ? AS lat_max)
SELECT r.id, r.name_ru, r.level
FROM record r CROSS JOIN bb
WHERE r.lat BETWEEN bb.lat_min AND bb.lat_max
  AND r.lon BETWEEN bb.lon_min AND bb.lon_max
ORDER BY r.id;
