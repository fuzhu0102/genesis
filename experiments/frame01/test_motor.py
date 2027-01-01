"""匿名手写的运动组件独立检查；不串接其他部件。"""
import importlib.util
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))


class TestMotor(unittest.TestCase):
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
