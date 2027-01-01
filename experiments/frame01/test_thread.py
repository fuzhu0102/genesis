"""Hand-written boundary evidence only. No call to any life activity."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from frame import Body, Choice, Mind, Person, Scene, Trace, View
from control import Authority
from motor import Skill, Motion
from experience import Archive, Episode, Impulse
from planning import Work, Thought
from effects import Effect


class ThreadTests(unittest.TestCase):
    def test_whole_frame_carries_unfinished_work_even_if_nobody_moved(self):
        import json, sqlite3, tempfile
        from boundary import Journal
        from continuity import Record, Thread
        from agenda import Question
        self.assertIn('tasks', Thread.__dataclass_fields__)
        b = Body('A', (0, 0), 5, 0)
        far = Body('C', (5, 0), 0, 0)
        rows = ('.T*...',)
        start = Scene(0, rows, (Person(b, Mind()), Person(far, Mind())))
        order = Choice('wait')
        orders = {k: order for k in 'AC'}
        receipts = {v.key: Effect(v, 'still', 0, order) for v in (b, far)}
        def handwritten(body, visible, goal, work):
            k = body.key
            view = View(0, body.at, visible, ())
            urge = Impulse(k, 0, goal, order, (), (), '驻足', '平静')
            thought = Thought(k, 0, work, (), (), '待定')
            consent = Authority(k, 0, 'impulse', (order,), False, 'available now')
            motion = Motion(k, 0, order, Skill(k, (order,), order, 0, 0), 'approved')
            log = Record(view, urge, goal, (), thought, consent, motion, 'still', Question(goal, (), 'review'))
            archive = Archive(k, (Episode(0, 'wait', body.at, '.', 'still', 0, 'still',
                                          context=(False, False, k == 'A', False), goal=goal),))
            return Person(body, Mind(past=(Trace(0, body.at, 'wait', 'still', expected='still'),)),
                          Thread(archive, Skill(k, last_tick=0), log, (work,) if work else ()))
        tiles = (((0, 0), '.'), ((1, 0), 'T'), ((2, 0), '*'))
        w = Work('A', 0, 'food', b.at, ((Choice('cut', (1, 0), reason='cut'),),), ((),), tiles)
        a = handwritten(b, tiles, 'food', w)
        c = handwritten(far, tuple(((x, 0), '.') for x in (3, 4, 5)), 'explore', None)
        with tempfile.TemporaryDirectory(dir=HERE) as d:
            path = Path(d) / 'inert.db'
            with Journal(path, start) as j:
                r = a.thread.record
                for bad in (None, c.thread, replace(a.thread, tasks=()),
                            replace(a.thread, tasks=(replace(w, owner='C'),)),
                            replace(a.thread, record=replace(r, permission=replace(
                        r.permission, grant=(Choice('eat'),)))), replace(a.thread, record=replace(
                            r, thought=replace(r.thought, work=replace(w, owner='C')))),
                            replace(a.thread, archive=Archive('A'))):
                    with self.assertRaises(ValueError):
                        j.append(start, Scene(1, rows, (replace(a, thread=bad), c)), orders, receipts)
                j.append(start, Scene(1, rows, (a, c)), orders, receipts)
            db = sqlite3.connect(path)
            try:
                saved, = db.execute('SELECT snapshot FROM history WHERE tick=1').fetchone()
                people = json.loads(saved)['people']
                self.assertEqual(people[0]['thread']['record']['thought']['work']['goal'], 'food')
                self.assertEqual(people[1]['thread']['archive']['owner'], 'C')
            finally:
                db.close()

    def test_no_anonymous_reset_or_borrowed_history(self):
        self.assertIn('thread', Person.__dataclass_fields__, 'no place for unfinished cognition')
        from continuity import Thread, prior_for
        b = Body('K', (0, 0), 3, 0)
        person = Person(b, Mind())
        self.assertEqual(prior_for(person, 0), Thread(Archive('K'), Skill('K')))
        with self.assertRaises(ValueError):
            prior_for(person, 3)
        for bad in (Thread(Archive('Q'), Skill('K')), Thread(Archive('K'), Skill('Q'))):
            with self.assertRaises(ValueError):
                prior_for(replace(person, thread=bad), 0)
