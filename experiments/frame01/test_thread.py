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
from planning import Decision, Work, Thought
from effects import Effect


class ThreadTests(unittest.TestCase):
    def test_recall_has_a_visible_subject_and_a_bounded_source(self):
        from continuity import Thread, _check_recall
        from experience import Gist
        b = Body('B', (1, 0), 0, 0, thirst=1)
        v = View(4, b.at, (((0, 0), '~'), (b.at, '.'), ((2, 0), '~')), ('A',), ((3, 0),))
        same, other = (True, False, False, True), (False, False, False, True)
        episodes = (Episode(2, 'drink', (0, 0), '~', 'blocked', -1, 'drank', context=same),
                    Episode(3, 'rest', b.at, '.', 'rested', 4, 'rested', context=same))
        gist = Gist('drink', '~', '', (1, 3), (same, other))
        old = Thread(Archive('B', episodes, (gist,)), Skill('B', last_tick=3))
        notes = ('余波#2 drink:blocked@0,0 预期drank 探索-1',
                 'drink/~/(0, 0) 近邻=True，按个人经历区分，未证实因果',
                 'drink/~/(0, 0) ← 亲历#2 drink:blocked@0,0 预期drank 值-2',
                 '后续#2 当时-2 现估+0，未证实因果', 'drink/~/(0, 0) ← 概括 同类1次 合计+1',
                 'drink/~/(2, 0) ← 类比#2 drink:blocked@0,0 预期drank 值-2',
                 '后续#2 当时-2 现估+0，未证实因果', '旧址#3 rest:rested@1,0 地形.')
        _check_recall(b, Mind(), v, old, notes)
        for wrong in (notes[0].replace('-1', '+1'), notes[1].replace('近邻', '饥饿'),
                      notes[2].replace('亲历', '类比'), notes[3].replace('+0', '-2'),
                      notes[4].replace('1次 合计+1', '2次 合计+4'), notes[5].replace('类比', '亲历'),
                      notes[2].replace('(0, 0)', '(4, 0)'), '旧址#2 drink:blocked@0,0 地形~'):
            with self.subTest(note=wrong), self.assertRaises(ValueError):
                _check_recall(b, Mind(), v, old, (wrong,))
        with self.assertRaises(ValueError):
            _check_recall(b, Mind(), v, old, notes + (notes[3],))

    def test_only_a_better_supported_alternative_can_preempt_an_available_probe(self):
        from agenda import Puzzle, Question
        from continuity import _check_puzzles
        from experience import Gist
        b = Body('B', (0, 0), 2, 1, thirst=3)
        v = View(6, b.at, ((b.at, '.'), ((1, 0), '~')), ())
        case = Puzzle('B', 0, 0, Choice('drink', (1, 0)), '~', (('near', False), ('hunger', False)))
        ask = Question('probe', (), '', puzzles=(case,), probe=case)
        wish = Impulse('B', 6, 'explore', Choice('move', (0, 1)), (), (), '', '',
                       alternatives=('explore', 'water', 'rest'))
        base = Episode(5, 'move', b.at, '.', 'moved', -1, 'moved', goal='explore', changes=(0, 0, -1, 0))
        rest = Gist('rest', '.', '', (1,), effects=(('rest', (0, 0, 1, 0)),))
        water = Gist('drink', '~', '', (2,), effects=(('water', (0, 3, -1, 0)),))
        def inspect(goal, events, groups):
            route = (Choice('drink', (1, 0), reason='drank'),) if goal == 'probe' else ()
            t = Thought('B', 6, None, route, (), '', topic=goal)
            q = ask if route else replace(ask, probe=None, goal=goal)
            _check_puzzles(b, v, (case,), events, q, t, wish, False, (), groups)
        inspect('probe', (), (rest, water))  # No baseline to compare with.
        inspect('water', (base,), (rest, water))
        inspect('rest', (base,), (rest,))
        for wrong in ('probe', 'rest', 'explore'):
            with self.subTest(goal=wrong), self.assertRaises(ValueError):
                inspect(wrong, (base,), (rest, water))

    def test_exploration_with_no_probe_can_still_give_way_to_a_better_option(self):
        from agenda import Puzzle, Question
        from continuity import _check_puzzles
        from experience import Gist
        b = Body('B', (0, 0), 2, 1)
        v = View(8, b.at, ((b.at, '.'), ((1, 0), '~'), ((0, 1), '.')), ())
        case = Puzzle('B', 0, 3, Choice('drink', (1, 0)), '~', (('tired', False), ('hunger', False)))
        wish = Impulse('B', 8, 'explore', Choice('move', (0, 1)), (), (), '', '',
                       alternatives=('rest', 'explore'))
        base = Episode(7, 'move', b.at, '.', 'moved', -2, 'moved', goal='explore', changes=(-1, 0, -1, 0))
        rest = Gist('rest', '.', '', (1,), effects=(('rest', (0, 0, 1, 0)),))
        def inspect(goal, events, groups):
            q = Question(goal, (), '', puzzles=(case,))
            t = Thought('B', 8, None, (), (), '', topic=goal)
            _check_puzzles(b, v, (case,), events, q, t, wish, False, (), groups)
        inspect('explore', (), (rest,))  # No comparison without a baseline.
        inspect('rest', (base,), (rest,))
        with self.assertRaises(ValueError):
            inspect('rest', (), (rest,))
        with self.assertRaises(ValueError):
            inspect('explore', (base,), (rest,))

    def test_passing_up_an_opportunity_preserves_the_puzzle_not_a_future_grant(self):
        from agenda import Puzzle, Question
        from continuity import Record, Thread, check_record
        from experience import Attempt
        k, here, pond = 'B', (2, 0), (1, 0)
        b = Body(k, here, 0, 1, thirst=1)
        v = View(2, here, (((0, 0), '.'), (pond, '~'), (here, '.')), ('A',), ((0, 0),))
        wait, drink = Choice('wait'), Choice('drink', pond, reason='drank')
        case = Puzzle(k, 0, 0, Choice('drink', pond), '~',
                      (('near', False), ('tired', True), ('hunger', True), ('thirst', False)))
        ask = Question('probe', (), '', puzzles=(case,), probe=case)
        idle = Program(k, 2, 'idle', (), '')
        earlier = replace(idle, tick=1)
        wish = Impulse(k, 2, 'explore', Choice('wait', reason='暂缓'), (),
                       ('wait:still@2,0', 'drink:blocked@1,0'), 'explore:wait:(2, 0)', '戒备',
                       recall=('余波#0 drink:blocked@1,0 预期drank 探索-1',
                               'drink/~/(1, 0) ← 亲历#0 drink:blocked@1,0 预期drank 值-2',
                               '旧址#1 wait:still@2,0 地形.'), alternatives=('water',))
        veto = ('rest',)
        old = Record(replace(v, tick=1), replace(wish, tick=1, lessons=(), recall=()), 'explore', (),
                     Thought(k, 1, None, (), veto, '', topic='explore'), earlier,
                     Motion(k, 1, wait, Skill(k, last_tick=1), 'idle'), 'still',
                     Question('explore', (), '', puzzles=(case,)), earlier)
        context = (True, True, False, True)
        miss = Episode(0, 'drink', pond, '~', 'blocked', -1, 'drank', context=(True, False, False, True),
                       goal='water', changes=(0, 0, -1, 0))
        history = (miss, Episode(1, 'wait', here, '.', 'still', 0, 'still', context=context))
        attempts = (Attempt(0, drink, (0, 1, 0, 6), ''),)
        before = Thread(Archive(k, history, attempts=attempts), Skill(k, last_tick=1), old)
        past = (Trace(0, here, 'drink', 'blocked', expected='drank'), Trace(1, here, 'wait', 'still', expected='still'))
        p = Person(b, Mind(veto=veto, past=past), before)
        scene = Scene(2, ('.~.',), (p, Person(Body('A', (0, 0), 0, 0), Mind())))
        after = replace(b, thirst=2)
        event = Episode(2, 'wait', here, '.', 'still', -1, 'still', context=context, changes=(0, -1, 0, 0))
        d = Decision('pass', 'probe', (drink,), idle, precedent=0)
        t = Thought(k, 2, None, (drink,), veto, '', topic='probe', decision=d)
        skill = Skill(k, last_tick=2)
        mind = Mind(veto=veto, past=(*past, Trace(2, here, 'wait', 'still', expected='still')))
        def inspect(idea=t, q=ask, u=wish):
            cues = ('drink:blocked@1,0',) if q.probe else ()
            r = Record(v, u, q.goal, cues, idea, idle, Motion(k, 2, wait, skill, 'idle'), 'still', q, idle)
            following = Thread(Archive(k, (*history, event), attempts=attempts), skill, r,
                               (idea.pending,) if idea.pending else ())
            check_record(scene, p, Person(after, mind, following), Effect(after, 'still', 2, wait))
        with self.subTest(case='considered but deliberately passed up'):
            inspect()
        # The selected copy can be changed independently of the surviving puzzle.
        for date in (False, 0.0):
            for field in ('opened', 'latest'):
                probe = replace(case, **{field: date})
                with self.subTest(probe=field, date=date), self.assertRaises(ValueError):
                    inspect(q=replace(ask, probe=probe))
            with self.subTest(probe_precedent=date), self.assertRaises(ValueError):
                inspect(replace(t, decision=replace(d, precedent=date)))
        omitted = replace(ask, goal='explore', probe=None)
        for goal in ('explore', 'water'):
            with self.subTest(erased=goal), self.assertRaises(ValueError):
                inspect(Thought(k, 2, None, (), veto, '', topic=goal), replace(omitted, goal=goal))
        for bad in (replace(t, decision=replace(d, precedent=None)), replace(t, decision=replace(d, mode='adopt')),
                    replace(t, held=Work(k, 2, 'probe', here, ((drink,),), (), v.tiles, v.occupied, (), veto))):
            with self.assertRaises(ValueError):
                inspect(bad)
        with self.assertRaises(ValueError):
            inspect(q=replace(ask, puzzles=()))

    def test_old_personal_questions_cannot_be_forgotten_retargeted_or_closed_without_evidence(self):
        from agenda import Puzzle, Question, Unexplained
        import continuity
        self.assertTrue(hasattr(continuity, '_check_puzzles'))
        k, here, pond = 'B', (2, 0), (1, 0)
        b = Body(k, here, 1, 0, thirst=2)
        v = View(4, here, (((0, 0), '.'), (pond, '~'), (here, '.')), ('A',), ((0, 0),))
        case = Puzzle(k, 0, 0, Choice('drink', pond), '~',
                      (('near', False), ('tired', True), ('hunger', True), ('thirst', False)))
        wait = Episode(3, 'wait', here, '.', 'still', -1, 'still', context=(True, False, False, True))
        found = Episode(3, 'drink', pond, '~', 'drank', 1, 'blocked', context=(True, False, True, True))
        route = (Choice('drink', pond, reason='drank'),)
        ask = Question('probe', (), '', puzzles=(case,), probe=case)
        urge = Impulse(k, 4, 'explore', Choice('wait'), (), (), '', '')
        def inspect(q, fact=wait, path=route, body=b, wish=urge):
            t = Thought(k, 4, None, path, (), '', topic=q.goal)
            continuity._check_puzzles(body, v, (case,), (fact,), q, t, wish, False)
        inspect(ask)
        for fake in (replace(ask, puzzles=()), replace(ask, released=(case,)), replace(ask, probe=None),
                     replace(ask, goal='water'), replace(ask, probe=replace(case, owner='A')),
                     replace(ask, puzzles=(replace(case, guesses=(('near', False),)),)),
                     replace(ask, puzzles=(case, case))):
            with self.assertRaises(ValueError):
                inspect(fake)
        for plan in ((Choice('drink', (0, 0)),), (Choice('rest'),), route * 2, ()):
            with self.assertRaises(ValueError):
                inspect(ask, path=plan)
        with self.assertRaises(ValueError):
            inspect(ask, body=replace(b, hunger=0))
        with self.assertRaises(ValueError):
            inspect(ask, wish=replace(urge, goal='water'))
        narrower = replace(case, guesses=(('hunger', True),), latest=3)
        kept = Question('explore', (), '', puzzles=(narrower,))
        gap = Unexplained(k, case.action, case.tile, 0, (3,))
        closed = Question('explore', (), '', released=(case,), unexplained=gap)
        with self.assertRaises(ValueError):
            inspect(replace(closed, unexplained=None), replace(found, context=wait.context), ())
        # Updating or exhausting the guesses does not itself justify rest.
        for q, fact in ((kept, found), (closed, replace(found, context=wait.context))):
            inspect(q, fact, ())
            with self.assertRaises(ValueError):
                inspect(replace(q, goal='rest'), fact, ())
        for wrong in (closed, replace(kept, puzzles=()), replace(kept, puzzles=(case,))):
            with self.assertRaises(ValueError):
                inspect(wrong, found, ())

    def test_a_probe_has_a_personal_question_but_no_invented_eyewitness(self):
        from agenda import Puzzle, Question
        from continuity import Record, Thread, check_record
        from experience import Attempt
        k, here, pond = 'B', (2, 0), (1, 0)
        b = Body(k, here, 1, 0, thirst=2)
        v = View(8, here, ((pond, '~'), (here, '.')), ())
        wait, drink = Choice('wait'), Choice('drink', pond, reason='drank')
        case = Puzzle(k, 0, 0, Choice('drink', pond), '~',
                      (('near', False), ('tired', True), ('hunger', True), ('thirst', False)))
        ask = Question('probe', (), '', puzzles=(case,), probe=case)
        idle = Program(k, 8, 'idle', (), '')
        earlier = replace(idle, tick=7)
        wish = Impulse(k, 8, 'explore', wait, (), (), '', '平静', alternatives=('water',))
        history = Record(replace(v, tick=7), replace(wish, tick=7), 'explore', (),
                         Thought(k, 7, None, (), (), '', topic='explore'), earlier,
                         Motion(k, 7, wait, Skill(k, last_tick=7), 'idle'), 'still',
                         Question('explore', (), '', puzzles=(case,)), earlier)
        past = (Episode(7, 'wait', here, '.', 'still', -1, 'still', context=(False, False, False, True)),)
        old = Thread(Archive(k, past), Skill(k, last_tick=7), history)
        p = Person(b, Mind(), old)
        scene = Scene(8, ('.~.',), (p,))
        after = replace(b, tired=1, thirst=0)
        event = Episode(8, 'drink', pond, '~', 'drank', 1, 'drank', context=(False, False, True, True),
                        goal='probe', changes=(0, 2, -1, 0))
        attempt = Attempt(8, drink, (1, 2, 0, 6), '')
        judgment = Decision('adopt', 'probe', (drink,), idle)
        thought = Thought(k, 8, None, (drink,), (), '', topic='probe', decision=judgment)
        permit = Program(k, 8, 'thought', (drink,), 'probe')
        motion = Motion(k, 8, drink, Skill(k, (drink,), drink, 8, 8), 'approved')
        trace = Trace(8, here, 'drink', 'drank', expected='drank')
        def inspect(cues=(), review=ask, decision=thought, recall=()):
            r = Record(v, replace(wish, lessons=cues, recall=recall), 'probe', cues, decision, permit, motion, 'drank', review, idle)
            thread = Thread(Archive(k, (*past, event), (), (attempt,)), Skill(k, last_tick=8), r)
            check_record(scene, p, Person(after, Mind(past=(trace,)), thread), Effect(after, 'drank', 8, drink))
        inspect()
        inspect(recall=('旧址#7 wait:still@2,0 地形.',))
        for false_note in ('drink/~/(1, 0) ← 亲历#0 drink:blocked@1,0 预期drank 值-2',
                           'drink/~/(1, 0) ← 概括 同类1次 合计-2', '旧址#7 wait:still@1,0 地形.',
                           '未决#7 water 同类线索优先', '余波#7 wait:still@2,0 预期drank 探索-2'):
            with self.subTest(invented=false_note), self.assertRaises(ValueError):
                inspect(recall=(false_note,))
        with self.assertRaises(ValueError):
            inspect(('drink:blocked@1,0',))  # both lists agree, yet no episode supplies this cue
        with self.assertRaises(ValueError):
            inspect(review=replace(ask, puzzles=()))
        with self.assertRaises(ValueError):
            inspect(decision=replace(thought, decision=None))

    def test_a_deferred_drink_is_a_saved_possibility_not_a_current_order(self):
        from agenda import Question, Puzzle
        from continuity import Record, Thread, check_record
        from experience import Attempt
        k, at, pond = 'B', (2, 0), (1, 0)
        drink, wait = Choice('drink', pond, reason='drank'), Choice('wait')
        b = Body(k, at, 0, 1, thirst=8)
        tiles = (((0, 0), '.'), (pond, '~'), (at, '.'))
        v = View(1, at, tiles, ('A',), ((0, 0),))
        q = Question('water', (), '')
        draft = Program(k, 1, 'idle', (), '')
        before = replace(draft, tick=0)
        first = Episode(0, 'drink', pond, '~', 'blocked', -1, 'drank', context=(True, False, False, True),
                        goal='water', changes=(0, 0, -1, 0))
        old = (Attempt(0, drink, (0, 8, 0, 6), ''),)
        urge = Impulse(k, 1, 'water', drink, (), (), '', '戒备')
        prior = Record(replace(v, tick=0), replace(urge, tick=0), 'water', (),
                       Thought(k, 0, None, (drink,), (), '', topic='water',
                               decision=Decision('adopt', 'water', (drink,), before)),
                       Program(k, 0, 'thought', (drink,), 'water'),
                       Motion(k, 0, drink, Skill(k, (drink,), drink, 0, 0), 'approved'), 'drank', q, before)
        past = (Trace(0, at, 'drink', 'blocked', expected='drank'),)
        p = Person(b, Mind(past=past), Thread(Archive(k, (first,), (), old), Skill(k, last_tick=0), prior))
        scene = Scene(1, ('.~.',), (p, Person(Body('A', (0, 0), 0, 1), Mind())))
        # Independently check the boundary that saves the surprise, before
        # any question exists. The order and the receipt retain integer cells.
        start = Person(replace(b, tired=0), Mind())
        initial = Scene(0, ('.~.',), (start, Person(Body('A', (0, 0), 0, 0, thirst=8), Mind())))
        receipt = Effect(b, 'blocked', 0, drink)
        check_record(initial, start, p, receipt)
        for date in (False, 0.0):
            with self.subTest(new_receipt_date=date), self.assertRaises(ValueError):
                archive = replace(p.thread.archive, episodes=(replace(first, tick=date),))
                check_record(initial, start, replace(p, thread=replace(p.thread, archive=archive)), receipt)
        for point in ((True, 0), (1.0, 0), (1, False)):
            with self.subTest(source=point), self.assertRaises(ValueError):
                archive = replace(p.thread.archive, episodes=(replace(first, at=point),))
                check_record(initial, start, replace(p, thread=replace(p.thread, archive=archive)), receipt)
        with self.subTest(source='recent movement history'), self.assertRaises(ValueError):
            check_record(initial, start, replace(p, mind=Mind(past=(replace(past[0], at=(2.0, 0)),))), receipt)
        held = Work(k, 1, 'water', at, ((drink,),), (), tiles, v.occupied)
        d = Decision('defer', 'water', (drink,), draft, precedent=0)
        event = Episode(1, 'wait', at, '.', 'still', 0, 'still', context=(True, True, False, True))
        mind = Mind(past=(*past, Trace(1, at, 'wait', 'still', expected='still')))
        skill = Skill(k, last_tick=1)
        case = Puzzle(k, 0, 0, Choice('drink', pond), '~',
                      (('near', False), ('tired', True), ('hunger', True), ('thirst', False)))
        def inspect(decision, saved, questions=(case,), candidate=(drink,), task=None, retained=first):
            idea = Thought(k, 1, None, candidate, (), '', topic='water', decision=decision, held=saved)
            r = Record(v, urge, 'water', (), idea, draft, Motion(k, 1, wait, skill, 'idle'), 'still',
                       replace(q, puzzles=questions), draft)
            following = Thread(Archive(k, (retained, event), (), old), skill, r, (task or saved,) if saved else ())
            check_record(scene, p, Person(b, mind, following), Effect(b, 'still', 1, wait))
        inspect(d, held)
        for date in (False, 0.0):
            with self.subTest(retained_date=date), self.assertRaises(ValueError):
                inspect(d, held, retained=replace(first, tick=date))
            with self.subTest(ordinary_precedent=date), self.assertRaises(ValueError):
                inspect(replace(d, precedent=date), held)
        with self.assertRaises(ValueError):
            inspect(d, held, retained=replace(first, at=(True, 0)))
        for target in ((True, 0), (1.0, 0), (1, False)):
            swapped = replace(drink, target=target)
            wrong = replace(held, frontier=((swapped,),))
            with self.subTest(copy='held', target=target), self.assertRaises(ValueError):
                inspect(d, wrong)
            with self.subTest(copy='task', target=target), self.assertRaises(ValueError):
                inspect(d, held, task=wrong)
            with self.subTest(copy='candidate', target=target), self.assertRaises(ValueError):
                inspect(replace(d, candidate=(swapped,)), held)
            with self.subTest(copy='puzzle', target=target), self.assertRaises(ValueError):
                inspect(d, held, (replace(case, action=Choice('drink', target)),))
        for tail in (Choice('give', peer='C', reason='gave'), Choice('move', (0, 0), reason='moved'), drink):
            candidate = (drink, tail)
            saved = None if tail.peer else replace(held, frontier=(candidate,))
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                inspect(replace(d, candidate=candidate), saved, candidate=candidate)
        for changed in ((), (replace(case, owner='A'),), (replace(case, guesses=(('thirst', True),)),)):
            with self.assertRaises(ValueError):
                inspect(d, held, changed)
        for wrong, saved in ((None, held), (d, None), (replace(d, mode='adopt'), None),
                             (replace(d, precedent=1), held), (replace(d, progress=0), held),
                             (d, replace(held, frontier=((Choice('rest'),),))), (d, replace(held, owner='A'))):
            with self.subTest(wrong=wrong, saved=saved), self.assertRaises(ValueError):
                inspect(wrong, saved)

    def test_personal_progress_supports_keeping_but_not_a_foreign_or_invented_commitment(self):
        import continuity
        from agenda import Question
        self.assertTrue(hasattr(continuity, '_check_decision'))
        k, at = 'K', (0, 0)
        b = Body(k, at, 6, 6, ('fruit',))
        v = View(1, at, ((at, '+'),), ())
        rest, eat = Choice('rest', reason='rested'), Choice('eat', reason='ate')
        draft = Program(k, 1, 'ongoing', (eat,), 'food')
        held = Work(k, 1, 'rest', at, ((rest,),), (), v.tiles, (), b.bag)
        d = Decision('keep', 'rest', (rest,), draft, progress=0)
        q = Question('rest', (), '')
        picked = Episode(0, 'pick', at, '*', 'picked', 5, 'picked', goal='food')
        def inspect(judgement, progress=picked):
            t = Thought(k, 1, None, (rest,), (), '', topic='rest', decision=judgement, held=held)
            continuity._check_decision(b, v, Archive(k, (progress,)), draft, q, t)
        inspect(d)
        for date in (False, 0.0):
            with self.subTest(progress_date=date), self.assertRaises(ValueError):
                inspect(replace(d, progress=date))
        for wrong in (None, replace(d, progress=None), replace(d, mode='adopt'), replace(d, topic='water'),
                      replace(d, alternative=replace(draft, owner='L')), replace(d, candidate=(eat,))):
            with self.assertRaises(ValueError):
                inspect(wrong)
        for bad in (replace(picked, goal='water'), replace(picked, relief=0), replace(picked, outcome='blocked')):
            with self.assertRaises(ValueError):
                inspect(d, bad)

    def test_even_a_held_path_needs_locally_consistent_steps_and_a_matching_end(self):
        from continuity import _check_decision
        from agenda import Question
        k, at, crossing, tree = 'N', (0, 0), (1, 0), (2, 0)
        b = Body(k, at, 4, 1)
        view = View(4, at, ((at, '.'), (crossing, 'T'), (tree, '*')), ())
        cut, move = Choice('cut', crossing, reason='cut'), Choice('move', crossing, reason='moved')
        pick, eat = Choice('pick', tree, reason='picked'), Choice('eat', reason='ate')
        build = Choice('build', crossing, reason='built')
        draft = Program(k, 4, 'idle', (), '')
        def inspect(route, body=b, v=view, veto=(), goal='food'):
            miss = Episode(3, route[0].verb, crossing, dict(v.tiles)[crossing], 'blocked', -1,
                           route[0].reason, goal=goal)
            held = Work(k, 4, goal, at, (route,), (), v.tiles, v.occupied, body.bag, veto)
            decision = Decision('defer', goal, route, draft, precedent=3)
            thought = Thought(k, 4, None, route, veto, '', topic=goal, decision=decision, held=held)
            _check_decision(body, v, Archive(k, (miss,)), draft, Question(goal, (), ''), thought)
        route = (cut, move, pick, eat)
        inspect(route)
        water = replace(view, tiles=((at, '.'), (crossing, '~'), (tree, '*')))
        inspect((build, move, pick, eat), replace(b, bag=('wood',)), water)
        for path, v, veto, goal in ((route, view, ('move',), 'food'), (route, view, (), 'water'),
                                    (route[:-1], view, (), 'food'), ((move, pick, eat), view, (), 'food'),
                                    ((cut, pick, eat), view, (), 'food'), ((cut, move, eat), view, (), 'food'),
                                    ((build, move, pick, eat), water, (), 'food'),
                                    (route, replace(view, occupied=(crossing,)), (), 'food')):
            with self.subTest(route=path, goal=goal, veto=veto), self.assertRaises(ValueError):
                inspect(path, b, v, veto, goal)

    def test_exploration_may_cross_a_recent_point_but_not_finish_on_it(self):
        from agenda import Question
        from continuity import _check_decision
        at, near, far = (0, 0), (1, 0), (2, 0)
        body = Body('A', at, 0, 0)
        view = View(2, at, ((at, '.'), (near, '.'), (far, '.')), ())
        old = Program('A', 2, 'idle', (), '')
        first, second = Choice('move', near, reason='moved'), Choice('move', far, reason='moved')
        def inspect(path, recent, topic='explore'):
            d = Decision('adopt', topic, path, old)
            idea = Thought('A', 2, None, path, (), '', topic=topic, decision=d)
            _check_decision(body, view, Archive('A'), old, Question(topic, (), ''), idea, recent)
        inspect((first, second), (near, at))
        inspect((first,), (at,))
        for route, visited, topic in (((first, second), (at,), 'explore'), ((first,), (near, at), 'explore'),
                                      ((first,), (), 'shelter'), ((first,), (), 'probe'),
                                      ((replace(first, reason='ate'),), (), 'explore')):
            with self.subTest(path=route, topic=topic), self.assertRaises(ValueError):
                inspect(route, visited, topic)

    def test_an_unexecuted_offer_still_needs_the_right_person_and_topic(self):
        from continuity import _check_decision
        from agenda import Question
        k, at = 'A', (0, 0)
        b = Body(k, at, 2, 1, ('fruit',))
        v = View(1, at, ((at, '+'), ((1, 0), '.')), ('B',), ((1, 0),))
        old = Program(k, 1, 'ongoing', (Choice('eat', reason='ate'),), 'food')
        picked = Episode(0, 'pick', at, '*', 'picked', 1, 'picked', goal='food')
        offer = Choice('offer', peer='B', reason='offered')
        q = Question('social', (), '', exchange=Choice('offer', peer='B'))
        def inspect(candidate, review=q, veto=()):
            d = Decision('keep', review.goal, candidate, old, progress=0)
            t = Thought(k, 1, None, candidate, veto, '', topic=review.goal, decision=d)
            _check_decision(b, v, Archive(k, (picked,)), old, review, t)
        inspect((offer,))
        give = Choice('give', peer='B', reason='gave')
        inspect((offer, give))  # an imagined future with the same person is still not a grant
        inspect((offer, give), veto=('give',))
        with self.assertRaises(ValueError):
            _check_decision(b, v, Archive(k, (picked,)), old, q, Thought(k, 1, None, (), (), '', topic='social'))
        with self.assertRaises(ValueError):
            inspect((offer,), veto=('offer',))
        for route, review in (((replace(offer, peer='C'),), q), ((give,), q),
                              ((offer, replace(give, peer='C')), q), ((offer,), replace(q, exchange=None)),
                              ((offer,), Question('explore', (), '')),
                              ((replace(offer, peer='C'),), replace(q, exchange=Choice('offer', peer='C')))):
            with self.subTest(route=route, exchange=review.exchange), self.assertRaises(ValueError):
                inspect(route, review)

    def test_a_veto_needs_its_source_even_when_a_saved_tree_agrees(self):
        from continuity import _check_veto
        at, step = (0, 0), Choice('move', (1, 0))
        t = Trace(2, at, 'move', 'blocked')
        m = Mind(veto=('eat',), past=(t, replace(t, tick=3)))
        veto = ('eat', 'move')
        tree = Work('K', 4, 'food', at, ((Choice('pick', (1, 0)),),), ((),), veto=veto)
        thought = Thought('K', 4, tree, (), veto, '', topic='food')
        _check_veto(m, thought)
        _check_veto(m, replace(thought, topic='shelter', work=None, veto=('eat',)))
        for bad in (replace(tree, veto=()), replace(tree, frontier=((step,),)),
                    replace(tree, expanded=((), (step,)))):
            with self.assertRaises(ValueError):
                _check_veto(m, replace(thought, work=bad))
        for past in ((t,), (replace(t, tick=1), replace(t, tick=3)),
                     (t, replace(t, tick=3, at=(1, 0))), (t, replace(t, tick=3, action='give'))):
            with self.assertRaises(ValueError):
                _check_veto(replace(m, past=past), thought)

    def test_forgotten_steps_support_a_tendency_but_not_invented_dates_or_strength(self):
        from agenda import Question
        from continuity import Record, Thread, check_record
        from experience import Attempt, Gist, Practice, Routine
        k, at, dest = 'Q', (1, 0), (2, 0)
        b = Body(k, at, 2, 0, thirst=3)
        a = replace(b, at=dest, tired=1)
        context = (False, False, True, True)
        quiet = tuple(Episode(t, 'wait', at, '.', 'still', -h-w, 'still', context=context,
                              changes=(-h, -w, 0, 0)) for t, h, w in ((5,0,1), (6,0,0), (7,1,0), (8,0,1)))
        cue = Practice('.', (1, 0), 2)
        wait, step = Choice('wait'), Choice('move', dest)
        tiles = tuple(((i, 0), '.') for i in range(3))
        def record(t, routine, action):
            path = (action,) if routine else ()
            grant = Program(k, t, 'habit' if routine else 'idle', path, '')
            skill = Skill(k, path, action, t, t) if path else Skill(k, last_tick=t)
            motion = Motion(k, t, action, skill, 'approved' if path else 'idle')
            urge = Impulse(k, t, 'explore', wait, (), (), '', '', routine=routine)
            thought = Thought(k, t, None, (), (), '', topic='explore')
            return Record(View(t, at, tiles, ()), urge, 'explore', (), thought, grant, motion,
                          'moved' if path else 'still', Question('explore', (), ''), grant)
        trace = tuple(Trace(i, at, 'wait', 'still', expected='still') for i in (5, 6, 7, 8))
        prior = Thread(Archive(k, quiet, practice=(cue,)), Skill(k, last_tick=8), record(8, None, wait))
        p = Person(b, Mind(past=trace), prior)
        scene = Scene(9, ('...',), (p,))
        event = Episode(9, 'move', dest, '.', 'moved', -1, 'moved', context=context,
                        changes=(0, 0, -1, 0), stride=(1, 0))
        group = Gist('wait', '.', '', (-1,), (context,))
        archive = Archive(k, quiet[1:]+(event,), (group,), (Attempt(9, step, (2, 3, 0, 6), ''),),
                          (replace(cue, strength=3),))
        mind = Mind(past=trace[1:]+(Trace(9, dest, 'move', 'moved', expected='moved'),))
        def inspect(routine):
            thread = Thread(archive, Skill(k, last_tick=9), record(9, routine, step))
            check_record(scene, p, Person(a, mind, thread), Effect(a, 'moved', 9, step))
        good = Routine(k, 9, step, (), cue)
        inspect(good)
        # A consistent account of stopping and losing practice still needs
        # a real objection. Changing the tree as well must not manufacture one.
        hold = Program(k, 9, 'decline', (), '', dest)
        brake = Motion(k, 9, wait, Skill(k, last_tick=9), 'stopped')
        stopped = Episode(9, 'wait', at, '.', 'still', 0, 'still', context=context, interrupted=(1, 0))
        weak = Archive(k, quiet[1:]+(stopped,), (group,), (), (replace(cue, strength=1),))
        still = Mind(past=trace[1:]+(Trace(9, at, 'wait', 'still', expected='still'),))
        # A real standing veto cannot make a fictitious social candidate into
        # evidence that a completely unrelated habitual step was interrupted.
        before = replace(p, mind=replace(p.mind, veto=('give',)))
        plan = (Choice('give', peer='B', reason='gave'),)
        draft = Program(k, 9, 'habit', (step,), '')
        bogus = Thought(k, 9, None, plan, ('give',), '', topic='explore',
                        decision=Decision('oppose', 'explore', plan, draft))
        log = replace(record(9, good, step), thought=bogus, motion=brake, permission=hold, expected='still')
        following = Person(b, replace(still, veto=('give',)), Thread(weak, Skill(k, last_tick=9), log))
        with self.assertRaises(ValueError):
            check_record(replace(scene, people=(before,)), before, following, Effect(b, 'still', 9, wait))
        for banned in ((), ('move',)):
            tree = Work(k, 9, 'explore', at, ((step,),), ((),), tiles, veto=banned)
            fake = Thought(k, 9, tree, (), ('move',), 'pending', topic='explore')
            log = replace(record(9, good, step), thought=fake, motion=brake, permission=hold, expected='still')
            following = Person(b, still, Thread(weak, Skill(k, last_tick=9), log, (tree,)))
            with self.subTest(tree=banned), self.assertRaises(ValueError):
                check_record(scene, p, following, Effect(b, 'still', 9, wait))
        for bad in (replace(good, evidence=(0, 1)), replace(good, practice=None),
                    replace(good, practice=replace(cue, strength=3)), replace(good, owner='B')):
            with self.assertRaises(ValueError):
                inspect(bad)

    def test_only_a_full_slice_below_the_tree_limit_can_be_pending(self):
        from continuity import _check_slice
        from planning import LIMIT, SLICE
        # Only the bookkeeping boundary here; geometry is checked separately.
        at = (0, 0)
        b = Body('Q', at, 0, 0, thirst=4)
        paths = tuple((Choice('cut', (x, 0), reason='cut'),) for x in range(LIMIT + 1))
        def inspect(n):
            old = Work('Q', 7, 'water', at, paths[n-SLICE:n+1], paths[:n-SLICE], ((at, '.'), ((1, 0), '~')))
            work = replace(old, tick=8, expanded=paths[:n], frontier=(paths[n],))
            _check_slice(b, 8, (), (old,), Thought('Q', 8, work, (), (), '', topic='water'))
        inspect(LIMIT - 1)
        with self.assertRaises(ValueError):
            inspect(LIMIT)

    def test_only_personal_matching_prefixes_can_reduce_the_slice_cost(self):
        from continuity import _check_slice
        k, at, east, tree = 'Q', (1, 0), (2, 0), (3, 0)
        go = Choice('move', east, reason='moved')
        cut = Choice('cut', east, reason='cut')
        pick = Choice('pick', tree, reason='picked')
        route = (cut, go, pick, Choice('eat', reason='ate'))
        old = Work(k, 1, 'food', at, ((cut, go),), ((), (cut,)), ((at, '.'), (east, 'T'), (tree, '*')))
        def inspect(task, past=(), plan=route, work=None):
            _check_slice(Body(k, at, 6, 0), 4, past, (task,) if task else (),
                         Thought(k, 4, work, plan, (), '', topic='food'))
        inspect(old)
        inspect(replace(old, frontier=(route,), expanded=()))  # a complete, previously held solution
        inspect(old, plan=(), work=replace(old, tick=4, expanded=((), (cut,), (cut, go)), frontier=((cut, go, pick),)))
        for task in (None, replace(old, goal='water'), replace(old, owner='A'), replace(old, tick=4),
                     replace(old, frontier=((cut,),), expanded=((),)),
                     replace(old, frontier=((cut, Choice('move', (1, 1), reason='moved')),))):
            with self.subTest(old=task), self.assertRaises(ValueError):
                inspect(task)
        approach = Choice('move', at, reason='moved')
        previous = replace(old, tick=3, origin=(0, 0), frontier=((approach, cut, go),),
                           expanded=((), (approach,), (approach, cut)))
        arrived = Trace(3, at, 'move', 'moved')
        inspect(previous, (arrived,))
        for past in ((), (replace(arrived, outcome='blocked'),), (replace(arrived, tick=2),)):
            with self.subTest(past=past), self.assertRaises(ValueError):
                inspect(previous, past)
        with self.assertRaises(ValueError):
            inspect(replace(previous, frontier=((cut, go, pick),)), (arrived,))

    def test_a_fresh_slice_cannot_take_credit_for_a_three_step_change_of_mind(self):
        from agenda import Question, Resistance
        from continuity import Record, Thread, check_record
        from experience import Attempt, Practice, Routine
        k, first, at, left, turn, fruit = 'N', (3, 0), (2, 0), (1, 0), (2, 1), (2, 2)
        b = Body(k, at, 6, 10)
        rows = ('.....', '##.##', '##*##')
        tiles = tuple(((x, 0), '.') for x in range(5)) + (((1, 1), '#'), (turn, '.'), ((3, 1), '#'), (fruit, '*'))
        v = View(2, at, tiles, ())
        step, wait = Choice('move', left), Choice('wait')
        context = (False, True, True, False)
        traces = tuple(Trace(i, p, 'move', 'moved', expected='moved') for i, p in enumerate((first, at)))
        past = Mind(past=traces, veto=('rest',))
        events = tuple(Episode(i, 'move', p, '.', 'moved', -1, 'moved', context=context, goal='explore',
                               changes=(0, 0, -1, 0), stride=(-1, 0)) for i, p in enumerate((first, at)))
        attempts = tuple(Attempt(i, Choice('move', p, reason='moved'), (6, 0, 8+i, 6), '')
                         for i, p in enumerate((first, at)))
        cue = Practice('.', (-1, 0), 2)
        idle = Program(k, 1, 'idle', (), '')
        previous = attempts[-1].attempted
        old_view = View(1, first, tuple((p, t) for p, t in tiles if p not in ((0, 0), (1, 1), fruit))
                        + (((4, 1), '#'), ((3, 2), '#')), ())
        prior = Record(old_view, Impulse(k, 1, 'explore', previous, (), (), '', ''), 'explore', (),
                       Thought(k, 1, None, (previous,), past.veto, '', topic='explore',
                               decision=Decision('adopt', 'explore', (previous,), idle)),
                       Program(k, 1, 'thought', (previous,), 'explore'),
                       Motion(k, 1, previous, Skill(k, (previous,), previous, 1, 1), 'approved'), 'moved',
                       Question('explore', (), ''), idle)
        p = Person(b, past, Thread(Archive(k, events, (), attempts, (cue,)), Skill(k, last_tick=1), prior))
        scene = Scene(2, rows, (p,))
        down = Choice('move', turn, reason='moved')
        pick, eat = Choice('pick', fruit, reason='picked'), Choice('eat', reason='ate')
        route = (down, pick, eat)
        work = Work(k, 2, 'food', at, ((down, pick), (down, Choice('move', fruit, reason='moved')),
                    (replace(step, reason='moved'),), (Choice('move', first, reason='moved'),)),
                    ((), (down,)), tuple(sorted(tiles)), veto=past.veto, recent=(first, at))
        end = replace(past, past=(*traces, Trace(2, at, 'wait', 'still', expected='still')))
        draft = Program(k, 2, 'habit', (step,), '')
        urge = Impulse(k, 2, 'food', down, (), (), '', '', routine=Routine(k, 2, step, (0, 1)))
        skill = Skill(k, last_tick=2)
        def inspect(pending, veto=past.veto):
            changed = pending is None
            thought = Thought(k, 2, pending, route if changed else (), veto, '', topic='food',
                              decision=Decision('adopt', 'food', route, draft) if changed else None)
            permit = Program(k, 2, 'thought', route, 'food', left) if changed else draft
            barrier = Resistance(k, 2, permit.grant[0], 'fatigue protection')
            r = Record(v, urge, 'food', (), thought, permit, Motion(k, 2, wait, skill, barrier.reason),
                       'still', Question('food', (), ''), draft)
            event = Episode(2, 'wait', at, '.', 'still', -1, 'still', context=context,
                            changes=(0, -1, 0, 0), interrupted=(-1, 0) if changed else None)
            memory = Archive(k, (*events, event), (), (*attempts, Attempt(2, barrier.attempted, (6, 0, 10, 6),
                             barrier.reason)), (replace(cue, strength=1) if changed else cue,))
            a = replace(b, thirst=1)
            following = Person(a, replace(end, veto=veto), Thread(memory, skill, r, (pending,) if pending else (), barrier))
            previous_record = replace(prior, thought=replace(prior.thought, veto=veto))
            before = replace(p, mind=replace(past, veto=veto), thread=replace(p.thread, record=previous_record))
            check_record(replace(scene, people=(before,)), before, following, Effect(a, 'still', 2, wait))
        inspect(work)
        forbidden = (*past.veto, 'eat')
        with self.subTest(reason='no food search when eating is vetoed'), self.assertRaises(ValueError):
            inspect(replace(work, veto=forbidden), forbidden)
        for incomplete in (replace(work, expanded=(), frontier=((),)),
                           replace(work, expanded=((),), frontier=((down,),)),
                           replace(work, expanded=((down,), ()))):
            with self.subTest(expanded=incomplete.expanded), self.assertRaises(ValueError):
                inspect(incomplete)
        for bad in (None, replace(work, frontier=(route,)), replace(work, expanded=(*work.expanded, (down, pick))),
                    replace(work, frontier=((down, pick), (replace(step, reason='moved'), Choice('move', (0, 0), reason='moved')))),
                    replace(work, frontier=((down, replace(pick, target=first)),)),
                    replace(work, frontier=((replace(down, reason=''),),))):
            with self.subTest(pending=bad), self.assertRaises(ValueError):
                inspect(bad)

    def test_only_the_body_stops_the_unopposed_step_and_practice_is_intact(self):
        from agenda import Inquiry, Question, Resistance
        from continuity import Record, Thread, check_record
        from experience import Attempt, Gist, Practice, Routine
        k, at, right, pond = 'A', (2, 0), (3, 0), (2, 1)
        first = (1, 0)
        wait, step, drink = Choice('wait'), Choice('move', right), Choice('drink', pond, reason='drank')
        b = Body(k, at, 1, 10, thirst=4)
        rows = ('.....', '##~##')
        tiles = tuple(((x, 0), '.') for x in range(5)) + (((1, 1), '#'), (pond, '~'), ((3, 1), '#'))
        v = View(4, at, tiles, ('B',), ((4, 0),))
        far, near = (False, True, False, True), (True, True, False, True)
        moves = (Episode(0, 'move', first, '.', 'moved', -1, 'moved', context=far, goal='explore',
                         changes=(0, 0, -1, 0), stride=(1, 0)),
                 Episode(1, 'move', at, '.', 'moved', -1, 'moved', context=near, goal='water',
                         changes=(0, 0, -1, 0), stride=(1, 0)))
        events = (*moves, Episode(2, 'drink', pond, '~', 'drank', 6, 'drank', context=near,
                                  goal='water', changes=(0, 7, -1, 0)),
                  Episode(3, 'wait', at, '.', 'still', -1, 'still', context=near, changes=(-1, 0, 0, 0)))
        attempts = (Attempt(0, Choice('move', first, reason='moved'), (0, 11, 7, 6), ''),
                    Attempt(1, Choice('move', at, reason='moved'), (0, 11, 8, 6), ''),
                    Attempt(2, drink, (0, 11, 9, 6), ''), Attempt(3, drink, (0, 4, 10, 6), 'fatigue protection'))
        cue = Practice('.', (1, 0), 2)
        traces = (Trace(0, first, 'move', 'moved', expected='moved'), Trace(1, at, 'move', 'moved', expected='moved'),
                  Trace(2, at, 'drink', 'drank', expected='drank'), Trace(3, at, 'wait', 'still', expected='still'))
        m = Mind(past=traces, veto=('rest',))
        idle = Program(k, 3, 'idle', (), '')
        prior = Record(replace(v, tick=3, occupied=(right,)), Impulse(k, 3, 'water', drink, (), (), '', ''),
                       'water', (), Thought(k, 3, None, (drink,), m.veto, '', topic='water',
                       decision=Decision('adopt', 'water', (drink,), idle, precedent=2)),
                       Program(k, 3, 'thought', (drink,), 'water'),
                       Motion(k, 3, wait, Skill(k, last_tick=3), 'fatigue protection'), 'still',
                       Question('water', (), ''), idle)
        p = Person(b, m, Thread(Archive(k, events, (), attempts, (cue,)), Skill(k, last_tick=3), prior, (),
                                Resistance(k, 3, drink, 'fatigue protection')))
        scene = Scene(4, rows, (p, Person(Body('B', (4, 0), 1, 1, thirst=1), Mind())))
        routine = Routine(k, 4, step, (0, 1))
        draft = Program(k, 4, 'habit', (step,), '')
        d = Decision('oppose', 'water', (drink,), draft, precedent=2)
        thought = Thought(k, 4, None, (drink,), m.veto, '', topic='water', decision=d)
        bare = Choice('drink', pond)
        review = Question('water', (bare,), '', inquiry=Inquiry(bare, ('thirst', 'tired'), (2, 3)))
        group = Gist('move', '.', '', (0,), (far,), (('explore', (0, 0, -1, 0)),))
        skill = Skill(k, last_tick=4)
        def inspect(corrected):
            permit = Program(k, 4, 'decline', (), '', right) if corrected else draft
            motion = Motion(k, 4, wait, skill, 'stopped' if corrected else 'fatigue protection')
            urge = Impulse(k, 4, 'water', drink, (), (), '', '', routine=routine)
            log = Record(v, urge, 'water', (), thought, permit, motion, 'still', review, draft)
            event = Episode(4, 'wait', at, '.', 'still', 0, 'still', context=(True, True, True, True),
                            interrupted=(1, 0) if corrected else None)
            samples = attempts if corrected else (*attempts, Attempt(4, step, (1, 4, 10, 6), 'fatigue protection'))
            memory = Archive(k, (*events[1:], event), (group,), samples, (replace(cue, strength=1) if corrected else cue,))
            feedback = None if corrected else Resistance(k, 4, step, 'fatigue protection')
            end = replace(m, past=(*traces[1:], Trace(4, at, 'wait', 'still', expected='still')))
            check_record(scene, p, Person(b, end, Thread(memory, skill, log, (), feedback)), Effect(b, 'still', 4, wait))
        with self.subTest('wrongly credited to correction'), self.assertRaises(ValueError):
            inspect(True)
        with self.subTest('actual physical restriction'):
            inspect(False)

    def test_objection_needs_the_actual_contrast_not_just_matching_dates(self):
        from agenda import Inquiry, Question, Resistance
        from continuity import Record, Thread, check_record
        from experience import Attempt
        at, pond = (0, 0), (1, 0)
        drink, wait = Choice('drink', pond, reason='drank'), Choice('wait')
        v = View(2, at, ((at, '.'), (pond, '~')), ())
        b = Body('K', at, 0, 10, thirst=3)
        a = replace(b, thirst=4)
        past = (Trace(0, at, 'drink', 'drank', expected='drank'), Trace(1, at, 'wait', 'still', expected='still'))
        mind = Mind(past=past, veto=('rest',))
        context = (False, True, False, True)
        episodes = (Episode(0, 'drink', pond, '~', 'drank', 7, 'drank', context=context, goal='water',
                            changes=(0, 8, -1, 0)), Episode(1, 'wait', at, '.', 'still', 0, 'still', context=context))
        attempts = (Attempt(0, drink, (0, 11, 9, 6), ''), Attempt(1, drink, (0, 3, 10, 6), 'fatigue protection'))
        def record(tick, q, source, reason):
            impulse = Impulse('K', tick, 'water', drink, (), (), 'water', '平静')
            idle = Program('K', tick, 'idle', (), '')
            d = Decision('oppose' if q.objections else 'adopt', 'water', (drink,), idle, precedent=0)
            idea = Thought('K', tick, None, (drink,), ('rest',), '', topic='water', decision=d)
            path = (drink,) if source == 'thought' else ()
            plan = Program('K', tick, source, path, 'water' if path else '')
            motion = Motion('K', tick, wait, Skill('K', last_tick=tick), reason)
            return Record(replace(v, tick=tick), impulse, 'water', (), idea, plan, motion, 'still', q,
                          Program('K', tick, 'idle', (), ''))
        previous = record(1, Question('water', (), ''), 'thought', 'fatigue protection')
        old = Thread(Archive('K', episodes, (), attempts), Skill('K', last_tick=1), previous, (),
                     Resistance('K', 1, drink, 'fatigue protection'))
        p = Person(b, mind, old)
        scene = Scene(2, ('.~',), (p,))
        last = Episode(2, 'wait', at, '.', 'still', -1, 'still', context=context, changes=(0, -1, 0, 0))
        action = Choice('drink', pond)
        def inspect(axes):
            inquiry = Inquiry(action, axes, (0, 1))
            q = Question('water', (action,), '', inquiry=inquiry)
            thread = Thread(Archive('K', (*episodes, last), (), attempts), Skill('K', last_tick=2),
                            record(2, q, 'decline', 'stopped'))
            following = Person(a, replace(mind, past=(*past, Trace(2, at, 'wait', 'still', expected='still'))), thread)
            check_record(scene, p, following, Effect(a, 'still', 2, wait))
        inspect(('thirst', 'tired'))
        for axes in (('health',), ('tired',), ('thirst', 'hunger'), ('tired', 'tired')):
            with self.subTest(axes=axes), self.assertRaises(ValueError):
                inspect(axes)

    def test_matching_orders_cannot_invent_an_offer_or_its_recipient(self):
        from agenda import Question
        from continuity import Record, Thread
        from experience import Attempt
        from invariants import check_delta
        tiles = (((0, 0), '.'), ((1, 0), '.'))
        fruit, wait = ('fruit',), Choice('wait')
        offer = Choice('offer', peer='B', reason='offered')
        orders = {'A': Choice('give', peer='B', reason='gave'), 'B': Choice('take', peer='A', reason='received')}
        # Supply every fact by hand, including both parties' decisions. No earlier output is reused.
        def record(k, tick, action, outcome):
            other, x = ('B', 0) if k == 'A' else ('A', 1)
            view = View(tick, (x, 0), tiles, (other,), ((1-x, 0),))
            topic = 'social' if action.peer else 'explore'
            proposal = Choice(action.verb, peer=action.peer) if action.peer else None
            path = (action,) if proposal else ()
            impulse = Impulse(k, tick, topic, action, (), (), '', '', exchanges=(proposal,) if proposal else ())
            draft = Program(k, tick, 'idle', (), '')
            d = Decision('adopt', topic, path, draft) if path else None
            thought = Thought(k, tick, None, path, (), '', topic=topic, decision=d)
            permit = Program(k, tick, 'thought', path, topic) if path else draft
            skill = Skill(k, path, action, tick, tick) if path else Skill(k, last_tick=tick)
            motion = Motion(k, tick, action, skill, 'approved' if path else 'idle')
            return Record(view, impulse, topic, (), thought, permit, motion, outcome,
                          Question(topic, (), '', proposal), draft)

        def inspect(claim, heard, blocked=False, predicted=False):
            before, after, receipts = {}, {}, {}
            for k, x, hunger, supply, result, gain in (('A', 0, 0, fruit, 'gave', -1), ('B', 1, 5, (), 'received', 4)):
                at, action = (x, 0), orders[k]
                body = Body(k, at, hunger, 0, supply)
                prev = claim if k == 'A' else wait
                out = 'offered' if prev.peer else 'still'
                past = (Trace(0, at, prev.verb, out, prev.peer, out),)
                mind = Mind(past=past, inbox=heard if k == 'B' else ())
                context = (True, False, bool(hunger), False)
                first = Episode(0, prev.verb, at, '.', out, 0, out, prev.peer, context, 'social' if prev.peer else '')
                old = (Attempt(0, prev, (hunger, 0, 0, 6), ''),) if prev.peer else ()
                prior = Thread(Archive(k, (first,), (), old), Skill(k, last_tick=0), record(k, 0, prev, out))
                before[k] = Person(body, mind, prior)
                end = Body(k, at, hunger, 1, () if k == 'A' else fruit)
                if blocked:
                    end, result, gain = replace(end, bag=supply), 'blocked', -1
                forecast = 'blocked' if predicted else action.reason
                event = Episode(1, action.verb, at, '.', result, gain, forecast, action.peer, context, 'social', (0, 0, -1, 0))
                attempts = (*old, Attempt(1, action, (hunger, 0, 0, 6), ''))
                thread = Thread(Archive(k, (first, event), (), attempts), Skill(k, last_tick=1), record(k, 1, action, forecast))
                after[k] = Person(end, Mind(past=(*past, Trace(1, at, action.verb, result, action.peer, forecast))), thread)
                receipts[k] = Effect(end, result, 1, action)
            check_delta(Scene(1, ('..',), tuple(before.values())), Scene(2, ('..',), tuple(after.values())),
                        before, after, orders, receipts, 'cognition-05')

        # Even a valid current proposal is not evidence of a prior refusal.
        from continuity import check_record
        b = Body('A', (0, 0), 0, 0, fruit)
        original = Person(b, Mind())
        v = record('A', 0, offer, 'offered')
        stop = Program('A', 0, 'decline', (), '')
        motion = Motion('A', 0, wait, Skill('A', last_tick=0), 'stopped')
        event = Episode(0, 'wait', b.at, '.', 'still', 0, 'still', context=(True, False, False, False))
        forged = replace(v, permission=stop, motion=motion, expected='still',
                         thought=replace(v.thought, plan=(), decision=None, rejected=(Choice('offer', peer='B'),)))
        false = Thread(Archive('A', (event,)), Skill('A', last_tick=0), forged)
        other = Person(Body('B', (1, 0), 0, 0), Mind())
        still = Mind(past=(Trace(0, b.at, 'wait', 'still', expected='still'),))
        with self.assertRaises(ValueError):
            check_record(Scene(0, ('..',), (original, other)), original, Person(b, still, false),
                         Effect(b, 'still', 0, wait))
        # A hypothetical follow-up in thought is not part of today's consent.
        first = Episode(0, 'offer', b.at, '.', 'offered', 0, 'offered', 'B', (True, False, False, False), 'social')
        history = Archive('A', (first,), (), (Attempt(0, offer, (0, 0, 0, 6), ''),))
        future = (offer, orders['A'])
        plan = replace(v.thought, plan=future, decision=replace(v.thought.decision, candidate=future))
        written = replace(v, thought=plan)
        log = Thread(history, Skill('A', last_tick=0), written)
        speaker = Person(b, Mind(past=(Trace(0, b.at, 'offer', 'offered', 'B', 'offered'),)), log)
        check_record(Scene(0, ('..',), (original, other)), original, speaker, Effect(b, 'offered', 0, offer))
        inspect(offer, ('A',))
        with self.assertRaises(ValueError):
            inspect(offer, ('A',), blocked=True)
        with self.assertRaises(ValueError):
            inspect(offer, ('A',), predicted=True)
        for sent, heard in ((wait, ()), (wait, ('A',)), (offer, ()), (offer, ('C',))):
            with self.subTest(sent=sent, heard=heard), self.assertRaises(ValueError):
                inspect(sent, heard)

    def test_a_consistent_story_of_fatigue_still_needs_a_body_that_was_tired(self):
        from agenda import Question, Resistance
        from continuity import Record, Thread, check_record
        from experience import Attempt
        # All records are supplied, not calculated by a controller or settlement.
        at, eat, wait = (0, 0), Choice('eat', reason='ate'), Choice('wait')
        view = View(0, at, ((at, '.'),), ())
        plan = Program('K', 0, 'thought', (eat,), 'food')
        d = Decision('adopt', 'food', (eat,), Program('K', 0, 'idle', (), ''))
        idea = Thought('K', 0, None, (eat,), (), 'eat', topic='food', decision=d)
        impulse = Impulse('K', 0, 'food', eat, (), (), 'food', '平静')
        skill = Skill('K', last_tick=0)

        def inspect(tired, reason, decision=d):
            b = Body('K', at, 11, tired, ('fruit',))
            p = Person(b, Mind())
            motion = Motion('K', 0, wait, skill, reason)
            r = Record(view, impulse, 'food', (), replace(idea, decision=decision), plan, motion, 'still',
                       Question('food', (), ''), Program('K', 0, 'idle', (), ''))
            event = Episode(0, 'wait', at, '.', 'still', 0, 'still', context=(False, True, True, False))
            archive = Archive('K', (event,), (), (Attempt(0, eat, (11, 0, tired, 6), reason),))
            thread = Thread(archive, skill, r, (), Resistance('K', 0, eat, reason))
            after = Person(b, Mind(past=(Trace(0, at, 'wait', 'still', expected='still'),)), thread)
            check_record(Scene(0, ('.',), (p,)), p, after, Effect(b, 'still', 0, wait))

        inspect(10, 'fatigue protection')
        for wrong in (None, replace(d, mode='keep'), replace(d, mode='defer'), replace(d, precedent=0)):
            with self.assertRaises(ValueError):
                inspect(10, 'fatigue protection', wrong)
        # Deleting the attempt and changing every downstream field to 'declined'
        # must not turn an otherwise unopposed instruction into a personal refusal.
        b = Body('K', at, 11, 10, ('fruit',))
        p = Person(b, Mind())
        stopped = Program('K', 0, 'decline', (), '')
        forgery = Record(view, impulse, 'food', (), idea, stopped, Motion('K', 0, wait, skill, 'stopped'),
                         'still', Question('food', (), ''), Program('K', 0, 'idle', (), ''))
        event = Episode(0, 'wait', at, '.', 'still', 0, 'still', context=(False, True, True, False))
        t = Thread(Archive('K', (event,)), skill, forgery)
        after = Person(b, Mind(past=(Trace(0, at, 'wait', 'still', expected='still'),)), t)
        with self.assertRaises(ValueError):
            check_record(Scene(0, ('.',), (p,)), p, after, Effect(b, 'still', 0, wait))
        fabricated = replace(forgery, thought=replace(idea, veto=('eat',)))
        with self.assertRaises(ValueError):
            check_record(Scene(0, ('.',), (p,)), p, replace(after, thread=replace(t, record=fabricated)),
                         Effect(b, 'still', 0, wait))
        for tired, reason in ((9, 'fatigue protection'), (10, 'no fruit'), (10, 'idle'), (10, 'stopped'),
                              (9, 'no fruit'), (9, 'invented')):
            with self.subTest(tired=tired, reason=reason), self.assertRaises(ValueError):
                inspect(tired, reason)

    def test_an_inhibition_is_not_exhaustion_or_a_new_decision(self):
        from agenda import Question, Resistance
        from continuity import Record, Thread, check_record
        from experience import Attempt, Flinch
        # Two inert boundaries for B only: middle square was occupied, now vacant.
        k, at, dest, left = 'B', (2, 0), (1, 0), (0, 0)
        step, wait = Choice('move', dest, reason='moved'), Choice('wait')
        b = Body(k, at, 0, 0, thirst=1)
        a = Body(k, at, 1, 0, thirst=1)
        close = (True, False, False, False)
        history = (Episode(0, 'move', dest, '.', 'blocked', -1, 'moved', context=close,
                           goal='explore', changes=(0, 0, -1, 0)),
                   Episode(1, 'rest', at, '.', 'rested', 1, 'rested', context=(True, True, False, False),
                           goal='rest', changes=(0, 0, 1, 0)),
                   Episode(2, 'wait', at, '.', 'still', -1, 'still', context=close, changes=(0, -1, 0, 0)))
        attempts = (Attempt(0, step, (0, 0, 0, 6), ''), Attempt(1, Choice('rest', reason='rested'), (0, 0, 1, 6), ''))
        past = (Trace(0, at, 'move', 'blocked', expected='moved'), Trace(1, at, 'rest', 'rested', expected='rested'),
                Trace(2, at, 'wait', 'still', expected='still'))
        tiles = ((left, '.'), (dest, '.'), (at, '.'))
        def record(tick, reason, signal, occupied, plan):
            urge = Impulse(k, tick, 'explore', wait, (), (), '', '', flinch=signal)
            draft = Program(k, tick, 'idle', (), '')
            d = Decision('adopt', 'explore', plan, draft, precedent=0) if plan else None
            idea = Thought(k, tick, None, plan, (), '', topic='explore', decision=d)
            permit = Program(k, tick, 'thought', plan, 'explore') if plan else draft
            motion = Motion(k, tick, wait, Skill(k, last_tick=tick), reason)
            return Record(View(tick, at, tiles, ('A',), (occupied,)), urge, 'explore', (), idea, permit, motion,
                          'still', Question('explore', (), ''), draft)
        prior = Thread(Archive(k, history, (), attempts), Skill(k, last_tick=2), record(2, 'idle', None, dest, ()))
        p = Person(b, Mind(past=past), prior)
        scene = Scene(3, ('...',), (p, Person(Body('A', left, 0, 1, thirst=1), Mind())))
        event = Episode(3, 'wait', at, '.', 'still', -1, 'still', context=(True, False, False, True),
                        changes=(-1, 0, 0, 0))
        def inspect(reason, signal):
            attempt = Attempt(3, step, (0, 1, 0, 6), reason)
            t = Thread(Archive(k, (*history, event), (), (*attempts, attempt)), Skill(k, last_tick=3),
                       record(3, reason, signal, left, (step,)), (), Resistance(k, 3, step, reason))
            after = Person(a, Mind(past=(*past, Trace(3, at, 'wait', 'still', expected='still'))), t)
            check_record(scene, p, after, Effect(a, 'still', 3, wait))
        inspect('conditioned pause', Flinch(k, 3, dest, 0))
        # The same prior question is informative when nearby and thirsty.
        # Without the signal, even a forged successful move could appear legitimate.
        from agenda import Puzzle
        from experience import Practice
        puzzle = Puzzle(k, 0, 0, Choice('move', dest), '.',
                        (('near', False), ('tired', True), ('hunger', True), ('thirst', True)))
        previous = replace(prior.record, review=replace(prior.record.review, puzzles=(puzzle,)))
        owner = replace(p, thread=replace(prior, record=previous))
        world = replace(scene, people=(owner, scene.people[1]))
        review = Question('probe', (), '', puzzles=(puzzle,), probe=puzzle)
        base = record(3, 'approved', None, left, (step,))
        adopted = replace(base.thought, topic='probe', decision=replace(base.thought.decision, topic='probe'))
        move = Motion(k, 3, step, Skill(k, (step,), step, 3, 3), 'approved')
        fake = replace(base, review=review, considered='probe', thought=adopted, permission=replace(base.permission, aim='probe'),
                       motion=move, expected='blocked')
        crossed = replace(a, at=dest, tired=1)
        leg = Episode(3, 'move', dest, '.', 'moved', -2, 'blocked', context=(True, False, False, True),
                      goal='probe', changes=(-1, 0, -1, 0), stride=(-1, 0))
        attempt = Attempt(3, step, (0, 1, 0, 6), '')
        claimed = Archive(k, (*history, leg), (), (*attempts, attempt), (Practice('.', (-1, 0), 1),))
        walked = Person(crossed, Mind(past=(*past, Trace(3, dest, 'move', 'moved', expected='blocked'))),
                        Thread(claimed, Skill(k, last_tick=3), fake))
        with self.assertRaises(ValueError):
            check_record(world, owner, walked, Effect(crossed, 'moved', 3, step))
        # Suppress the signal *and* the attempted step. Even an idle record
        # must report the signal. Otherwise a route check alone could suffice.
        quiet = Thread(Archive(k, (*history, event), (), attempts), Skill(k, last_tick=3),
                       record(3, 'idle', None, left, ()))
        still = Person(a, Mind(past=(*past, Trace(3, at, 'wait', 'still', expected='still'))), quiet)
        with self.assertRaises(ValueError):
            check_record(scene, p, still, Effect(a, 'still', 3, wait))
        signalled = replace(quiet, record=record(3, 'idle', Flinch(k, 3, dest, 0), left, ()))
        check_record(scene, p, replace(still, thread=signalled), Effect(a, 'still', 3, wait))
        for reason in ('conditioned pause', 'unsafe or occupied destination', 'stopped'):
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                inspect(reason, None)

    def test_handwritten_habit_is_not_evidence_of_intent_to_eat(self):
        from agenda import Question
        from continuity import Record, Thread, check_record
        from experience import Attempt, Flinch, Routine, Practice
        # Two inert boundaries specified by hand, not produced by any activity.
        k, at, dest = 'K', (2, 0), (3, 0)
        b = Body(k, at, 6, 2)
        a = Body(k, dest, 6, 3, thirst=1)
        first = Episode(0, 'move', (1, 0), '.', 'moved', -1, goal='explore', stride=(1, 0))
        second = replace(first, tick=1, at=at)
        earlier = Program(k, 1, 'thought', (Choice('move', at),), 'explore')
        prior = Record(View(1, (1, 0), (), ()), Impulse(k, 1, 'explore', Choice('move', at), (), (), '', ''),
                       'explore', (), Thought(k, 1, None, earlier.grant, (), '', topic='explore', decision=Decision(
                           'adopt', 'explore', earlier.grant, Program(k, 1, 'idle', (), ''))), earlier,
                       Motion(k, 1, earlier.grant[0], Skill(k), 'approved'), 'moved',
                       Question('explore', (), ''), Program(k, 1, 'idle', (), ''))
        training = Practice('.', (1, 0), 2)
        p = Person(b, Mind(), Thread(Archive(k, (first, second), practice=(training,)), Skill(k, last_tick=1), prior))
        scene = Scene(2, ('....*',), (p,))
        v = View(2, at, tuple(((i, 0), t) for i, t in enumerate('....*')), ())
        step = Choice('move', dest)
        urge = Impulse(k, 2, 'food', step, (), (), '', '', routine=Routine(k, 2, step, (0, 1)))
        go = replace(step, reason='moved')  # the search copy, not the habit itself
        work = Work(k, 2, 'food', at, ((go, Choice('pick', (4, 0), reason='picked')),), ((), (go,)), v.tiles)
        draft = Program(k, 2, 'habit', (step,), '')
        thought = Thought(k, 2, work, (), (), 'pending', topic='food')
        motion = Motion(k, 2, step, Skill(k, (step,), step, 2, 2), 'approved')
        r = Record(v, urge, 'food', (), thought, draft, motion, 'moved', Question('food', (), ''), draft)
        event = Episode(2, 'move', dest, '.', 'moved', -2, 'moved', context=(False, True, True, False),
                        changes=(0, -1, -1, 0), stride=(1, 0))
        mem = Archive(k, (first, second, event), (), (Attempt(2, step, (6, 0, 2, 6), ''),),
                      (replace(training, strength=3),))
        thread = Thread(mem, Skill(k, last_tick=2), r, (work,))
        after = Person(a, Mind(past=(Trace(2, dest, 'move', 'moved', expected='moved'),)), thread)
        effect = Effect(a, 'moved', 2, step)
        check_record(scene, p, after, effect)
        wrong = replace(go, target=(3.0, 0))
        for bad in (replace(work, origin=(2.0, 0)), replace(work, recent=((True, 0),)),
                    replace(work, frontier=((wrong, Choice('pick', (4, 0), reason='picked')),)),
                    replace(work, expanded=((), (wrong,))), replace(work, tick=2.0)):
            with self.subTest(work=bad), self.assertRaises(ValueError):
                altered = replace(r, thought=replace(thought, work=bad))
                check_record(scene, p, replace(after, thread=replace(thread, record=altered, tasks=(bad,))), effect)
        for wrong in ((), (training,), (replace(training, strength=4),), (replace(training, stride=(-1, 0)),)):
            with self.subTest(practice=wrong), self.assertRaises(ValueError):
                bad = replace(thread, archive=replace(mem, practice=wrong))
                check_record(scene, p, replace(after, thread=bad), effect)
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
                          thought=dict(plan=[], rejected=objections, veto=[], decision=None, held=None), permission=dict(source=source),
                          motion=dict(owner=key, tick=5, order=wait, reason=reason), expected='still')
            return dict(body=dict(key=key, health=6), thread=dict(record=record, resistance=resistance, tasks=tasks))
        blocked = row('A', eat, 'fatigue protection', 'thought', [], dict(attempted=eat), [dict(goal='water')])
        refused = row('B', share, 'stopped', 'decline', [share], None, [])
        distant = row('C', wait, 'idle', 'idle', [], None, [])
        distant['thread']['record']['thought'].update(plan=[eat], decision=dict(mode='defer', precedent=4),
                                                     held=dict(goal='food'))
        distant['thread']['tasks'] = [dict(goal='food')]
        question = dict(owner='C', opened=1, latest=3, action=dict(verb='drink', target=[1, 0]))
        distant['thread']['record']['review'].update(puzzles=[question], probe=None, released=[])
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
        self.assertEqual(report['C'].get('decision'), dict(mode='defer', precedent=4))
        self.assertEqual(report['C'].get('held'), 'food')
        self.assertEqual(report['C']['review']['puzzles'], [question])
        self.assertIsNone(report['C']['review']['probe'])
        self.assertIsNone(report['B']['decision'])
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
        self.assertEqual(Journal.rules, 'cognition-05')
        b = Body('A', (0, 0), 5, 0)
        far = Body('C', (5, 0), 0, 0)
        rows = ('.T*##.',)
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
        cut = Choice('cut', (1, 0), reason='cut')
        go = Choice('move', (1, 0), reason='moved')
        w = Work('A', 0, 'food', b.at, ((cut, go),), ((), (cut,)), tiles)
        a = handwritten(b, tiles, 'food', w)
        c = handwritten(far, tuple(((x, 0), rows[0][x]) for x in (3, 4, 5)), 'explore', None)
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
                self.assertEqual(people[0]['thread']['tasks'][0]['expanded'][1][0]['verb'], 'cut')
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
