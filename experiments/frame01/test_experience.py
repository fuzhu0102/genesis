"""手写匿名单次输入；若同一刺激在相反经验下仍给出相同取舍，退回该部件。
只用标准库和小元组，写入与提议分开检查，不把任何结果当作下一份材料。
"""
from dataclasses import asdict, replace
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frame import Body, Choice, Mind, Trace, View
from effects import Effect
import experience as exp
from experience import Archive, Episode, remember

HERE = (1, 1)
EAST = (2, 1)
WEST = (0, 1)


class RememberTests(unittest.TestCase):
    def test_practice_accumulates_executed_steps_and_weakens_only_the_corrected_cue(self):
        self.assertIn('practice', Archive.__dataclass_fields__)
        b = Body('A', HERE, 0, 0)
        v = View(7, HERE, ((HERE, '.'), (WEST, '.'), (EAST, '.')), ())
        east, west = (1, 0), (-1, 0)
        plain, bridge = exp.Practice('.', east, 2), exp.Practice('=', east, 3)
        old = Archive('A', practice=(plain, bridge))
        step = Choice('move', WEST)
        went = Effect(replace(b, at=WEST, tired=1), 'moved', 7, step)
        result = remember(old, b, v, step, went, 'moved', interrupted=east)
        self.assertCountEqual(result.practice, (replace(plain, strength=1), bridge, exp.Practice('.', west, 1)))
        self.assertEqual(set(asdict(result.practice[0])), {'tile', 'stride', 'strength'})
        lost = Effect(replace(b, tired=1), 'blocked', 7, step)
        self.assertEqual(remember(old, b, v, step, lost, 'moved').practice, old.practice)
        wait = Choice('wait')
        still = Effect(b, 'still', 7, wait)
        self.assertEqual(remember(old, b, v, wait, still, 'still').practice, old.practice)
        stop = remember(old, b, v, wait, still, 'still', interrupted=east)
        self.assertEqual(stop.practice, (replace(plain, strength=1), bridge))
        forward = Choice('move', EAST)
        ok = Effect(replace(b, at=EAST, tired=1), 'moved', 7, forward)
        for strength, expected in ((1, 2), (3, 4), (4, 4)):
            given = Archive('A', practice=(replace(plain, strength=strength),))
            self.assertEqual(remember(given, b, v, forward, ok, 'moved').practice,
                             (replace(plain, strength=expected),))

    def test_only_an_executed_stride_counts_and_an_override_leaves_a_trace(self):
        b = Body('A', HERE, 1, 0)
        v = View(2, HERE, ((HERE, '.'), (WEST, '.'), (EAST, '.')), ())
        step = Choice('move', WEST)
        went = Effect(replace(b, at=WEST, tired=1), 'moved', 2, step)
        e = remember(Archive('A'), b, v, step, went, 'moved', 'explore').episodes[-1]
        self.assertEqual(getattr(e, 'stride', None), (-1, 0))
        missed = Effect(replace(b, tired=1), 'blocked', 2, step)
        self.assertIsNone(remember(Archive('A'), b, v, step, missed, 'moved').episodes[-1].stride)
        changed = remember(Archive('A'), b, v, step, went, 'moved', interrupted=(1, 0))
        self.assertEqual(changed.episodes[-1].interrupted, (1, 0))

    def test_motor_attempt_is_distinct_from_wait_and_environment_block(self):
        self.assertTrue(hasattr(exp, 'Attempt'))
        b = Body('K', HERE, 11, 10, ('fruit',))
        v = View(4, HERE, ((HERE, '.'), (EAST, '.')), ())
        eat, wait = Choice('eat'), Choice('wait')
        receipt = Effect(b, 'still', 4, wait)
        a = remember(Archive('K'), b, v, wait, receipt, 'still', '', eat, 'fatigue protection')
        self.assertEqual(a.attempts, (exp.Attempt(4, eat, (11, 0, 10, 6), 'fatigue protection'),))
        self.assertEqual(a.episodes[0].verb, 'wait')
        self.assertFalse(remember(Archive('K'), b, v, wait, receipt, 'still').attempts)
        move = Choice('move', EAST)
        env = Effect(replace(b, tired=5), 'blocked', 4, move)
        out = remember(Archive('K'), replace(b, tired=4), v, move, env, 'moved', 'explore')
        self.assertEqual(out.attempts, (exp.Attempt(4, move, (11, 0, 4, 6), ''),))
        with self.assertRaises(ValueError):
            remember(Archive('K'), b, v, move, env, 'moved', '', eat, 'fatigue protection')

    def test_personal_outcome_survives_loss_of_place_and_tick(self):
        self.assertIn('effects', exp.Gist.__dataclass_fields__)
        first = Episode(1, 'rest', WEST, '.', 'rested', 4, goal='rest', changes=(0, 0, 4, 0))
        recent = tuple(Episode(i, 'wait', HERE, '.', 'still', 0) for i in (2, 3, 4))
        b = Body('A', HERE, 0, 0, thirst=1)
        order = Choice('wait')
        saved = remember(Archive('A', (first, *recent)), b, View(5, HERE, ((HERE, '.'),), ()), order,
                         Effect(replace(b, thirst=2), 'still', 5, order), 'still')
        group, = saved.gists
        self.assertEqual(group.effects, (('rest', (0, 0, 4, 0)),))
        self.assertNotIn('at', asdict(group))
        self.assertNotIn('tick', asdict(group))

    def test_same_receipt_label_can_relieve_or_aggravate_discomfort(self):
        order = Choice('drink', EAST)
        view = View(4, HERE, ((HERE, '.'), (EAST, '~')), ())
        for thirst, sign in ((7, 1), (0, -1)):
            before = Body('A', HERE, 0, 1, thirst=thirst)
            receipt = Effect(Body('A', HERE, 0, 2), 'drank', 4, order)
            saved = remember(Archive('A'), before, view, order, receipt, 'drank')
            event, = saved.episodes
            self.assertEqual((event.tick, event.at, event.tile, event.verb, event.outcome),
                             (4, EAST, '~', 'drink', 'drank'))
            self.assertGreater(event.value * sign, 0)
            self.assertEqual(event.changes, (0, thirst, -1, 0))
            json.dumps(asdict(saved), allow_nan=False)

    def test_surprise_amplifies_actual_gain_not_predicted_result(self):
        order = Choice('take', peer='B')
        view = View(4, HERE, ((HERE, '.'),), ('B',))
        before = Body('A', HERE, 5, 0)
        receipt = Effect(Body('A', HERE, 5, 1, ('fruit',)), 'received', 4, order)
        for expected, value in (('', 4), ('received', 4), ('blocked', 8)):
            event, = remember(Archive('A'), before, view, order, receipt, expected).episodes
            self.assertEqual((event.peer, event.at, event.outcome, event.expected, event.value),
                             ('B', HERE, 'received', expected, value))

    def test_only_bound_receipts_are_admissible(self):
        b = Body('A', HERE, 0, 0)
        v = View(4, HERE, ((HERE, '.'), (EAST, '*')), ())
        order = Choice('pick', EAST)
        receipt = Effect(Body('A', HERE, 0, 1), 'blocked', 4, order)
        for bad in (replace(receipt, tick=3), replace(receipt, body=replace(b, key='B')),
                    replace(receipt, order=Choice('pick', WEST)), replace(receipt, outcome='ate'),
                    replace(receipt, body=replace(b, at=EAST))):
            with self.assertRaises(ValueError):
                remember(Archive('A'), b, v, order, bad, 'picked')
        replay = Archive('A', (Episode(4, 'wait', HERE, '.', 'still', 0),))
        for archive, view in ((Archive('B'), v), (replay, v), (Archive('A'), replace(v, at=WEST)),
                              (Archive('A'), replace(v, tiles=((HERE, '.'),)))):
            with self.assertRaises(ValueError):
                remember(archive, b, view, order, receipt, '')

    def test_forecast_depends_on_relevant_experience_not_the_last_label(self):
        self.assertTrue(hasattr(exp, 'anticipate'))
        c = Choice('take', peer='B')
        v = View(4, HERE, ((HERE, '.'),), ('B', 'C'))
        missed = Episode(1, 'take', HERE, '.', 'blocked', -1, 'received', 'B')
        unrelated = Episode(2, 'take', HERE, '.', 'received', 3, 'received', 'C')
        self.assertEqual(exp.anticipate(Archive('A', (missed, unrelated)), v, c), 'blocked')
        self.assertEqual(exp.anticipate(Archive('A', (unrelated,)), v, c), 'received')
        contrary = replace(unrelated, tick=3, peer='B')
        self.assertEqual(exp.anticipate(Archive('A', (missed, contrary)), v, c), 'received')

    def test_consolidation_retains_delayed_value_not_invented_detail(self):
        a = Archive('A', (Episode(1, 'give', HERE, '.', 'gave', -1, 'gave', 'B'),
                          Episode(2, 'drink', EAST, '~', 'drank', 7, 'drank'),
                          Episode(3, 'wait', HERE, '.', 'still', 0),
                          Episode(4, 'wait', HERE, '.', 'still', 0)))
        b = Body('A', HERE, 0, 0)
        order = Choice('wait')
        saved = remember(a, b, View(5, HERE, ((HERE, '.'),), ()), order,
                         Effect(b, 'still', 5, order), 'still')
        self.assertGreater(saved.gists[0].values[0], 0)
        self.assertNotIn('gave', json.dumps(asdict(saved)))

    def test_discard_exact_details_but_pool_similar_contexts(self):
        old = Episode(0, 'drink', EAST, '~', 'blocked', -1, 'drank')
        recent = (Episode(1, 'wait', HERE, '.', 'still', 0),
                  Episode(2, 'wait', HERE, '.', 'still', -1),
                  Episode(3, 'wait', HERE, '.', 'still', -1))
        a = Archive('A', (old, *recent), (exp.Gist('drink', '~', '', (4,)),))
        b = Body('A', HERE, 1, 0)
        order = Choice('wait')
        v = View(4, HERE, ((HERE, '.'),), ())
        saved = remember(a, b, v, order, Effect(b, 'still', 4, order), '')
        self.assertEqual(saved.episodes, (*recent, Episode(4, 'wait', HERE, '.', 'still', 0,
                                                          context=(False, False, True, False))))
        self.assertEqual(saved.gists, (exp.Gist('drink', '~', '', (4, -2)),))
        self.assertNotIn('blocked', json.dumps(asdict(saved)))
        self.assertEqual(a.episodes[0], old)


