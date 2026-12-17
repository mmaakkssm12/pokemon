-- q07_grid: Топ ячеек сетки по числу записей (плотность по градусной сетке).
-- Бизнес-вопрос: в каких квадратах 0.5°×0.5° больше всего покемонов?
-- Ожидаемая размерность: не более top (top=20).
-- Те же выражения floor(lat/cell), floor(lon/cell), что и в geo.
-- params: (0.5, 20)
WITH par AS (SELECT ? AS cell),
g AS (
    SELECT floor(r.lat / par.cell) AS gj,
           floor(r.lon / par.cell) AS gi
    FROM record r CROSS JOIN par
)
SELECT g.gj * par.cell AS lat0, g.gi * par.cell AS lon0,
       COUNT(*) AS records
FROM g CROSS JOIN par
GROUP BY g.gj, g.gi, par.cell
ORDER BY records DESC, lat0, lon0
LIMIT ?;
