"""Static cut for two recipients of the same public notices. No scheduler.

A and B belong to one logical cut. C belongs later. S is arrival of a trusted
manifest for this cut. X and Y are two hosts' readiness notices, not choices.
Examine all prefixes of 720 physical orders. Missing evidence is unresolved,
never a decision. A host-time sample is the intentionally wrong comparison.
"""
from itertools import permutations
import unittest


def cut(packets, manifest):
    """Read positions in declared order only after complete, unambiguous coverage."""
    if manifest is None or len(set(manifest)) != len(manifest):
        return None
    slots = {}
    for tag, payload in packets:
        if tag not in manifest:  # manifest is assumed complete for this cut
            continue
        if tag in slots and slots[tag] != payload:
            return None
        slots[tag] = payload
    if not all(tag in slots for tag in manifest):
        return None
    return tuple(slots[tag] for tag in manifest)


class TimingCards(unittest.TestCase):
    def test_all_arrival_prefixes_against_independent_barrier(self):
        unequal = 0
        for arrival in permutations('ABCSXY'):
            # Sample the same logical public inputs at the two physical notices.
            x, y = [tuple(k for k in 'AB' if arrival.index(k) < arrival.index(host))
                    for host in 'XY']
            unequal += x != y
            for length in range(7):
                prefix = arrival[:length]
                data = tuple((k, k.lower()) for k in prefix if k in 'ABC')
                seal = ('A', 'B') if 'S' in prefix else None
                expected = ('a', 'b') if set('ABS') <= set(prefix) else None
                self.assertEqual(cut(data, seal), expected)
        self.assertEqual(unequal, 360)

    def test_missing_conflicting_or_repeated_slot(self):
        pair = (('A', 'old'), ('B', 'new'))
        self.assertIsNone(cut(pair, None))
        self.assertIsNone(cut(pair[1:], ('A', 'B')))
        self.assertIsNone(cut(pair + (('B', 'other'),), ('A', 'B')))
        self.assertIsNone(cut(pair, ('A', 'A')))
        self.assertEqual(cut(pair + pair, ('A', 'B')), ('old', 'new'))
        self.assertEqual(cut(pair + (('C', 'p'), ('C', 'q')), ('A', 'B')), ('old', 'new'))
        self.assertEqual(cut((), ()), ())

    def test_same_contents_different_logical_order_or_membership(self):
        pair = (('A', 'old'), ('B', 'new'))
        self.assertEqual(cut(pair, ('B', 'A')), ('new', 'old'))
        self.assertEqual(cut(pair, ('A',)), ('old',))
        self.assertEqual(cut((('A', 'old'), ('B', 'old')), ('A', 'B')), ('old', 'old'))
