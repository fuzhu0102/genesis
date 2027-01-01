"""Storage uses hand-written inert records. Wiring is read as text, never imported."""
import ast
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from dataclasses import replace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from frame import Body, Choice, Mind, Person, Scene, Trace
from effects import Effect


def fixture(tick=0):
    def record(at, focus=''):
        if tick == 0:
            return Mind(focus)
        return Mind(focus, past=(Trace(0, at, 'wait', 'still'),), curiosity=1, interest=1)
    return Scene(tick, ('....',), (
        Person(Body('Y', (0, 0), 1, 1), record((0, 0), '休息')),
        Person(Body('X', (3, 0), 0, 0), record((3, 0))),
        Person(Body('Z', (2, 0), 0, 0, health=0), Mind())))


class Boundary(unittest.TestCase):
    def setUp(self):
        self.assertTrue((HERE / 'boundary.py').exists(), 'missing boundary')

    def test_schedule_and_observer(self):
        from boundary import roster, summary
        self.assertEqual(roster(fixture()), ('X', 'Y'))
        self.assertEqual(summary(fixture()), {'tick': 0, 'living': 2, 'fallen': 1, 'fruit': 0})

    def test_stop_is_latched(self):
        from boundary import Stop
        stop = Stop()
        self.assertFalse(stop.requested())
        stop.request()
        self.assertTrue(stop.requested())
        self.assertFalse(hasattr(stop, 'resume'))

    def test_one_history(self):
        from boundary import Journal
        orders = {k: Choice('wait') for k in 'XY'}
        results = {p.body.key: Effect(p.body, 'still', 0, Choice('wait')) for p in fixture(1).people if p.body.health}
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            path = Path(folder) / 'synthetic.db'
            with Journal(path, fixture()) as book:
                with self.assertRaises(FileExistsError):
                    Journal(path, fixture())
                with self.assertRaises(ValueError):
                    book.append(fixture(), fixture(1), {}, results)
                with self.assertRaises(ValueError):
                    book.append(fixture(), fixture(1), orders, dict(results, Y=results['X']))
                with self.assertRaises(ValueError):
                    book.append(fixture(), replace(fixture(1), people=fixture().people[:-1]), orders, results)
                with self.assertRaises(ValueError):
                    book.append(fixture(), fixture(2), orders, results)
                with self.assertRaises(ValueError):
                    book.append(replace(fixture(), rows=('...*',)), replace(fixture(1), rows=('...*',)), orders, results)
                book.append(fixture(), fixture(1), orders, results)
                with self.assertRaises(ValueError):
                    book.append(fixture(), fixture(1), orders, results)
            db = sqlite3.connect(path)
            try:
                rows = db.execute('SELECT tick, snapshot, events FROM history ORDER BY tick').fetchall()
                self.assertEqual([r[0] for r in rows], [0, 1])
                self.assertEqual(len(json.loads(rows[1][1])['people']), 3)
                self.assertEqual(json.loads(rows[1][2])['orders']['Y']['verb'], 'wait')
            finally:
                db.close()

    def test_unjustified_delta(self):
        from boundary import Journal
        s = fixture(1)
        for bad in (replace(s, rows=('.T..',)),
                    replace(s, people=(replace(s.people[0], mind=Mind('other')), *s.people[1:]))):
            with self.subTest(rows=bad.rows), tempfile.TemporaryDirectory(dir=HERE) as folder:
                with Journal(Path(folder) / 'synthetic.db', fixture()) as book:
                    with self.assertRaises(ValueError):
                        book.append(fixture(), bad, {k: Choice('wait') for k in 'XY'},
                                    {p.body.key: Effect(p.body, 'still', 0, Choice('wait')) for p in s.people[:2]})

    def test_double_receipt(self):
        from boundary import Journal
        before = Scene(0, ('..',), tuple(Person(Body(k, (i, 0), 0, 0), Mind())
                                        for i, k in enumerate('AB')))
        orders = {'A': Choice('take', peer='B'), 'B': Choice('take', peer='A')}
        effects = {p.body.key: Effect(replace(p.body, bag=('fruit',), tired=1),
                                      'received', 0, orders[p.body.key]) for p in before.people}
        after = Scene(1, ('..',), tuple(Person(e.body, Mind(curiosity=1,
                      past=(Trace(0, e.body.at, 'take', 'received', e.order.peer),),
                      affinity=((e.order.peer, 2),))) for e in effects.values()))
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            with Journal(Path(folder) / 'synthetic.db', before) as book:
                with self.assertRaisesRegex(ValueError, 'inconsistent history'):
                    book.append(before, after, orders, effects)

    def test_inert_archive_preserves_dead(self):
        from boundary import Journal
        s = fixture()
        revived = replace(s.people[-1], body=Body('Z', (2, 0), 0, 0))
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            with Journal(Path(folder) / 'synthetic.db', s) as book:
                with self.assertRaises(ValueError):
                    book.append(s, Scene(1, s.rows, (*s.people[:2], revived)),
                                {k: Choice('wait') for k in 'XY'},
                                {p.body.key: Effect(p.body, 'still', 0, Choice('wait')) for p in s.people[:2]})


