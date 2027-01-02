"""Single-stage checks: all views, old judgements and receipts are handwritten."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agenda import Puzzle, Question, consider
from continuity import _check_decision, _check_puzzles
from control import Program
from experience import Archive, Episode, Impulse, incline
from frame import Body, Choice, Mind, View
from planning import Decision, Thought, deliberate


K, POND, HERE = 'B', (1, 0), (2, 0)
DRINK = Choice('drink', POND)
BODY = Body(K, HERE, 2, 0, thirst=0)
VIEW = View(8, HERE, ((POND, '~'), (HERE, '.')), ())
IDLE = Impulse(K, 8, 'explore', Choice('wait'), (), (), '', '平静')
ONE = Puzzle(K, 0, 6, DRINK, '~', (('hunger', True),))
USE = Episode(6, 'drink', POND, '~', 'drank', 0, 'drank', context=(True, False, True, True),
              goal='water', changes=(0, 1, -1, 0))
REST = Episode(7, 'rest', HERE, '.', 'rested', 0, 'rested', context=(True, True, True, False),
               goal='rest', changes=(-1, 0, 1, 0))
WAIT = Episode(7, 'wait', HERE, '.', 'still', -1, 'still', context=(True, True, True, False),
               changes=(-1, 0, 0, 0))

ASK = Question('probe', (), '', puzzles=(ONE,), probe=ONE, refutes='blocked')
EMPTY = Program(K, 8, 'idle', (), '')
ROUTE = (Choice('drink', POND, reason='drank'),)
IDEA = Thought(K, 8, None, ROUTE, (), '', topic='probe')


class LastGuess(unittest.TestCase):
    def test_recent_use_without_thirst_does_not_itself_bid_for_water(self):
        urge = incline(Archive(K, (USE, REST)), BODY, Mind(), VIEW)
        self.assertEqual((urge.goal, urge.proposal.verb), ('explore', 'wait'))
        self.assertNotIn('water', urge.alternatives)
        self.assertIsNone(urge.routine)

    def test_removing_the_question_leaves_the_same_explorer_with_no_probe(self):
        q = consider(BODY, Mind(), VIEW, IDLE, (), '', None, Archive(K, (USE, REST)), ())
        self.assertEqual((q.goal, q.probe, q.refutes, q.puzzles), ('explore', None, '', ()))

    def test_a_real_split_has_priority_and_no_single_refutation_label(self):
        site = (3, 0)
        other = Puzzle(K, 1, 3, Choice('drink', site), '~', (('tired', True), ('hunger', True)))
        view = replace(VIEW, tiles=(*VIEW.tiles, (site, '~')))
        for ps in ((ONE, other), (other, ONE)):
            q = consider(BODY, Mind(), view, IDLE, (), '', None, Archive(K, (USE, REST)), ps)
            self.assertEqual((q.probe, q.refutes), (other, ''))
        for mind, urge, aim in ((Mind(veto=('drink',)), IDLE, ''), (Mind(), IDLE, 'food'),
                                (Mind(), replace(IDLE, goal='rest', proposal=Choice('rest')), '')):
            q = consider(BODY, mind, VIEW, urge, (), aim, None, Archive(K, (USE, REST)), (ONE,))
            self.assertEqual((q.puzzles, q.probe, q.refutes), ((ONE,), None, ''))

    def test_only_the_actual_attempt_can_eliminate_the_last_guess(self):
        refuted = Episode(8, 'drink', POND, '~', 'blocked', -2, 'drank', context=(False, False, True, False),
                          goal='probe', changes=(0, -1, -1, 0))
        waiting = Episode(8, 'wait', HERE, '.', 'still', -1, 'still', context=(False, False, True, False),
                          changes=(0, -1, 0, 0))
        ordinary = replace(refuted, goal='water', expected='blocked', context=(False, False, True, True))
        for fact, active, dropped in ((refuted, (), (ONE,)), (waiting, (ONE,), ()), (ordinary, (), (ONE,))):
            b = replace(BODY, thirst=2 if fact == ordinary else 1, tired=0 if fact == waiting else 1)
            q = consider(b, Mind(), replace(VIEW, tick=9), replace(IDLE, tick=9),
                         (), '', None, Archive(K, (USE, REST, fact)), (ONE,))
            self.assertEqual((q.puzzles, q.released), (active, dropped))

    def test_audit_requires_an_opportunity_not_merely_a_single_guess(self):
        def inspect(q=ASK, events=(USE, REST), puzzles=(ONE,), view=VIEW):
            _check_puzzles(BODY, view, puzzles, events, q, IDEA, IDLE, False)
        try:
            inspect()
        except ValueError:
            self.fail('genuine challenge was rejected')
        for q in (replace(ASK, refutes='drank'), replace(ASK, refutes=''),
                  Question('explore', (), '', puzzles=(ONE,))):
            with self.assertRaises(ValueError):
                inspect(q=q)
        for use in (replace(USE, goal='probe'), replace(USE, tick=4), replace(USE, at=HERE),
                    replace(USE, changes=(0, 0, 0, 0)), replace(USE, context=(False, False, True, False))):
            with self.assertRaises(ValueError):
                inspect(events=(use, REST))
        other = Puzzle(K, 1, 3, Choice('drink', (3, 0)), '~', (('tired', True), ('hunger', True)))
        with self.assertRaises(ValueError):
            inspect(replace(ASK, puzzles=(ONE, other)), puzzles=(ONE, other),
                    view=replace(VIEW, tiles=(*VIEW.tiles, ((3, 0), '~'))))

    def _inspect_drink(self, use=USE, recent=REST, context=(False, False, True, False), wish=IDLE,
                       question=ASK, old_puzzle=ONE):
        from continuity import Record, Thread, check_record
        from effects import Effect
        from experience import Attempt
        from frame import Person, Scene, Trace
        from motor import Motion, Skill
        # Two handwritten boundaries; only the proposed record is varied.
        rest = Choice('rest', reason='rested')
        earlier = replace(EMPTY, tick=7)
        old_view = View(7, HERE, (((0, 0), '.'), *VIEW.tiles), ('A',), ((0, 0),))
        previous = Record(old_view, replace(IDLE, tick=7, goal='rest', proposal=rest), 'rest', (),
                          Thought(K, 7, None, (rest,), (), '', topic='rest',
                                  decision=Decision('adopt', 'rest', (rest,), earlier)),
                          Program(K, 7, 'thought', (rest,), 'rest'),
                          Motion(K, 7, rest, Skill(K, (rest,), rest, 7, 7), 'approved'), 'rested',
                          Question('rest', (), '', puzzles=(old_puzzle,)), earlier)
        attempts = (Attempt(6, ROUTE[0], (1, 1, 0, 6), ''), Attempt(7, rest, (1, 0, 1, 6), ''))
        prior = Thread(Archive(K, (USE, REST), attempts=attempts), Skill(K, last_tick=7), previous)
        past = (Trace(6, HERE, 'drink', 'drank', expected='drank'), Trace(7, HERE, 'rest', 'rested', expected='rested'))
        person = Person(BODY, Mind(past=past), prior)
        scene = Scene(8, ('.~.',), (Person(Body('A', (0, 0), 2, 0, thirst=1), Mind()), person))
        after = replace(BODY, thirst=1, tired=1)
        action, = ROUTE
        receipt = Effect(after, 'blocked', 8, action)
        goal = question.goal
        event = Episode(8, 'drink', POND, '~', 'blocked', -2, 'drank', context=context,
                        goal=goal, changes=(0, -1, -1, 0))
        motion = Motion(K, 8, action, Skill(K, ROUTE, action, 8, 8), 'approved')
        memory = Mind(past=(*past, Trace(8, HERE, 'drink', 'blocked', expected='drank')))
        samples = (*attempts, Attempt(8, action, (2, 0, 0, 6), ''))
        d = Decision('adopt', goal, ROUTE, EMPTY, precedent=6, refutes=question.refutes)
        idea = replace(IDEA, topic=goal, decision=d)
        r = Record(VIEW, wish, goal, (), idea, Program(K, 8, 'thought', ROUTE, goal),
                   motion, 'drank', question, EMPTY)
        a = Archive(K, (use, recent, event), attempts=samples)
        new = Person(after, memory, Thread(a, Skill(K, last_tick=8), r))
        check_record(scene, person, new, receipt)

    def test_saved_uses_must_still_be_readable_as_personal_evidence(self):
        self._inspect_drink()
        for name, fact in (('use', USE), ('recent', REST), ('context', None)):
            readings = fact.context if fact else (False, False, True, False)
            for index, flag in enumerate(readings):
                for alias in (int(flag), float(flag)):
                    context = (*readings[:index], alias, *readings[index + 1:])
                    with self.subTest(copy=name, slot=index, value=alias), self.assertRaises(ValueError):
                        self._inspect_drink(**{name: replace(fact, context=context) if fact else context})

    def test_an_unthirsty_probe_cannot_be_relabeled_as_an_ordinary_drink(self):
        self._inspect_drink()
        water = Question('water', (), '', puzzles=(ONE,))
        for goal, action in (('water', DRINK), ('water', Choice('wait')), ('rest', Choice('rest')),
                             ('social', Choice('give', peer='A')), ('food', Choice('eat')),
                             ('shelter', Choice('wait')), ('unknown', Choice('wait'))):
            for alternatives in ((), (goal,)):
                wish = replace(IDLE, goal=goal, proposal=action, alternatives=alternatives)
                with self.subTest(goal=goal, proposal=action, available=alternatives), self.assertRaises(ValueError):
                    self._inspect_drink(question=water, wish=wish)
        with self.assertRaises(ValueError):
            self._inspect_drink(wish=replace(IDLE, alternatives=('explore', 'water')))

    def test_no_probe_does_not_justify_switching_from_exploration_to_water(self):
        # Neither a contested prediction nor a single guess. No ordinary
        # option can account for a change of subject from explore/wait.
        same = replace(ONE, guesses=(('tired', False), ('hunger', True)))
        keep = Question('explore', (), '', puzzles=(same,))
        thought = Thought(K, 8, None, (), (), '', topic='explore')
        _check_puzzles(BODY, VIEW, (same,), (USE, REST), keep, thought, IDLE, False)
        with self.assertRaises(ValueError):
            self._inspect_drink(old_puzzle=same, question=replace(keep, goal='water'))

    def test_an_available_rest_cannot_explain_switching_to_water_without_a_comparison(self):
        b = replace(BODY, tired=1)
        rest = replace(IDLE, goal='rest', proposal=Choice('rest'), alternatives=('rest',))
        for topic in ('rest', 'water'):
            q = Question(topic, (), '', puzzles=(ONE,))
            thought = replace(IDEA, topic=topic, plan=(Choice('rest', reason='rested'),) if topic == 'rest' else ROUTE)
            if topic == 'rest':
                _check_puzzles(b, VIEW, (ONE,), (USE, WAIT), q, thought, rest, False)
            else:
                with self.assertRaises(ValueError):
                    _check_puzzles(b, VIEW, (ONE,), (USE, WAIT), q, thought, rest, False)

    def test_free_proposal_can_seek_a_route_without_a_direct_drink(self):
        from continuity import _check_free_impulse
        b = replace(BODY, thirst=4)
        far = View(6, HERE, (((0, 0), '~'), (POND, '#'), (HERE, '.')), ())
        seek = replace(IDLE, tick=6, goal='water', proposal=Choice('wait', reason='寻找通路 (0, 0)', score=3))
        _check_free_impulse(b, Mind(), far, seek)
        for bad in (replace(seek, alternatives=('water',)), replace(seek, proposal=DRINK)):
            with self.assertRaises(ValueError):
                _check_free_impulse(b, Mind(), far, bad)
        with self.assertRaises(ValueError):
            _check_free_impulse(b, Mind(veto=('drink',)), far, seek)
        step = replace(seek, proposal=Choice('move', POND), alternatives=('water',))
        open_path = replace(far, tiles=(((0, 0), '~'), (POND, '.'), (HERE, '.')))
        _check_free_impulse(b, Mind(), open_path, step)
        with self.assertRaises(ValueError):
            _check_free_impulse(b, Mind(), replace(open_path, occupied=(POND,)), step)
        # Equal pressure leaves the step exploratory, even with water in view.
        _check_free_impulse(replace(b, thirst=3), Mind(), open_path,
                            replace(step, goal='explore', alternatives=('explore',)))

    def test_free_proposal_keeps_the_peer_and_support_for_a_change_of_topic(self):
        from continuity import _check_free_impulse
        from frame import Trace
        peer = Choice('give', peer='A')
        offer = Choice('offer', peer='C')
        b = replace(BODY, bag=('fruit',))
        view = replace(VIEW, tick=6, near=('A', 'C'), tiles=((POND, '.'), (HERE, '.'), ((3, 0), '.')),
                       occupied=(POND, (3, 0)))
        mind = Mind(past=(Trace(5, HERE, 'offer', 'offered', peer='A'),))
        wish = replace(IDLE, tick=6, goal='social', proposal=replace(peer, score=3),
                       alternatives=('food', 'social'), exchanges=(peer, offer))
        _check_free_impulse(b, mind, view, wish)
        for bad in (replace(wish, exchanges=(peer,)), replace(wish, proposal=Choice('give', peer='C'))):
            with self.assertRaises(ValueError):
                _check_free_impulse(b, mind, view, bad)
        case = replace(ONE, latest=2)
        old = Episode(3, 'give', HERE, '.', 'blocked', -1, peer='A', goal='social', changes=(0, 0, -1, 0))
        other = Episode(4, 'offer', HERE, '.', 'offered', 0, peer='C', goal='social')
        ask = Question('social', (), '', exchange=offer, puzzles=(case,))
        idea = Thought(K, 6, None, (), (), '', topic='social')
        _check_puzzles(b, view, (case,), (old, other), ask, idea, wish, False)
        with self.assertRaises(ValueError):
            _check_puzzles(b, view, (case,), (old, other), replace(ask, exchange=peer), idea, wish, False)

    def test_audit_checks_the_cost_and_the_claim_before_any_grant(self):
        def inspect(body=BODY, mode='adopt', date=6, refutes='blocked'):
            d = Decision(mode, 'probe', ROUTE, EMPTY, precedent=date, refutes=refutes)
            old = Archive(K, (USE, WAIT if body.tired else REST))
            _check_decision(body, VIEW, old, EMPTY, ASK, replace(IDEA, decision=d))
        tired = replace(BODY, tired=1)
        try:
            inspect()
            inspect(tired, 'pass')
        except ValueError:
            self.fail('genuine choice was rejected')
        for changes in ({'mode': 'pass'}, {'body': tired}, {'date': None}, {'refutes': 'drank'}):
            with self.assertRaises(ValueError):
                inspect(**changes)

    def test_cost_of_a_success_can_change_the_decision_not_the_prediction(self):
        self.assertIn('refutes', Decision.__dataclass_fields__)
        for fatigue, mode in ((0, 'adopt'), (1, 'pass')):
            earlier = WAIT if fatigue else REST
            t = IDEA.weigh(replace(BODY, tired=fatigue), VIEW, Archive(K, (USE, earlier)), EMPTY, ASK)
            self.assertEqual(t.decision, Decision(mode, 'probe', ROUTE, EMPTY, precedent=6, refutes='blocked'))
            self.assertIsNone(t.pending)
        for q, old in ((replace(ASK, refutes='drank'), USE), (replace(ASK, refutes=''), USE),
                       (ASK, replace(USE, goal='probe')), (ASK, replace(USE, outcome='blocked')),
                       (ASK, replace(USE, at=(3, 0)))):
            with self.subTest(q=q, old=old), self.assertRaises(ValueError):
                IDEA.weigh(BODY, VIEW, Archive(K, (old, REST)), EMPTY, q)

    def test_same_cost_but_only_one_guess_disagrees_with_personal_forecast(self):
        # Keep the felt cost and the most recent ordinary receipt fixed. Change
        # the surviving hypothesis, not the success label of the planned step.
        tired = replace(BODY, tired=1)
        for result, axis, sign, contrary, mode in (
                ('drank', 'hunger', True, 'blocked', 'pass'),
                ('drank', 'thirst', True, 'drank', 'adopt'),
                ('blocked', 'hunger', False, 'drank', 'pass'),
                ('blocked', 'near', False, 'blocked', 'adopt')):
            with self.subTest(result=result, axis=axis):
                if result == 'drank':
                    body, history = tired, Archive(K, (USE, WAIT))
                else:
                    miss = replace(USE, outcome='blocked', relief=-1, changes=(0, 0, -1, 0))
                    wait = replace(WAIT, context=(True, True, True, True))
                    body, history = replace(tired, thirst=1), Archive(K, (miss, wait))
                puzzle = replace(ONE, guesses=((axis, sign),))
                ask = Question('probe', (), '', puzzles=(puzzle,), probe=puzzle, refutes=contrary)
                actual = IDEA.weigh(body, VIEW, history, EMPTY, ask)
                self.assertEqual(actual.decision, Decision(mode, 'probe', ROUTE, EMPTY,
                                                           precedent=6, refutes=contrary))
                self.assertIsNone(actual.pending)

    def test_audit_and_permission_distinguish_agreement_from_conflict(self):
        tired = replace(BODY, tired=1)
        conflict = replace(ONE, guesses=(('thirst', True),))
        other = Question('probe', (), '', puzzles=(conflict,), probe=conflict, refutes='drank')
        for ask, mode, wrong, grant in ((ASK, 'pass', 'adopt', EMPTY),
                                        (other, 'adopt', 'pass', Program(K, 8, 'thought', ROUTE, 'probe'))):
            with self.subTest(contrary=ask.refutes):
                # No output from weigh, amend or the audit is input to another stage.
                d = Decision(mode, 'probe', ROUTE, EMPTY, precedent=6, refutes=ask.refutes)
                history = Archive(K, (USE, WAIT))
                _check_decision(tired, VIEW, history, EMPTY, ask, replace(IDEA, decision=d))
                with self.assertRaises(ValueError):
                    _check_decision(tired, VIEW, history, EMPTY, ask,
                                    replace(IDEA, decision=replace(d, mode=wrong)))
                self.assertEqual(replace(IDEA, decision=d).amend(EMPTY, ask), grant)

    def test_a_hidden_side_path_is_a_destination_only_for_the_explorer(self):
        from frame import Trace
        # A's planning problem alone. Neither route is used as anyone's input.
        left, mouth, side = (0, 0), (1, 0), (1, 1)
        a = Body('A', left, 0, 0, thirst=1)
        mind = Mind(past=(Trace(0, mouth, 'drink', 'drank', expected='drank'),
                          Trace(1, left, 'move', 'moved', expected='moved'),
                          Trace(2, left, 'rest', 'rested', expected='rested')))
        visible = ((left, '.'), (mouth, '.'), ((2, 0), '~'), ((0, 1), '#'))
        for tile, route in (('.', (Choice('move', mouth, reason='moved'), Choice('move', side, reason='moved'))),
                            ('#', ())):
            v = View(3, left, (*visible, (side, tile)), ())
            thought = deliberate(a, mind, v, 'explore', None, ())
            self.assertEqual(thought.plan, route)
            self.assertIsNone(thought.pending)

    def test_one_nearby_guess_same_fatigue_and_different_observations(self):
        # B's decision alone. Both views and both questions are supplied here.
        pond, here = (2, 0), (3, 0)
        b = Body(K, here, 1, 3, thirst=0)
        tiles = (((1, 0), '.'), (pond, '~'), (here, '.'), ((2, 1), '#'), ((3, 1), '#'))
        past = Archive(K, (
            Episode(0, 'drink', pond, '~', 'blocked', -1, 'drank', context=(True, True, False, True),
                    goal='water', changes=(0, 0, -1, 0)),
            Episode(1, 'wait', here, '.', 'still', 0, 'still', context=(True, True, False, True)),
            Episode(2, 'drink', pond, '~', 'drank', 2, 'blocked', context=(False, True, False, True),
                    goal='water', changes=(0, 3, -1, 0)),
            Episode(3, 'wait', here, '.', 'still', -1, 'still', context=(False, True, False, False),
                    changes=(-1, 0, 0, 0))))
        case = Puzzle(K, 0, 2, Choice('drink', pond), '~', (('near', False),))
        route = (Choice('drink', pond, reason='drank'),)
        idea = Thought(K, 4, None, route, ('rest',), '', topic='probe')
        empty = Program(K, 4, 'idle', (), '')
        for near, occupied, refutes, mode in ((('A',), ((1, 0),), 'drank', 'adopt'), ((), (), 'blocked', 'pass')):
            view = View(4, here, tiles, near, occupied)
            q = Question('probe', (), '', puzzles=(case,), probe=case, refutes=refutes)
            self.assertEqual(idea.weigh(b, view, past, empty, q).decision,
                             Decision(mode, 'probe', route, empty, precedent=2, refutes=refutes))

    def test_the_grant_cannot_silently_change_what_would_refute_the_guess(self):
        self.assertIn('refutes', Decision.__dataclass_fields__)
        d = Decision('adopt', 'probe', ROUTE, EMPTY, precedent=6, refutes='blocked')
        t = replace(IDEA, decision=d)
        self.assertEqual(t.amend(EMPTY, ASK), Program(K, 8, 'thought', ROUTE, 'probe'))
        self.assertEqual(replace(t, decision=replace(d, mode='pass')).amend(EMPTY, ASK), EMPTY)
        for fake in (replace(ASK, refutes=''), replace(ASK, refutes='drank')):
            with self.assertRaises(ValueError):
                t.amend(EMPTY, fake)
        with self.assertRaises(ValueError):
            replace(t, decision=replace(d, precedent=None)).amend(EMPTY, ASK)

    def test_the_plan_names_a_single_guess_without_claiming_disagreement(self):
        plan = deliberate(BODY, Mind(), VIEW, 'probe', None, (), probe=ONE)
        self.assertEqual(plan.plan, ROUTE)
        self.assertIn('反例', plan.reason)
        self.assertNotIn('相互冲突', plan.reason)

    def test_unthirsty_with_a_dated_use_can_seek_a_counterexample(self):
        for hunger, contrary in ((2, 'blocked'), (0, 'drank')):
            b = replace(BODY, hunger=hunger)
            q = consider(b, Mind(), VIEW, IDLE, (), '', None, Archive(K, (USE, REST)), (ONE,))
            self.assertEqual((q.goal, q.probe), ('probe', ONE))
            self.assertEqual(q.refutes, contrary)
            self.assertEqual((q.puzzles, q.released), ((ONE,), ()))
        # Same place, same readings: no unsupported, self-perpetuating investigation.
        for events in ((REST,), (replace(USE, at=(3, 0)), REST), (replace(USE, goal='probe'), REST),
                       (replace(USE, changes=(0, 0, 0, 0)), REST), (replace(USE, tick=5), REST),
                       (replace(USE, context=(False, False, True, False)), REST),
                       (replace(USE, tick=5, context=(False, False, True, False)), USE, REST)):
            with self.subTest(events=events):
                quiet = consider(BODY, Mind(), VIEW, IDLE, (), '', None, Archive(K, events), (ONE,))
                self.assertEqual((quiet.goal, quiet.probe, quiet.refutes, quiet.puzzles),
                                 ('explore', None, '', (ONE,)))
