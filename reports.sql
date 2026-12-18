-- report: Итоги смены
SELECT COUNT(*) AS "Всего",
       COUNT(*) FILTER (WHERE status='new') AS "В очереди",
       COUNT(*) FILTER (WHERE status='active') AS "В работе",
       COUNT(localized) AS "Завершено",
       COUNT(*) FILTER (WHERE localized IS NOT NULL AND margin>=0) AS "В срок",
       COUNT(*) FILTER (WHERE localized IS NOT NULL AND margin<0) AS "С опозданием",
       ROUND(100.0 * SUM(CASE WHEN localized IS NOT NULL AND margin>=0 THEN 1 ELSE 0 END)
             / NULLIF(COUNT(localized), 0), 1) AS "В срок, %"
FROM response;

-- report: Прогноз и факт
SELECT id AS "Заявка", name AS "Бригада", category AS "Система",
       forecast AS "Прогноз, мин", localized-dispatched AS "Факт, мин",
       localized-dispatched-forecast AS "Ошибка, мин",
       elapsed AS "От регистрации, мин", margin AS "Запас, мин"
FROM response WHERE localized IS NOT NULL ORDER BY id;

-- report: Открытые заявки
SELECT id AS "Заявка", address AS "Дом", category AS "Система",
       COALESCE(name, 'Не назначена') AS "Бригада",
       now_minute-registered AS "Прошло, мин", margin AS "До срока, мин"
FROM response WHERE localized IS NULL ORDER BY deadline, id;

-- report: Нарушения срока
SELECT id AS "Заявка", address AS "Дом", category AS "Система",
       CASE WHEN localized IS NULL THEN 'Открыта' ELSE 'Завершена' END AS "Состояние",
       -margin AS "Опоздание, мин"
FROM response WHERE margin<0 ORDER BY margin, id;

-- report: Нагрузка бригад
SELECT c.name AS "Бригада", COUNT(t.id) AS "Выезды",
       COUNT(t.localized) AS "Завершено",
       COUNT(t.id) FILTER (WHERE t.localized IS NULL) AS "В работе",
       COALESCE(SUM(COALESCE(t.localized, t.now_minute)-t.dispatched), 0) AS "Занято, мин",
       ROUND(AVG(t.localized-t.dispatched), 1) AS "Средний выезд, мин"
FROM crew c LEFT JOIN response t ON t.crew_id=c.id GROUP BY c.id ORDER BY c.id;

-- report: Статистика по домам
SELECT b.address AS "Дом", COUNT(t.id) AS "Заявки", COUNT(t.localized) AS "Завершено",
       COUNT(t.id) FILTER (WHERE t.margin<0) AS "Нарушения",
       ROUND(AVG(t.elapsed), 1) AS "Среднее от регистрации, мин"
FROM building b LEFT JOIN response t ON t.building_id=b.id
GROUP BY b.id ORDER BY COUNT(t.id) DESC, b.id;

-- report: Инженерные системы
SELECT category AS "Система", COUNT(*) AS "Заявки", COUNT(requested) AS "Запросы резерва",
       ROUND(AVG(dispatched-registered), 1) AS "До выезда, мин",
       ROUND(AVG(elapsed), 1) AS "До локализации, мин",
       MAX(elapsed) AS "Максимум, мин"
FROM response GROUP BY system ORDER BY COUNT(*) DESC, category;

-- report: Запросы резерва
SELECT id AS "Заявка", category AS "Система",
       CASE WHEN backup THEN 'Резерв' WHEN crew_id IS NOT NULL THEN 'Штатная'
            ELSE 'Ожидание' END AS "Исполнитель",
       COALESCE(name, 'Нет') AS "Бригада",
       COALESCE(dispatched, now_minute)-requested AS "Ожидание, мин",
       margin AS "Запас, мин"
FROM response WHERE requested IS NOT NULL ORDER BY requested, id;

-- report: Доступные бригады
SELECT t.id AS "Заявка", c.name AS "Бригада",
       CASE WHEN a.backup THEN 'Резерв' ELSE 'Штатная' END AS "Тип",
       a.minutes AS "Прогноз, мин", t.margin-a.minutes AS "Запас, мин",
       CASE WHEN t.margin>=a.minutes THEN 'Да' ELSE 'Нет' END AS "В срок"
FROM candidates a JOIN response t ON t.id=a.ticket_id JOIN crew c ON c.id=a.crew_id
ORDER BY t.deadline, t.id, a.backup, a.minutes, c.id;

-- report: Хронология действий
SELECT e.ticket_id AS "Заявка", e.minute AS "Минута смены",
       CASE e.action WHEN 'register' THEN 'Регистрация' WHEN 'reserve' THEN 'Запрос резерва'
                     WHEN 'dispatch' THEN 'Выезд' WHEN 'localize' THEN 'Локализация' END AS "Действие",
       e.minute - LAG(e.minute) OVER (PARTITION BY e.ticket_id ORDER BY e.id)
           AS "От прошлого действия, мин"
FROM event e ORDER BY e.ticket_id, e.id;
