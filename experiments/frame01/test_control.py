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


class Control(TestCase):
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
        changed = replace(OPEN, work=None, plan=(Choice('drink', (2, 1)),))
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
            changed = replace(OPEN, work=None, plan=(action,)).amend(draft, WATER)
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
        offer_now = replace(OPEN, work=None, plan=(offer, GIVE), topic='social')
        self.assertEqual(offer_now.amend(draft, q).grant, (offer,))
        for wrong in (GIVE, replace(offer, peer='C'), Choice('take', peer='B')):
            self.assertTrue(replace(offer_now, plan=(wrong,)).amend(draft, q).stop)
        give = replace(offer_now, plan=(GIVE,))
        selected = replace(q, exchange=GIVE)
        self.assertTrue(replace(give, rejected=(replace(GIVE, score=8),)).amend(draft, selected).stop)
        self.assertEqual(replace(give, rejected=(replace(GIVE, peer='C'),)).amend(draft, selected).grant, (GIVE,))
        self.assertTrue(replace(give, plan=(), rejected=(GIVE,)).amend(draft, selected).stop)
        self.assertFalse(replace(give, plan=()).amend(draft, selected).stop)
        self.assertEqual(replace(give, topic='water', plan=(STEP, GIVE)).amend(draft, WATER).grant, (STEP,))
