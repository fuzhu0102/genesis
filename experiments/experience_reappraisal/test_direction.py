"""Independent vector pairs only. No import of the route calculation or fixtures."""
from fractions import Fraction as F
from itertools import product
import unittest

from direction import Pair, direction


class AssociationDirection(unittest.TestCase):
    def test_same_means_opposite_pairings_and_an_unchanged_last_pair(self):
        for flip in (1, -1):
            rows = {
                1: Pair('m', 1, 'g', (-1, 2), (-flip, 3 * flip)),
                2: Pair('m', 2, 'g', (1, 2), (flip, -3 * flip)),
                4: Pair('m', 4, 'g', (0, 2), (0, 0)),
            }
            self.assertEqual(direction(rows, (1, 0), owner='m', cut=5).pooled,
                             (F(2 * flip, 3), -2 * flip))
            self.assertEqual(direction(rows, (0, 1), owner='m', cut=5).pooled, (0, 0))

    def test_each_setting_has_the_opposite_sign_to_the_pooled_association(self):
        rows = {
            1: Pair('m', 1, 'i', (0,), (2,)),
            2: Pair('m', 2, 'i', (2,), (0,)),
            3: Pair('m', 3, 'j', (4,), (6,)),
            4: Pair('m', 4, 'j', (6,), (4,)),
        }
        found = direction(rows, (1,), owner='m', cut=5)
        self.assertEqual(found.local, {'i': (-1,), 'j': (-1,)})
        self.assertEqual((found.pooled, found.within, found.between), ((3,), (-1,), (4,)))

    def test_unequal_numbers_of_opportunities_and_offset_invariance(self):
        for offset in (0, 17):
            rows = {
                7: Pair('m', 7, 'i', (offset + 1,), (offset + 2,)),
                3: Pair('m', 7, 'i', (offset - 1,), (offset - 2,)),
                8: Pair('m', 8, 'j', (offset + 1,), (offset + 3,)),
            }
            found = direction(rows, (1,), owner='m', cut=9)
            self.assertEqual(found.dates, {'i': (3, 7), 'j': (8,)})
            self.assertEqual(found.local, {'i': (2,), 'j': (0,)})
            self.assertEqual(found.within, (F(4, 3),))
            self.assertEqual(found.between, (F(2, 3),))

    def test_second_moments_can_lose_a_determining_relation(self):
        # One companion is the product, the other its negative. Every
        # linear query sees zero despite the incompatible assignments.
        for sign in (1, -1):
            rows = {i: Pair('m', i, 'g', (x, y), (sign * x * y,))
                    for i, (x, y) in enumerate(product((-1, 1), repeat=2))}
            for q in ((1, 0), (0, 1), (7, -5)):
                self.assertEqual(direction(rows, q, owner='m', cut=4).pooled, (0,))

    def test_absent_is_not_invariant_and_late_or_mixed_readings_are_invalid(self):
        self.assertIsNone(direction({}, (1,), owner='m', cut=4))
        for bad in (Pair('n', 2, 'g', (1,), (1,)), Pair('m', 4, 'g', (1,), (1,)),
                    Pair('m', 2, 'g', (1, 2), (1,)), Pair('m', 2, 'g', (1,), (1, 2))):
            with self.assertRaises(ValueError):
                direction({0: Pair('m', 0, 'g', (0,), (0,)), 1: bad}, (1,), owner='m', cut=4)


if __name__ == '__main__':
    unittest.main()
