"""Isolated owner control, no perception, planning, movement or feedback calls."""
from pathlib import Path
import sys
from unittest import TestCase

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from frame import Choice


class Control(TestCase):
    def test_personal_review_is_not_an_impulse_and_refusal_is_not_silence(self):
        from agenda import Question
        from control import resolve, Ballot
        from dataclasses import replace
        self.assertIn('rejected', Ballot.__dataclass_fields__)
        eat, offer = Choice('eat'), Choice('offer', peer='C')
        reviewed = Question('social', (), 'independent review', exchange=offer)
        vote = Ballot('A', 2, 'food', eat, (offer,), (), False, 'social', (), reviewed)
        self.assertEqual(resolve('A', 2, (), '', (), vote).grant, (offer,))
        wrong = replace(vote, plan=(Choice('give', peer='C'),))
        self.assertEqual(resolve('A', 2, (), '', (), wrong).grant, (eat,))
        wrong = replace(vote, plan=(Choice('offer', peer='B'),))
        self.assertEqual(resolve('A', 2, (), '', (), wrong).grant, (eat,))
        give = Choice('give', peer='C', score=5)
        refusal = replace(vote, goal='social', impulse=give, plan=(), rejected=(Choice('give', peer='C'),),
                          review=replace(reviewed, exchange=give))
        self.assertTrue(resolve('A', 2, (), '', (), refusal).stop)
        self.assertEqual(resolve('A', 2, (), '', (), replace(refusal, rejected=())).grant, (give,))
        self.assertEqual(resolve('A', 2, (), '', (), replace(refusal, rejected=(Choice('give', peer='B'),))).grant, (give,))

    def test_thinking_does_not_cancel_an_unrelated_skill(self):
        self.assertTrue((HERE / 'control.py').is_file(), 'no owner handoff')
        from control import Ballot, resolve
        underway = (Choice('move', (1, 0)), Choice('pick', (2, 0)))
        hand = Ballot('N', 5, 'food', Choice('rest'), (), (), True)
        answer = resolve('N', 5, (), 'food', underway, hand)
        self.assertIsNone(answer.grant)
        self.assertFalse(answer.stop)
        self.assertEqual(answer.source, 'skill')

    def test_rival_goals_and_revocation(self):
        from control import Ballot, resolve
        underway = (Choice('pick', (1, 0)),)
        for changed, blocked in [('rest', ()), ('food', ('pick',))]:
            vote = Ballot('N', 5, changed, Choice('rest'), (), blocked, True)
            ans = resolve('N', 5, (), 'food', underway, vote)
            self.assertEqual(ans.grant, (Choice('rest'),))
            self.assertNotEqual(ans.source, 'skill')

    def test_opposition_can_leave_no_action(self):
        from control import Ballot, resolve
        offer = Choice('offer', peer='K')
        vote = Ballot('N', 5, 'social', offer, (Choice('give', peer='K'),), ('offer',), False)
        ans = resolve('N', 5, ('give',), '', (), vote)
        self.assertTrue(ans.stop)
        self.assertEqual(ans.grant, ())

    def test_a_plan_is_a_proposal_not_a_second_controller(self):
        from control import Ballot, resolve
        plan = (Choice('move', (1, 0)), Choice('pick', (2, 0)))
        vote = Ballot('N', 5, 'food', Choice('wait'), plan, (), False)
        ans = resolve('N', 5, (), '', (), vote)
        self.assertEqual(ans.grant, plan)
        self.assertEqual(ans.source, 'thought')
        for owner, tick in [('N', 4), ('N', 6), ('K', 5)]:
            with self.assertRaises(ValueError):
                resolve(owner, tick, (), '', (), vote)

    def test_no_deferred_gift_and_no_transfer_by_momentum(self):
        from control import Ballot, resolve
        offer, give = Choice('offer', peer='Y'), Choice('give', peer='Y')
        suggestion = Ballot('N', 4, 'social', Choice('wait'), (offer, give), (), False)
        self.assertEqual(resolve('N', 4, (), '', (), suggestion).grant, (offer,))
        waiting = Ballot('N', 4, 'social', Choice('wait'), (), (), True)
        self.assertNotEqual(resolve('N', 4, (), 'social', (give,), waiting).grant, None)

    def test_slow_result_does_not_preempt_a_changed_goal(self):
        from control import Ballot, resolve
        self.assertIn('considered', Ballot.__dataclass_fields__)
        old = Ballot('N', 5, 'shelter', Choice('move', (0, 1)), (Choice('eat'),), (), False,
                     considered='food', opposition=('move',))
        decision = resolve('N', 5, (), 'food', (Choice('eat'),), old)
        self.assertEqual(decision.grant, (Choice('move', (0, 1)),))
        self.assertEqual(decision.source, 'impulse')
        self.assertIn('superseded', decision.reason)

    def test_slow_veto_applies_while_proposal_unfinished(self):
        from control import Ballot, resolve
        self.assertIn('opposition', Ballot.__dataclass_fields__)
        vote = Ballot('N', 5, 'explore', Choice('move', (0, 1)), (), (), True,
                      considered='explore', opposition=('move',))
        self.assertTrue(resolve('N', 5, (), 'explore', (Choice('move', (0, 1)),), vote).stop)

    def test_social_planning_cannot_swap_a_person_or_escalate_an_offer(self):
        from control import Ballot, resolve
        selected = Choice('take', peer='C')
        for proposal, alternative in ((selected, Choice('take', peer='B')),
                                      (Choice('offer', peer='C'), Choice('give', peer='C'))):
            vote = Ballot('N', 5, 'social', proposal, (alternative,), (), False)
            self.assertEqual(resolve('N', 5, (), '', (), vote).grant, (proposal,))

    def test_current_counterproposal_can_win_but_not_borrow_a_gift(self):
        from control import Ballot, resolve
        self.assertIn('review', Ballot.__dataclass_fields__)
        from agenda import Question
        urgent = Question('water', (), 'near dehydration')
        plan = (Choice('drink', (1, 0)),)
        hand = Ballot('A', 6, 'rest', Choice('rest'), plan, (), False, 'water', (), urgent)
        self.assertEqual(resolve('A', 6, (), '', (), hand).grant, plan)
        from dataclasses import replace
        denial = replace(hand, plan=(), pending=True, review=Question('water', (Choice('rest'),), 'conflict'))
        self.assertTrue(resolve('A', 6, (), '', (), denial).stop)
        stale = replace(hand, review=Question('food', (), 'different concern'))
        self.assertEqual(resolve('A', 6, (), '', (), stale).grant, (Choice('rest'),))
        transfer = replace(hand, plan=(Choice('give', peer='B'),))
        self.assertEqual(resolve('A', 6, (), '', (), transfer).grant, (Choice('rest'),))

    def test_fresh_objection_overrides_previous_path(self):
        from control import Ballot, resolve
        plan = (Choice('rest'),)
        vote = Ballot('N', 4, 'rest', Choice('wait'), plan, (), False)
        self.assertEqual(resolve('N', 4, (), 'rest', (Choice('move', (2, 0)),), vote).grant, plan)
