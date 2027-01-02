"""Individual judgements only. All candidate plans and earlier facts are supplied."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agenda import Question
from control import Program
from experience import Archive, Episode
from frame import Body, Choice, View
from planning import Thought


K, HERE, POND = 'K', (0, 0), (1, 0)
DRINK = Choice('drink', POND, reason='drank')
EAT = Choice('eat', reason='ate')
PLAN = Thought(K, 4, None, (DRINK,), (), 'got a route', topic='water')
WATER = Question('water', (), '')
BODY = Body(K, HERE, 6, 1, ('fruit',), 8)
VIEW = View(4, HERE, ((HERE, '.'), (POND, '~')), ())
IDLE = Program(K, 4, 'idle', (), '')
OLD = Program(K, 4, 'ongoing', (EAT,), 'food')


class Adoption(unittest.TestCase):
    def test_a_useful_probe_can_be_passed_up_without_discarding_the_question(self):
        from agenda import Puzzle
        puzzle = Puzzle(K, 0, 0, Choice('drink', POND), '~',
                        (('near', False), ('tired', True), ('hunger', True), ('thirst', False)))
        question = Question('probe', (), '', puzzles=(puzzle,), probe=puzzle)
        route = replace(PLAN, topic='probe', tick=2)
        view = replace(VIEW, tick=2, near=('B',))
        b = Body(K, HERE, 0, 1, thirst=1)
        idle = replace(IDLE, tick=2)
        loss = Episode(0, 'drink', POND, '~', 'blocked', -1, 'drank', context=(True, False, False, True),
                       goal='water', changes=(0, 0, -1, 0))
        # The last attempt was for water, not research. Its cost still matters.
        for body, history, mode, date in (
                (b, (loss,), 'pass', 0),
                (replace(b, hunger=1), (loss,), 'adopt', 0),
                (replace(b, hunger=1, tired=0), (loss,), 'adopt', 0),
                (b, (replace(loss, at=(2, 0)),), 'adopt', None),
                (b, (replace(loss, changes=(-1, 0, 0, 0)),), 'adopt', 0),
                (b, (), 'adopt', None)):
            with self.subTest(body=body, history=history):
                t = route.weigh(body, view, Archive(K, history), idle, question)
                self.assertEqual((t.decision.mode, t.decision.precedent), (mode, date))
                self.assertEqual(t.plan, (DRINK,))
                self.assertIsNone(t.pending)  # A probe is not a reusable route.
                self.assertFalse(t.veto or t.rejected)
        for invalid in (replace(question, probe=None), replace(question, puzzles=()),
                        replace(question, probe=replace(puzzle, owner='Z'))):
            with self.assertRaises(ValueError):
                route.weigh(b, view, Archive(K, (loss,)), idle, invalid)

    def test_a_new_solution_alone_is_not_permission(self):
        for draft in (IDLE, OLD):
            with self.assertRaises(ValueError):
                PLAN.amend(draft, WATER)

    def test_same_two_routes_different_personal_reasons_to_confirm_the_original(self):
        self.assertTrue(hasattr(PLAN, 'weigh'))
        picked = Episode(3, 'pick', HERE, '*', 'picked', 4, 'picked', goal='food')
        familiar = Episode(1, 'drink', POND, '~', 'drank', 6, 'drank', goal='water')
        for history, mode in (((picked,), 'keep'), ((replace(picked, relief=-2),), 'adopt'),
                              ((familiar, picked), 'adopt'), ((replace(familiar, at=(3, 0)), picked), 'keep')):
            with self.subTest(history=history):
                idea = PLAN.weigh(BODY, VIEW, Archive(K, history), OLD, WATER)
                self.assertEqual(idea.plan, (DRINK,))
                self.assertEqual(idea.decision.mode, mode)
                self.assertEqual(idea.decision.progress, 3 if history[-1].relief > 0 else None)
                self.assertEqual(idea.decision.precedent, 1 if history[0] == familiar else None)
                if mode == 'keep':
                    self.assertEqual((idea.pending.goal, idea.pending.frontier), ('water', ((DRINK,),)))
                else:
                    self.assertIsNone(idea.pending)
        for invalid in (replace(OLD, owner='B'), replace(OLD, tick=3)):
            with self.assertRaises(ValueError):
                PLAN.weigh(BODY, VIEW, Archive(K, (picked,)), invalid, WATER)
        for invalid in (Archive('B'), Archive(K, (replace(picked, tick=4),))):
            with self.assertRaises(ValueError):
                PLAN.weigh(BODY, VIEW, invalid, OLD, WATER)

    def test_recent_surprise_can_postpone_a_known_solution_without_banning_it(self):
        self.assertTrue(hasattr(PLAN, 'weigh'))
        miss = Episode(3, 'drink', POND, '~', 'blocked', -1, 'drank', goal='water')
        for event, mode in ((miss, 'defer'), (replace(miss, tick=2), 'adopt'),
                            (replace(miss, expected='blocked'), 'adopt'), (replace(miss, relief=0), 'adopt'),
                            (replace(miss, at=(2, 0)), 'adopt'), (replace(miss, tile='.'), 'adopt')):
            with self.subTest(event=event):
                idea = PLAN.weigh(BODY, VIEW, Archive(K, (event,)), IDLE, WATER)
                self.assertEqual(idea.decision.mode, mode)
                self.assertFalse(idea.rejected or idea.work or idea.veto)
                if mode == 'defer':
                    self.assertEqual((idea.pending.owner, idea.pending.tick, idea.pending.goal), (K, 4, 'water'))
                    self.assertEqual((idea.pending.frontier, idea.pending.tiles), (((DRINK,),), VIEW.tiles))
        denied = replace(WATER, objections=(Choice('drink', POND),))
        idea = PLAN.weigh(BODY, VIEW, Archive(K, (miss,)), IDLE, denied)
        self.assertEqual(idea.decision.mode, 'oppose')
        self.assertIsNone(idea.pending)

    def test_keeping_is_not_available_for_habits_or_disallowed_old_actions(self):
        self.assertTrue(hasattr(PLAN, 'weigh'))
        prior = Archive(K, (Episode(3, 'pick', HERE, '*', 'picked', 4, 'picked', goal='food'),))
        for thought, draft, question in ((replace(PLAN, veto=('eat',)), OLD, WATER),
                                         (PLAN, OLD, replace(WATER, objections=(EAT,))),
                                         (PLAN, replace(OLD, source='habit', aim=''), WATER)):
            result = thought.weigh(BODY, VIEW, prior, draft, question)
            self.assertEqual(result.decision.mode, 'adopt')
        unresolved = replace(PLAN, plan=()).weigh(BODY, VIEW, prior, OLD, WATER)
        self.assertIsNone(unresolved.decision)

    def test_social_consent_is_never_held_as_a_future_route(self):
        self.assertTrue(hasattr(PLAN, 'weigh'))
        offer = Choice('offer', peer='B')
        social = replace(PLAN, topic='social', plan=(replace(offer, reason='offered'),))
        prior = Archive(K, (Episode(3, 'pick', HERE, '*', 'picked', 4, 'picked', goal='food'),))
        result = social.weigh(BODY, replace(VIEW, near=('B',)), prior, OLD, Question('social', (), '', offer))
        self.assertEqual(result.decision.mode, 'keep')
        self.assertIsNone(result.pending)
