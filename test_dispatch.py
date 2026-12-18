import itertools
import random
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from bridge import ROOT, compile_java, run_java
from planner import assign
from reports import reports
from service import change, connect, initialize, snapshot, state


def setUpModule():
    compile_java()


def optimum(jobs, options):
    # Independent exhaustive enumeration, including the option to skip each job.
    choices = [[None] + [c for t, c, d in options if t == key and d <= remaining]
               for key, remaining in jobs]
    best = 0
    for variant in itertools.product(*choices):
        used = [crew for crew in variant if crew is not None]
        if len(set(used)) == len(used):
            best = max(best, len(used))
    return best


class Planning(unittest.TestCase):
    def test_exact_limit_and_expired(self):
        jobs = [(1, 10), (2, 9), (3, -1)]
        edges = [(1, 1, 10), (2, 2, 10), (3, 3, 1)]
        self.assertEqual(assign(jobs, edges), {1: 1})

    def test_augmenting_path(self):
        self.assertEqual(assign([(1, 10), (2, 12)], [(1, 1, 2), (1, 2, 4), (2, 1, 5)]),
                         {1: 2, 2: 1})

    def test_tie_break(self):
        self.assertEqual(assign([(2, 5), (1, 5)], [(2, 9, 3), (1, 9, 3)]), {1: 9})
        self.assertEqual(assign([(1, 5)], [(1, 9, 3), (1, 8, 3)]), {1: 8})

    def test_earlier_deadline(self):
        self.assertEqual(assign([(1, 5), (2, 4)], [(1, 9, 1), (2, 9, 4)]), {2: 9})

    def test_long_chain(self):
        n = 1200
        jobs = [(j, 10) for j in range(n)]
        edges = [(j, j, 1) for j in range(n - 1)] + [(n - 1, 0, 1)]
        edges.extend((j, j + 1, 2) for j in range(n - 1))
        expected = {j: (j + 1) % n for j in range(n)}
        self.assertEqual(assign(jobs, edges), expected)
        self.assertEqual(run_java([(jobs, edges)])[0][0], expected)

    def test_all_3_by_3_and_random(self):
        cases = []
        pairs = list(itertools.product(range(3), repeat=2))
        for mask in range(512):
            cases.append(([(t, 10) for t in range(3)],
                          [(t, c, 5) for i, (t, c) in enumerate(pairs) if mask & (1 << i)]))
        rng = random.Random(47)
        for _ in range(500):
            jobs = [(t, rng.randint(-2, 30)) for t in range(rng.randint(0, 5))]
            options = [(t, c, rng.randint(1, 30)) for t, _ in jobs for c in range(5)
                       if rng.random() < 0.6]
            rng.shuffle(options)
            cases.append((jobs, options))
        results = run_java(cases)
        for (jobs, edges), (java, _) in zip(cases, results, strict=True):
            plan = assign(jobs, edges)
            self.assertEqual(plan, java)
            self.assertEqual(len(plan), optimum(jobs, edges))
            self.assertEqual(len(plan), len(set(plan.values())))
            self.assertLessEqual(set(plan.items()),
                                 {(t, c) for t, c, d in edges if d <= dict(jobs)[t]})


