"""Finite paper tables only. No actor, controller, journal or frame imports."""
from collections import Counter
from itertools import combinations, permutations, product
import unittest


def answers(n):
    return tuple(''.join(row) for row in product('RD', repeat=n))


def common_splits(rows, visible, slots):
    """For each observation, intersect feasible R capacities. D gets the rest."""
    if not rows or not rows[0] or slots < 0:
        raise ValueError('expected nonempty paper table and nonnegative capacity')
    n = len(rows[0])
    if len(set(visible)) != len(visible) or not set(visible) <= set(range(n)):
        raise ValueError('invalid visible columns')
    result = {}
    for row in rows:
        if len(row) != n or set(row) - {'R', 'D'}:
            raise ValueError('incomplete or unknown answer')
        seen = ''.join(row[i] for i in visible)
        refusals, deferrals = row.count('R'), row.count('D')
        fits = {r for r in range(slots + 1) if refusals <= r and deferrals <= slots - r}
        if seen in result:
            result[seen].intersection_update(fits)
        else:
            result[seen] = fits
    return result


class Capacity(unittest.TestCase):
    def test_each_pair_is_complete_even_when_two_joint_answers_are_lost(self):
        rows = answers(3)
        kept = {row for row in rows if row.count('R') <= 2 and row.count('D') <= 2}
        self.assertEqual(set(rows) - kept, {'RRR', 'DDD'})
        for i, j in combinations(range(3), 2):
            self.assertEqual({row[i] + row[j] for row in kept}, {'RR', 'RD', 'DR', 'DD'})

    def test_seeing_all_replies_hides_the_impossible_early_split(self):
        rows = answers(3)
        late = common_splits(rows, (0, 1, 2), 3)
        self.assertEqual(len(late), 8)
        self.assertTrue(all(late.values()))
        self.assertEqual(late['RDR'], {2})
        self.assertEqual(late['RDD'], {1})
        early = common_splits(rows, (0, 1), 3)
        self.assertEqual(early, {'RR': set(), 'RD': set(), 'DR': set(), 'DD': set()})
        self.assertEqual(common_splits(rows, (0, 1), 4)['RD'], {2})

    def test_binary_bound_against_enumeration_for_every_visible_subset(self):
        for n in range(1, 7):
            rows = answers(n)
            for k in range(n + 1):
                for visible in combinations(range(n), k):
                    for slots in range(2 * n + 1):
                        with self.subTest(n=n, visible=visible, slots=slots):
                            groups = common_splits(rows, visible, slots)
                            self.assertEqual(len(groups), 2 ** k)
                            for fits in groups.values():
                                self.assertEqual(bool(fits), slots >= 2 * n - k)

    def test_an_independent_constraint_changes_the_capacity(self):
        # A different paper problem explicitly requires both kinds to occur.
        mixed = ('RRD', 'RDR', 'DRR', 'RDD', 'DRD', 'DDR')
        self.assertEqual(common_splits(mixed, (), 3), {'': set()})
        self.assertEqual(common_splits(mixed, (), 4), {'': {2}})
        self.assertEqual(common_splits(answers(3), (), 4), {'': set()})

    def test_with_a_constraint_it_matters_which_column_is_visible(self):
        # The last two columns must agree in this separate table.
        tied = ('RRR', 'RDD', 'DRR', 'DDD')
        self.assertEqual(common_splits(tied, (0,), 4), {'R': set(), 'D': set()})
        self.assertEqual(common_splits(tied, (1,), 4), {'R': {3}, 'D': {1}})

    def test_variable_lengths_can_make_fixed_owner_quotas_wasteful(self):
        # Independently supplied sizes, exclusive of common frame metadata.
        for lengths, shared in ((((1, 1), (1, 3), (3, 1)), 4),
                                (((1, 1), (1, 3), (3, 1), (3, 3)), 6)):
            self.assertEqual(sum(max(col) for col in zip(*lengths)), 6)
            self.assertEqual(max(map(sum, lengths)), shared)

    def test_a_missing_answer_is_not_a_deferral_or_an_empty_success(self):
        for rows in ((), ('',), ('RRD', 'RD'), ('RD?',)):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                common_splits(rows, (), 6)
        for visible in ((-1,), (1, 1), (3,)):
            with self.subTest(visible=visible), self.assertRaises(ValueError):
                common_splits(('RDD',), visible, 3)


