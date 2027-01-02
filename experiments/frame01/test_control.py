"""Each case supplies its own draft or observation. No step drives another stage."""
from dataclasses import replace
from pathlib import Path
import sys
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parent))
import control
from agenda import Question
from experience import Routine, Episode
from frame import Choice
from planning import Thought, Work

STEP = Choice('move', (3, 0))
PICK = Choice('pick', (4, 0))
GIVE = Choice('give', peer='B')
WATER = Question('water', (), 'thinking about water')
OPEN = Thought('N', 5, Work('N', 5, 'water', (2, 0), ((),)), (), (), 'pending', topic='water')


def judged(t, draft, mode='adopt', progress=None, precedent=None):
    # Deliberately handwritten: no planner or weighing call supplies an input.
    from planning import Decision
    return replace(t, decision=Decision(mode, t.topic, t.plan, draft, progress, precedent))


class Control(TestCase):
    def test_passing_up_a_probe_grants_nothing_and_only_stops_the_matching_step(self):
        from agenda import Puzzle
        clue = Puzzle('N', 2, 2, STEP, '.', (('near', True), ('tired', False), ('hunger', True)))
        ask = Question('probe', (), '', puzzles=(clue,), probe=clue)
        t = replace(OPEN, work=None, topic='probe', plan=(replace(STEP, reason='moved'),))
        idle = control.Program('N', 5, 'idle', (), '')
        habit = control.Program('N', 5, 'habit', (STEP,), '')
        other = replace(habit, grant=(Choice('move', (1, 0)),))
        for draft, result in ((idle, idle), (other, other),
                              (habit, control.Program('N', 5, 'decline', (), '', STEP.target))):
            with self.subTest(draft=draft):
                decision = judged(t, draft, 'pass', precedent=2)
                self.assertEqual(decision.amend(draft, ask), result)
        for wrong in (replace(ask, probe=None), replace(ask, puzzles=())):
            with self.assertRaises(ValueError):
                judged(t, idle, 'pass', precedent=2).amend(idle, wrong)
        with self.assertRaises(ValueError):
            judged(replace(t, topic='water'), idle, 'pass', precedent=2).amend(idle, WATER)

    def test_opposing_a_drink_does_not_cancel_or_correct_a_step(self):
        drink = Choice('drink', (2, 1), reason='drank')
        question = replace(WATER, objections=(Choice('drink', drink.target),))
        candidate = replace(OPEN, work=None, plan=(drink,))
        for source, path, aim, allowed in (('habit', (STEP,), '', (STEP,)),
                                           ('ongoing', (STEP, PICK), 'food', (STEP, PICK)),
                                           ('ongoing', (STEP, drink), 'water', (STEP,))):
            draft = control.Program('N', 5, source, path, aim)
            with self.subTest(source=source, path=path):
                result = judged(candidate, draft, 'oppose').amend(draft, question)
                self.assertEqual(result, replace(draft, grant=allowed))
        draft = control.Program('N', 5, 'habit', (STEP,), '')
        both = replace(question, objections=(*question.objections, STEP))
        self.assertEqual(judged(candidate, draft, 'oppose').amend(draft, both),
                         control.Program('N', 5, 'decline', (), '', STEP.target))
        idle = control.Program('N', 5, 'idle', (), '')
        self.assertTrue(judged(candidate, idle, 'oppose').amend(idle, question).stop)

    def test_the_same_candidate_can_leave_a_previous_commitment_in_place(self):
        self.assertIn('decision', Thought.__dataclass_fields__)
        draft = control.Program('N', 5, 'ongoing', (PICK,), 'food')
        route = replace(OPEN, work=None, plan=(Choice('drink', (2, 1)),))
        keep = judged(route, draft, 'keep', progress=4)
        self.assertEqual(keep.amend(draft, WATER), draft)
        self.assertEqual(judged(route, draft).amend(draft, WATER).grant, route.plan)
        for wrong in (replace(keep, plan=(STEP,)), replace(keep, plan=()),
                      replace(keep, decision=replace(keep.decision, mode='unknown')),
                      replace(keep, decision=replace(keep.decision, alternative=replace(draft, owner='F')))):
            with self.assertRaises(ValueError):
                wrong.amend(draft, WATER)
        empty = control.Program('N', 5, 'idle', (), '')
        self.assertEqual(judged(route, empty, 'defer', precedent=4).amend(empty, WATER), empty)
        habit = control.Program('N', 5, 'habit', (STEP,), '')
        same = replace(route, plan=(replace(STEP, reason='moved'),))
        pause = judged(same, habit, 'defer', precedent=4).amend(habit, WATER)
        self.assertTrue(pause.stop)
        self.assertEqual(pause.interrupted, STEP.target)
        self.assertEqual(judged(route, habit, 'defer', precedent=4).amend(habit, WATER), habit)

    def test_condensed_practice_cannot_claim_two_dated_memories_or_a_destination(self):
        from experience import Practice
        self.assertIn('practice', Routine.__dataclass_fields__)
        cue = Practice('.', (1, 0), 3)
        routine = Routine('N', 9, STEP, (), cue)
        self.assertEqual(control.prepare('N', 9, (2, 0), None, None, routine),
                         control.Program('N', 9, 'habit', (STEP,), ''))
        for bad in (replace(routine, evidence=(1, 2)), replace(routine, practice=None),
                    replace(routine, practice=replace(cue, strength=1)), replace(routine, step=GIVE),
                    replace(routine, step=Choice('move', (1, 0))), replace(routine, tick=0)):
            with self.assertRaises(ValueError):
                control.prepare('N', bad.tick, (2, 0), None, None, bad)

    def test_a_finished_plan_cannot_acquire_a_new_purpose_by_relabelling(self):
        self.assertIn('topic', Thought.__dataclass_fields__)
        completed = Thought('N', 5, None, (STEP, PICK), (), 'found a route', topic='food')
        with self.assertRaises(ValueError):
            completed.amend(control.Program('N', 5, 'idle', (), ''), WATER)

    def test_an_unpractised_urge_is_not_permission(self):
        self.assertTrue(hasattr(control, 'prepare'))
        draft = control.prepare('N', 5, (2, 0), None, None, None)
        self.assertFalse(draft.grant)
        self.assertEqual(draft.source, 'idle')
        self.assertFalse(draft.stop)

    def test_only_a_practiced_local_step_can_fill_an_empty_program(self):
        self.assertTrue(hasattr(control, 'prepare'))
        routine = Routine('N', 5, STEP, (1, 3))
        draft = control.prepare('N', 5, (2, 0), None, None, routine)
        self.assertEqual((draft.source, draft.grant, draft.aim), ('habit', (STEP,), ''))
        for bad in (replace(routine, tick=4), replace(routine, owner='Q'), replace(routine, evidence=(1, 5)),
                    replace(routine, evidence=(3, 3)), replace(routine, step=GIVE),
                    replace(routine, step=Choice('move', (4, 0))), replace(routine, step=Choice('eat'))):
            with self.assertRaises(ValueError):
                control.prepare('N', 5, (2, 0), None, None, bad)

    def test_continuation_depends_on_own_effect_not_topic_or_motor_advice(self):
        self.assertTrue(hasattr(control, 'Program'))
        old = control.Program('N', 4, 'thought', (Choice('cut', (3, 0)), STEP, PICK), 'food')
        last = Episode(4, 'cut', (3, 0), 'T', 'cut', -1, goal='food')
        draft = control.prepare('N', 5, (2, 0), old, last, Routine('N', 5, Choice('move', (1, 0)), (1, 3)))
        self.assertEqual((draft.source, draft.grant, draft.aim), ('ongoing', (STEP, PICK), 'food'))
        for outcome in (replace(last, outcome='blocked'), Episode(4, 'wait', (2, 0), '.', 'still', 0)):
            self.assertEqual(control.prepare('N', 5, (2, 0), old, outcome, None).grant, ())
        for invalid in (replace(old, tick=2), replace(old, owner='X'), replace(old, grant=(STEP, GIVE))):
            with self.assertRaises(ValueError):
                control.prepare('N', 5, (2, 0), invalid, last, None)

    def test_a_new_question_cannot_cancel_a_previously_approved_route(self):
        self.assertTrue(hasattr(OPEN, 'amend'))
        draft = control.Program('N', 5, 'ongoing', (STEP, PICK), 'food')
        self.assertEqual(OPEN.amend(draft, WATER), draft)
        self.assertEqual(replace(OPEN, work=None).amend(draft, WATER), draft)
        self.assertTrue(replace(OPEN, veto=('move',)).amend(draft, WATER).stop)
        changed = judged(replace(OPEN, work=None, plan=(Choice('drink', (2, 1)),)), draft)
        self.assertEqual(changed.amend(draft, WATER).aim, 'water')
        self.assertEqual(changed.amend(draft, WATER).grant, changed.plan)
        self.assertEqual(replace(OPEN, veto=('pick',)).amend(draft, WATER).grant, (STEP,))

    def test_interrupting_a_habit_is_not_the_same_as_performing_it(self):
        self.assertTrue(hasattr(OPEN, 'amend'))
        draft = control.Program('N', 5, 'habit', (STEP,), '')
        self.assertEqual(OPEN.amend(draft, WATER), draft)
        stop = OPEN.amend(draft, replace(WATER, objections=(replace(STEP, score=9),)))
        self.assertTrue(stop.stop)
        self.assertEqual(stop.interrupted, STEP.target)
        for action, interrupted in ((Choice('rest'), STEP.target), (replace(STEP, reason='moved'), None)):
            changed = judged(replace(OPEN, work=None, plan=(action,)), draft).amend(draft, WATER)
            self.assertEqual((changed.source, changed.interrupted), ('thought', interrupted))
        for wrong in (replace(OPEN, tick=4), replace(OPEN, owner='X'), replace(OPEN, plan=(STEP,)),
                      replace(OPEN, veto=('wait',)), replace(OPEN, work=replace(OPEN.work, goal='rest'))):
            with self.assertRaises(ValueError):
                wrong.amend(draft, WATER)

    def test_current_consent_never_extends_to_another_verb_peer_or_tick(self):
        self.assertTrue(hasattr(OPEN, 'amend'))
        draft = control.Program('N', 5, 'idle', (), '')
        offer = Choice('offer', peer='B')
        q = Question('social', (), 'reconsider', exchange=offer)
        offer_now = judged(replace(OPEN, work=None, plan=(offer, GIVE), topic='social'), draft)
        self.assertEqual(offer_now.amend(draft, q).grant, (offer,))
        for wrong in (GIVE, replace(offer, peer='C'), Choice('take', peer='B')):
            self.assertTrue(judged(replace(offer_now, plan=(wrong,)), draft).amend(draft, q).stop)
        give = judged(replace(offer_now, plan=(GIVE,)), draft)
        selected = replace(q, exchange=GIVE)
        self.assertTrue(replace(give, rejected=(replace(GIVE, score=8),)).amend(draft, selected).stop)
        self.assertEqual(replace(give, rejected=(replace(GIVE, peer='C'),)).amend(draft, selected).grant, (GIVE,))
        self.assertTrue(replace(give, plan=(), decision=None, rejected=(GIVE,)).amend(draft, selected).stop)
        self.assertFalse(replace(give, plan=(), decision=None).amend(draft, selected).stop)
        route = judged(replace(give, topic='water', plan=(STEP, GIVE)), draft)
        self.assertEqual(route.amend(draft, WATER).grant, (STEP,))