class Storage(unittest.TestCase):
    def setUp(self):
        self.db = connect(':memory:')
        self.addCleanup(self.db.close)
        initialize(self.db)

    def send(self, action, **data):
        return change(self.db, dict(action=action, **data))

    def dispatch(self):
        return self.send('dispatch', plan={'102': 2, '103': 1})

    def test_shift(self):
        self.assertEqual(state(self.db)['plan'], {102: 2, 103: 1})
        self.send('reserve', id=101)
        self.assertEqual(self.dispatch()['plan'], {})
        self.send('advance', minutes=15)
        result = self.send('localize', id=102)
        self.assertEqual(result['tickets'][1]['localized'], 567)
        self.assertEqual(len(result['events']), 7)
        self.assertEqual(self.send('register', building=1, system='water',
                                   place='Узел ввода')['plan'], {104: 2})
        self.assertEqual(self.db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        self.assertEqual(self.db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_repeat_initialization(self):
        self.dispatch()
        initialize(self.db)
        self.assertEqual(len(state(self.db)['events']), 5)

    def test_no_double_booking(self):
        self.dispatch()
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("""INSERT INTO ticket VALUES
                (104,1,'power','Щит',552,1,552,NULL)""")

    def test_wrong_skill(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute('UPDATE ticket SET crew_id=2, dispatched=552 WHERE id=103')

    def test_stale_plan(self):
        self.send('advance', minutes=15)
        with self.assertRaises(ValueError):
            self.dispatch()
        self.assertEqual(len(snapshot(self.db)[0]), 3)

    def test_duplicate_reserve(self):
        self.send('reserve', id=101)
        with self.assertRaises(ValueError):
            self.send('reserve', id=101)

    def test_invalid_transitions(self):
        with self.assertRaises(ValueError):
            self.send('localize', id=101)
        with self.assertRaises(ValueError):
            self.send('reserve', id=102)
        self.dispatch()
        self.send('localize', id=103)
        with self.assertRaises(ValueError):
            self.send('localize', id=103)

    def test_invalid_input(self):
        for value in (' ', 'x' * 81, None):
            with self.assertRaises(ValueError):
                self.send('register', building=1, system='heat', place=value)
        for value in (True, -1, 0, 61):
            with self.assertRaises(ValueError):
                self.send('advance', minutes=value)

    def test_rollback_on_divergence(self):
        with patch('service.run_java', return_value=[({}, [])]):
            with self.assertRaises(RuntimeError):
                self.send('register', building=1, system='water', place='Стояк')
        self.assertEqual(len(snapshot(self.db)[0]), 3)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM event').fetchone()[0], 3)

    def test_backup_is_manual(self):
        self.assertNotIn(4, [c for _, c, _ in snapshot(self.db)[1]])
        with self.assertRaisesRegex(ValueError, 'Сначала'):
            self.send('backup', id=101, crew=4)
        self.send('reserve', id=101)
        with self.assertRaisesRegex(ValueError, 'недоступна'):
            self.send('backup', id=101, crew=3)
        after = self.send('backup', id=101, crew=4)
        self.assertEqual(after['plan'], {102: 2, 103: 1})
        self.assertEqual(after['backups'], [])
        self.assertEqual(after['tickets'][0]['name'], 'Р-01')
        with self.assertRaises(ValueError):
            self.send('backup', id=101, crew=4)

    def test_late_dispatch_preserves_deadline(self):
        self.send('reserve', id=101)
        self.send('advance', minutes=15)
        self.send('backup', id=101, crew=4)
        self.send('advance', minutes=10)
        result = self.send('localize', id=101)
        self.assertEqual(result['tickets'][0]['deadline'], 564)
        self.assertEqual(result['tickets'][0]['margin'], -13)
        self.assertEqual(result['reports'][7]['rows'][0][-2:], (15, -13))

    def test_busy_backup_and_reuse(self):
        self.send('advance', minutes=30)
        for ticket in (101, 102):
            self.send('reserve', id=ticket)
        self.send('backup', id=101, crew=4)
        with self.assertRaisesRegex(ValueError, 'недоступна'):
            self.send('backup', id=102, crew=4)
        self.send('localize', id=101)
        result = self.send('backup', id=102, crew=4)
        self.assertEqual(result['tickets'][1]['status'], 'active')

    def test_waiting_can_return_to_regular_plan(self):
        self.dispatch()
        self.send('register', building=1, system='water', place='Ввод')
        self.send('reserve', id=104)
        self.send('localize', id=102)
        with self.assertRaisesRegex(ValueError, 'ручного решения'):
            self.send('backup', id=104, crew=4)
        data = self.send('dispatch', plan={'104': 2})
        self.assertEqual(data['reports'][7]['rows'][0][2], 'Штатная')

    def test_reports_before_first_dispatch(self):
        data = reports(self.db)
        self.assertEqual(len(data), 10)
        self.assertEqual(data[0]['rows'], [(3, 3, 0, 0, 0, 0, None)])
        self.assertEqual(data[1]['rows'], [])
        self.assertTrue(all(r[1:5] == (0, 0, 0, 0) for r in data[4]['rows']))
        self.assertIn((101, 'Б-03', 'Штатная', 16, -4, 'Нет'), data[8]['rows'])

    def test_complete_shift_reports(self):
        self.send('reserve', id=101)
        self.send('backup', id=101, crew=4)
        self.dispatch()
        self.send('advance', minutes=15)
        for ticket in (102, 103, 101):
            self.send('localize', id=ticket)
        data = [report['rows'] for report in reports(self.db)]
        self.assertEqual(data[0], [(3, 0, 0, 3, 2, 1, 66.7)])
        self.assertEqual([r[-3:] for r in data[1]], [(5, 33, -3), (1, 27, 3), (4, 23, 7)])
        self.assertEqual(data[2], [])
        self.assertEqual(len(data[3]), 1)
        self.assertEqual(data[3][0][-1], 3)
        self.assertEqual(sum(r[4] for r in data[4]), 45)
        self.assertEqual(sum(r[2] for r in data[5]), 3)
        self.assertEqual(sum(r[2] for r in data[6]), 1)
        self.assertEqual(data[7][0][2:4], ('Резерв', 'Р-01'))
        self.assertEqual(data[8], [])
        self.assertEqual(len(data[9]), 10)
        self.assertEqual(data[9][3][-1], 15)

    def test_exact_deadline_in_reports(self):
        self.dispatch()
        self.send('advance', minutes=18)
        self.send('localize', id=102)
        data = reports(self.db)
        self.assertEqual(data[0]['rows'][0][-3:], (1, 0, 100.0))
        self.assertEqual(data[3]['rows'][0][-2:], ('Открыта', 6))

    def test_existing_shift_upgrade(self):
        with closing(connect(':memory:')) as db:
            db.executescript((ROOT / 'schema.sql').read_text(encoding='utf-8')
                             .split('CREATE TABLE IF NOT EXISTS standby')[0])
            db.executescript((ROOT / 'demo.sql').read_text(encoding='utf-8'))
            with db:
                db.execute('UPDATE clock SET minute=561')
                db.execute("INSERT INTO event(ticket_id, minute, action) VALUES(101,561,'reserve')")
            initialize(db)
            initialize(db)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM standby').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT requested FROM response WHERE id=101')
                             .fetchone()[0], 561)
            self.assertEqual(db.execute('SELECT minute FROM clock').fetchone()[0], 561)

    def test_two_connections_confirm_same_plan(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'shift.sqlite'
            with closing(connect(path)) as db:
                initialize(db)
            barrier = Barrier(2)

            def confirm():
                with closing(connect(path)) as db:
                    barrier.wait(timeout=10)
                    try:
                        change(db, {'action': 'dispatch', 'plan': {'102': 2, '103': 1}})
                    except ValueError as exc:
                        if 'План пуст или изменился' not in str(exc):
                            raise
                        return False
                    return True

            with ThreadPoolExecutor(max_workers=2) as pool:
                tasks = [pool.submit(confirm) for _ in range(2)]
                self.assertEqual(sum(task.result() for task in tasks), 1)
            with closing(connect(path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(DISTINCT crew_id) FROM ticket')
                                 .fetchone()[0], 2)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM event WHERE action='dispatch'")
                                 .fetchone()[0], 2)


if __name__ == '__main__':
    unittest.main()
