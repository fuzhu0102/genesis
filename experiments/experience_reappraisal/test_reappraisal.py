"""Independent anonymous paper cases. Only the one read under study is called."""
from dataclasses import replace
from fractions import Fraction as F
from itertools import product
import unittest

from reappraisal import Encounter, Entry, Visit, reappraise


def paper(visits, contacts):
    rows = {i: Entry('p', i, 'direct', Visit(a, tuple(o)))
            for i, (a, o) in enumerate(visits)}
    for i, (c, o, x) in enumerate(contacts, 10):
        rows[i] = Entry('p', i, 'direct', Encounter(c, tuple(o), None if x is None else tuple(x)))
    return rows


def crossed(reverse=False, outcome_slice=slice(None), trace_slice=slice(None)):
    # Both ways share the last outcome, never separately encountered.
    visits = [('a', '00'), ('a', '11'), ('a', '22'), ('b', '01'), ('b', '10'), ('b', '22')]
    pairs = (('xx', 'yy'), ('xy', 'yx'))
    contacts = [(c, o[outcome_slice], x[trace_slice])
                for i, c in enumerate('cd')
                for j, group in enumerate((('00', '11'), ('01', '10')))
                for o in group for x in pairs[i ^ j ^ reverse]]
    return paper([(a, o[outcome_slice]) for a, o in visits], contacts)


