"""Independent categorical examples, with no pre-selected prediction task."""
import unittest

from questions import Partial, questions


def sound(rows):
    return next(q for q in questions(rows) if q.target == 'sound')


def factors(q):
    return {frozenset(k for group in partition for k, _ in group.conditions)
            for partition in q.partitions}


class Questions(unittest.TestCase):
    def test_two_explanations_generate_both_discriminating_questions(self):
        rows = {1: dict(light='on', side='east', sound='high'),
                2: dict(light='off', side='west', sound='low'),
                3: dict(light='on', side='east', sound='high'),
                4: dict(light='off', side='west', sound='low')}
        q = sound(rows)
        self.assertEqual({q.target for q in questions(rows)}, {'sound', 'side', 'light'})
        self.assertEqual(factors(q), {frozenset(['light']), frozenset(['side'])})
        self.assertEqual(len(q.disagreements), 2)
        answers = {frozenset((next(iter(g.conditions)), g.readings) for g in pair)
                   for pair in q.disagreements}
        high, low = ((1, 'high'), (3, 'high')), ((2, 'low'), (4, 'low'))
        self.assertEqual(answers, {
            frozenset([(('light', 'on'), high), (('side', 'west'), low)]),
            frozenset([(('light', 'off'), low), (('side', 'east'), high)])})
        self.assertEqual(questions(rows), questions(dict(reversed(rows.items()))))

    def test_contradicting_observation_removes_one_explanation(self):
        rows = {1: dict(light='on', side='east', sound='high'),
                2: dict(light='off', side='west', sound='low'),
                3: dict(light='on', side='west', sound='low')}
        q = sound(rows)
        self.assertEqual(factors(q), {frozenset(['side'])})
        self.assertFalse(q.disagreements)
        self.assertEqual(q.observations, ((1, 'high'), (2, 'low'), (3, 'low')))

    def test_inclusion_minimal_does_not_mean_only_shortest(self):
        # A single proxy and a two-factor interaction both fit perfectly.
        rows = {1: dict(a='0', b='0', proxy='x', sound='low'),
                2: dict(a='0', b='1', proxy='y', sound='high'),
                3: dict(a='1', b='0', proxy='y', sound='high'),
                4: dict(a='1', b='1', proxy='x', sound='low')}
        q = sound(rows)
        self.assertEqual(factors(q), {frozenset(['a', 'b']), frozenset(['proxy'])})
        self.assertEqual(len(q.disagreements), 4)

    def test_identical_per_cue_histories_hide_opposite_joint_experiences(self):
        # Every individual cue has exactly the same ordered readings in both
        # tables. No imported trace, caller-provided question or goal label.
        a = {1: dict(place='east', light='on', feeling='x'),
             2: dict(place='west', light='off', feeling='x'),
             3: dict(place='east', light='off', feeling='y'),
             4: dict(place='west', light='on', feeling='y')}
        b = {1: dict(place='east', light='off', feeling='x'),
             2: dict(place='west', light='on', feeling='x'),
             3: dict(place='east', light='on', feeling='y'),
             4: dict(place='west', light='off', feeling='y')}
        for rows, value in ((a, 'x'), (b, 'y')):
            for key, v in (('place', 'east'), ('place', 'west'), ('light', 'on'), ('light', 'off')):
                self.assertEqual([rows[t]['feeling'] for t in sorted(rows) if rows[t][key] == v],
                                 ['x', 'y'])
            q, = (item for item in questions(rows) if item.target == 'feeling')
            self.assertEqual(factors(q), {frozenset(['place', 'light'])})
            partition, = q.partitions
            group, = (g for g in partition if dict(g.conditions) == dict(place='east', light='on'))
            self.assertEqual([v for _, v in group.readings], [value])

    def test_shared_factor_cannot_hold_two_values_in_one_question(self):
        rows = {1: dict(a='0', b='0', c='0', sound='low'),
                2: dict(a='0', b='1', c='1', sound='high'),
                3: dict(a='1', b='0', c='0', sound='high'),
                4: dict(a='1', b='1', c='1', sound='low')}
        q = sound(rows)
        self.assertEqual(factors(q), {frozenset(['a', 'b']), frozenset(['a', 'c'])})
        self.assertEqual(len(q.disagreements), 4)
        for pair in q.disagreements:
            self.assertEqual(len({v for g in pair for k, v in g.conditions if k == 'a'}), 1)

    def test_missing_is_not_a_category_and_mixed_groups_survive(self):
        q = sound({1: dict(light='on', side='east', sound='high'),
                   2: dict(light='on', side=None, sound='low'),
                   3: dict(light='off', sound=None), 4: {}})
        self.assertEqual(q.unknown, (3, 4))
        self.assertEqual(q.incomplete_factors, {Partial('side', ((1, 'east'),), (2,))})
        self.assertEqual({g.readings for g in q.unresolved}, {((1, 'high'), (2, 'low'))})
        self.assertFalse(q.partitions)
        self.assertFalse(q.disagreements)

    def test_partial_discriminator_remains_visible_without_imputation(self):
        q = sound({1: dict(light='on', side='east', sound='high'),
                   2: dict(light='on', side='west', sound='low'),
                   3: dict(light='off', sound='high')})
        self.assertEqual(q.incomplete_factors,
                         {Partial('side', ((1, 'east'), (2, 'west')), (3,))})
        self.assertFalse(q.partitions)
        self.assertEqual({g.readings for g in q.unresolved}, {((1, 'high'), (2, 'low'))})

    def test_no_variation_or_malformed_input(self):
        self.assertFalse(questions({}))
        self.assertFalse(questions({1: {'a': 'x'}, 2: {'a': 'x'}}))
        for rows in ({True: {}}, {-1: {}}, {1: {1: 'a'}}, {1: {'a': 1}}):
            with self.assertRaises(ValueError):
                questions(rows)


if __name__ == '__main__':
    unittest.main()
