"""Two claims and three reports. No connection to the retrieval code.

Test if aggregate source labels or counts identify the underlying bindings.
A lossless description must separate swaps, repeated roots and lost access.
Enumerate four assignments and all five partitions of three reports.
"""
from itertools import product
import unittest


class SourceCards(unittest.TestCase):
    def test_source_union_loses_which_claim_was_seen(self):
        by_summary = {}
        for pair in product(('seen', 'heard'), repeat=2):
            labelled = tuple(zip(('A', 'B'), pair, strict=True))
            by_summary.setdefault(tuple(sorted(pair)), []).append(labelled)
        self.assertEqual(len(by_summary), 3)
        self.assertCountEqual(by_summary[('heard', 'seen')], [
            (('A', 'seen'), ('B', 'heard')),
            (('A', 'heard'), ('B', 'seen')),
        ])

    def test_same_modes_per_claim_still_allow_the_wrong_original(self):
        # In these cards each numbered observation supports just one claim.
        expected = {'A': (('seen', 1), ('heard', 2)), 'B': (('seen', 3), ('heard', 4))}
        swapped = {'A': (('seen', 3), ('heard', 2)), 'B': (('seen', 1), ('heard', 4))}
        for claim in expected:
            self.assertEqual([mode for mode, _ in expected[claim]],
                             [mode for mode, _ in swapped[claim]])
        self.assertEqual(sorted(expected['A'] + expected['B']), sorted(swapped['A'] + swapped['B']))
        self.assertNotEqual(expected, swapped)

    def test_unknown_shared_origin_cannot_be_recovered_from_report_count(self):
        # Privileged paper labels. Only equality of roots matters.
        partitions = {tuple(row.index(r) for r in row) for row in product('abc', repeat=3)}
        self.assertEqual(len(partitions), 5)
        # Identical local messages in five different audit contexts. No
        # recipient sees the labels, even when a maintainer can trace them.
        reports = (('S', 'rain'), ('T', 'rain'), ('U', 'rain'))
        cases = [(reports, roots) for roots in partitions]
        self.assertEqual(len({local for local, _ in cases}), 1)
        self.assertEqual({len(set(roots)) for _, roots in cases}, {1, 2, 3})
        for same, different, counts in [
            ((), (), {1, 2, 3}),
            (((0, 1),), (), {1, 2}),
            (((0, 1),), ((1, 2),), {2}),
            (((0, 1), (1, 2)), (), {1}),
            (((0, 1), (1, 2)), ((0, 2),), set()),
        ]:
            possible = {len(set(r)) for r in partitions
                        if all(r[i] == r[j] for i, j in same)
                        and all(r[i] != r[j] for i, j in different)}
            self.assertEqual(possible, counts)

    def test_retained_claim_does_not_restore_its_source(self):
        # Same retained sentence in all three cards. An unavailable original
        # cannot tell the person whether it was once heard or once seen.
        cards = (('seen', False), ('heard', False), ('heard', True))
        available = {(mode if accessible else None) for mode, accessible in cards}
        self.assertEqual(available, {None, 'heard'})
        self.assertEqual({mode for mode, accessible in cards if not accessible},
                         {'seen', 'heard'})
