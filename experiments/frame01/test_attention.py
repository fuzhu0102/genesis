"""Separate hand-written inputs. No replay and no output used as another stage's input."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agenda
from experience import Archive, Episode, Impulse
from frame import Body, Choice, Mind, View


POND, HERE, OTHER = (1, 0), (2, 0), (3, 0)
DRINK = Choice('drink', POND)
B = Body('B', HERE, 2, 1, thirst=2)
V = View(6, HERE, (((0, 0), '.'), (POND, '~'), (HERE, '.'), (OTHER, '~')), ('A',), ((0, 0),))
REST = Impulse('B', 6, 'rest', Choice('rest'), (), (), '', '平静', alternatives=('rest', 'water'))
EARLY = Episode(3, 'drink', POND, '~', 'drank', 6, 'drank', context=(True, False, True, True),
                goal='water', changes=(-1, 8, -1, 0))
MISS = Episode(5, 'drink', POND, '~', 'blocked', -2, 'drank', context=(True, False, True, True),
               goal='water', changes=(0, -1, -1, 0))
QUIET = Episode(5, 'wait', HERE, '.', 'still', -1, 'still', context=(True, True, True, True),
                changes=(0, -1, 0, 0))


class VisibleDistinction(unittest.TestCase):
    def test_no_visible_occupant_is_not_the_same_as_a_visible_empty_bank(self):
        from frame import Person, Scene, sense
        bank = (0, 0)
        for tick, place, health, visible, occupied, names in (
                (6, bank, 6, True, True, ('A',)), (6, OTHER, 6, True, False, ('A',)),
                (8, bank, 6, False, False, ()), (6, bank, 0, True, True, ())):
            with self.subTest(tick=tick, place=place, health=health):
                neighbour = Body('A', place, 0, 0, health=health)
                view = sense(Scene(tick, ('.~..',), (Person(B, Mind()), Person(neighbour, Mind()))), 'B')
                self.assertEqual((bank in dict(view.tiles), bank in view.occupied, view.near),
                                 (visible, occupied, names))

    def test_an_ordinary_drink_does_not_store_every_detail_in_sight(self):
        from effects import Effect
        from experience import remember
        b = replace(B, tired=0)
        order = replace(DRINK, reason='drank')
        receipt = Effect(replace(b, tired=1, thirst=0), 'drank', 6, order)
        tiles = (((0, 0), '.'), (POND, '~'), (HERE, '.'), (OTHER, '.'))
        archives = []
        for who, cell in (('A', (0, 0)), ('A', OTHER), ('C', (0, 0))):
            view = View(6, HERE, tiles, (who,), (cell,))
            archives.append(remember(Archive('B'), b, view, order, receipt, 'drank', 'water'))
        self.assertEqual(archives[0].episodes[0].context, (True, False, True, True))
        self.assertEqual(archives, [archives[0]] * 3)

    def test_without_a_new_distinction_the_last_drink_wins(self):
        from experience import anticipate
        view = View(6, HERE, (((0, 0), '.'), (POND, '~'), (HERE, '.'), (OTHER, '.')), ('A',), ((0, 0),))
        last = replace(EARLY, tick=5, expected='blocked', relief=1, changes=(0, 2, -1, 0))
        for first in (EARLY, replace(MISS, tick=3, changes=(-1, 0, -1, 0))):
            with self.subTest(first=first.outcome):
                self.assertEqual(anticipate(Archive('B', (first, last)), view, DRINK), 'drank')


class LostExplanation(unittest.TestCase):
    def test_the_first_surprise_may_already_rule_out_every_guess(self):
        middle = Episode(4, 'rest', HERE, '.', 'rested', 1, 'rested', context=(True, True, True, True),
                         goal='rest', changes=(0, 0, 1, 0))
        result = agenda.consider(B, Mind(), V, REST, (), '', None, Archive('B', (EARLY, middle, MISS)))
        self.assertEqual((result.puzzles, result.released, result.probe, result.goal), ((), (), None, 'rest'))
        gap = getattr(result, 'unexplained', None)
        self.assertIsNotNone(gap, 'same circumstances, opposite receipts: not an uneventful wait')
        self.assertEqual((gap.owner, gap.action, gap.tile, gap.opened, gap.evidence),
                         ('B', DRINK, '~', None, (3, 5)))
        for events in ((QUIET,), (EARLY, QUIET), (EARLY, replace(MISS, expected='blocked')),
                       (EARLY, replace(MISS, context=())), (EARLY, replace(MISS, tick=4)),
                       (EARLY, replace(MISS, at=OTHER)), (replace(EARLY, at=OTHER), MISS),
                       (EARLY, replace(MISS, context=(True, True, True, True)))):
            with self.subTest(events=events):
                other = agenda.consider(B, Mind(), V, REST, (), '', None, Archive('B', events))
                self.assertIsNone(other.unexplained)

    def test_a_predicted_result_can_exhaust_an_old_question_even_when_busy(self):
        prior = agenda.Puzzle('B', 0, 3, DRINK, '~', (('hunger', True),))
        elsewhere = agenda.Puzzle('B', 1, 1, Choice('drink', OTHER), '~', (('near', False),))
        previous = replace(MISS, tick=3, context=(True, False, False, True),
                           changes=(-1, 0, -1, 0))
        events = (previous, replace(MISS, expected='blocked'))
        result = agenda.consider(B, Mind(), V, REST, (), 'food', None, Archive('B', events), (prior, elsewhere))
        self.assertEqual((result.puzzles, result.released, result.goal, result.probe),
                         ((elsewhere,), (prior,), 'rest', None))
        gap = getattr(result, 'unexplained', None)
        self.assertIsNotNone(gap, 'dropping a guess must not erase what contradicted it')
        self.assertEqual((gap.owner, gap.action, gap.tile, gap.opened, gap.evidence),
                         ('B', DRINK, '~', 0, (5,)))


class SavedFailure(unittest.TestCase):
    def test_a_different_probe_can_coexist_with_the_failed_explanation(self):
        from continuity import _check_puzzles
        from planning import Thought
        old = agenda.Puzzle('B', 0, 3, DRINK, '~', (('hunger', True),))
        other = agenda.Puzzle('B', 1, 1, Choice('drink', OTHER), '~',
                              (('near', True), ('tired', False), ('hunger', False), ('thirst', True)))
        gap = agenda.Unexplained('B', DRINK, '~', 0, (5,))
        review = agenda.Question('probe', (), '', puzzles=(other,), released=(old,), probe=replace(other),
                                 unexplained=gap)
        urge = Impulse('B', 6, 'explore', Choice('wait'), (), (), '', '平静', alternatives=('rest', 'water'))
        idea = Thought('B', 6, None, (Choice('drink', OTHER, reason='drank'),), (), '', topic='probe')
        def inspect(q):
            _check_puzzles(B, V, (old, other), (replace(MISS, expected='blocked'),), q, idea, urge, False)
        inspect(review)
        for bad in (replace(review, unexplained=None), replace(review, probe=old),
                    replace(review, probe=replace(other, opened=True)),
                    replace(review, probe=replace(other, latest=1.0))):
            with self.subTest(review=bad), self.assertRaises(ValueError):
                inspect(bad)

    def inspect(self, gap, events=(EARLY, MISS), prior=(), busy=True, released=None):
        from continuity import _check_puzzles
        from planning import Thought
        review = agenda.Question('rest', (), '', released=prior if released is None else released, unexplained=gap)
        idea = Thought('B', 6, None, (Choice('rest', reason='rested'),), (), '', topic='rest')
        _check_puzzles(B, V, prior, events, review, idea, REST, busy)

    def test_even_a_busy_person_has_their_own_evidence_or_none(self):
        gap = agenda.Unexplained('B', DRINK, '~', None, (3, 5))
        self.inspect(gap)
        self.inspect(None, (QUIET,))
        for bad in (None, replace(gap, owner='A'), replace(gap, tile='.'), replace(gap, opened=0),
                    replace(gap, action=Choice('drink', OTHER)), replace(gap, evidence=(5,)),
                    replace(gap, evidence=(3, 4, 5)), replace(gap, evidence=(5, 3))):
            with self.subTest(gap=bad), self.assertRaises(ValueError):
                self.inspect(bad)
        for events in ((QUIET,), (replace(EARLY, at=OTHER), MISS), (EARLY, replace(MISS, expected='blocked'))):
            with self.subTest(events=events), self.assertRaises(ValueError):
                self.inspect(gap, events)

    def test_a_closed_puzzle_is_not_a_dated_observation(self):
        old = agenda.Puzzle('B', 0, 3, DRINK, '~', (('hunger', True),))
        gap = agenda.Unexplained('B', DRINK, '~', 0, (5,))
        self.inspect(gap, (MISS,), (old,))
        for changes in ({'opened': None}, {'opened': False}, {'evidence': (0, 5)},
                        {'evidence': (5.0,)}, {'action': Choice('drink', (True, 0))}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.inspect(replace(gap, **changes), (MISS,), (old,))

    def test_dates_cannot_change_type_on_the_other_copy(self):
        old = agenda.Puzzle('B', 0, 3, DRINK, '~', (('hunger', True),))
        gap = agenda.Unexplained('B', DRINK, '~', 0, (5,))
        for dates in ({'opened': False}, {'latest': 3.0}):
            with self.subTest(dates=dates), self.assertRaises(ValueError):
                self.inspect(gap, (MISS,), (old,), released=(replace(old, **dates),))
        with self.assertRaises(ValueError):
            self.inspect(gap, (replace(MISS, tick=5.0),), (old,))
