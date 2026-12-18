BEGIN;
INSERT INTO clock VALUES (1,552);
INSERT INTO building VALUES (1,'ул. Парковая, 14'),(2,'ул. Парковая, 16'),(3,'ул. Берёзовая, 7');
INSERT INTO crew VALUES (1,'Б-01'),(2,'Б-02'),(3,'Б-03');
INSERT INTO skill VALUES (1,'water'),(1,'power'),(2,'water'),(3,'heat');
INSERT INTO estimate VALUES
    (1,1,8),(1,2,11),(1,3,14),
    (2,1,14),(2,2,9),(2,3,12),
    (3,1,10),(3,2,12),(3,3,16);
INSERT INTO ticket(id, building_id, system, place, registered) VALUES
    (101,3,'heat','Подвал, узел ввода',534),
    (102,1,'water','Стояк ХВС, подъезд 2',540),
    (103,2,'power','Вводной щит, подъезд 1',544);
INSERT INTO event(ticket_id,minute,action)
    SELECT id, registered, 'register' FROM ticket ORDER BY registered, id;
COMMIT;
