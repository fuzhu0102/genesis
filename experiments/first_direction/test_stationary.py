"""Independent hand-specified tables. No other project input or component."""
import unittest
from collections import Counter
from dataclasses import replace
from fractions import Fraction as F
from itertools import product

from stationary import Pair, inspect_pairs


# In order of preparation amplitude -2, -1, 1, 2. Both columns have sum(t*s) = 3.
A = (-2, 1, 2, -1)
B = (1, -2, -1, 2)


def table(columns=(A, A, A, A), signs=(1, 1, 1, 1), *, flip_p=False, flip_s=False):
    rows = {}
    for k, (i, j) in enumerate(product(range(2), repeat=2)):
        for t, w in zip((-2, -1, 1, 2), columns[k]):
            p = -t if flip_p else t
            s = signs[k] * (-w if flip_s else w)
            date = len(rows)
            rows[date] = Pair('a', 'u', date + 1, (0, p) if j else (p, 0),
                              (0, s) if i else (s, 0))
    return rows


def read(rows, now=(0, 0), damping=F(5, 16)):
    return inspect_pairs(rows, owner='a', context='u', cut=17, now=now, damping=damping)


class StaticContrastTests(unittest.TestCase):
    def test_all_signs_equal_marginals_and_equal_absolute_coupling(self):
        one_side = Counter({v: 2 for t in (-2, -1, 1, 2) for v in ((t, 0), (0, t))})
        for signs in product((-1, 1), repeat=4):
            with self.subTest(signs=signs):
                rows = table(signs=signs)
                self.assertEqual(Counter(r.preparation for r in rows.values()), one_side)
                self.assertEqual(Counter(r.sensation for r in rows.values()), one_side)
                result = read(rows)
                self.assertEqual(result.trace, F(9, 64))
                self.assertEqual(tuple(x for row in result.cross for x in row),
                                 tuple(F(3 * v, 16) for v in signs))
                a, b, c, d = signs
                self.assertEqual(result.axis_terms, (0, F(9 * (a * c + b * d), 128)))
                self.assertEqual(result.unforced, 'simple' if a * d == b * c else 'below')

    def test_same_full_covariance_different_seed_and_exact_cancellation(self):
        for columns, scale, alignment in (
                ((A, A, A, A), (1, 1), 'parallel'),
                ((B, B, B, B), (-1, -1), 'parallel'),
                ((A, B, A, B), (0, 0), 'zero'),
                ((A, A, B, B), (1, -1), 'orthogonal'),
                ((A, A, A, B), (1, 0), 'mixed')):
            with self.subTest(columns=columns):
                result = read(table(columns))
                self.assertEqual(result.cross, ((F(3, 16),) * 2,) * 2)
                self.assertEqual(result.intensity_delta, F(-5, 2))
                self.assertEqual(result.intensity_cross, tuple(F(-9 * x, 8) for x in scale))
                self.assertEqual(result.forcing, tuple(F(45 * x, 16) for x in scale))
                self.assertEqual(result.alignment, alignment)

    def test_current_observation_is_not_a_default(self):
        self.assertEqual(read(table(), (1, 2)).forcing, (F(-45, 16),) * 2)
        self.assertEqual(read(table(), (1, 0)).forcing, (F(27, 16),) * 2)
        unknown = read(table(), None)
        self.assertIsNone(unknown.forcing)
        self.assertIsNone(unknown.intensity_delta)
        self.assertIsNone(unknown.alignment)
        self.assertEqual(unknown.unforced, 'simple')

    def test_actual_rest_in_the_table_does_not_imply_a_prediction(self):
        # Every previously seen (0, 0) was paired with (0, 0). Vary its frequency.
        for column, sign in ((A, 1), (B, -1)):
            for rests in (1, 3, 4):
                n = 16 + rests
                rows = table((column,) * 4)
                for t in range(16, n):
                    rows[t] = Pair('a', 'u', t + 1, (0, 0), (0, 0))
                result = inspect_pairs(rows, owner='a', context='u', cut=n + 1,
                                       now=(0, 0), damping=F(5, 16))
                self.assertEqual(result.forcing, (F(720 * sign, n * n),) * 2)
                self.assertEqual(result.unforced, 'simple' if rests < 4 else 'below')

    def test_reversed_means_and_reversed_sensation_have_same_linear_table(self):
        for flip_p, flip_s, sign in ((True, False, 1), (False, True, -1)):
            result = read(table(flip_p=flip_p, flip_s=flip_s))
            self.assertEqual(result.cross, ((F(-3, 16),) * 2,) * 2)
            self.assertEqual(result.axis_terms, (0, F(9, 64)))
            self.assertEqual(result.forcing, (F(45 * sign, 16),) * 2)

    def test_opposite_axis_and_no_joint_sample(self):
        rows = table(signs=(1, 1, -1, -1))
        self.assertTrue(all(0 in r.preparation and 0 in r.sensation for r in rows.values()))
        result = read(rows)
        self.assertEqual(result.axis_terms, (0, F(-9, 64)))
        self.assertEqual(result.forcing, (F(45, 16), F(-45, 16)))

    def test_exact_crossings_even_below_float_resolution(self):
        for offset, kind in ((-1, 'simple'), (0, 'critical'), (1, 'below')):
            result = read(table(), damping=F(3, 8) + F(offset, 10 ** 30))
            self.assertEqual(result.unforced, kind)
        tied = read(table(signs=(1, 1, 1, -1)), damping=F(1, 4))
        self.assertEqual(tied.axis_terms, (0, 0))
        self.assertEqual((tied.unforced, tied.alignment), ('repeated', 'isotropic'))

    def test_origin_coordinate_names_and_storage_order(self):
        # Raw fixture with translated preparation, swapped and translated sensation.
        rows = {t: replace(r, preparation=(4 - r.preparation[1], 5 + r.preparation[0]),
                           sensation=(7 + r.sensation[1], 9 + r.sensation[0]))
                for t, r in reversed(list(table(columns=(A, A, A, B)).items()))}
        result = read(rows, now=(4, 5))
        self.assertEqual(result.cross, ((F(-3, 16), F(3, 16)),) * 2)
        self.assertEqual(result.forcing, (0, F(45, 16)))
        self.assertEqual(result.alignment, 'mixed')

    def test_change_of_units_can_cross_boundary(self):
        rows = {t: replace(r, sensation=tuple(2 * x for x in r.sensation))
                for t, r in table(signs=(1, 1, 1, -1)).items()}
        self.assertEqual(read(rows).unforced, 'repeated')

    def test_scaling_one_channel_can_create_a_strong_component(self):
        rows = {t: replace(r, sensation=(2 * r.sensation[0], r.sensation[1]))
                for t, r in table(columns=(A, A, B, B)).items()}
        result = read(rows)
        self.assertEqual(result.axis_terms, (F(27, 128), F(9, 32)))
        self.assertEqual(result.forcing, (F(45, 8), F(-45, 16)))
        self.assertEqual(result.alignment, 'mixed')

    def test_no_evidence_and_observed_constant_are_different(self):
        self.assertIsNone(read({}))
        self.assertIsNone(read({0: Pair('a', 'u', 1, (0, 0), (0, 0))}))
        constant = {i: Pair('a', 'u', i, (1, 0), (2, 1)) for i in range(3)}
        self.assertEqual(read(constant).unforced, 'below')
        self.assertEqual(read(constant).forcing, (0, 0))

    def test_do_not_pool_another_owner_context_future_or_bad_row(self):
        for change in (dict(owner='b'), dict(context='v'), dict(seen=17), dict(seen=0),
                       dict(sensation=(True, 0)), dict(preparation=(1,))):
            rows = table()
            rows[1] = replace(rows[1], **change)
            with self.assertRaises(ValueError):
                read(rows)
        with self.assertRaises(ValueError):
            read(table(), now=(0, None))
        with self.assertRaises(ValueError):
            read(table(), damping=F(0))


if __name__ == '__main__':
    unittest.main()
