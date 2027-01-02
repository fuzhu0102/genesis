"""Four paper cases only. No Genesis imports, learned state, calls or decisions."""
from fractions import Fraction
from itertools import product
import unittest


# First bit: acquired the item. Second bit: injured. Neither is a preference.
OUTCOMES = ('00', '01', '10', '11')
A, B = 0, 1
OBSERVED = ((A, '11'), (A, '10'), (B, '00'), (B, '01'))


def completions(*, exact_columns=False, injury_facts=()):
    """Fill only the unobserved cell of each row. Do not weight completions."""
    for missing in product(OUTCOMES, repeat=len(OBSERVED)):
        rows = tuple((seen, other) if act == A else (other, seen)
                     for (act, seen), other in zip(OBSERVED, missing, strict=True))
        if exact_columns and any(sorted(column) != list(OUTCOMES) for column in zip(*rows)):
            continue
        # Extra stipulations are about injury only. Case numbers start at one.
        if all(rows[case - 1][act][1] == bit for case, act, bit in injury_facts):
            yield rows


def difference(rows):
    """All-A minus all-B frequency of joint outcome 10 on the same four cases."""
    return Fraction(sum((a == '10') - (b == '10') for a, b in rows), len(rows))


class ChoiceEvidence(unittest.TestCase):
    def test_actual_frequencies_do_not_identify_the_sign(self):
        rates = [Fraction(sum(result == '10' for act, result in OBSERVED if act == method),
                          sum(act == method for act, _ in OBSERVED)) for method in (A, B)]
        self.assertEqual(rates, [Fraction(1, 2), 0])
        tables = set(completions())
        self.assertEqual(len(tables), 256)
        for rows in tables:
            self.assertEqual(tuple(row[act] for row, (act, _) in zip(rows, OBSERVED, strict=True)),
                             ('11', '10', '00', '01'))
        self.assertEqual({difference(t) for t in tables}, {Fraction(i, 4) for i in range(-1, 4)})

    def test_identical_joint_columns_still_allow_opposite_answers(self):
        tables = set(completions(exact_columns=True))
        self.assertEqual(len(tables), 4)
        self.assertEqual({difference(t) for t in tables}, {0})
        self.assertEqual({t[0][B] for t in tables}, {'10', '11'})
        # Explicit witnesses, including the unchanged outcomes of cases 3 and 4.
        self.assertIn((('11', '11'), ('10', '10'), ('00', '00'), ('01', '01')), tables)
        self.assertIn((('11', '10'), ('10', '11'), ('00', '00'), ('01', '01')), tables)

    def test_a_constraint_on_another_case_can_resolve_the_question(self):
        for injured, expected in (('0', '11'), ('1', '10')):
            with self.subTest(injured=injured):
                tables = list(completions(exact_columns=True, injury_facts=((2, B, injured),)))
                self.assertEqual(len(tables), 2)
                self.assertEqual({t[0][B] for t in tables}, {expected})

    def test_an_unrelated_constraint_reduces_tables_but_not_ambiguity(self):
        tables = list(completions(exact_columns=True, injury_facts=((3, A, '0'),)))
        self.assertEqual(len(tables), 2)
        self.assertEqual({t[0][B] for t in tables}, {'10', '11'})

    def test_incompatible_constraints_leave_no_witness(self):
        # B needs two injuries. One is already on case 4 and case 3 is uninjured.
        tables = list(completions(exact_columns=True, injury_facts=((1, B, '0'), (2, B, '0'))))
        self.assertEqual(tables, [])


if __name__ == '__main__':
    unittest.main()
