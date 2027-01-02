"""Partial identification on finite, invented cards, never a personal score.

Assume reported bids V*p - cost, no post cost, post belief 1, two periods.
Earlier independent evidence of concern is separate from its current value.
Either a practiced or an explicitly directed walk can produce the same steps.
"""
from fractions import Fraction
from itertools import product
from typing import NamedTuple
import unittest


class Card(NamedTuple):
    prior_value: int
    later_value: int
    belief: Fraction
    cost: int
    earlier_concern: bool
    source: str


def compatible(bids, **known):
    """Keep all cards consistent with reported amounts and independent facts."""
    if not known.keys() <= set(Card._fields):
        raise ValueError('unknown evidence')
    matches = set()
    for c in product((2, 6), (2, 6), (Fraction(1, 3), Fraction(1)), (0, 4),
                     (False, True), ('practiced', 'directed')):
        card = Card(*c)
        if (card.prior_value * card.belief - card.cost, card.later_value) != bids:
            continue
        if all(getattr(card, k) == v for k, v in known.items() if v is not None):
            matches.add(card)
    return matches


class Revaluation(unittest.TestCase):
    def test_bid_change_admits_value_belief_and_cost_explanations(self):
        found = compatible((2, 6))
        self.assertEqual({(c.prior_value, c.belief, c.cost) for c in found},
                         {(2, 1, 0), (6, Fraction(1, 3), 0), (6, 1, 4)})
        self.assertEqual(len(found), 12)

    def test_belief_alone_does_not_exclude_change_in_cost(self):
        self.assertEqual({c.prior_value for c in compatible((2, 6), belief=1)}, {2, 6})
        self.assertEqual({c.prior_value for c in compatible((2, 6), belief=1, cost=0)}, {2})

    def test_earlier_concern_and_motor_source_need_separate_evidence(self):
        found = compatible((2, 6), belief=1, cost=0, earlier_concern=None)
        self.assertEqual({(c.earlier_concern, c.source) for c in found},
                         set(product((False, True), ('directed', 'practiced'))))
        prior = compatible((2, 6), belief=1, cost=0, earlier_concern=True)
        self.assertEqual({c.source for c in prior}, {'practiced', 'directed'})
        directed = compatible((2, 6), source='directed')
        self.assertEqual({c.earlier_concern for c in directed}, {False, True})

    def test_constant_bid_can_hide_value_change(self):
        found = compatible((2, 2))
        self.assertEqual({c.prior_value for c in found}, {2, 6})

    def test_outside_grid_and_incompatible_constraints_have_no_card(self):
        # The grid omits 1/2, so it cannot settle this case.
        self.assertFalse(compatible((2, 6), belief=Fraction(1, 2)))
        # Within the grid these constraints would give a first bid of -2.
        self.assertFalse(compatible((2, 6), belief=1, cost=4, prior_value=2))
        with self.assertRaises(ValueError):
            compatible((2, 6), topic='river')


if __name__ == '__main__':
    unittest.main()
