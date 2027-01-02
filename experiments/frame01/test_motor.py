"""匿名手写的运动组件独立检查；不串接其他部件。"""
import importlib.util
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))


class TestMotor(unittest.TestCase):
    def test_ground_fruit_is_in_reach_for_both_new_and_continuing_instructions(self):
        from frame import Body, Mind, View, Choice
        from motor import Skill, dispatch
        b = Body('A', (1, 0), 6, 1)
        v = View(2, b.at, ((b.at, '.'), ((2, 0), '*')), ('B',), ((2, 0),))
        pick = Choice('pick', (2, 0))
        prior = Skill('A', (pick, Choice('eat')), last_tick=1)
        for grant in (None, (pick,)):
            self.assertEqual(dispatch(b, Mind(), v, prior, grant, False).order, pick)
        step = Choice('move', (2, 0))
        self.assertEqual(dispatch(b, Mind(), v, prior, (step,), False).order, Choice('wait'))

    def test_conditioned_pause_neither_retargets_nor_depends_on_a_thought(self):
        from frame import Body, Mind, View, Choice
        import inspect, motor, experience
        self.assertIn('flinch', inspect.signature(motor.dispatch).parameters)
        b = Body('A', (1, 0), 0, 1)
        v = View(4, b.at, (((0, 0), '.'), ((1, 0), '.'), ((2, 0), '.')), ('B',))
        east, west = Choice('move', (2, 0)), Choice('move', (0, 0))
        prior = motor.Skill('A', (east,), last_tick=3)
        startle = experience.Flinch('A', 4, east.target, 1)
        for path in (None, (east,)):
            r = motor.dispatch(b, Mind(), v, prior, path, False, startle)
            self.assertEqual((r.order, r.reason), (Choice('wait'), 'conditioned pause'))
        self.assertEqual(motor.dispatch(b, Mind(), v, prior, (west,), False, startle).order, west)
        self.assertEqual(motor.dispatch(b, Mind(), v, prior, None, False).order, east)
        with self.assertRaises(ValueError):
            motor.dispatch(b, Mind(), v, prior, None, False, experience.Flinch('B', 4, east.target, 1))

    def test_even_an_offer_cannot_be_inherited_or_bundled(self):
        from frame import Body, Mind, View, Choice
        import motor
        b = Body('A', (0, 0), 0, 0, ('fruit',))
        view = View(2, b.at, ((b.at, '.'),), ('B',))
        offer = Choice('offer', peer='B')
        old = motor.Skill('A', (offer,), last_tick=1)
        for grant in (None, (offer, Choice('give', peer='B'))):
            self.assertEqual(motor.dispatch(b, Mind(), view, old, grant, False).order.verb, 'wait')
        self.assertEqual(motor.dispatch(b, Mind(), view, old, (offer,), False).order, offer)

    def test_motor_exports_contract(self):
        self.assertIsNotNone(importlib.util.find_spec('motor'))

    def test_confirm_advances_handwritten_pending_action(self):
        from frame import Body, Choice
        from effects import Effect
        import motor
        move = Choice('move', (1, 0))
        rest = Choice('rest')
        pending = motor.Skill('a', (move, rest), move, 3, 3)
        effect = Effect(Body('a', (1, 0), 0, 1), 'moved', 3, move)
        result = motor.confirm(pending, effect)
        self.assertEqual(result.remaining, (rest,))
        self.assertIsNone(result.pending)
        self.assertEqual(result.last_tick, 3)

    def test_confirm_rejects_unbound_receipts_and_interrupts_blocked(self):
        from frame import Body, Choice
        from effects import Effect
        import motor
        move, rest = Choice('move', (1, 0)), Choice('rest')
        state = motor.Skill('a', (move, rest), move, 3, 3)
        for body, tick, order in ((Body('b', (0, 0), 0, 0), 3, move),
                                  (Body('a', (0, 0), 0, 0), 4, move),
                                  (Body('a', (0, 0), 0, 0), 3, rest)):
            with self.subTest(body=body, tick=tick, order=order):
                with self.assertRaises(ValueError):
                    motor.confirm(state, Effect(body, 'blocked', tick, order))
        with self.assertRaises(ValueError):
            motor.confirm(motor.Skill('a'), Effect(Body('a', (0, 0), 0, 0), 'moved', 3, move))
        blocked = motor.confirm(state, Effect(Body('a', (0, 0), 0, 0), 'blocked', 3, move))
        self.assertEqual(blocked.remaining, ())
        self.assertIsNone(blocked.pending)

    def test_continue_stop_and_pending_interruption(self):
        from frame import Body, Mind, View, Choice
        import motor
        b = Body('a', (0, 0), 0, 0)
        v = View(4, (0, 0), (((0, 0), '.'), ((1, 0), '.')), ())
        move = Choice('move', (1, 0))
        continued = motor.dispatch(b, Mind(), v, motor.Skill('a', (move,), last_tick=3), None, False)
        self.assertEqual(continued.order, move)
        stopped = motor.dispatch(b, Mind(), v, motor.Skill('a', (move,), last_tick=3), None, True)
        self.assertEqual(stopped.order.verb, 'wait')
        self.assertEqual(stopped.skill.remaining, ())
        waiting = motor.dispatch(b, Mind(), v, motor.Skill('a', (move,), move, 3, 3), None, False)
        self.assertEqual(waiting.order.verb, 'wait')
        self.assertEqual(waiting.skill.pending_tick, 3)

    def test_protection_blocks_unusable_or_unapproved_actions(self):
        from frame import Body, Mind, View, Choice
        import motor
        b = Body('a', (0, 0), 0, 0)
        tiles = (((0, 0), '.'), ((1, 0), '.'), ((0, 1), '!'), ((-1, 0), '~'))
        cases = [
            (b, Mind(veto=('move',)), View(4, b.at, tiles, ()), Choice('move', (1, 0))),
            (b, Mind(), View(4, b.at, tiles, (), ((1, 0),)), Choice('move', (1, 0))),
            (b, Mind(), View(4, b.at, tiles, ()), Choice('move', (0, 1))),
            (b, Mind(), View(4, b.at, tiles, ()), Choice('move', (2, 0))),
            (b, Mind(), View(4, b.at, tiles, ()), Choice('move', (-1, 0))),
            (Body('a', (0, 0), 0, 10), Mind(), View(4, b.at, tiles, ()), Choice('move', (1, 0))),
            (b, Mind(), View(4, b.at, tiles, ()), Choice('eat')),
            (b, Mind(), View(4, b.at, tiles, ()), Choice('give', peer='b')),
        ]
        for body, mind, view, action in cases:
            with self.subTest(action=action, body=body, mind=mind, view=view):
                result = motor.dispatch(body, mind, view, motor.Skill('a'), (action,), False)
                self.assertEqual(result.order.verb, 'wait')
                self.assertEqual(result.skill.remaining, ())

    def test_stop_does_not_erase_already_dispatched_pending_receipt(self):
        from frame import Body, Mind, View, Choice
        import motor
        move, rest = Choice('move', (1, 0)), Choice('rest')
        b = Body('a', (0, 0), 0, 0)
        v = View(4, b.at, (((0, 0), '.'),), ())
        state = motor.Skill('a', (move, rest), move, 3, 3)
        result = motor.dispatch(b, Mind(), v, state, None, True)
        self.assertEqual(result.order.verb, 'wait')
        self.assertEqual(result.skill.pending, move)
        self.assertTrue(result.skill.cancelled)
        self.assertEqual(result.skill.remaining, (move,))
        self.assertEqual(result.skill.last_tick, 4)

    def test_cancelled_handwritten_pending_confirm_clears_remaining(self):
        from frame import Body, Choice
        from effects import Effect
        import motor
        move = Choice('move', (1, 0))
        state = motor.Skill('a', (move,), move, 3, 4, cancelled=True)
        effect = Effect(Body('a', (1, 0), 0, 0), 'moved', 3, move)
        result = motor.confirm(state, effect)
        self.assertEqual(result.remaining, ())
        self.assertIsNone(result.pending)
        self.assertEqual(result.last_tick, 4)

    def test_transfers_need_single_current_approval(self):
        from frame import Body, Mind, View, Choice
        import motor
        b = Body('a', (0, 0), 0, 0, ('fruit',))
        v = View(4, b.at, (((0, 0), '.'),), ('b',))
        give = Choice('give', peer='b')
        approved = motor.dispatch(b, Mind(), v, motor.Skill('a'), (give,), False)
        self.assertEqual(approved.order, give)
        inherited = motor.dispatch(b, Mind(), v, motor.Skill('a', (give,), last_tick=3), None, False)
        self.assertEqual(inherited.order.verb, 'wait')
        bundled = motor.dispatch(b, Mind(), v, motor.Skill('a'), (give, Choice('rest')), False)
        self.assertEqual(bundled.order.verb, 'wait')
        take = Choice('take', peer='b')
        approved_take = motor.dispatch(b, Mind(inbox=('b',)), v, motor.Skill('a'), (take,), False)
        self.assertEqual(approved_take.order, take)

    def test_confirm_rejects_impossible_wait_failure(self):
        from frame import Body, Choice
        from effects import Effect
        import motor
        order = Choice('wait')
        state = motor.Skill('a', (order,), order, 2, 2)
        with self.assertRaises(ValueError):
            motor.confirm(state, Effect(Body('a', (0, 0), 0, 0), 'blocked', 2, order))

    def test_approved_move_is_dispatched_once(self):
        from frame import Body, Mind, View, Choice
        import motor
        b = Body('a', (0, 0), 0, 0)
        v = View(3, (0, 0), (((0, 0), '.'), ((1, 0), '.')), ())
        move = Choice('move', (1, 0))
        motion = motor.dispatch(b, Mind(), v, motor.Skill('a'), (move,), False)
        self.assertEqual(motion.order, move)
        self.assertEqual(motion.skill.remaining, (move,))
        self.assertEqual(motion.skill.pending, move)


if __name__ == '__main__':
    unittest.main()