class StaticIntegration(unittest.TestCase):
    def test_guard_and_data_flow(self):
        path = HERE / 'wiring.py'
        self.assertTrue(path.is_file(), 'missing static wiring')
        tree = ast.parse(path.read_text(encoding='utf-8'))
        self.assertTrue(all(isinstance(n, (ast.ImportFrom, ast.FunctionDef)) for n in tree.body))
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        self.assertEqual([n.name for n in functions], ['trial'])
        fn = functions[0]
        self.assertFalse(fn.decorator_list or fn.args.defaults or fn.args.kw_defaults)
        self.assertIsInstance(fn.body[0], ast.Raise)
        self.assertIsInstance(fn.body[0].exc, ast.Call)
        self.assertEqual(fn.body[0].exc.func.id, 'PermissionError')
        calls = [ast.unparse(n) for n in sorted(ast.walk(fn), key=lambda n: getattr(n, 'lineno', 0))
                 if isinstance(n, ast.Call)]
        self.assertEqual(calls, ["PermissionError('Frame 01 locked')", 'type(limit)',
            "ValueError('invalid budget')", 'Journal(TRIAL_PATH, initial)', 'range(limit)',
            'stop.requested()', 'roster(current)', 'sense(current, key)',
            'choose(p.body, p.mind, view)', 'settle(current, orders)',
            'people.append(p)', 'revise(current.tick, p, orders[key], effect)',
            'people.append(Person(effect.body, memory))', 'Person(effect.body, memory)',
            'Scene(current.tick + 1, changes.rows, tuple(people))', 'tuple(people)',
            'book.append(current, following, orders, changes.effects)', 'summary(current)'])
        code = ast.unparse(fn)
        for edge in ('current = initial', 'for key in roster(current):', 'p = owners[key]',
                     'view = sense(', 'orders[key] = choose(', 'changes = settle(',
                     'effect = changes.effects[key]', 'memory = revise(',
                     'people.append(Person(effect.body, memory))', 'following = Scene(',
                     'current = following'):
            self.assertIn(edge, code)
        self.assertLess(code.index('book.append('), code.index('current = following'))

    def test_no_other_callers(self):
        for path in HERE.glob('*.py'):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    self.assertNotEqual(ast.unparse(node.func).split('.')[-1], 'trial')
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    self.assertNotIn('wiring', ast.unparse(node))
                    self.assertFalse(any(a.asname and a.name in ('sense', 'choose', 'settle', 'revise')
                                         for a in node.names))
                if isinstance(node, ast.FunctionDef) and path.name != 'wiring.py':
                    parts = {ast.unparse(c.func).split('.')[-1] for c in ast.walk(node)
                             if isinstance(c, ast.Call)} & {'sense', 'choose', 'settle', 'revise'}
                    self.assertLessEqual(len(parts), 1, node.name)


if __name__ == '__main__':
    unittest.main()
