"""One sensory read per example. No memory, prediction, decision or execution."""
import importlib.util
import unittest


class Perception(unittest.TestCase):
    def test_distinguish_visible_unoccupied_unidentified_and_unseen(self):
        self.assertIsNotNone(importlib.util.find_spec('perception'), 'missing local sensory boundary')
        from perception import Body, sense
        body = Body('Q', (1, 0), 1, 2, 0, 6, ())
        # Only the contact layer: no access to anyone else's plans or stock.
        view = sense(8, body, ('...*.',), (((2, 0), None), ((4, 0), 'R')), ('P',))
        self.assertEqual(view.cells, (((0, 0), '.', ''), ((1, 0), '.', 'Q'), ((2, 0), '.', None)))
        self.assertEqual(view.heard, ('P',))
        self.assertNotIn('R', repr(view.cells))
        self.assertNotIn((3, 0), dict((cell, tile) for cell, tile, _ in view.cells))
        day = sense(6, body, ('...*.',), (((2, 0), 'R'),), ())
        self.assertEqual(day.cells[-2:], (((2, 0), '.', 'R'), ((3, 0), '*', '')))

    def test_distant_difference_does_not_change_this_observation(self):
        from perception import Body, sense
        body = Body('Q', (0, 0), 1, 2, 0, 6, ())
        first = sense(1, body, ('...*',), (((3, 0), 'R'),), ())
        other = sense(1, body, ('...+',), (), ())
        self.assertEqual(first, other)

    def test_no_colliding_or_aliased_contact(self):
        from perception import Body, sense
        body = Body('Q', (0, 0), 1, 2, 0, 6, ())
        for contacts in ((((1, 0), 'Q'),), (((1, 0), ''),), (((True, 0), 'P'),),
                         (((0, 0), 'P'),), (((1, 0), 'P'), ((2, 0), 'P'))):
            with self.subTest(contacts=contacts), self.assertRaises(ValueError):
                sense(0, body, ('...',), contacts, ())