class Reappraisal(unittest.TestCase):
    def test_swapping_only_the_later_matches_changes_the_joint_reading(self):
        for reverse, sign in ((False, -1), (True, 1)):
            table = reappraise(crossed(reverse), owner='p', split=10, cut=30)
            delta = table.differences['a', 'b', 'c', 'd']
            self.assertEqual(delta.recorded, {
                ('x', 'x'): sign * F(2, 3), ('y', 'y'): sign * F(2, 3),
                ('x', 'y'): -sign * F(2, 3), ('y', 'x'): -sign * F(2, 3)})
            self.assertEqual(table.visits['a'], {('0', '0'): (0,), ('1', '1'): (1,), ('2', '2'): (2,)})
            self.assertEqual(sum(len(dates) for group in table.visits.values() for dates in group.values()), 6)
            self.assertEqual(table.encounters['c', ('0', '0')][('x', 'y') if reverse else ('x', 'x')], (10,))

    def test_common_gap_cancels_only_in_the_shared_contrast(self):
        table = reappraise(crossed(), owner='p', split=10, cut=30)
        x = ('x', 'x')
        self.assertEqual(table.profiles['a', 'c'].bounds[x], (F(1, 3), F(2, 3)))
        self.assertEqual(table.profiles['a', 'd'].bounds[x], (0, F(1, 3)))
        self.assertEqual(table.profiles['a', 'd'].unseen, (0, F(1, 3)))
        delta = table.differences['a', 'b', 'c', 'd']
        self.assertEqual(delta.bounds[x], (-F(2, 3), -F(2, 3)))
        self.assertNotIn(('c', ('2', '2')), delta.coefficients)
        self.assertEqual(delta.unseen, (0, 0))
        # If absent cells can depend on the way, even zero becomes possible.
        self.assertEqual(delta.unshared_extra, F(2, 3))

    def test_a_missing_measurement_is_not_two_independent_unknowns(self):
        visits = [('a', 'u'), ('b', 'u')]
        data = paper(visits, [('c', 'u', None), ('d', 'u', None)])
        result = reappraise(data, owner='p', split=10, cut=20)
        delta = result.differences['a', 'b', 'c', 'd']
        self.assertEqual(delta.unseen, (0, 0))
        self.assertEqual(delta.unshared_extra, 0)

    def test_dropping_either_channel_on_either_side_hides_the_difference(self):
        for index in (slice(0, 1), slice(1, 2)):
            for data in (crossed(outcome_slice=index), crossed(trace_slice=index)):
                result = reappraise(data, owner='p', split=10, cut=30)
                diff = result.differences['a', 'b', 'c', 'd']
                self.assertTrue(diff.bounds)
                self.assertEqual(set(diff.bounds.values()), {(0, 0)})

    def test_no_target_trace_and_no_choice_menu_needed(self):
        rows = paper([('a', 'u')], [('c', 'v', 'x'), ('c', 'u', None)])
        table = reappraise(rows, owner='p', split=10, cut=20)
        self.assertEqual(table.differences, {})
        self.assertEqual(table.profiles['a', 'c'].bounds[('x',)], (0, 1))
        self.assertEqual(table.encounters['c', ('u',)][None], (11,))
        unknown = reappraise(paper([('a', 'u')], [('c', 'v', None)]),
                             owner='p', split=10, cut=20)
        self.assertEqual(unknown.profiles['a', 'c'].unseen, (0, 1))
        self.assertNotIn(('c', ('u',)), unknown.encounters)
        self.assertEqual(reappraise({}, owner='p', split=10, cut=20).profiles, {})

    def test_opposite_contacts_survive_unequal_opportunity_counts(self):
        rows = paper([('a', 'u'), ('a', 'v')],
                     [('c', 'u', 'x'), ('c', 'v', 'y'), ('c', 'v', 'x'), ('c', 'v', None)])
        result = reappraise(rows, owner='p', split=10, cut=20)
        profile = result.profiles['a', 'c']
        self.assertEqual(profile.bounds[('x',)], (F(2, 3), F(5, 6)))
        self.assertEqual(profile.bounds[('y',)], (F(1, 6), F(1, 3)))
        self.assertEqual(profile.unseen, (0, F(1, 6)))

    def test_reports_repetitions_and_imagined_scenes_are_not_reobservations(self):
        rows = paper([('a', 'u')], [('c', 'u', 'x')])
        for t, source in enumerate(('report', 'reminder', 'imagined', 'unclear'), 11):
            rows[t] = Entry('p', t, source, Encounter('c', ('u',), ('y',)))
        rows[1] = Entry('p', 3, 'report', Visit('b', ('v',)))
        original = rows.copy()
        rows = dict(reversed(rows.items()))
        result = reappraise(rows, owner='p', split=10, cut=20)
        self.assertEqual(rows, original)
        self.assertEqual(result.indirect, (1, 11, 12, 13, 14))
        self.assertEqual(list(result.visits), ['a'])
        self.assertEqual(result.profiles['a', 'c'].recorded, {('x',): 1})

    def test_hindsight_and_foreign_or_ill_defined_records_do_not_enter(self):
        rows = paper([('a', 'u')], [('d', 'u', 'x')])
        bad = (replace(rows[10], owner='q'), replace(rows[10], read=20),
               replace(rows[10], read=9), replace(rows[10], source=''),
               replace(rows[10], content=Visit('a', ('v',))),
               replace(rows[10], content=Encounter('d', ('u', 'v'), ('x',))),
               replace(rows[10], content=Encounter('d', ('',), ('x',))))
        for entry in bad:
            with self.assertRaises(ValueError):
                reappraise({0: rows[0], 10: entry}, owner='p', split=10, cut=20)

    def test_endpoints_match_direct_completion_of_the_raw_paper(self):
        # Select one possible trace x. An unobserved opportunity may be x or y.
        # Missing whole cells may place all or none of their mass on x.
        ways = [('a', 'u'), ('a', 'u'), ('a', 'v'), ('b', 'u'), ('b', 'v')]
        cells = (('c', 'u'), ('c', 'v'), ('d', 'u'), ('d', 'v'))
        possibilities = ((), ('x',), ('y',), (None,), ('x', None), ('y', None))
        for raw in product(possibilities, repeat=4):
            # Each condition must have at least one actual opportunity.
            if not any(raw[:2]) or not any(raw[2:]):
                continue
            contacts = [(c, o, x) for (c, o), group in zip(cells, raw) for x in group]
            candidates = []
            for group in raw:
                choices = [(0, 1) if x is None else (int(x == 'x'),) for x in group]
                candidates.append([F(sum(bits), len(bits)) for bits in product(*choices)] if group else [0, 1])
            values = []
            for cu, cv, du, dv in product(*candidates):
                # Direct average over the five original visits, no coefficient merging.
                ac, bc = F(cu + cu + cv, 3), F(cu + cv, 2)
                ad, bd = F(du + du + dv, 3), F(du + dv, 2)
                values.append((ad - ac) - (bd - bc))
            result = reappraise(paper(ways, contacts), owner='p', split=10, cut=30)
            delta = result.differences['a', 'b', 'c', 'd']
            self.assertEqual(delta.bounds.get(('x',), delta.unseen), (min(values), max(values)), raw)
            # Separate ways ONLY for cells with no encounters at all.
            separate = []
            options = [list(product(v, v)) if not g else [(x, x) for x in v]
                       for g, v in zip(raw, candidates)]
            for cu, cv, du, dv in product(*options):
                first = F(2 * (du[0] - cu[0]) + dv[0] - cv[0], 3)
                second = F(du[1] - cu[1] + dv[1] - cv[1], 2)
                separate.append(first - second)
            self.assertEqual(delta.unshared_extra, min(values) - min(separate))
            self.assertEqual(delta.unshared_extra, max(separate) - max(values))


if __name__ == '__main__':
    unittest.main()
