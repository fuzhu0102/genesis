"""Anonymous symbolic episodes and edits, unrelated to any other fixture."""
from fractions import Fraction
import unittest

from reminders import Edit, Reminder, reminders


class Reminders(unittest.TestCase):
    def test_all_current_sources_and_swapped_adjacency_with_fixed_counts(self):
        a = {1: ('river', 'bridge'), 2: ('river', 'bridge'),
             3: ('tree', 'roof'), 4: ('tree', 'roof')}
        b = {1: ('river', 'roof'), 2: ('river', 'roof'),
             3: ('tree', 'bridge'), 4: ('tree', 'bridge')}
        for rows, target, other in ((a, 'bridge', 'roof'), (b, 'roof', 'bridge')):
            found = reminders(episodes=rows, surroundings=('river', 'tree'), ongoing=('river',),
                              edits=(), cut=5)
            self.assertEqual(found, {
                Reminder('river', target, frozenset({'surroundings', 'ongoing'}),
                         ((1, 0), (2, 0)), 1, frozenset()),
                Reminder('tree', other, frozenset({'surroundings'}),
                         ((3, 0), (4, 0)), 1, frozenset())})

    def test_common_background_versus_specific_pair(self):
        rows = {1: ('river', 'ground'), 2: ('tree', 'ground'),
                3: ('river', 'bridge'), 4: ('tree', 'roof')}
        found = reminders(episodes=rows, surroundings=(), ongoing=('river',), edits=(), cut=5)
        self.assertEqual({r.content: (len(r.positions), r.expected) for r in found},
                         {'ground': (1, 1), 'bridge': (1, Fraction(1, 2))})

    def test_personal_edits_change_references_without_rewriting_experience(self):
        rows = {1: ('water', 'bridge', 'water', 'bridge')}
        a = Edit(2, 'a', ('water', 'bridge'))
        b = Edit(3, 'b', ('water', 'bridge'))
        shift = Edit(4, 'a', ('water', 'song'))
        drop = Edit(5, 'b', None)
        close = Edit(6, 'a', None)
        for edits, refs, song in (((), set(), False), ((a, b), {('a', 2), ('b', 3)}, False),
                                  ((a, b, shift), {('b', 3)}, True),
                                  ((a, b, shift, drop), set(), True),
                                  ((a, b, shift, drop, close), set(), False)):
            found = reminders(episodes=rows, surroundings=('water',), ongoing=(), edits=edits, cut=7)
            bridge, = (r for r in found if r.content == 'bridge')
            self.assertEqual(bridge.references, refs)
            self.assertEqual(bridge.positions, ((1, 0), (1, 2)))
            self.assertEqual(bridge.episode_dates, {1})
            self.assertEqual(bridge.expected, Fraction(4, 3))
            self.assertEqual({r.content for r in found}, {'bridge', 'song'} if song else {'bridge'})
            if song:
                idea, = (r for r in found if r.content == 'song')
                self.assertEqual((idea.references, idea.positions), ({('a', 4)}, ()))

    def test_no_external_query_no_forced_reminder(self):
        edit = Edit(2, 'a', ('sound', 'song'))
        for scene, ongoing in (((), ()), ((None,), (None,)), (('rain',), ())):
            self.assertFalse(reminders(episodes={}, surroundings=scene, ongoing=ongoing,
                                       edits=(edit,), cut=3))
        idea, = reminders(episodes={}, surroundings=(), ongoing=('sound',), edits=(edit,), cut=3)
        self.assertEqual((idea.sources, idea.expected, idea.positions), ({'ongoing'}, None, ()))

    def test_no_bridging_gaps_or_episode_boundaries(self):
        rows = {1: ('river',), 2: ('bridge',), 3: ('river', None, 'roof')}
        self.assertFalse(reminders(episodes=rows, surroundings=('river',), ongoing=(),
                                   edits=(), cut=4))

    def test_no_recency_advantage_in_counts(self):
        older = {1: ('river', 'bridge'), 2: ('tree', 'roof')}
        newer = {1: ('tree', 'roof'), 2: ('river', 'bridge')}
        for rows, date in ((older, 1), (newer, 2)):
            item, = reminders(episodes=rows, surroundings=('river',), ongoing=(), edits=(), cut=3)
            self.assertEqual((item.expected, item.positions), (Fraction(1, 2), ((date, 0),)))

    def test_malformed_future_and_conflicting_revisions_cannot_reactivate(self):
        a = Edit(2, 'a', ('river', 'bridge'))
        for rows, edits in (({4: ('river', 'bridge')}, ()), ({}, (a, Edit(2, 'a', None))),
                            ({}, (Edit(3, 'a', None), a)), ({}, (Edit(4, 'a', None),)),
                            ({}, (Edit(2, 'a', ('river',)),))):
            with self.assertRaises(ValueError):
                reminders(episodes=rows, surroundings=('river',), ongoing=(), edits=edits, cut=4)


if __name__ == '__main__':
    unittest.main()
