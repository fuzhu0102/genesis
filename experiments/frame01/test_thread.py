"""Hand-written boundary evidence only. No call to any life activity."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from frame import Body, Choice, Mind, Person, Scene, Trace, View
from control import Program
from motor import Skill, Motion
from experience import Archive, Episode, Impulse
from planning import Work, Thought
from effects import Effect


class ThreadTests(unittest.TestCase):
    def test_handwritten_habit_is_not_evidence_of_intent_to_eat(self):
        from agenda import Question
        from continuity import Record, Thread, check_record
        from experience import Attempt, Flinch, Routine
        # Two inert boundaries specified by hand, not produced by any activity.
        k, at, dest = 'K', (2, 0), (3, 0)
        b = Body(k, at, 6, 2)
        a = Body(k, dest, 6, 3, thirst=1)
        first = Episode(0, 'move', (1, 0), '.', 'moved', -1, goal='explore', stride=(1, 0))
        second = replace(first, tick=1, at=at)
        earlier = Program(k, 1, 'thought', (Choice('move', at),), 'explore')
        prior = Record(View(1, (1, 0), (), ()), Impulse(k, 1, 'explore', Choice('move', at), (), (), '', ''),
                       'explore', (), Thought(k, 1, None, earlier.grant, (), '', topic='explore'), earlier,
                       Motion(k, 1, earlier.grant[0], Skill(k), 'approved'), 'moved',
                       Question('explore', (), ''), Program(k, 1, 'idle', (), ''))
        p = Person(b, Mind(), Thread(Archive(k, (first, second)), Skill(k, last_tick=1), prior))
        scene = Scene(2, ('....*',), (p,))
        v = View(2, at, tuple(((i, 0), t) for i, t in enumerate('....*')), ())
        step = Choice('move', dest)
        urge = Impulse(k, 2, 'food', step, (), (), '', '', routine=Routine(k, 2, step, (0, 1)))
        work = Work(k, 2, 'food', at, ((step, Choice('pick', (4, 0))),), ((),), v.tiles)
        draft = Program(k, 2, 'habit', (step,), '')
        thought = Thought(k, 2, work, (), (), 'pending', topic='food')
        motion = Motion(k, 2, step, Skill(k, (step,), step, 2, 2), 'approved')
        r = Record(v, urge, 'food', (), thought, draft, motion, 'moved', Question('food', (), ''), draft)
        event = Episode(2, 'move', dest, '.', 'moved', -2, 'moved', context=(False, True, True, False),
                        changes=(0, -1, -1, 0), stride=(1, 0))
        mem = Archive(k, (first, second, event), (), (Attempt(2, step, (6, 0, 2, 6), ''),))
        thread = Thread(mem, Skill(k, last_tick=2), r, (work,))
        after = Person(a, Mind(past=(Trace(2, dest, 'move', 'moved', expected='moved'),)), thread)
        effect = Effect(a, 'moved', 2, step)
        check_record(scene, p, after, effect)
        for bad in (replace(r, permission=replace(draft, aim='food')),
                    replace(r, impulse=replace(urge, flinch=Flinch(k, 2, dest, 0))),
                    replace(r, impulse=replace(urge, routine=replace(urge.routine, evidence=(0, 2)))),
                    replace(r, prepared=replace(draft, owner='L')),
                    replace(r, permission=replace(draft, source='decline', grant=())),
                    replace(r, permission=replace(draft, source='thought', aim='food'))):
            with self.assertRaises(ValueError):
                check_record(scene, p, replace(after, thread=replace(thread, record=bad)), effect)

    def test_observer_separates_intention_refusal_and_consequence_for_all(self):
        import boundary
        import json
        self.assertTrue(hasattr(boundary, 'observe'))
        wait = {'verb': 'wait'}
        eat = {'verb': 'eat'}
        share = {'verb': 'give', 'peer': 'C'}
        def row(key, action, reason, source, objections, resistance, tasks):
            record = dict(impulse=dict(proposal=action, routine=None, flinch=None), prepared=dict(source='idle'),
                          review=dict(goal='food', inquiry=None, objections=[]),
                          thought=dict(plan=[], rejected=objections, veto=[]), permission=dict(source=source),
                          motion=dict(owner=key, tick=5, order=wait, reason=reason), expected='still')
            return dict(body=dict(key=key, health=6), thread=dict(record=record, resistance=resistance, tasks=tasks))
        blocked = row('A', eat, 'fatigue protection', 'thought', [], dict(attempted=eat), [dict(goal='water')])
        refused = row('B', share, 'stopped', 'decline', [share], None, [])
        distant = row('C', wait, 'idle', 'idle', [], None, [])
        old = dict(body=dict(key='D', health=0), thread=None)
        snapshot = json.dumps(dict(tick=6, people=[blocked, refused, distant, old]))
        events = json.dumps(dict(effects={k:dict(tick=5, body=dict(key=k, health=6), order=wait,
                                                  outcome='still', heard=[]) for k in 'ABC'}))
        report = boundary.observe(snapshot, events)
        self.assertEqual(set(report), set('ABCD'))
        self.assertEqual((report['A']['attempted'], report['A']['action'], report['A']['pending']), (eat, wait, ['water']))
        self.assertEqual(report['B']['rejected'], [share])
        self.assertEqual(report['C']['outcome'], 'still')
        self.assertEqual(report['C'].get('prepared'), dict(source='idle'))
        self.assertIn('routine', report['C'])
        self.assertIn('flinch', report['C'])
        self.assertEqual(report['D'], {'active': False})
        self.assertNotIn('archive', json.dumps(report))
        with self.assertRaises(ValueError):
            boundary.observe(snapshot, events.replace('"tick": 5', '"tick": 4'))
        with self.assertRaises(ValueError):
            boundary.observe(snapshot, json.dumps(dict(effects={})))

    def test_whole_frame_carries_unfinished_work_even_if_nobody_moved(self):
        import json, sqlite3, tempfile
        from boundary import Journal
        from continuity import Record, Thread
        from agenda import Question
        from experience import Attempt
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
            thought = Thought(k, 0, work, (), (), '待定', topic=goal)
            consent = Program(k, 0, 'idle', (), '')
            motion = Motion(k, 0, order, Skill(k, last_tick=0), 'idle')
            log = Record(view, urge, goal, (), thought, consent, motion, 'still', Question(goal, (), 'review'), consent)
            archive = Archive(k, (Episode(0, 'wait', body.at, '.', 'still', 0, 'still',
                                          context=(False, False, k == 'A', False)),))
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
                            replace(a.thread, record=replace(r, prepared=replace(r.prepared, source='ongoing'))),
                            replace(a.thread, record=replace(r, permission=replace(r.permission, aim='food'))),
                            replace(a.thread, archive=replace(a.thread.archive, attempts=(
                                Attempt(0, Choice('eat'), (5, 0, 0, 6), 'limit'),))),
                            replace(a.thread, record=replace(r, review=replace(
                                r.review, exchange=Choice('give', peer='C')))),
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
