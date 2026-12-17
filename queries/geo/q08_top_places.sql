-- q08_top_places: Топ населённых пунктов по числу привязанных записей.
-- Бизнес-вопрос: в каких НП больше всего покемонов (топ-10)?
-- Ожидаемая размерность: не более top (top=10).
-- Запрос чисто реляционный, в обоих вариантах идентичен.
-- params: (10,)
SELECT p.name AS place, COUNT(*) AS records
FROM record r
JOIN place p ON p.id = r.place_id
GROUP BY p.name
ORDER BY records DESC, p.name
LIMIT ?;
