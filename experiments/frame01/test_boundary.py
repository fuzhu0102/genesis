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
from boundary import Journal as Ledger


class Journal(Ledger):
    """Only these historical fixtures describe the old impression rules."""
    rules = 'frame01-v1'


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

    def test_pause_keeps_the_same_waiter_and_stop_releases_it(self):
        from boundary import Stop
        from threading import Event, Thread
        self.assertTrue(hasattr(Stop, 'paused_at'), 'pause request is not an acknowledgement')
        for end in (False, True):
            gate, entered, left = Stop(), Event(), Event()
            answers = []
            gate.pause()
            self.assertIsNone(gate.paused_at(0))
            def waiter():
                entered.set()
                answers.append(gate.checkpoint(7))
                left.set()
            thread = Thread(target=waiter, daemon=True)
            thread.start()
            self.assertTrue(entered.wait(2))
            self.assertEqual(gate.paused_at(2), 7)
            self.assertFalse(left.wait(0.03))
            gate.request() if end else gate.release()
            thread.join(2)
            self.assertEqual(answers, [not end])
            self.assertIsNone(gate.paused_at(0))
            gate.release()
            self.assertEqual(gate.checkpoint(), not end)

    def test_inactive_person_cannot_be_rewritten_with_equal_numbers(self):
        # No activity or state transition is computed. A fresh, identical
        # inert observation is allowed; changing a recorded type is not.
        before = Person(Body('N', (0, 0), 0, 0, health=0), Mind())
        start = Scene(0, ('.',), (before,))
        after = Scene(1, ('.',), (replace(before),))
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            with Ledger(Path(folder) / 'inactive.db', start) as book:
                for changed in (replace(before, body=replace(before.body, health=False)),
                                replace(before, mind=replace(before.mind, interest=0.0))):
                    with self.subTest(body=changed.body), self.assertRaises(ValueError):
                        book.append(start, replace(after, people=(changed,)), {}, {})
                book.append(start, after, {}, {})

    def test_one_history(self):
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

    def test_storage_failure_does_not_publish_a_partial_frame(self):
        orders = {k: Choice('wait') for k in 'XY'}
        results = {p.body.key: Effect(p.body, 'still', 0, orders[p.body.key])
                   for p in fixture(1).people if p.body.health}
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            path = Path(folder) / 'synthetic.db'
            with Journal(path, fixture()) as book:
                db = sqlite3.connect(path)
                try:
                    original = db.execute('SELECT * FROM history').fetchall()
                    db.execute("CREATE TRIGGER fail AFTER INSERT ON history BEGIN "
                               "SELECT RAISE(FAIL, 'synthetic fault'); END")
                    with self.assertRaisesRegex(sqlite3.IntegrityError, 'synthetic fault'):
                        book.append(fixture(), fixture(1), orders, results)
                    self.assertFalse(book._db.in_transaction)
                    self.assertEqual(db.execute('SELECT * FROM history').fetchall(), original)
                finally:
                    db.close()

    def test_unjustified_delta(self):
        s = fixture(1)
        for bad in (replace(s, rows=('.T..',)),
                    replace(s, people=(replace(s.people[0], mind=Mind('other')), *s.people[1:]))):
            with self.subTest(rows=bad.rows), tempfile.TemporaryDirectory(dir=HERE) as folder:
                with Journal(Path(folder) / 'synthetic.db', fixture()) as book:
                    with self.assertRaises(ValueError):
                        book.append(fixture(), bad, {k: Choice('wait') for k in 'XY'},
                                    {p.body.key: Effect(p.body, 'still', 0, Choice('wait')) for p in s.people[:2]})

    def test_blocked_attempt_still_needs_a_reachable_cell(self):
        before = Scene(0, ('.*.*',), (Person(Body('Q', (0, 0), 0, 0), Mind()),))
        b = Body('Q', (0, 0), 0, 1)
        for target in ((999, 0), (-1, 0), (0, 1), (3, 0), (0.5, 0), (True, 0)):
            order = Choice('pick', target)
            mind = Mind(past=(Trace(0, b.at, 'pick', 'blocked'),), curiosity=1,
                        interest=1, places=((target, -2),))
            after = Scene(1, before.rows, (Person(b, mind),))
            with self.subTest(target=target), tempfile.TemporaryDirectory(dir=HERE) as folder:
                path = Path(folder) / 'synthetic.db'
                with Journal(path, before) as book:
                    with self.assertRaisesRegex(ValueError, 'inconsistent history'):
                        book.append(before, after, {'Q': order}, {'Q': Effect(b, 'blocked', 0, order)})
                db = sqlite3.connect(path)
                try:
                    self.assertEqual(db.execute('SELECT tick FROM history').fetchall(), [(0,)])
                finally:
                    db.close()

    def test_blockage_requires_an_obstacle_or_a_successful_earlier_claim(self):
        from invariants import check_delta
        # Inert physical receipts only, never generated by settlement.
        target = (1, 0)
        def inspect(tick, keys, winner, tile='.'):
            people = {'A': 0, 'B': 2}
            before, after, orders, effects = {}, {}, {}, {}
            for k in keys:
                old = Body(k, (people[k], 0), 0, 0)
                before[k] = Person(old, Mind())
                won = k == winner
                out = 'moved' if won else 'blocked'
                body = replace(old, at=target if won else old.at, tired=1)
                orders[k] = Choice('move', target)
                effects[k] = Effect(body, out, tick, orders[k])
                mind = Mind(past=(Trace(tick, body.at, 'move', out),), curiosity=0 if won else 1,
                            interest=1, places=((target, 0 if won else -2),))
                after[k] = Person(body, mind)
            rows = ('.' + tile + '.',)
            check_delta(Scene(tick, rows, tuple(before.values())), Scene(tick+1, rows, tuple(after.values())),
                        before, after, orders, effects, 'frame01-v1')
        inspect(0, 'A', None, '#')
        inspect(0, 'BA', 'A')
        inspect(1, 'AB', 'B')
        for t, keys, win in ((0, 'A', None), (0, 'AB', None), (0, 'AB', 'B'), (1, 'BA', 'A')):
            with self.subTest(t=t, keys=keys, win=win), self.assertRaises(ValueError):
                inspect(t, keys, win)

    def test_real_contention_keeps_both_impressions(self):
        before = Scene(0, ('.*.',), tuple(Person(Body(k, (x, 0), 0, 0), Mind())
                                          for k, x in (('A', 0), ('B', 2))))
        orders = {k: Choice('pick', (1, 0)) for k in 'AB'}
        people, receipts = [], {}
        for k, x, bag, result, gain in [('A', 0, ('fruit',), 'picked', 2),
                                        ('B', 2, (), 'blocked', -2)]:
            b = Body(k, (x, 0), 0, 1, bag)
            m = Mind(past=(Trace(0, b.at, 'pick', result),), curiosity=1,
                     interest=1, places=(((1, 0), gain),))
            people.append(Person(b, m))
            receipts[k] = Effect(b, result, 0, orders[k])
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            with Journal(Path(folder) / 'synthetic.db', before) as book:
                book.append(before, Scene(1, ('.+.',), tuple(people)), orders, receipts)

    def test_double_receipt(self):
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
        s = fixture()
        revived = replace(s.people[-1], body=Body('Z', (2, 0), 0, 0))
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            with Journal(Path(folder) / 'synthetic.db', s) as book:
                with self.assertRaises(ValueError):
                    book.append(s, Scene(1, s.rows, (*s.people[:2], revived)),
                                {k: Choice('wait') for k in 'XY'},
                                {p.body.key: Effect(p.body, 'still', 0, Choice('wait')) for p in s.people[:2]})


