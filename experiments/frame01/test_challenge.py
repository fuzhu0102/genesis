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
