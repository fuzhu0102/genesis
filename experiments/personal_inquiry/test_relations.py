"""Independent symbol tables. No readings from another implementation or component."""
from collections import Counter
from itertools import permutations, product
from math import comb
import unittest

from relations import contrasts


def histories(repeat_first=()):
    # For a fixed middle pair B,C there are two possible endpoints A,D.
    # The two rows either repeat A and D respectively, or exchange them.
    rows = {}
    for date, (a, b, c, d) in enumerate(permutations('abcd')):
        rows[date] = (a, b, c, a if (b, c) in repeat_first else d)
    return rows


def short_counts(rows):
    return Counter((i, row[i:i + size]) for row in rows.values()
                   for size in (1, 2, 3) for i in range(5 - size))


class Relations(unittest.TestCase):
    def test_opposite_evidence_with_the_same_short_windows_and_unfamiliar_names(self):
        returning = histories(set(permutations('abcd', 2)))
        changing = histories()
        self.assertEqual(short_counts(returning), short_counts(changing))
        for earlier, role, name in ((returning, 0, 'u'), (changing, 3, None)):
            self.assertTrue(all(set(row).isdisjoint('uvw') for row in earlier.values()))
            table = contrasts(earlier, ('u', 'v', 'w'), cut=24, width=3)
            item, = (r for r in table if r.shape == (0, 1, 2))
            self.assertEqual(item.names, ('u', 'v', 'w'))
            option, = (o for o in item.continuations if o.role is not None)
            self.assertEqual((option.role, option.bound), (role, name))
            self.assertEqual({(s.date, s.start) for s in option.sources},
                             {(t, 0) for t in range(24)})

    def test_all_pairings_keep_short_counts_but_support_every_even_split(self):
        middle = tuple(permutations('abcd', 2))
        expected = short_counts(histories())
        histogram = Counter()
        for flags in product((False, True), repeat=len(middle)):
            repeat = {pair for pair, keep in zip(middle, flags, strict=True) if keep}
            rows = histories(repeat)
            self.assertEqual(short_counts(rows), expected)
            table = contrasts(rows, (), cut=24, width=3)
            item, = (r for r in table if r.shape == (0, 1, 2))
            self.assertIsNone(item.names)
            counts = {o.role: len(o.sources) for o in item.continuations}
            self.assertEqual(counts.get(0, 0), 2 * sum(flags))
            self.assertEqual(counts.get(3, 0), 24 - 2 * sum(flags))
            self.assertEqual(counts[None], 24)  # three symbols at each segment end
            histogram[counts.get(0, 0)] += 1
        self.assertEqual(histogram, {2 * k: comb(12, k) for k in range(13)})

    def test_literal_exception_is_recoverable_inside_a_shared_shape(self):
        rows = {1: tuple('aba'), 2: tuple('cdc'), 3: tuple('eff')}
        table = contrasts(rows, ('e', 'f'), cut=4, width=2)
        item, = (r for r in table if r.shape == (0, 1))
        self.assertEqual({o.bound for o in item.continuations if o.role is not None},
                         {'e', 'f'})
        self.assertEqual({(s.date, s.following, o.bound)
                          for o in item.continuations for s in o.sources
                          if s.words == ('e', 'f')}, {(3, ('f',), 'f')})

    def test_repeated_role_and_longer_span_with_no_named_question(self):
        table = contrasts({2: tuple('!xyxzy')}, tuple('pqpv'), cut=3, width=5)
        item, = (r for r in table if r.shape == (0, 1, 0, 2))
        self.assertEqual(item.names, ('p', 'q', 'v'))
        option, = item.continuations
        self.assertEqual((option.role, option.bound), (1, 'q'))
        source, = option.sources
        self.assertEqual((source.date, source.start, source.words, source.following),
                         (2, 1, tuple('xyxz'), ('y',)))

    def test_unseen_within_the_window_is_not_a_never_seen_word(self):
        table = contrasts({1: tuple('cabc')}, tuple('uv'), cut=2, width=2)
        item, = (r for r in table if r.shape == (0, 1))
        novel, = (o for o in item.continuations if o.role == 2)
        self.assertIsNone(novel.bound)
        self.assertIn((1, ('c',)), {(s.start, s.following) for s in novel.sources})

    def test_no_bridge_at_a_gap_or_between_records(self):
        rows = {1: ('a', 'b', None, 'a'), 2: ('z', 'y'), 3: ('z',)}
        table = contrasts(rows, ('x', None, 'y'), cut=4, width=4)
        self.assertEqual({r.shape for r in table}, {(0,), (0, 1)})
        item, = (r for r in table if r.shape == (0, 1))
        self.assertIsNone(item.names)
        missing, = item.continuations
        self.assertIsNone(missing.role)
        self.assertEqual({(s.date, s.following) for s in missing.sources},
                         {(1, (None,)), (2, ())})

    def test_overlapping_sources_are_not_independent_dates(self):
        table = contrasts({4: tuple('aaaa')}, ('v', 'v'), cut=5, width=2)
        item, = (r for r in table if r.shape == (0, 0))
        option, = (o for o in item.continuations if o.role == 0)
        self.assertEqual({(s.date, s.start) for s in option.sources}, {(4, 0), (4, 1)})

    def test_new_suffix_supplies_no_evidence_and_does_not_hide_old_shapes(self):
        table = contrasts({0: ('a', 'a')}, ('p', 'q'), cut=1, width=3)
        item, = (r for r in table if r.shape == (0, 1))
        self.assertFalse(item.continuations)
        self.assertIn((0, 0), {r.shape for r in table})
        self.assertFalse(contrasts({}, (), cut=0, width=2))

    def test_width_is_a_real_limit_and_dictionary_order_is_irrelevant(self):
        rows = {0: tuple('abca'), 1: tuple('defg')}
        left = contrasts(rows, (), cut=2, width=2)
        right = contrasts({1: tuple('defg'), 0: tuple('abca')}, (), cut=2, width=2)
        self.assertEqual(left, right)
        self.assertFalse(any(len(r.shape) > 2 for r in left))

    def test_current_or_future_entries_do_not_become_prior_evidence(self):
        for date in (3, 4):
            with self.subTest(date=date), self.assertRaises(ValueError):
                contrasts({date: ('x',)}, (), cut=3, width=2)


if __name__ == '__main__':
    unittest.main()
