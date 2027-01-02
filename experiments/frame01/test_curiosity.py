"""Handwritten judgements: no perception, retrieval, planner or world is run here."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agenda
from experience import Archive, Episode, Impulse
from frame import Body, Choice, Mind, View

K, L, HERE, R = 'B', (0, 0), (1, 0), (2, 0)
B = Body(K, HERE, 1, 0, thirst=2)
V = View(6, HERE, ((L, '~'), (HERE, '.'), (R, '~')), ('A',))
EXPLORE = Impulse(K, 6, 'explore', Choice('wait'), (), (), '', '平静', alternatives=('water',))
BEFORE = (True, False, False, True)
MISS = Episode(5, 'drink', L, '~', 'blocked', -1, 'drank', context=BEFORE, goal='water')
QUIET = Episode(5, 'wait', HERE, '.', 'still', 0, 'still', context=BEFORE)


class Curiosity(unittest.TestCase):
    def test_a_new_question_is_grounded_in_personal_surprise_not_a_supplied_task(self):
        self.assertIn('puzzles', agenda.Question.__dataclass_fields__)
        for location in (L, R):
            case = replace(MISS, at=location)
            result = agenda.consider(B, Mind(), V, EXPLORE, (), '', None, Archive(K, (case,)))
            self.assertEqual(len(result.puzzles), 1)
            item, = result.puzzles
            self.assertEqual((item.owner, item.opened, item.latest, item.action, item.tile),
                             (K, 5, 5, Choice('drink', location), '~'))
            self.assertEqual(item.guesses, (('near', False), ('tired', True), ('hunger', True), ('thirst', False)))
            self.assertIsNone(result.probe)  # not an order to immediately repeat a failed action
        for events in ((), (QUIET,), (replace(MISS, expected='blocked'),), (replace(MISS, expected=''),),
                       (replace(MISS, peer='A', verb='give', expected='gave', tile='.', at=HERE),)):
            result = agenda.consider(B, Mind(), V, EXPLORE, (), '', None, Archive(K, events))
            self.assertEqual((result.puzzles, result.probe, result.goal), ((), None, 'explore'))

    def test_only_a_discriminating_opportunity_can_redirect_idle_exploration(self):
        self.assertTrue(hasattr(agenda, 'Puzzle'))
        for location in (R, L):
            issue = agenda.Puzzle(K, 0, 0, Choice('drink', location), '~',
                                  (('near', False), ('tired', True), ('hunger', True), ('thirst', False)))
            for b, v, mind, urge, aim, wants in (
                    (B, V, Mind(), EXPLORE, '', True),
                    (replace(B, hunger=0), V, Mind(), EXPLORE, '', False),
                    (B, replace(V, tiles=((HERE, '.'),)), Mind(), EXPLORE, '', False),
                    (B, replace(V, tiles=((HERE, '.'), (location, '='))), Mind(), EXPLORE, '', False),
                    (B, V, Mind(veto=('drink',)), EXPLORE, '', False),
                    (B, V, Mind(), EXPLORE, 'food', False),
                    (B, V, Mind(), replace(EXPLORE, goal='water', proposal=Choice('drink', R)), '', False)):
                result = agenda.consider(b, mind, v, urge, (), aim, None, Archive(K, (QUIET,)), (issue,))
                self.assertEqual(result.puzzles, (issue,))  # original detail long gone
                self.assertEqual(result.probe, issue if wants else None)
                self.assertEqual(result.goal, 'probe' if wants else urge.goal)
                self.assertFalse(result.exchange or result.objections)
        for broken in ((replace(issue, owner='A'),), (issue, issue), (replace(issue, latest=6),)):
            with self.assertRaises(ValueError):
                agenda.consider(B, Mind(), V, EXPLORE, (), '', None, Archive(K, (QUIET,)), broken)

    def test_an_unavailable_probe_does_not_crowd_out_a_weaker_opportunity(self):
        first = agenda.Puzzle(K, 0, 0, Choice('drink', L), '~',
                              (('near', False), ('tired', True), ('hunger', True), ('thirst', False)))
        carrying = replace(B, bag=('wood',))
        for verb, tile, occupied in (('cut', 'T', ()), ('build', '~', (R,))):
            view = replace(V, tiles=((HERE, '.'), (L, '~'), (R, tile)), occupied=occupied)
            better = agenda.Puzzle(K, 1, 1, Choice(verb, R), tile, (('near', False), ('hunger', True)))
            result = agenda.consider(carrying, Mind(), view, EXPLORE, (), '', None,
                                     Archive(K, (QUIET,)), (first, better))
            with self.subTest(verb=verb):
                self.assertEqual(result.probe, first)
                self.assertEqual(result.puzzles, (first, better))

    def test_contrary_results_narrow_then_can_refute_all_current_explanations(self):
        self.assertTrue(hasattr(agenda, 'Puzzle'))
        item = agenda.Puzzle(K, 0, 0, Choice('drink', L), '~',
                             (('near', False), ('tired', True), ('hunger', True), ('thirst', False)))
        other = replace(item, action=Choice('drink', R), opened=1, latest=1)
        success = replace(MISS, outcome='drank', expected='blocked', relief=1, context=(True, False, True, True))
        right = replace(item, guesses=(('hunger', True),), latest=5)
        for fact, keep, released in ((success, (right, other), ()),
                                     (replace(success, context=BEFORE), (other,), (item,)),
                                     (replace(success, goal='probe'), (right, other), ()),
                                     (QUIET, (item, other), ())):
            result = agenda.consider(B, Mind(), V, EXPLORE, (), '', None, Archive(K, (fact,)), (item, other))
            self.assertEqual((result.puzzles, result.released), (keep, released))
        # A prior success at the same place must constrain the very first question, too.
        prior = replace(success, tick=3, expected='drank')
        result = agenda.consider(B, Mind(), V, EXPLORE, (), '', None, Archive(K, (prior, MISS)))
        self.assertEqual(result.puzzles, (replace(right, opened=5),))

    def test_the_last_guess_can_be_refuted_by_an_ordinary_attempt(self):
        # Current limitation: no competing prediction, hence no dedicated probe.
        single = agenda.Puzzle(K, 0, 3, Choice('drink', L), '~', (('hunger', True),))
        for hunger in (0, 1):
            quiet = agenda.consider(replace(B, hunger=hunger), Mind(), V, EXPLORE, (), '', None,
                                    Archive(K, (QUIET,)), (single,))
            self.assertEqual((quiet.puzzles, quiet.probe, quiet.released), ((single,), None, ()))
        ordinary = replace(MISS, outcome='drank', expected='drank', relief=1, goal='water')
        reviewed = agenda.consider(B, Mind(), V, EXPLORE, (), '', None, Archive(K, (ordinary,)), (single,))
        self.assertEqual((reviewed.puzzles, reviewed.released), ((), (single,)))

    def test_a_better_split_beats_the_oldest_question_and_ties_do_not_use_coordinates(self):
        self.assertTrue(hasattr(agenda, 'Puzzle'))
        old = agenda.Puzzle(K, 0, 0, Choice('drink', L), '~',
                            (('near', False), ('tired', True), ('hunger', True), ('thirst', False)))
        new = agenda.Puzzle(K, 2, 3, Choice('drink', R), '~', (('tired', True), ('hunger', True)))
        for first, second, wanted in ((old, new, new), (replace(old, guesses=new.guesses), new,
                                                        replace(old, guesses=new.guesses))):
            for issues in ((first, second), (second, first)):
                result = agenda.consider(B, Mind(), V, EXPLORE, (), '', None, Archive(K, (QUIET,)), issues)
                self.assertEqual(result.probe, wanted)