class StaticIntegration(unittest.TestCase):
    def test_retired_entry_has_no_hidden_behavior_even_beyond_the_lock(self):
        # Removing a guard must never reactivate the legacy controller.
        expected = ast.parse("def trial(initial, limit, stop):\n    raise PermissionError('Frame 01 retired')")
        actual = ast.parse((HERE / 'wiring.py').read_text(encoding='utf-8'))
        self.assertEqual(ast.dump(expected), ast.dump(actual))

    def test_guard_and_data_flow(self):
        # A non-importable negative control. These old edges are not admission evidence.
        path = HERE / 'controller.py.txt'
        self.assertTrue(path.is_file(), 'missing archived counterexample')
        tree = ast.parse(path.read_text(encoding='utf-8'))
        self.assertTrue(all(isinstance(n, (ast.ImportFrom, ast.FunctionDef)) for n in tree.body))
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        self.assertEqual([n.name for n in functions], ['trial'])
        fn = functions[0]
        self.assertFalse(fn.decorator_list or fn.args.defaults or fn.args.kw_defaults)
        self.assertIsInstance(fn.body[0], ast.Raise)
        self.assertIsInstance(fn.body[0].exc, ast.Call)
        self.assertEqual(fn.body[0].exc.func.id, 'PermissionError')
        calls = [ast.unparse(n.func) for n in sorted(ast.walk(fn), key=lambda n: getattr(n, 'lineno', 0))
                 if isinstance(n, ast.Call)]
        self.assertEqual(calls, ['PermissionError', 'type', 'ValueError', 'Journal', 'range',
            'stop.checkpoint', 'roster', 'prior_for', 'sense', 'incline', 'prepare', 'consider', 'next', 'retrieve', 'deliberate',
            'solution.weigh', 'retain', 'idea.amend', 'dispatch', 'Resistance', 'anticipate', 'Record', 'settle', 'people.append',
            'remember', 'confirm', 'Trace', 'replace', 'Thread', 'people.append', 'Person',
            'Scene', 'tuple', 'book.append', 'summary'])
        code = ast.unparse(fn)
        for edge in ('current = initial', 'for key in roster(current):', 'p = owners[key]',
                     'stop.checkpoint(current.tick)', 'view = sense(current, key)', 'old = prior_for(p, current.tick)',
                     'focus = old.record.thought.pending if old.record else None',
                     'urge = incline(old.archive, p.body, p.mind, view, focus)',
                     'draft = prepare(key, current.tick, p.body.at, old.record.permission if old.record else None, old.archive.episodes[-1] if old.record else None, urge.routine)',
                     'puzzles = old.record.review.puzzles if old.record else ()',
                     'review = consider(p.body, p.mind, view, urge, old.tasks, draft.aim, old.resistance, old.archive, puzzles)',
                     'work = next((t for t in old.tasks if t.goal == considered), None)',
                     'considered = review.goal', 'tasks = retain(old.tasks, considered, idea.pending)',
                     'cues = retrieve(considered, urge.lessons[::-1], review.probe)',
                     'solution = deliberate(p.body, p.mind, view, considered, work, cues, review.exchange, review.probe)',
                     'idea = solution.weigh(p.body, view, old.archive, draft, review)',
                     'intervene = idea.decision or idea.veto or idea.rejected or review.objections',
                     'permit = idea.amend(draft, review) if intervene else draft',
                     'record = Record(view, urge, considered, cues, idea, permit, motion, expected, review, draft)',
                     "continuing = permit.source == 'ongoing' and permit.grant == old.skill.remaining",
                     'motion = dispatch(p.body, p.mind, view, old.skill, None if continuing else permit.grant, permit.stop, urge.flinch)',
                     'orders[key] = motion.order', 'changes = settle(current, orders)',
                     'old, record, tasks, resistance = prepared[key]', 'effect = changes.effects[key]',
                     'target = record.permission.interrupted',
                     'correction = (target[0] - p.body.at[0], target[1] - p.body.at[1]) if target else None',
                     "archive = remember(old.archive, p.body, record.view, orders[key], effect, record.expected, record.permission.aim if record.motion.reason == 'approved' else '', resistance.attempted if resistance else None, resistance.reason if resistance else '', correction)",
                     'confirm(record.motion.skill, effect)', 'thread = Thread(archive, skill, record, tasks, resistance)',
                     'Trace(current.tick, effect.body.at, orders[key].verb, effect.outcome, orders[key].peer, record.expected)',
                     'people.append(Person(effect.body, memory, thread))', 'following = Scene(',
                     'book.append(current, following, orders, changes.effects)',
                     'current = following'):
            self.assertIn(edge, code)
        self.assertLess(code.index('book.append('), code.index('current = following'))

    def test_no_other_callers(self):
        stages = {'sense', 'choose', 'settle', 'revise', 'incline', 'remember', 'dispatch',
                  'prepare', 'amend', 'weigh', 'deliberate', 'anticipate', 'retrieve', 'confirm', 'consider', 'retain'}
        for path in HERE.glob('*.py'):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    self.assertNotEqual(ast.unparse(node.func).split('.')[-1], 'trial')
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    self.assertNotIn('wiring', ast.unparse(node))
                    self.assertFalse(any(a.asname and a.name in stages
                                         for a in node.names))
                if isinstance(node, ast.FunctionDef) and path.name != 'wiring.py':
                    parts = {ast.unparse(c.func).split('.')[-1] for c in ast.walk(node)
                             if isinstance(c, ast.Call)} & stages
                    self.assertLessEqual(len(parts), 1, node.name)


if __name__ == '__main__':
    unittest.main()
