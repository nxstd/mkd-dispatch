"""Storage and dispatch rules for a simulated shift."""
import sqlite3

from bridge import ROOT, run_java
from planner import assign

SYSTEMS = {'water': 'Водоснабжение', 'heat': 'Отопление', 'power': 'Электроснабжение'}


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db


def initialize(db):
    db.executescript((ROOT / 'schema.sql').read_text(encoding='utf-8'))
    if db.execute('SELECT 1 FROM clock').fetchone() is None:
        db.executescript((ROOT / 'demo.sql').read_text(encoding='utf-8'))


def rows(db, sql):
    return [dict(row) for row in db.execute(sql)]


def now(db):
    return db.execute('SELECT minute FROM clock').fetchone()[0]


def snapshot(db):
    jobs = [tuple(row) for row in db.execute(
        'SELECT id, deadline-? FROM journal WHERE crew_id IS NULL ORDER BY id', (now(db),))]
    options = [tuple(row) for row in db.execute("""
        SELECT t.id, s.crew_id, e.minutes
        FROM ticket t JOIN skill s ON t.system=s.system
        JOIN estimate e ON e.crew_id=s.crew_id AND e.building_id=t.building_id
        WHERE t.crew_id IS NULL AND NOT EXISTS (
            SELECT 1 FROM ticket a WHERE a.crew_id=s.crew_id AND a.localized IS NULL
        ) ORDER BY t.id, s.crew_id""")]
    return jobs, options


def state(db):
    jobs, options = snapshot(db)
    plan = assign(jobs, options)
    alternative, _ = run_java([(jobs, options)])[0]
    if plan != alternative:
        raise RuntimeError('Планы Python и Java различаются. Назначение остановлено.')
    return {
        'minute': now(db), 'systems': SYSTEMS,
        'buildings': rows(db, 'SELECT * FROM building ORDER BY id'),
        'crews': rows(db, 'SELECT * FROM crew ORDER BY id'),
        'skills': rows(db, 'SELECT * FROM skill ORDER BY crew_id, system'),
        'tickets': rows(db, 'SELECT * FROM journal ORDER BY registered, id'),
        'events': rows(db, 'SELECT * FROM event ORDER BY id DESC'),
        'options': options, 'plan': plan,
    }


def log(db, ticket, action):
    db.execute('INSERT INTO event(ticket_id, minute, action) VALUES (?,?,?)',
               (ticket, now(db), action))


def positive(data, key):
    value = data.get(key)
    if type(value) is not int or not 1 <= value <= 2**31 - 1:
        raise ValueError(f'Некорректное поле {key}')
    return value


def change(db, data):
    with db:
        db.execute('BEGIN IMMEDIATE')
        action = data.get('action')
        minute = now(db)
        if action == 'register':
            place = data.get('place')
            if not isinstance(place, str) or not 1 <= len(place.strip()) <= 80:
                raise ValueError('Укажите место аварии, от 1 до 80 символов')
            building, system = positive(data, 'building'), data.get('system')
            if not isinstance(system, str) or system not in SYSTEMS:
                raise ValueError('Неизвестная инженерная система')
            if not db.execute('SELECT 1 FROM building WHERE id=?', (building,)).fetchone():
                raise ValueError('Дом не найден')
            cursor = db.execute(
                'INSERT INTO ticket(building_id,system,place,registered) VALUES(?,?,?,?)',
                (building, system, place.strip(), minute))
            log(db, cursor.lastrowid, 'register')
        elif action == 'dispatch':
            plan = state(db)['plan']
            if not plan or data.get('plan') != {str(k): v for k, v in plan.items()}:
                raise ValueError('План пуст или изменился. Обновите журнал.')
            for ticket, crew in plan.items():
                db.execute('UPDATE ticket SET crew_id=?, dispatched=? WHERE id=?',
                           (crew, minute, ticket))
                log(db, ticket, 'dispatch')
        elif action == 'reserve':
            ticket = positive(data, 'id')
            jobs, options = snapshot(db)
            if ticket not in dict(jobs) or ticket in assign(jobs, options):
                raise ValueError('Эта заявка не требует ручного решения')
            if db.execute("SELECT 1 FROM event WHERE ticket_id=? AND action='reserve'",
                          (ticket,)).fetchone():
                raise ValueError('Запрос уже отмечен')
            log(db, ticket, action)
        elif action == 'localize':
            ticket = positive(data, 'id')
            cursor = db.execute("""UPDATE ticket SET localized=?
                WHERE id=? AND crew_id IS NOT NULL AND localized IS NULL""",
                                (minute, ticket))
            if cursor.rowcount != 1:
                raise ValueError('Заявка не находится в работе')
            log(db, ticket, 'localize')
        elif action == 'advance':
            step = positive(data, 'minutes')
            if step > 60:
                raise ValueError('Шаг времени не должен превышать 60 минут')
            db.execute('UPDATE clock SET minute=minute+?', (step,))
        else:
            raise ValueError('Неизвестная операция')
        return state(db)
