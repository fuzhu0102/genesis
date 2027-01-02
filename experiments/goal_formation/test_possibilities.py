"""Static, sparse, hand-authored records. No sensor, memory writer or forecast."""
from dataclasses import replace
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'frame02'))
from perception import Body, Delivery, View
from personal import Act, Change, Event, Memory
from possibilities import Gap, Witness, gaps


def stock(item):
    return ((item, 1),)


def record(t, item, h, act=None, tile='.', tired=0):
    body = Body('P', (0, 0), 1, 2, 3, 4, ())
    view = View(t, body, (((0, 0), tile, 'P'),), (), (0, 0))
    return Event(view, act, Change('noted', (0, 0, tired, h), stock(item)))


def table(*rows):
    return Memory('P', tuple(record(3 * i, *row) for i, row in enumerate(rows, 1)))


class Possibilities(unittest.TestCase):
    def test_no_query_no_act_and_all_source_dates(self):
        memory = table(('wood', -1), ('fruit', -1), ('fruit', 0), ('wood', -1))
        dates = Witness((3, 12), (6,), (9,))
        expected = Gap('P', ('stock', stock('wood')), ('health', 0),
                       (stock('fruit'), -1), dates, (), frozenset({dates}), frozenset({dates}))
        self.assertEqual(gaps(memory, owner='P', before_tick=13), {expected})
        self.assertEqual(len(memory.events), 4)

    def test_equal_marginals_and_last_event_do_not_supply_a_missing_bridge(self):
        a = table(('wood', -1), ('fruit', -1), ('shell', -2), ('fruit', 0), ('stone', 1))
        b = table(('wood', -1), ('shell', -1), ('fruit', -2), ('fruit', 0), ('stone', 1))
        self.assertEqual(len(gaps(a, owner='P', before_tick=16)), 1)
        self.assertFalse(gaps(b, owner='P', before_tick=16))
        self.assertFalse(gaps(table(('wood', -1), ('fruit', 0)), owner='P', before_tick=7))
        self.assertFalse(gaps(Memory('P'), owner='P', before_tick=0))

    def test_known_pair_no_longer_an_open_pair(self):
        memory = table(('wood', -1), ('fruit', -1), ('fruit', 0), ('wood', 0))
        self.assertFalse(gaps(memory, owner='P', before_tick=13))

    def test_known_elsewhere_but_not_under_matching_readings_and_act(self):
        memory = table(('wood', 0, None, '*'), ('wood', -1), ('fruit', -1),
                       ('fruit', 0), ('wood', 0, Act('get')))
        found = gaps(memory, owner='P', before_tick=16)
        self.assertEqual(len(found), 1)
        gap, = found
        self.assertEqual(gap.elsewhere, (3, 15))
        self.assertEqual(gap.local, {Witness((6,), (9,), (12,))})
        self.assertEqual(gap.local, gap.aligned)

    def test_different_side_effects_do_not_reopen_a_known_pair(self):
        memory = table(('x', -1), ('y', -1), ('y', 0), ('x', 0, None, '.', 1))
        self.assertFalse(any(g.left[0] == 'stock' and g.right[0] == 'health'
                             for g in gaps(memory, owner='P', before_tick=13)))

    def test_no_preference_for_health_or_item_name(self):
        memory = table(('x', 0), ('y', 0), ('y', -2))
        dates = Witness((3,), (6,), (9,))
        self.assertEqual(gaps(memory, owner='P', before_tick=10),
                         {Gap('P', ('stock', stock('x')), ('health', -2),
                              (stock('y'), 0), dates, (), frozenset({dates}), frozenset({dates}))})

    def test_all_bridges_and_context_subsets(self):
        memory = table(('wood', -1), ('fruit', -1), ('fruit', 0), ('wood', -1, Act('get')),
                       ('nut', -1, None, '*'), ('nut', 0), ('fruit', 0, None, '*'))
        found = {g.via: g for g in gaps(memory, owner='P', before_tick=22)}
        self.assertEqual(set(found), {(stock('fruit'), -1), (stock('nut'), -1),
                                      (stock('fruit'), 0)})
        reopened = found[stock('fruit'), 0]
        self.assertEqual(reopened.left, ('stock', stock('nut')))
        self.assertEqual(reopened.right, ('health', -1))
        self.assertEqual(reopened.elsewhere, (15,))
        self.assertEqual(reopened.local, {Witness((18,), (9,), (6,))})
        self.assertEqual(found[stock('fruit'), -1].dates, Witness((3, 12), (6,), (9, 21)))
        self.assertEqual(found[stock('fruit'), -1].aligned, {Witness((3,), (6,), (9,))})
        self.assertFalse(found[stock('nut'), -1].aligned)

    def test_unpaired_side_effect_cannot_disappear_in_context_check(self):
        memory = table(('x', -1), ('y', -1, None, '.', 1), ('y', 0))
        hits = [g for g in gaps(memory, owner='P', before_tick=10)
                if g.left[0] == 'stock' and g.right[0] == 'health']
        self.assertEqual(len(hits), 1)
        self.assertFalse(hits[0].aligned)

    def test_body_dimensions_can_be_recombined_without_inventory_changes(self):
        memory = table(('x', 0), ('x', 0, None, '.', 1), ('x', 1, None, '.', 1))
        self.assertEqual({(g.left, g.right) for g in gaps(memory, owner='P', before_tick=10)},
                         {(('tired', 0), ('health', 1))})

    def test_words_are_not_events_of_the_described_kind(self):
        message = Delivery('Q', 'P', 'wood +1 health 0', 2, 3, 'after')
        e = record(3, 'wood', -1)
        heard = replace(e.change, outcome='do it', heard=(('Q', message.words),))
        memory = Memory('P', (replace(e, change=heard, arrivals=(message,)),
                              record(6, 'fruit', -1), record(9, 'fruit', 0)))
        gap, = gaps(memory, owner='P', before_tick=10)
        self.assertEqual(gap.right, ('health', 0))
        self.assertTrue(gap.local)
        self.assertFalse(gap.aligned)

    def test_owner_and_completed_history_are_required(self):
        memory = table(('x', -1), ('y', -1), ('y', 0))
        for who, cut in (('Q', 10), ('P', 9), ('P', 7), ('P', True), ('P', -1)):
            with self.assertRaises(ValueError):
                gaps(memory, owner=who, before_tick=cut)

    def test_all_two_by_two_graphs_in_two_places(self):
        pairs = tuple(product('xy', (0, 1)))
        cards = tuple(product(pairs, '.*'))
        for mask in range(1 << len(cards)):
            rows = [(item, h, None, tile) for i, ((item, h), tile) in enumerate(cards)
                    if mask & (1 << i)]
            locations = {pair: {tile for x, h, _, tile in rows if (x, h) == pair}
                         for pair in pairs}
            expected = set()
            for pair in pairs:
                others = [locations[p] for p in pairs if p != pair]
                local = set.intersection(*others) - locations[pair]
                if all(others) and (not locations[pair] or local):
                    expected.add((stock(pair[0]), pair[1], bool(locations[pair]), len(local)))
            found = gaps(table(*rows), owner='P', before_tick=25)
            self.assertEqual({(g.left[1], g.right[1], bool(g.elsewhere), len(g.local))
                              for g in found}, expected, rows)

    def test_exact_against_cartesian_definition_on_every_three_by_three_graph(self):
        # Independent oracle enumerates four values, not adjacency lists.
        items, changes = 'xyz', (-1, 0, 1)
        pairs = tuple(product(items, changes))
        for mask in range(1 << len(pairs)):
            rows = [p for i, p in enumerate(pairs) if mask & (1 << i)]
            observed = set(rows)
            expected = {(('stock', stock(a)), ('health', b), (stock(u), v))
                        for (a, b), (u, v) in product(pairs, repeat=2)
                        if (a, b) not in observed
                        and {(a, v), (u, v), (u, b)} <= observed}
            found = gaps(table(*rows), owner='P', before_tick=28)
            self.assertEqual({(g.left, g.right, g.via) for g in found}, expected, rows)
            self.assertEqual(len(found), len(expected), rows)


if __name__ == '__main__':
    unittest.main()