def matches(row, cards):
    """Compare unordered (parent, owner, answer) cards to a given three-person row."""
    expected = Counter((7, owner, answer) for owner, answer in zip('ABC', row, strict=True))
    return Counter(cards) == expected


class Attribution(unittest.TestCase):
    def test_one_true_tag_cannot_distinguish_a_decision_and_an_old_motor_stop(self):
        # Each row lists the tags that could truthfully be kept on their own.
        cases = {
            ('R', 'no program'): ('R',),
            ('D', 'no program'): ('D',),
            ('R', 'blocked'): ('R', 'I'),
            ('D', 'blocked'): ('D', 'I'),
        }
        choices = list(product(*cases.values()))
        self.assertEqual(len(choices), 4)
        self.assertEqual(max(len(set(tags)) for tags in choices), 3)

        # Keeping the personal decision plus a separate program record suffices.
        # Adding just the visible result (no step in all four cases) does not.
        decisions = ('R', 'D', 'R', 'D')
        programs = ('no program', 'no program', 'blocked', 'blocked')
        self.assertIn(decisions, choices)
        self.assertEqual(tuple(zip(decisions, programs, strict=True)), tuple(cases))
        for tags in choices:
            self.assertLess(len({(tag, 'no step') for tag in tags}), len(cases))

    def test_no_act_and_counts_lose_information_even_with_unlimited_space(self):
        issued = {'R': None, 'D': None}
        by_action = Counter(tuple(issued[x] for x in row) for row in answers(3))
        by_count = Counter(row.count('R') for row in answers(3))
        self.assertEqual(by_action, {(None, None, None): 8})
        self.assertEqual(by_count, {0: 1, 1: 3, 2: 3, 3: 1})

    def test_one_generic_place_per_owner_matches_any_input_permutation(self):
        # Enumerate all layouts independently of the candidate source rows.
        layouts = product(((7, 'A', 'R'), (7, 'A', 'D')),
                          ((7, 'B', 'R'), (7, 'B', 'D')),
                          ((7, 'C', 'R'), (7, 'C', 'D')))
        sources = Counter()
        for cards in layouts:
            for order in permutations(cards):
                compatible = [row for row in answers(3) if matches(row, order)]
                self.assertEqual(len(compatible), 1)
                sources[compatible[0]] += 1
        self.assertEqual(sources, {row: 6 for row in answers(3)})

    def test_swapping_two_owners_preserves_the_entire_range_but_changes_four_rows(self):
        rows = answers(3)
        swapped = {row[1] + row[0] + row[2] for row in rows}
        self.assertEqual(swapped, set(rows))
        wrong = set()
        for row in rows:
            cards = ((7, 'A', row[1]), (7, 'B', row[0]), (7, 'C', row[2]))
            if not matches(row, cards):
                wrong.add(row)
        self.assertEqual(wrong, {'RDR', 'RDD', 'DRR', 'DRD'})

    def test_missing_duplicate_stale_or_substituted_cards_are_not_the_original(self):
        a, b, c = (7, 'A', 'R'), (7, 'B', 'D'), (7, 'C', 'D')
        self.assertTrue(matches('RDD', (a, b, c)))
        for cards in ((a, b), (a, b, b), (a, b, c, c), (a, b, (6, 'C', 'D')),
                      (a, b, (7, 'X', 'D')), (a, b, (7, 'C', None)), (a, b, (7, 'C', 'R'))):
            with self.subTest(cards=cards):
                self.assertFalse(matches('RDD', cards))


if __name__ == '__main__':
    unittest.main()
