"""Each query has handwritten observations. Never call a Frame 02 producer."""
from fractions import Fraction
from itertools import product
from pathlib import Path
import sys
import unittest

# Frame 02 uses sibling imports. Load only its value types for these fixtures.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'frame02'))
from perception import Body, Delivery, View
from personal import Act, Change, Event, Memory
from recall import Cue, Reference, recall


BANK = Cue('tile', '~')
X = Cue('person', 'X')


def view(t, tile='~', person='', bag=(), notes=(), owner='P'):
    body = Body(owner, (0, 0), 1, 2, 3, 4, bag)
    return View(t, body, (((0, 0), '.', owner), ((1, 0), tile, person)), notes, (1, 0))


def event(t, tile, person, bag=(), notes=(), act=None):
    return Event(view(t, tile, person, bag, notes), act, Change('still', (0, 0, 0, 0)))


def via(match, key=X):
    return next(link for link in match.links if link.via == key)


class PersonalAssociations(unittest.TestCase):
    def test_swap_pairing_with_fixed_dates_counts_and_direct_hits(self):
        for third, fourth, expected in [('X', 'Y', 24), ('Y', 'X', 36)]:
            past = Memory('P', (event(0, '~', 'X'), event(12, 'T', 'Y'),
                                event(24, '+', third, act=Act('wait')),
                                event(36, '*', fourth, act=Act('wait'))))
            bank = recall(past, view(48), BANK)
            self.assertEqual((bank.owner, bank.tick, bank.query), ('P', 48, BANK))
            self.assertEqual([d.tick for d in bank.direct], [0])
            self.assertEqual(via(bank).together, (Reference(0, (1,)),))
            self.assertEqual([e.tick for e in via(bank).other_records], [expected])
            self.assertEqual(via(bank).record_contrast, Fraction(2, 3))
            self.assertEqual(via(bank, Cue('tile', '.')).record_contrast, 0)
            self.assertIsNone(via(bank, Cue('tile', '.')).visible_range)

    def test_hold_the_entire_last_observation_fixed(self):
        for a, b, date in [('X', 'Y', 24), ('Y', 'X', 36)]:
            past = Memory('P', (event(0, '~', 'X'), event(12, 'T', 'Y'),
                                event(24, '+', a), event(36, '*', b), event(48, '-', 'Z')))
            answer = recall(past, view(60), BANK)
            self.assertEqual(via(answer).other_records, (Reference(date, (1,)),))
            self.assertEqual(via(answer).record_contrast, Fraction(3, 4))

    def test_ambiguous_contact_is_not_a_name_or_an_empty_cell(self):
        for who, unresolved in [(None, (Reference(12, (1,)),)), ('', ())]:
            past = Memory('P', (event(0, '~', 'X'), event(12, '+', who)))
            result = recall(past, view(24), BANK)
            self.assertEqual(result.unidentified, unresolved)
            self.assertNotIn(X, {link.via for link in result.links})
        with self.assertRaises(ValueError):
            recall(Memory('P'), view(24, person=None), X)
        other_side = Memory('P', (event(0, '~', None), event(12, '+', 'X')))
        result = recall(other_side, view(24), BANK)
        self.assertEqual(result.unidentified, (Reference(0, (1,)),))
        self.assertNotIn(X, {link.via for link in result.links})

    def test_no_query_no_automatic_background_lookup(self):
        past = Memory('P', (event(0, '~', 'X'), event(12, '+', 'Y')))
        none = recall(past, view(24), None)
        self.assertEqual((none.direct, none.links, none.unidentified), ((), (), ()))
        common = recall(past, view(24), Cue('tile', '.'))
        self.assertEqual([r.tick for r in common.direct], [0, 12])
        self.assertFalse(common.links)
        self.assertEqual(recall(past, view(24), BANK), recall(past, view(24, bag=('new',)), BANK))

    def test_an_unseen_tile_does_not_disclose_unrelated_contacts(self):
        past = Memory('P', (event(0, '+', None),))
        self.assertEqual(recall(past, view(24), BANK), recall(Memory('P'), view(24), BANK))

    def test_unidentified_is_not_evidence_that_the_person_was_absent(self):
        # Same recorded-name contrast, different missing evidence. The last
        # two contacts could both be X on the unresolved card.
        for who, missing in [('', ()), (None, (24, 36))]:
            past = Memory('P', (event(0, '~', 'X'), event(12, '+', 'X'),
                                event(24, 'T', who), event(36, '*', who)))
            result = recall(past, view(48), BANK)
            self.assertEqual(via(result).record_contrast, Fraction(2, 3))
            self.assertEqual(tuple(r.tick for r in result.unidentified), missing)
            self.assertEqual(via(result).visible_range,
                             (0 if missing else Fraction(2, 3), Fraction(2, 3)))

    def test_missing_names_can_reverse_the_sign(self):
        past = Memory('P', (event(0, '~', 'X'), event(12, '~', None), event(24, '~', None),
                            event(36, '+', 'X'), event(48, '+', '')))
        link = via(recall(past, view(60), BANK))
        self.assertEqual(link.record_contrast, Fraction(-1, 6))
        self.assertEqual(link.visible_range, (Fraction(-1, 6), Fraction(1, 2)))
        self.assertEqual(link.together, (Reference(0, (1,)),))

    def test_bounds_against_all_completions_of_small_anonymous_cards(self):
        # Unknown cells are Boolean possibilities for one named contact.
        # The two end groups each already have an independent positive hit.
        for a, b in product(('X', '', None), repeat=2):
            past = Memory('P', (event(0, '~', 'X'), event(12, '~', a),
                                event(24, '+', 'X'), event(36, '+', b)))
            possible = {Fraction(x-y, 2) for x, y in product((0, 1), repeat=2)
                        if (a is None or x == (a == 'X')) and (b is None or y == (b == 'X'))}
            link = via(recall(past, view(48), BANK))
            self.assertEqual(link.visible_range, (min(possible), max(possible)))

    def test_already_named_person_cannot_be_counted_twice(self):
        body = Body('P', (0, 0), 1, 2, 3, 4, ())
        seen = View(0, body, (((0, 0), '~', 'P'), ((1, 0), '.', 'X'),
                              ((2, 0), '.', None)), (), (2, 0))
        past = Memory('P', (Event(seen, None, Change('still', (0, 0, 0, 0))),
                            event(8, '+', 'X')))
        self.assertEqual(via(recall(past, view(20), BANK)).visible_range, (0, 0))

    def test_original_cell_positions_and_separate_paths_to_one_record(self):
        # Near at night, far by day. P has the same item on both dates.
        b = Body('P', (0, 0), 1, 2, 3, 4, ('m',))
        far = View(12, b, (((0, 0), '.', 'P'), ((1, 0), '+', ''), ((2, 0), '*', 'X')),
                   (), (2, 0))
        past = Memory('P', (event(8, '~', 'X', ('m',)),
                            Event(far, None, Change('still', (0, 0, 0, 0)))))
        result = recall(past, view(32), BANK)
        self.assertEqual(via(result).together, (Reference(8, (1,)),))
        self.assertEqual(via(result).other_records, (Reference(12, (2,)),))
        self.assertEqual(via(result, Cue('item', 'm')).other_records, (Reference(12, (0,)),))
        self.assertEqual({r.tick for link in result.links for r in link.other_records}, {12})

    def test_same_word_and_speaker_do_not_fabricate_sight(self):
        note = Delivery('X', 'P', 'X', 11, 12, 'before')
        past = Memory('P', (event(0, '~', 'X'), event(12, 'X', '', ('X',), (note,))))
        bank = recall(past, view(24), BANK)
        self.assertNotIn(X, {link.via for link in bank.links})
        self.assertEqual({link.via for link in bank.links}, {Cue('tile', '.')})

    def test_a_quote_can_link_as_a_quote_but_not_across_speakers_or_phases(self):
        quote = Cue('quote', 'rain', 'S')
        earlier = Delivery('S', 'P', 'rain', 1, 12, 'before')
        late = Delivery('S', 'P', 'rain', 48, 48, 'after')
        past = Memory('P', (
            event(12, '~', '', notes=(earlier,)),
            event(24, '+', '', notes=(Delivery('S', 'P', 'rain', 23, 24, 'before'),)),
            event(36, '*', '', notes=(Delivery('T', 'P', 'rain', 35, 36, 'before'),)),
            Event(view(48, 'T'), None, Change('still', (0, 0, 0, 0),
                  heard=(('S', 'rain'),)), (late,))))
        link = via(recall(past, view(60), BANK), quote)
        self.assertEqual([e.tick for e in link.other_records], [24])

    def test_unfamiliar_item_names_and_counting_by_date(self):
        for token in ('shell', 'arbitrary-17'):
            past = Memory('P', (event(0, '~', '', (token, token)), event(12, '+', '', (token,)),
                                event(24, '*', '', (token,)), event(36, '~', '')))
            link = via(recall(past, view(48), BANK), Cue('item', token))
            self.assertEqual(link.together, (Reference(0, (0, 1)),))
            self.assertEqual([e.tick for e in link.other_records], [12, 24])
            self.assertEqual(link.record_contrast, Fraction(-1, 2))

    def test_absent_source_no_invented_path_or_fallback(self):
        for events in [(), (event(0, '~', 'X'),), (event(12, '+', 'X'),)]:
            result = recall(Memory('P', events), view(24), BANK)
            self.assertEqual(result.links, ())
        with self.assertRaises(ValueError):
            recall(Memory('Q'), view(24), BANK)
        for t in (24, 36):
            with self.assertRaises(ValueError):
                recall(Memory('P', (event(t, '~', 'X'),)), view(24), BANK)

    def test_exhaustive_binary_incidence_against_ordered_pair_definition(self):
        # Independent brute force over four dated cards. A pair needs a
        # witnessed name on both dates, and exactly the first has the seed.
        for rows in product(product(('~', '+'), ('X', '')), repeat=4):
            expected = {(12*i, 12*j) for i, a in enumerate(rows) for j, b in enumerate(rows)
                        if a == ('~', 'X') and b == ('+', 'X')}
            past = Memory('P', tuple(event(12*i, *r) for i, r in enumerate(rows)))
            match = recall(past, view(48), BANK)
            actual = {(t.tick, e.tick) for link in match.links if link.via == X
                      for t in link.together for e in link.other_records}
            self.assertEqual(actual, expected, rows)
