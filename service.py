"""Storage and dispatch rules for a simulated shift."""
import sqlite3

from bridge import ROOT, run_java
from planner import assign
from reports import reports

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
    db.executescript((ROOT / 'standby.sql').read_text(encoding='utf-8'))


def rows(db, sql):
    return [dict(row) for row in db.execute(sql)]


def now(db):
    return db.execute('SELECT minute FROM clock').fetchone()[0]


def snapshot(db):
    jobs = [tuple(row) for row in db.execute(
        'SELECT id, deadline-? FROM journal WHERE crew_id IS NULL ORDER BY id', (now(db),))]
    options = [tuple(row) for row in db.execute("""
        SELECT ticket_id, crew_id, minutes FROM candidates
        WHERE backup=0 ORDER BY ticket_id, crew_id""")]
    return jobs, options


def verified_plan(db):
    jobs, options = snapshot(db)
    plan = assign(jobs, options)
    alternative, _ = run_java([(jobs, options)])[0]
    if plan != alternative:
        raise RuntimeError('Планы Python и Java различаются. Назначение остановлено.')
    return plan, options


def state(db):
    plan, options = verified_plan(db)
    return {
        'minute': now(db), 'systems': SYSTEMS,
        'buildings': rows(db, 'SELECT * FROM building ORDER BY id'),
        'crews': rows(db, '''SELECT c.*, s.crew_id IS NOT NULL AS backup
                             FROM crew c LEFT JOIN standby s ON s.crew_id=c.id
                             ORDER BY c.id'''),
        'skills': rows(db, 'SELECT * FROM skill ORDER BY crew_id, system'),
        'tickets': rows(db, 'SELECT * FROM response ORDER BY registered, id'),
        'backups': rows(db, '''SELECT ticket_id, crew_id, minutes, name
                              FROM candidates JOIN crew ON crew.id=crew_id
                              WHERE backup=1 ORDER BY minutes, crew_id'''),
        'events': rows(db, 'SELECT * FROM event ORDER BY id DESC'),
        'options': options, 'plan': plan, 'reports': reports(db),
    }


def log(db, ticket, action):
    db.execute('INSERT INTO event(ticket_id, minute, action) VALUES (?,?,?)',
               (ticket, now(db), action))


def dispatch(db, ticket, crew):
    cursor = db.execute('UPDATE ticket SET crew_id=?, dispatched=? WHERE id=? AND crew_id IS NULL',
                        (crew, now(db), ticket))
    if cursor.rowcount != 1:
        raise ValueError('Заявка уже назначена или не найдена')
    log(db, ticket, 'dispatch')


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
            plan, _ = verified_plan(db)
            if not plan or data.get('plan') != {str(k): v for k, v in plan.items()}:
                raise ValueError('План пуст или изменился. Обновите журнал.')
            for ticket, crew in plan.items():
                dispatch(db, ticket, crew)
        elif action in ('reserve', 'backup'):
            ticket = positive(data, 'id')
            plan, _ = verified_plan(db)
            job = db.execute("SELECT requested FROM response WHERE id=? AND status='new'",
                             (ticket,)).fetchone()
            if not job or ticket in plan:
                raise ValueError('Эта заявка не требует ручного решения')
            if action == 'reserve':
                if job['requested'] is not None:
                    raise ValueError('Запрос уже отмечен')
                log(db, ticket, action)
            else:
                crew = positive(data, 'crew')
                if job['requested'] is None:
                    raise ValueError('Сначала запросите резерв')
                if not db.execute('''SELECT 1 FROM candidates WHERE ticket_id=?
                                     AND crew_id=? AND backup=1''', (ticket, crew)).fetchone():
                    raise ValueError('Бригада резерва недоступна')
                dispatch(db, ticket, crew)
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