class ImpulseTests(unittest.TestCase):
    def test_practice_outlasts_the_journey_without_inventing_one(self):
        b = Body('A', HERE, 6, 1, ('fruit',))
        view = View(14, HERE, ((HERE, '.'), (EAST, '.'), (WEST, '.')), ())
        quiet = tuple(Episode(t, 'wait', HERE, '.', 'still', 0) for t in range(10, 14))
        east = exp.Practice('.', (1, 0), 2)
        west = replace(east, stride=(-1, 0))
        a = Archive('A', quiet, practice=(east,))
        result = exp.incline(a, b, Mind(), view)
        self.assertIsNotNone(result.routine)
        self.assertEqual((result.goal, result.routine.step), ('food', Choice('move', EAST)))
        self.assertEqual((result.routine.evidence, result.routine.practice), ((), east))
        for cues in ((), (replace(east, strength=1),), (replace(east, tile='='),), (east, west), (west, east)):
            self.assertIsNone(exp.incline(replace(a, practice=cues), b, Mind(), view).routine)
        dominant = replace(a, practice=(east, replace(west, strength=3)))
        self.assertEqual(exp.incline(dominant, b, Mind(), view).routine.step.target, WEST)
        self.assertIsNone(exp.incline(a, b, Mind(veto=('move',)), view).routine)
        self.assertIsNone(exp.incline(a, b, Mind(), replace(view, occupied=(EAST,))).routine)
        for change in (replace(quiet[-1], interrupted=(1, 0)),
                       Episode(13, 'move', EAST, '.', 'blocked', -1, 'moved'),
                       Episode(13, 'move', HERE, '.', 'moved', -1, stride=(-1, 0))):
            self.assertIsNone(exp.incline(replace(a, episodes=quiet[:-1]+(change,)), b, Mind(), view).routine)
        barrier = exp.Attempt(11, Choice('move', EAST), (0, 0, 10, 6), 'fatigue protection')
        self.assertIsNone(exp.incline(replace(a, attempts=(barrier,)), b, Mind(), view).routine)
        self.assertIsNotNone(exp.incline(replace(a, attempts=(replace(barrier, tick=8),)), b, Mind(), view).routine)
        # A recent step corroborates the same tendency; it does not count twice.
        single = Episode(13, 'move', HERE, '.', 'moved', -1, stride=(1, 0))
        for level, active in ((1, False), (2, True)):
            given = Archive('A', quiet[:-1]+(single,), practice=(replace(east, strength=level),))
            self.assertEqual(bool(exp.incline(given, b, Mind(), view).routine), active)

    def test_unexpected_obstruction_conditions_only_the_seen_approach(self):
        b = Body('A', HERE, 0, 1)
        view = View(4, HERE, ((HERE, '.'), (EAST, '.'), (WEST, '.')), ('B',))
        loss = Episode(1, 'move', EAST, '.', 'blocked', -1, 'moved', context=(True, False, False, False))
        self.assertIn('flinch', exp.Impulse.__dataclass_fields__)
        self.assertEqual(exp.incline(Archive('A', (loss,)), b, Mind(), view).flinch,
                         exp.Flinch('A', 4, EAST, 1))
        for event, seen in ((replace(loss, expected='blocked'), view), (replace(loss, relief=0), view),
                            (replace(loss, outcome='moved'), view), (loss, replace(view, near=())),
                            (loss, replace(view, tiles=((HERE, '.'), (WEST, '.'))))):
            self.assertIsNone(exp.incline(Archive('A', (event,)), b, Mind(), seen).flinch)
        for later in (replace(loss, tick=3, outcome='moved'), replace(loss, tick=3, expected='blocked')):
            self.assertIsNone(exp.incline(Archive('A', (loss, later)), b, Mind(), view).flinch)
        attempt = exp.Attempt(3, Choice('move', EAST), (0, 0, 1, 6), 'conditioned pause')
        self.assertIsNone(exp.incline(Archive('A', (loss,), attempts=(attempt,)), b, Mind(), view).flinch)

    def test_an_unfinished_question_primes_a_visible_cue_without_granting_it(self):
        from planning import Work
        import inspect
        self.assertIn('focus', inspect.signature(exp.incline).parameters)
        b = Body('A', HERE, 0, 2, thirst=2)
        v = View(5, HERE, ((HERE, '.'), (EAST, '~')), ())
        old = Work('A', 4, 'water', HERE, ((Choice('move', WEST),),))
        self.assertEqual(exp.incline(Archive('A'), b, Mind(), v).goal, 'rest')
        alert = exp.incline(Archive('A'), b, Mind(), v, old)
        self.assertEqual(alert.goal, 'water')
        self.assertIsNone(alert.routine)
        self.assertEqual(exp.incline(Archive('A'), b, Mind(), replace(v, tiles=((HERE, '.'),)), old).goal, 'rest')
        for other in (replace(old, owner='B'), replace(old, tick=5), replace(old, tick=2)):
            with self.assertRaises(ValueError):
                exp.incline(Archive('A'), b, Mind(), v, other)

    def test_practice_evokes_a_relative_step_even_when_attention_is_elsewhere(self):
        self.assertIn('stride', Episode.__dataclass_fields__)
        b = Body('A', (2, 0), 8, 2, ('fruit',))
        view = View(4, b.at, ((b.at, '.'), ((3, 0), '.')), ())
        first = Episode(0, 'move', (1, 0), '.', 'moved', -1, stride=(1, 0))
        second = replace(first, tick=2, at=b.at)
        history = Archive('A', (first, second))
        urge = exp.incline(history, b, Mind(), view)
        self.assertEqual(urge.goal, 'food')
        self.assertEqual(urge.routine.step, Choice('move', (3, 0)))
        self.assertEqual(urge.routine.evidence, (0, 2))
        for changed in ((first,), (first, replace(second, outcome='blocked')),
                        (first, replace(second, stride=(-1, 0))),
                        (first, second, Episode(3, 'rest', b.at, '.', 'rested', 2, interrupted=(1, 0)))):
            self.assertIsNone(exp.incline(Archive('A', changed), b, Mind(), view).routine)
        for other in (replace(view, occupied=((3, 0),)), replace(view, tiles=((b.at, '.'), ((3, 0), '~')))):
            self.assertIsNone(exp.incline(history, b, Mind(), other).routine)
        self.assertIsNone(exp.incline(history, b, Mind(veto=('move',)), view).routine)

    def test_same_cue_opposite_experiences_change_action_attention_and_emotion(self):
        b = Body('A', HERE, 1, 2, thirst=1)
        v = View(5, HERE, ((HERE, '.'), (EAST, '~')), ())
        good = Archive('A', (Episode(1, 'drink', EAST, '~', 'drank', 6),))
        bad = Archive('A', (Episode(1, 'drink', EAST, '~', 'drank', -1),))
        approach = exp.incline(good, b, Mind(), v)
        avoid = exp.incline(bad, b, Mind(), v)
        self.assertEqual((approach.owner, approach.tick, approach.goal), ('A', 5, 'water'))
        self.assertEqual((approach.proposal.verb, approach.proposal.target), ('drink', EAST))
        self.assertEqual((avoid.proposal.verb, avoid.goal), ('rest', 'rest'))
        self.assertNotEqual(approach.attention, avoid.attention)
        self.assertNotEqual(approach.emotion, avoid.emotion)
        self.assertEqual(avoid.lessons, ('drink:drank@2,1',))
        self.assertTrue(avoid.recall)
        json.dumps(asdict(avoid), allow_nan=False)

    def test_reconstruct_from_gist_without_inventing_event_or_location(self):
        b = Body('A', HERE, 0, 2, thirst=1)
        v = View(5, HERE, ((HERE, '.'), (WEST, '~')), ())
        for values, goal in (((4, 6), 'water'), ((-2, -1), 'rest')):
            gist = exp.Gist('drink', '~', '', values)
            result = exp.incline(Archive('A', (), (gist,)), b, Mind(), v)
            self.assertEqual(result.goal, goal)
            self.assertEqual(result.lessons, ())
            self.assertIn('概括', result.recall[0])
            self.assertNotIn('drank', result.recall[0])
        similar = Archive('A', (Episode(1, 'drink', EAST, '~', 'drank', 5),))
        result = exp.incline(similar, b, Mind(), v)
        self.assertEqual(result.proposal.target, WEST)
        self.assertIn('类比', result.recall[0])
        self.assertEqual(result.lessons, ('drink:drank@2,1',))

    def test_offering_is_initiative_not_delivery_or_consent(self):
        b = Body('A', HERE, 0, 0, ('fruit',))
        v = View(5, HERE, ((HERE, '.'),), ('B',))
        opening = exp.incline(Archive('A'), b, Mind(), v)
        self.assertEqual((opening.goal, opening.proposal.verb, opening.proposal.peer),
                         ('social', 'offer', 'B'))
        offered = Trace(4, HERE, 'offer', 'offered', 'B')
        reconsider = exp.incline(Archive('A'), b, Mind(past=(offered,), veto=('give',)), v)
        self.assertEqual(reconsider.proposal.verb, 'wait')
        self.assertNotIn(Choice('give', peer='B'), reconsider.exchanges)
        unseen = exp.incline(Archive('A'), b, Mind(past=(offered,)), replace(v, near=()))
        self.assertEqual(unseen.proposal.verb, 'wait')

    def test_later_outcomes_change_value_without_rewriting_the_gift(self):
        # The earlier exchange and current stimulus are identical. A later
        # gain or injury, not a designer's reward for sharing, changes its value.
        b = Body('A', HERE, 0, 1, ('fruit',))
        v = View(7, HERE, ((HERE, '.'), (EAST, '.')), ('B',))
        m = Mind(past=(Trace(6, HERE, 'offer', 'offered', 'B'),))
        handover = Episode(2, 'give', HERE, '.', 'gave', -1, 'gave', 'B')
        later = Episode(3, 'drink', WEST, '~', 'drank', 7, 'drank')
        costly = Episode(3, 'wait', HERE, '.', 'still', -8, 'still')
        favorable = exp.incline(Archive('A', (handover, later)), b, m, v)
        adverse = exp.incline(Archive('A', (handover, costly)), b, m, v)
        self.assertEqual(favorable.proposal.verb, 'give')
        self.assertNotEqual(adverse.proposal.verb, 'give')
        self.assertIn('后续', ' '.join(favorable.recall))
        self.assertEqual(handover.value, -1)

    def test_which_cue_matters_depends_on_personal_contrasts(self):
        self.assertIn('context', Episode.__dataclass_fields__)
        b = Body('A', HERE, 0, 2, thirst=2)
        v = View(8, HERE, ((HERE, '.'), (EAST, '~')), ('B',))
        # Four same-site observations, equal overall gains and losses. In
        # one history crowding separates the outcomes; in another it does not.
        def case(tick, crowd, tired, gain):
            return Episode(tick, 'drink', EAST, '~', 'drank' if gain > 0 else 'blocked', gain,
                           context=(crowd, tired, False, True))
        crowd = Archive('A', (case(0, False, False, 4), case(2, False, True, 4),
                              case(4, True, False, -2), case(6, True, True, -2)))
        fatigue = Archive('A', (case(0, False, False, -2), case(2, False, True, 4),
                                case(4, True, False, -2), case(6, True, True, 4)))
        avoid = exp.incline(crowd, b, Mind(), v)
        seek = exp.incline(fatigue, b, Mind(), v)
        alone = exp.incline(crowd, b, Mind(), replace(v, near=()))
        self.assertEqual((avoid.goal, seek.goal, alone.goal), ('rest', 'water', 'water'))
        self.assertIn('近邻', ' '.join(avoid.recall))
        self.assertIn('疲劳', ' '.join(seek.recall))
        self.assertEqual(avoid.lessons, ('drink:blocked@2,1',)*2)
        pool = exp.Gist('drink', '~', '', (4, 4, -2, -2), tuple(t.context for t in crowd.episodes))
        inferred = exp.incline(Archive('A', (), (pool,)), b, Mind(), v)
        self.assertEqual(inferred.goal, 'rest')
        self.assertIn('近邻', ' '.join(inferred.recall))
        self.assertFalse(inferred.lessons)

    def test_reject_specific_invitation_not_every_visible_peer(self):
        b = Body('A', HERE, 1, 0)
        v = View(5, HERE, ((HERE, '.'),), ('B', 'C'))
        bad = Archive('A', (Episode(1, 'take', HERE, '.', 'blocked', -1, 'received', 'B'),))
        good = Archive('A', (Episode(1, 'take', HERE, '.', 'received', 3, 'received', 'B'),))
        refuse = exp.incline(bad, b, Mind(inbox=('B',)), v)
        accept = exp.incline(good, b, Mind(inbox=('B',)), v)
        other = exp.incline(bad, b, Mind(inbox=('B', 'C')), v)
        stale = exp.incline(good, b, Mind(inbox=('D',)), v)
        self.assertIn(Choice('take', peer='B'), refuse.exchanges)
        self.assertEqual((refuse.proposal.verb, refuse.aversion), ('wait', ('take',)))
        self.assertEqual(refuse.lessons, ('take:blocked@1,1',))
        self.assertEqual((accept.proposal.verb, accept.proposal.peer), ('take', 'B'))
        self.assertEqual((other.proposal.peer, other.aversion), ('C', ()))
        self.assertEqual(stale.proposal.verb, 'wait')

    def test_explore_novel_free_visible_one_step_even_without_request(self):
        b = Body('A', HERE, 0, 0)
        v = View(5, HERE, ((HERE, '.'), (EAST, '.'), (WEST, '.'), ((1, 0), '!'),
                          ((1, 2), '.'), ((3, 1), '.')), (), ((1, 2),))
        m = Mind(past=(Trace(3, WEST, 'move', 'moved'), Trace(4, HERE, 'move', 'moved')))
        result = exp.incline(Archive('A'), b, m, v)
        self.assertEqual((result.goal, result.proposal.verb, result.proposal.target),
                         ('explore', 'move', EAST))
        vetoed = exp.incline(Archive('A'), b, Mind(veto=('move',)), v)
        self.assertEqual(vetoed.proposal.verb, 'wait')
        trapped = exp.incline(Archive('A'), b, m, replace(v, occupied=(EAST, WEST, (1, 2))))
        self.assertEqual(trapped.proposal.verb, 'wait')

    def test_hunger_reopens_choice_after_an_offer_and_without_inventory(self):
        v = View(5, HERE, ((HERE, '.'), (EAST, '*')), ('B',))
        m = Mind(past=(Trace(4, HERE, 'offer', 'offered', 'B'),))
        for hunger, bag, goal, verb in ((6, (), 'food', 'pick'), (6, ('fruit',), 'food', 'eat'),
                                        (0, ('fruit',), 'social', 'give')):
            result = exp.incline(Archive('A'), Body('A', HERE, hunger, 0, bag), m if bag else Mind(), v)
            self.assertEqual((result.goal, result.proposal.verb), (goal, verb))
            self.assertEqual(result.proposal.peer, 'B' if verb == 'give' else '')
            self.assertEqual(result.proposal.target, EAST if verb == 'pick' else None)
            if bag and hunger:
                self.assertIn(Choice('give', peer='B'), result.exchanges)

    def test_danger_is_salient_but_other_motives_remain(self):
        v = View(5, HERE, ((HERE, '!'), (EAST, '.'), (WEST, '!')), ())
        b = Body('A', HERE, 0, 2)
        flee = exp.incline(Archive('A'), b, Mind(), v)
        self.assertEqual((flee.goal, flee.proposal.verb, flee.proposal.target),
                         ('shelter', 'move', EAST))
        self.assertEqual(flee.emotion, '警觉')
        blocked = exp.incline(Archive('A'), b, Mind(veto=('move',)), v)
        self.assertEqual((blocked.goal, blocked.proposal.verb), ('rest', 'rest'))
        stay = exp.incline(Archive('A'), replace(b, tired=12), Mind(), v)
        self.assertEqual(stay.goal, 'rest')
        self.assertIn('shelter', stay.alternatives)

    def test_unexpected_setback_briefly_dampens_unrelated_exploration(self):
        b = Body('A', HERE, 1, 1)
        v = View(5, HERE, ((HERE, '.'), (EAST, '.')), ())
        surprise = Archive('A', (Episode(4, 'pick', WEST, '*', 'blocked', -1, 'picked'),))
        predicted = Archive('A', (Episode(4, 'pick', WEST, '*', 'blocked', -1, 'blocked'),))
        recent = exp.incline(surprise, b, Mind(), v)
        familiar = exp.incline(predicted, b, Mind(), v)
        faded = exp.incline(surprise, b, Mind(), replace(v, tick=9))
        self.assertEqual((recent.emotion, recent.goal), ('戒备', 'rest'))
        self.assertEqual((familiar.emotion, familiar.goal), ('平静', 'explore'))
        self.assertEqual((faded.emotion, faded.goal), ('平静', 'explore'))
        self.assertIn('余波', recent.recall[0])

    def test_visible_but_distant_need_draws_attention_without_remote_action(self):
        b = Body('A', HERE, 6, 0)
        v = View(5, HERE, ((HERE, '.'), (WEST, '.'), (EAST, '.'), ((3, 1), '*')), ())
        result = exp.incline(Archive('A'), b, Mind(), v)
        self.assertEqual((result.goal, result.proposal.verb, result.proposal.target),
                         ('food', 'move', EAST))
        vetoed = exp.incline(Archive('A'), b, Mind(veto=('pick',)), v)
        self.assertEqual(vetoed.goal, 'explore')
        occupied = exp.incline(Archive('A'), b, Mind(), replace(v, occupied=(EAST,)))
        self.assertNotEqual(occupied.proposal.target, EAST)

    def test_hunger_can_focus_on_a_resource_even_without_a_ready_step(self):
        # An intervening tree makes instant gratification impossible.
        b = Body('A', HERE, 6, 0)
        v = View(5, HERE, ((HERE, '.'), (EAST, 'T'), ((3, 1), '*')), ())
        urge = exp.incline(Archive('A'), b, Mind(), v)
        self.assertEqual((urge.goal, urge.proposal.verb), ('food', 'wait'))
        self.assertNotEqual(exp.incline(Archive('A'), b, Mind(veto=('pick',)), v).goal, 'food')

    def test_cannot_use_foreign_unordered_or_future_evidence(self):
        b = Body('A', HERE, 0, 0)
        v = View(5, HERE, ((HERE, '.'), (WEST, '.')), ())
        t = Episode(4, 'wait', HERE, '.', 'still', 0)
        for a, m in ((Archive('B'), Mind()), (Archive('A', (t, t)), Mind()),
                     (Archive('A', (replace(t, tick=5),)), Mind()),
                     (Archive('A'), Mind(past=(Trace(5, WEST, 'move', 'moved'),)))):
            with self.assertRaises(ValueError):
                exp.incline(a, b, m, v)

    def test_recognize_a_visible_counterexample_before_it_is_reachable(self):
        old = Episode(1, 'pick', (3, 1), '*', 'blocked', -1, 'picked')
        b = Body('A', HERE, 6, 1)
        v = View(5, HERE, ((HERE, '.'), (EAST, '.'), ((3, 1), '*')), ())
        result = exp.incline(Archive('A', (old,)), b, Mind(), v)
        self.assertEqual(result.lessons, ('pick:blocked@3,1',))
        self.assertTrue(any('blocked' in r for r in result.recall))
        self.assertNotEqual(result.proposal.target, (3, 1))
