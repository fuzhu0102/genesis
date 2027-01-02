"""Handwritten opportunity counts. No actual thoughts, prompts, or decisions."""
from fractions import Fraction as F
import unittest

from revisits import Occasion, revisits


class Revisits(unittest.TestCase):
    def test_more_mentions_overall_but_fewer_in_each_context(self):
        # Overall 2/5 -> 3/5. More occasions by the river in the later period.
        river = Occasion(('river',), (('sound', 'own'),))
        town = Occasion(('town',), (('sound', 'own'),))
        quiet_town = Occasion(('town',), ())
        rows = {1: river, 2: town, 3: quiet_town, 4: quiet_town, 5: quiet_town,
                6: river, 7: river, 8: river, 9: Occasion(('river',), ()), 10: quiet_town}
        changes = revisits(rows, split=6)
        self.assertEqual({c.seen: c.difference for c in changes},
                         {('river',): (F(-1, 4), F(-1, 4)), ('town',): (F(-1, 4), F(-1, 4))})
        self.assertEqual(sum(len(c.earlier.mentions) for c in changes), 2)
        self.assertEqual(sum(len(c.later.mentions) for c in changes), 3)

    def test_no_outside_cue_repetition_is_not_multiple_opportunities(self):
        rows = {1: Occasion((), ()),
                2: Occasion((), (('sound', 'own'), ('sound', 'own'), ('shade', 'own')))}
        found = revisits(rows, split=2)
        self.assertEqual({c.symbol for c in found}, {'sound', 'shade'})
        self.assertTrue(all(c.difference == (1, 1) and c.later.mentions == (2,) for c in found))

    def test_missing_can_reverse_the_sign(self):
        rows = {1: Occasion((), (('sound', 'own'),)), 2: Occasion((), None), 3: Occasion((), ()),
                4: Occasion((), ()), 5: Occasion((), None), 6: Occasion((), (('sound', 'own'),))}
        result, = revisits(rows, split=4)
        self.assertEqual(result.difference, (F(-1, 3), F(1, 3)))
        self.assertEqual((result.earlier.unknown, result.later.unknown), ((2,), (5,)))

    def test_a_new_context_has_no_prior_rate(self):
        rows = {1: Occasion(('bridge',), ()), 2: Occasion(('river',), (('sound', 'own'),))}
        found = revisits(rows, split=2)
        self.assertEqual(len(found), 2)
        self.assertTrue(all(c.difference is None for c in found))
        self.assertFalse(revisits({1: Occasion((), None)}, split=2))

    def test_matching_words_do_not_decide_provenance(self):
        rows = {1: Occasion(('river',), (('river', 'echo'),)),
                2: Occasion(('river',), (('river', 'prompted'),)),
                3: Occasion(('river',), (('river', 'own'), ('river', 'unclear'))),
                4: Occasion(('river',), (('river', 'unclear'),))}
        result, = revisits(rows, split=3)
        self.assertEqual(result.earlier.echoed, (1,))
        self.assertEqual(result.earlier.prompted, (2,))
        self.assertFalse(result.earlier.mentions)
        self.assertEqual(result.later.mentions, (3,))
        self.assertEqual(result.later.unknown, (4,))
        self.assertEqual(result.difference, (F(1, 2), 1))

    def test_swap_pairing_without_changing_counts_or_last_occasion(self):
        water = Occasion(('water',), (('rhythm', 'own'),))
        wind = Occasion(('wind',), (('rhythm', 'own'),))
        quiet_water = Occasion(('water',), ())
        quiet_wind = Occasion(('wind',), ())
        first = {1: water, 2: wind, 3: quiet_water, 4: quiet_wind}
        a = {**first, 5: water, 6: quiet_wind, 7: water, 8: quiet_wind, 9: Occasion((), ())}
        b = {**first, 5: quiet_water, 6: wind, 7: quiet_water, 8: wind, 9: Occasion((), ())}
        for rows, direction in ((a, 1), (b, -1)):
            result = revisits(rows, split=5)
            self.assertEqual(sum(len(c.later.mentions) for c in result), 2)
            self.assertEqual({c.seen: c.difference for c in result},
                             {('water',): (F(direction, 2),) * 2,
                              ('wind',): (F(-direction, 2),) * 2, (): None})

    def test_replaying_ones_own_note_is_not_new_independent_material(self):
        rows = {1: Occasion((), (('rhythm', 'own'),)),
                2: Occasion((), (('rhythm', 'reminder'),)),
                3: Occasion((), (('rhythm', 'reminder'),)),
                4: Occasion((), (('rhythm', 'unclear'),))}
        result, = revisits(rows, split=2)
        self.assertEqual(result.later.reminded, (2, 3))
        self.assertFalse(result.later.mentions)
        self.assertEqual(result.later.bounds, (0, F(1, 3)))

    def test_no_implicit_split_or_string_tokenization(self):
        with self.assertRaises(ValueError):
            revisits({}, split=True)
        with self.assertRaises(ValueError):
            revisits({1: Occasion((), 'sound')}, split=2)
        with self.assertRaises(ValueError):
            revisits({1: Occasion((), (('sound', 'assumed'),))}, split=2)


if __name__ == '__main__':
    unittest.main()
