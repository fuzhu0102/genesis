"""Independent anonymous count tables. No memory, model, or world code."""
from collections import Counter, defaultdict
from itertools import combinations, combinations_with_replacement, product
from math import prod
import unittest

from bounds import bounds, widths


RAW = tuple('123456')
TOTALS = ('1234', '5678')
MIXED = ('123', '4', '567', '8')
RETRACT = tuple(''.join(days) for days in combinations('12345678', 7))
NEW = tuple(''.join(days) for days in combinations('12345678', 4)
            if ''.join(days) not in TOTALS)


class Retention(unittest.TestCase):
    def test_known_lost_and_mixed_details(self):
        # The invalidation names day 4 but does not say what was observed then.
        self.assertEqual(bounds(TOTALS, (2, 2), '1235678'), (3, 4))
        self.assertEqual(bounds(MIXED, (1, 1, 2, 0), '1235678'), (3, 3))
        self.assertEqual(bounds(MIXED, (2, 0, 2, 0), '1235678'), (4, 4))
        self.assertEqual(bounds(RAW, (1, 0, 0, 1, 1, 1), '1235678'), (3, 5))
        # One extreme block reveals every member. A partially filled one need not.
        self.assertEqual(bounds(TOTALS, (4, 0), '1357'), (2, 2))
        self.assertEqual(bounds(TOTALS, (2, 2), '1357'), (0, 4))

    def test_exhaustive_bounds_against_all_compatible_eight_day_tables(self):
        # Independently group all possible histories by literal equality of their sums.
        # The arguments to bounds are the Cartesian product of the paper count domains.
        for blocks in (RAW, TOTALS, MIXED):
            buckets = defaultdict(list)
            masks = [sum(1 << (int(i) - 1) for i in block) for block in blocks]
            for row in range(256):
                signature = tuple((row & m).bit_count() for m in masks)
                buckets[signature].append(row)
            for mask in range(256):
                query = ''.join(str(i+1) for i in range(8) if mask & (1 << i))
                expected = Counter()
                for counts in product(*(range(len(block) + 1) for block in blocks)):
                    answers = {(row & mask).bit_count() for row in buckets[counts]}
                    low, high = bounds(blocks, counts, query)
                    self.assertEqual(set(range(low, high + 1)), answers)
                    expected[max(answers) - min(answers)] += len(buckets[counts])
                self.assertEqual(widths(blocks, query), expected)

    def test_the_comparison_reverses_when_the_question_changes(self):
        self.assertEqual(len(NEW), 68)
        for blocks, original, invalidated, later in (
                (RAW, 0, 0, 3584), (TOTALS, 256, 256, 272), (MIXED, 256, 896, 2144)):
            self.assertEqual(widths(blocks, '12345678')[0], original)
            self.assertEqual(sum(widths(blocks, q)[0] for q in RETRACT), invalidated)
            self.assertEqual(sum(widths(blocks, q)[0] for q in NEW), later)

    def test_six_details_split_evenly_change_which_questions_can_be_answered(self):
        balanced = tuple('123567')
        self.assertEqual(sum(widths(balanced, q)[0] for q in TOTALS), 0)
        self.assertEqual(sum(widths(balanced, q)[0] for q in RETRACT), 0)
        self.assertEqual(sum(widths(balanced, q)[0] for q in NEW), 3840)

    def test_disjoint_count_designs_including_tightly_packed_layouts(self):
        patterns = ((4,), (3, 1), (2, 2), (2, 1, 1), (1, 1, 1, 1))
        results = {}
        for left, right in combinations_with_replacement(patterns, 2):
            states = prod(n + 1 for n in left + right)
            if states > 64:
                continue
            blocks, start = [], 0
            for n in left + right:
                blocks.append('12345678'[start:start + n])
                start += n
            layout = tuple(blocks)
            self.assertEqual(widths(layout, '1234'), {0: 256})
            self.assertEqual(widths(layout, '5678'), {0: 256})
            results[states] = tuple(sum(widths(layout, q)[0] for q in group)
                                    for group in (RETRACT, NEW))
        self.assertEqual(results, {25: (256, 272), 40: (576, 736), 45: (640, 1088),
                                   60: (896, 1536), 64: (896, 2144)})

    def test_counting_all_days_does_not_make_four_pairs_fit(self):
        with self.assertRaises(ValueError):
            widths(('12', '34', '56', '78'), '1234')
        with self.assertRaises(ValueError):
            widths(('12', '23'), '1234')


if __name__ == '__main__':
    unittest.main()
