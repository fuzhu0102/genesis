"""Memory receives handwritten observations and feedback. No sense or forecast call."""
import importlib.util
import unittest
from perception import Body, View


class Personal(unittest.TestCase):
    def test_an_unaddressed_name_cannot_become_a_personal_consequence(self):
        from personal import Memory, Receipt, remember
        b = Body('P', (0, 0), 1, 2, 1, 5, ())
        v = View(3, b, (((0, 0), '.', 'P'),), (), (0, 0))
        with self.assertRaises(ValueError):
            remember(Memory('P'), v, Receipt(3, None, b, 'still', ('X',)))

    def test_bind_before_and_after_deliveries_without_requiring_sight(self):
        from dataclasses import replace
        from perception import Delivery
        from personal import Memory, Receipt, Event, Change, remember
        b = Body('P', (0, 0), 1, 2, 1, 5, ())
        early = Delivery('X', 'P', 'north', 1, 3, 'before')
        late = Delivery('Y', 'P', 'east', 3, 3, 'after')
        v = View(3, b, (((0, 0), '.', 'P'), ((1, 0), '.', ''), ((2, 0), '.', '')), (early,), (2, 0))
        r = Receipt(3, None, b, 'still', (late,))
        event, = remember(Memory('P'), v, r).events
        self.assertEqual(event.before.heard, (('X', 'north'),))
        self.assertEqual(event.change.heard, (('Y', 'east'),))
        self.assertEqual(event.arrivals, (late,))
        for note in (early, replace(late, recipient='X'), replace(late, arrived=4)):
            with self.subTest(note=note), self.assertRaises(ValueError):
                remember(Memory('P'), v, replace(r, arrivals=(note,)))
        for fields in (dict(sent=4), dict(speaker='P')):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                replace(late, **fields)
        with self.assertRaises(ValueError):
            Event(v, None, Change('still', (0, 0, 0, 0), heard=(('X', 'north'),)), (late,))

    def test_only_attainable_readings_can_be_reported_as_past_facts(self):
        from personal import Change, Event
        b = Body('Q', (0, 0), 0, 1, 0, 3, ('a', 'a'))
        v = View(1, b, (((0, 0), '.', 'Q'),), (), (0, 0))
        zero = (0, 0, 0, 0)
        for change in (Change('x', zero, (('b', -1),)), Change('x', zero, (('a', -3),)),
                       Change('x', zero, shift=(-1, 0)), Change('x', zero, shift=(0, -1)),
                       Change('x', (-1, 0, 0, 0)), Change('x', (0, 0, 0, -4))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                Event(v, None, change)
        valid = Change('x', (0, -1, 0, -3), (('a', -2),))
        self.assertEqual(Event(v, None, valid).change, valid)

    def test_no_act_is_not_wait_and_still_has_personal_consequences(self):
        self.assertIsNotNone(importlib.util.find_spec('personal'), 'missing individual record')
        from perception import Delivery
        from personal import Memory, Act, Receipt, remember
        here = (1, 0)
        view = View(3, Body('P', here, 4, 1, 1, 5, ()),
                    (((0, 0), '.', ''), (here, '.', 'P'), ((2, 0), '.', ''), ((3, 0), '.', '')), (), (3, 0))
        after = Body('P', here, 5, 1, 1, 5, ())
        for act in (None, Act('wait')):
            received = Receipt(3, act, after, 'still', (Delivery('X', 'P', 'east', 2, 3, 'after'),))
            stored = remember(Memory('P'), view, received)
            event, = stored.events
            self.assertEqual(event.before, view)
            self.assertEqual(event.actual, act)
            self.assertEqual(event.change.delta, (1, 0, 0, 0))
            self.assertEqual(event.change.heard, (('X', 'east'),))

    def test_location_and_inventory_not_reduced_to_reward(self):
        from personal import Memory, Act, Receipt, remember
        before = Body('P', (0, 0), 4, 1, 1, 5, ('a', 'a', 'b'))
        after = Body('P', (0, 0), 4, 1, 2, 5, ('a', 'b', 'c'))
        for neighbor in ('R', 'S', '', None):
            v = View(1, before, (((0, 0), '.', 'P'), ((1, 0), '*', neighbor)), (), (1, 0))
            r = Receipt(1, Act('shape'), after, 'changed', ())
            event, = remember(Memory('P'), v, r).events
            self.assertEqual(event.before.cells[1][-1], neighbor)
            self.assertEqual(event.change.stock, (('a', -1), ('c', 1)))
            self.assertEqual(event.change.delta, (0, 0, 1, 0))

    def test_source_boundaries(self):
        from personal import Memory, Act, Receipt, remember
        b = Body('Q', (1, 0), 4, 1, 1, 5, ())
        v = View(3, b, (((0, 0), '.', ''), ((1, 0), '.', 'Q')), (), (1, 0))
        for owner, tick, after in [('X', 3, b), ('Q', 3.0, b), ('Q', 2, b),
                                   ('Q', 3, Body('P', (1, 0), 4, 1, 1, 5, ()) )]:
            with self.subTest(owner=owner, tick=tick), self.assertRaises(ValueError):
                remember(Memory(owner), v, Receipt(tick, Act('wait'), after, 'still', ()))
