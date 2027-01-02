"""Three sealed cards, two people, no world, action, or receipt producer.

Independent roster and evidence define the required partition. Compare all
six same-owner pairs and 64 possible extra bits. A blank answer, missing
person, extra recipient, damaged fact or leaked distinction must be detected.
"""
from itertools import combinations, product
import unittest


# P issued no act and paid a visible cost. Q can see a mark in B.
PEOPLE = ('P', 'Q')
CARDS = ('A', 'B', 'C')
EXPECTED = {
    ('P', 'A'): (None, 2, 'covered'), ('Q', 'A'): (None, 0, 'covered'),
    ('P', 'B'): (None, 2, 'covered'), ('Q', 'B'): (None, 0, 'red'),
    ('P', 'C'): (None, 1, 'covered'), ('Q', 'C'): (None, 0, 'covered'),
}
EQUAL = {('P', 'A', 'B'), ('Q', 'A', 'C')}


def audit(envelopes):
    # Each envelope contains the claimed observation and all other visible data.
    keys = set(product(PEOPLE, CARDS))
    coverage = len(keys ^ envelopes.keys())
    wrong = sum(envelopes[k][0] != EXPECTED[k] for k in keys & envelopes.keys())
    leaked = suppressed = 0
    for person in PEOPLE:
        for a, b in combinations(CARDS, 2):
            if (person, a) not in envelopes or (person, b) not in envelopes:
                continue
            same = envelopes[person, a] == envelopes[person, b]
            if (person, a, b) in EQUAL:
                leaked += not same
            else:
                suppressed += same
    return coverage, wrong, leaked, suppressed


class VisibilityCards(unittest.TestCase):
    def test_roster_facts_and_both_directions_of_the_partition(self):
        good = {k: (v, ()) for k, v in EXPECTED.items()}
        self.assertEqual(audit(good), (0, 0, 0, 0))
        self.assertEqual(audit({k: ((), ()) for k in EXPECTED}), (0, 6, 0, 4))
        self.assertEqual(audit({k: v for k, v in good.items() if k != ('P', 'B')})[0], 1)
        self.assertEqual(audit({**good, ('guest', 'A'): ((), ())})[0], 1)
        swapped = {k: (EXPECTED['Q' if k[0] == 'P' else 'P', k[1]], ()) for k in EXPECTED}
        self.assertEqual(audit(swapped)[1], 6)

    def test_all_single_bit_side_channels(self):
        safe = 0
        for bits in product((0, 1), repeat=6):
            data = {k: (EXPECTED[k], bit) for k, bit in zip(EXPECTED, bits, strict=True)}
            safe += audit(data) == (0, 0, 0, 0)
        self.assertEqual(safe, 16)  # Four independent classes after two equalities.

    def test_order_time_and_menu_are_visible_too(self):
        base = {k: (v, (('try',), 2, ('cost', 'mark'))) for k, v in EXPECTED.items()}
        for change in [(('try', 'look'), 2, ('cost', 'mark')),
                       (('try',), 3, ('cost', 'mark')),
                       (('try',), 2, ('mark', 'cost'))]:
            altered = {**base, ('P', 'B'): (EXPECTED['P', 'B'], change)}
            self.assertEqual(audit(altered), (0, 0, 1, 0))
