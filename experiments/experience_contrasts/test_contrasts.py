"""Handwritten prior fragments and one finite independent pairing argument."""
from itertools import product
import unittest

from contrasts import Gap, compare


class Contrasts(unittest.TestCase):
    def test_two_pasts_disagree_only_jointly_and_require_opposite_missing_readings(self):
        x, y = Gap('blur'), Gap('noise')
        rows = {1: tuple('a.pq'), 2: tuple('a.rs'), 3: ('b', '.', 'p', x),
                4: ('b', '.', 'r', y), 5: tuple('c.ps'), 6: tuple('c.rq')}
        report = compare(rows, cut=7)
        split, = (c for c in report.distinctions if {1, 2} == c.offsets)
        self.assertEqual({(h.words, h.dates) for h in split.histories},
                         {(('a', '.'), frozenset({1, 2})), (('c', '.'), frozenset({5, 6}))})
        at_mark = [c for c in report.conditions if c.assuming.offsets == {1, 2}]
        self.assertEqual(len(at_mark), 2)
        by_past = {frozenset(h.words[0] for h in c.assuming.histories): c.requires
                   for c in at_mark}
        self.assertEqual(by_past[frozenset('ab')], {(x, 'q'), (y, 's')})
        self.assertEqual(by_past[frozenset('bc')], {(x, 's'), (y, 'q')})
        self.assertFalse(any(c.assuming.offsets == {2} for c in report.conditions))
        self.assertEqual({q.gaps for q in report.questions
                          if all(c.offsets == {1, 2} for c in q.rivals)},
                         {frozenset({x}), frozenset({y})})

    def test_an_unasked_joint_question_even_when_no_single_answer_is_forced(self):
        x, y, u, v = map(Gap, 'xyuv')
        rows = {0: tuple('a.pq'), 1: tuple('a.rs'), 2: ('b', '.', x, y),
                3: ('b', '.', u, v), 4: tuple('c.ps'), 5: tuple('c.rq')}
        report = compare(rows, cut=6)
        self.assertFalse(report.conditions)
        self.assertEqual({q.gaps for q in report.questions},
                         {frozenset((i, j)) for i in (x, u) for j in (y, v)})
        for q in report.questions:
            self.assertEqual({frozenset(h.words[0] for h in c.histories) for c in q.rivals},
                             {frozenset('ab'), frozenset('bc')})
            self.assertTrue(all(c.offsets == {1, 2} for c in q.rivals))

    def test_an_unconstrained_rival_can_use_a_name_only_seen_by_the_other(self):
        rows = {0: ('a', '.', Gap('x')), 1: ('b', '.', Gap('y')), 2: tuple('c.p')}
        report = compare(rows, cut=3)
        self.assertFalse(report.questions)
        self.assertFalse(report.distinctions)
        self.assertEqual(len(report.conditions), 3)

    def test_distant_pair_is_found_without_telling_it_which_positions_matter(self):
        rows = {0: tuple('a.p--q'), 1: tuple('a.r--s'),
                2: tuple('b.p--s'), 3: tuple('b.r--q')}
        report = compare(rows, cut=5)
        self.assertEqual({c.offsets for c in report.distinctions
                          if all(len(h.words) == 2 for h in c.histories)},
                         {frozenset({1, 4})})

    def test_no_pair_of_future_positions_is_enough(self):
        rows = {i: tuple(s) for i, s in enumerate(
            ('a.000', 'a.011', 'a.101', 'a.110', 'b.111', 'b.100', 'b.010', 'b.001'))}
        report = compare(rows, cut=8)
        self.assertEqual({c.offsets for c in report.distinctions
                          if all(len(h.words) == 2 for h in c.histories)},
                         {frozenset({1, 2, 3})})

    def test_pairwise_compatible_histories_can_require_a_three_way_split_witness(self):
        rows = {0: tuple('a.p'), 1: ('a', '.', Gap('a')),
                2: tuple('b.q'), 3: ('b', '.', Gap('b')),
                4: tuple('c.r'), 5: ('c', '.', Gap('c'))}
        report = compare(rows, cut=6)
        claim, = report.distinctions
        self.assertEqual({h.words[0] for h in claim.histories}, {'a', 'b', 'c'})
        self.assertEqual(len(report.conditions), 3)

    def test_repeated_reference_cannot_take_two_values(self):
        for second, incompatible in ((Gap('x'), True), (Gap('y'), False)):
            rows = {0: tuple('a.p'), 1: tuple('a.q'),
                    2: ('b', '.', Gap('x')), 3: ('b', '.', second)}
            report = compare(rows, cut=4)
            self.assertEqual(bool(report.distinctions), incompatible)
            self.assertFalse(report.conditions)
            # With independent gaps only pq and qp fit. Neither cell is fixed,
            # and there is no third history to supply a rival comparison.
            self.assertFalse(report.questions)

    def test_unknown_prefix_skips_a_cut_instead_of_deleting_one_case(self):
        rows = {0: ('a', Gap('x'), '.', 'p'), 1: tuple('ab.q'), 2: tuple('cd.r')}
        report = compare(rows, cut=3)
        self.assertEqual(report.skipped_lengths, {2, 3})
        self.assertFalse(report.distinctions)

    def test_normalized_counts_and_literal_renaming(self):
        same = {0: tuple('a.p'), 1: tuple('a.q'), 2: tuple('b.p'),
                3: tuple('b.p'), 4: tuple('b.q'), 5: tuple('b.q')}
        self.assertFalse(compare(same, cut=6).distinctions)
        other = {11: tuple('Z!v'), 6: tuple('Z!u'), 4: tuple('X!v'),
                 10: tuple('X!v'), 8: tuple('X!u'), 7: tuple('X!u')}
        self.assertFalse(compare(other, cut=12).distinctions)
        uneven = {0: tuple('a.p'), 1: tuple('a.q'), 2: tuple('b.p'),
                  3: tuple('b.p'), 4: tuple('b.q')}
        self.assertTrue(compare(uneven, cut=5).distinctions)

    def test_all_small_partial_tables_against_an_independent_pairing_argument(self):
        # Each missing cell is independent. For two rows per group, test both bijections.
        for values in product(('x', 'y', None), repeat=8):
            cells = [v if v is not None else Gap(str(i)) for i, v in enumerate(values)]
            rows = {i: (head, '.', cells[2*i], cells[2*i+1])
                    for i, head in enumerate('aabb')}
            can_match = any(all(values[i] is None or values[j] is None
                                or values[i] == values[j] for i, j in enumerate(order))
                            for order in ((4, 5, 6, 7), (6, 7, 4, 5)))
            report = compare(rows, cut=4)
            separated = any(all(len(h.words) == 2 for h in c.histories)
                            for c in report.distinctions)
            self.assertEqual(separated, not can_match, values)

    def test_rejects_unaligned_or_not_yet_available_rows(self):
        for rows in ({1: ('a',), 2: ('b', 'c')}, {3: ('a', 'b')}, {0: ('a', None)}):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                compare(rows, cut=3)


if __name__ == '__main__':
    unittest.main()
