"""Memory receives handwritten observations and feedback. No sense or forecast call."""
import importlib.util
import unittest
from perception import Body, View


class Personal(unittest.TestCase):
    def test_no_act_is_not_wait_and_still_has_personal_consequences(self):
        self.assertIsNotNone(importlib.util.find_spec('personal'), 'missing individual record')
        from personal import Memory, Act, Receipt, remember
        here = (1, 0)
        view = View(3, Body('P', here, 4, 1, 1, 5, ()), ((here, '.', 'P'),), ())
        after = Body('P', here, 5, 1, 1, 5, ())
        for act in (None, Act('wait')):
            received = Receipt(3, act, after, 'still', ('X',))
            stored = remember(Memory('P'), view, received)
            event, = stored.events
            self.assertEqual(event.before, view)
            self.assertEqual(event.actual, act)
            self.assertEqual(event.change.delta, (1, 0, 0, 0))
            self.assertEqual(event.change.heard, ('X',))

    def test_location_and_inventory_not_reduced_to_reward(self):
        from personal import Memory, Act, Receipt, remember
        before = Body('P', (0, 0), 4, 1, 1, 5, ('a', 'a', 'b'))
        after = Body('P', (0, 0), 4, 1, 2, 5, ('a', 'b', 'c'))
        for neighbor in ('R', 'S', '', None):
            v = View(1, before, (((0, 0), '.', 'P'), ((1, 0), '*', neighbor)), ())
            r = Receipt(1, Act('shape'), after, 'changed', ())
            event, = remember(Memory('P'), v, r).events
            self.assertEqual(event.before.cells[1][-1], neighbor)
            self.assertEqual(event.change.stock, (('a', -1), ('c', 1)))
            self.assertEqual(event.change.delta, (0, 0, 1, 0))

    def test_source_boundaries(self):
        from personal import Memory, Act, Receipt, remember
        b = Body('Q', (1, 0), 4, 1, 1, 5, ())
        v = View(3, b, (((1, 0), '.', 'Q'),), ())
        for owner, tick, after in [('X', 3, b), ('Q', 3.0, b), ('Q', 2, b),
                                   ('Q', 3, Body('P', (1, 0), 4, 1, 1, 5, ()) )]:
            with self.subTest(owner=owner, tick=tick), self.assertRaises(ValueError):
                remember(Memory(owner), v, Receipt(tick, Act('wait'), after, 'still', ()))
