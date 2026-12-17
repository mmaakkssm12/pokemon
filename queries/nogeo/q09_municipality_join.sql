-- q09_municipality_join: Число записей в каждом муниципалитете.
-- Бизнес-вопрос: сколько покемонов приходится на каждый муниципальный округ?
-- Ожидаемая размерность: 20 (число муниципалитетов).
-- Аппроксимация: join по bbox полигона (r BETWEEN границ bbox) — включает
-- точки вне самого полигона; числа строк могут отличаться от geo (см. отчёт).
-- params: ()
SELECT m.name AS municipality, COUNT(r.id) AS records
FROM municipality m
LEFT JOIN record r
       ON r.lat BETWEEN m.lat_min AND m.lat_max
      AND r.lon BETWEEN m.lon_min AND m.lon_max
GROUP BY m.name
ORDER BY records DESC, m.name;
