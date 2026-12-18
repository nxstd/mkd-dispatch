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
