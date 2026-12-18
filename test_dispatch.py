import itertools
import random
import sqlite3
import unittest
from unittest.mock import patch

from bridge import compile_java, run_java
from planner import assign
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


if __name__ == '__main__':
    unittest.main()
