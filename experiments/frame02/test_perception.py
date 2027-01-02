"""One sensory read per example. No memory, prediction, decision or execution."""
import importlib.util
import unittest


class Perception(unittest.TestCase):
    def test_a_name_alone_is_not_a_delivery(self):
        from perception import Body, sense
        b = Body('Q', (0, 0), 2, 1, 0, 3, ())
        with self.assertRaises(ValueError):
            sense(8, b, ('...',), (), ('X',))

    def test_before_view_has_only_deliveries_for_this_person_and_phase(self):
        from dataclasses import replace
        from perception import Body, Delivery, sense
        b = Body('Q', (0, 0), 2, 1, 0, 3, ())
        note = Delivery('X', 'Q', 'north', 2, 8, 'before')
        self.assertEqual(sense(8, b, ('...',), (), (note,)).heard, (('X', 'north'),))
        for fields in (dict(recipient='Y'), dict(speaker='Q'), dict(arrived=7), dict(arrived=8.0),
                       dict(sent=True), dict(sent=9), dict(sent=8), dict(phase='after')):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                sense(8, b, ('...',), (), (replace(note, **fields),))

    def test_local_coverage_rejects_missing_cells(self):
        from dataclasses import replace
        from perception import Body, View
        b = Body('Q', (1, 0), 2, 1, 0, 3, ())
        row = (((0, 0), '.', ''), ((1, 0), '.', 'Q'), ((2, 0), '*', ''))
        with self.assertRaises(ValueError):
            View(3, b, row[1:2], (), limit=(1, 0))
        full = View(3, b, row, (), limit=(2, 0))
        for cells in (row[1:], row[:-1], row[::-1]):
            with self.subTest(cells=cells), self.assertRaises(ValueError):
                replace(full, cells=cells)
        for limit in ((True, 0), (0, 0), (4, 0), (2, 1)):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                replace(full, limit=limit)

    def test_coverage_does_not_disclose_the_size_of_a_distant_region(self):
        from perception import Body, sense
        b = Body('Q', (1, 1), 2, 1, 0, 3, ())
        a = sense(3, b, ('....',) * 4, (), ())
        self.assertEqual(a, sense(3, b, ('........',) * 8, (), ()))
        self.assertEqual(a.limit, (3, 3))
        self.assertEqual(tuple(pos for pos, _, _ in a.cells),
                         ((0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (2, 1), (3, 1),
                          (0, 2), (1, 2), (2, 2), (1, 3)))

    def test_distinguish_visible_unoccupied_unidentified_and_unseen(self):
        self.assertIsNotNone(importlib.util.find_spec('perception'), 'missing local sensory boundary')
        from perception import Body, Delivery, sense
        body = Body('Q', (1, 0), 1, 2, 0, 6, ())
        # Only the contact layer: no access to anyone else's plans or stock.
        view = sense(8, body, ('...*.',), (((2, 0), None), ((4, 0), 'R')),
                     (Delivery('P', 'Q', 'west', 6, 8, 'before'),))
        self.assertEqual(view.cells, (((0, 0), '.', ''), ((1, 0), '.', 'Q'), ((2, 0), '.', None)))
        self.assertEqual(view.heard, (('P', 'west'),))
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
