"""Finite social contrasts. Four invented occasions per condition.

Measure only a coded mention of a question, not a motive. Every missing
count is allowed to range from zero to four. No conversations are sent.
"""
from fractions import Fraction
from itertools import product
import unittest


def possibilities(cells):
    """All four conditional differences in proportions. Order 00,01,10,11."""
    if len(cells) != 4 or any(n is not None and (type(n) is not int or not 0 <= n <= 4)
                              for n in cells):
        raise ValueError('one bounded count per condition')
    result = set()
    for a, b, c, d in product(*(range(5) if n is None else (n,) for n in cells)):
        result.add(tuple(Fraction(delta, 4) for delta in (b-a, d-c, c-a, d-b)))
    return result


class SocialContrasts(unittest.TestCase):
    def test_information_request_crossed_with_tone(self):
        # Info-neutral, info-forceful, request-neutral, request-forceful.
        self.assertEqual(possibilities((1, 3, 3, 4)),
                         {(Fraction(1, 2), Fraction(1, 4), Fraction(1, 2), Fraction(1, 4))})

    def test_diagonal_alone_admits_meaning_tone_and_sign_reversal(self):
        possible = possibilities((1, None, None, 4))
        self.assertEqual(len(possible), 25)
        self.assertIn((0, 0, Fraction(3, 4), Fraction(3, 4)), possible)
        self.assertIn((Fraction(3, 4), Fraction(3, 4), 0, 0), possible)
        self.assertEqual(min(x[0] for x in possible), Fraction(-1, 4))
        self.assertEqual(max(x[0] for x in possible), Fraction(3, 4))

    def test_visible_difficulty_crossed_with_opportunity_for_contact_without_request(self):
        # No request or praise. First factor is an observable difficulty cue,
        # second factor is whether later contact appears possible.
        with_contact_only = possibilities((None, 1, None, 3))
        self.assertEqual({x[3] for x in with_contact_only}, {Fraction(1, 2)})
        self.assertEqual({x[2] for x in with_contact_only},
                         {Fraction(k, 4) for k in range(-4, 5)})
        # With independent no-contact observations, the gap can persist or vanish.
        self.assertEqual(possibilities((1, 1, 3, 3)),
                         {(0, 0, Fraction(1, 2), Fraction(1, 2))})
        self.assertEqual(possibilities((1, 1, 1, 3)),
                         {(0, Fraction(1, 2), 0, Fraction(1, 2))})

    def test_missing_is_not_zero_and_wrong_denominators_are_out_of_scope(self):
        self.assertEqual(len(possibilities((0, 0, 0, None))), 5)
        self.assertEqual(len(possibilities((0, 0, 0, 0))), 1)
        for data in ((0, 0), (0, 0, 1, 5), (0, False, 0, None), (1, -1, 3, 2)):
            with self.assertRaises(ValueError):
                possibilities(data)


if __name__ == '__main__':
    unittest.main()
