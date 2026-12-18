PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS building (
    id INTEGER PRIMARY KEY,
    address TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS crew (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS skill (
    crew_id INTEGER NOT NULL REFERENCES crew,
    system TEXT NOT NULL CHECK(system IN ('water','power','heat')),
    PRIMARY KEY (crew_id, system)
);
CREATE TABLE IF NOT EXISTS estimate (
    crew_id INTEGER NOT NULL REFERENCES crew,
    building_id INTEGER NOT NULL REFERENCES building,
    minutes INTEGER NOT NULL CHECK(minutes BETWEEN 1 AND 120),
    PRIMARY KEY (crew_id, building_id)
);
CREATE TABLE IF NOT EXISTS ticket (
    id INTEGER PRIMARY KEY,
    building_id INTEGER NOT NULL REFERENCES building,
    system TEXT NOT NULL CHECK(system IN ('water','power','heat')),
    place TEXT NOT NULL CHECK(length(trim(place)) BETWEEN 1 AND 80),
    registered INTEGER NOT NULL CHECK(registered >= 0),
    crew_id INTEGER REFERENCES crew,
    dispatched INTEGER,
    localized INTEGER,
    FOREIGN KEY (crew_id, system) REFERENCES skill(crew_id, system),
    CHECK((crew_id IS NULL) = (dispatched IS NULL)),
    CHECK(dispatched IS NULL OR dispatched >= registered),
    CHECK(localized IS NULL OR (dispatched IS NOT NULL AND localized >= dispatched))
);
CREATE UNIQUE INDEX IF NOT EXISTS active_crew ON ticket(crew_id)
    WHERE localized IS NULL AND crew_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS pending ON ticket(registered, id) WHERE crew_id IS NULL;

CREATE TABLE IF NOT EXISTS event (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES ticket,
    minute INTEGER NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('register','dispatch','reserve','localize')),
    UNIQUE(ticket_id, action)
);
CREATE TABLE IF NOT EXISTS clock (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    minute INTEGER NOT NULL CHECK(minute >= 0)
);

CREATE VIEW IF NOT EXISTS journal AS
SELECT t.*, b.address, c.name, t.registered + 30 AS deadline,
       CASE WHEN t.localized IS NOT NULL THEN 'done'
            WHEN t.crew_id IS NOT NULL THEN 'active'
            ELSE 'new' END AS status
FROM ticket t JOIN building b ON b.id = t.building_id
LEFT JOIN crew c ON c.id = t.crew_id;

CREATE TABLE IF NOT EXISTS standby (
    crew_id INTEGER PRIMARY KEY REFERENCES crew
);

CREATE VIEW IF NOT EXISTS candidates AS
SELECT t.id AS ticket_id, s.crew_id, e.minutes, r.crew_id IS NOT NULL AS backup
FROM ticket t JOIN skill s ON t.system=s.system
JOIN estimate e ON e.crew_id=s.crew_id AND e.building_id=t.building_id
LEFT JOIN standby r ON r.crew_id=s.crew_id
WHERE t.crew_id IS NULL AND NOT EXISTS (
    SELECT 1 FROM ticket a WHERE a.crew_id=s.crew_id AND a.localized IS NULL
);

CREATE VIEW IF NOT EXISTS response AS
SELECT j.*, c.minute AS now_minute, e.minutes AS forecast,
       j.localized - j.registered AS elapsed,
       j.deadline - COALESCE(j.localized, c.minute) AS margin,
       r.minute AS requested, b.crew_id IS NOT NULL AS backup,
       CASE j.system WHEN 'heat' THEN 'Отопление'
                     WHEN 'power' THEN 'Электроснабжение'
                     WHEN 'water' THEN 'Водоснабжение' END AS category
FROM journal j CROSS JOIN clock c
LEFT JOIN estimate e ON e.building_id=j.building_id AND e.crew_id=j.crew_id
LEFT JOIN event r ON r.ticket_id=j.id AND r.action='reserve'
LEFT JOIN standby b ON b.crew_id=j.crew_id;
