"""Only the estimator runs. Every history and query below is an independent fixture."""
from fractions import Fraction
import importlib.util
import unittest
from perception import Body, View
from personal import Act, Change, Event, Memory


A = Act('pick', (2, 0))
B = Act('rest')
HIT = Change('picked', (0, 0, 1, 0), (('fruit', 1),))
MISS = Change('blocked', (0, 0, 1, 0))


def seen(tick, neighbor, x=1):
    body = Body('Q', (x, 0), 2, 3, 1, 6, ())
    # P also has access to the fruit regardless of the more distant cue.
    cells = (((x-1, 0), '.', ''), ((x, 0), '.', 'Q'), ((x+1, 0), '*', 'P'))
    if neighbor is not None:
        if x > 1:
            cells = (((x-2, 0), '.', ''),) + cells
        cells += (((x+2, 0), '.', neighbor),)
    return View(tick, body, cells, ())


def history(swap=False):
    result = (MISS, HIT, MISS, HIT)
    cues = ('X', '', 'X', '') if not swap else ('', 'X', '', 'X')
    return Memory('Q', tuple(Event(seen(t, cue), A, outcome)
                             for t, cue, outcome in zip((0, 12, 24, 36), cues, result)))


class Forecasts(unittest.TestCase):
    def test_pairing_not_last_outcome_or_success_count(self):
        self.assertIsNotNone(importlib.util.find_spec('forecast'), 'missing before-action estimate')
        from forecast import forecast
        for swap in (False, True):
            p, = forecast(history(swap), seen(48, 'X'), (A,))
            mass = dict(p.outcomes)
            self.assertEqual(mass[HIT] > mass[MISS], swap)
            self.assertEqual(p.evidence, (0, 12, 24, 36))
            self.assertEqual(sum(mass.values()) + p.unresolved, Fraction(1))
            self.assertGreater(p.unresolved, 0)

    def test_remove_only_discriminating_cue(self):
        from forecast import forecast
        self.assertEqual(forecast(history(), seen(56, None), (A,)),
                         forecast(history(True), seen(56, None), (A,)))

    def test_translation_new_action_and_reordered_requests(self):
        from forecast import forecast
        elsewhere = Act('pick', (6, 0))
        empty, there, passive = forecast(history(), seen(48, 'X', x=5), (B, elsewhere, None))
        self.assertEqual((empty.act, there.act, passive.act), (B, elsewhere, None))
        self.assertEqual(empty.outcomes, ())
        self.assertEqual(passive.unresolved, 1)
        self.assertGreater(dict(there.outcomes)[MISS], dict(there.outcomes)[HIT])
        self.assertEqual(forecast(history(), seen(48, 'X', x=5), (None, elsewhere, B)),
                         (passive, there, empty))

    def test_novel_argument_cannot_claim_the_same_evidence(self):
        from forecast import forecast
        from dataclasses import replace
        def stocked(t):
            v = seen(t, 'X')
            return replace(v, body=replace(v.body, bag=('fruit',)))
        old, new = Act('give', peer='P'), Act('give', peer='X')
        # Handwritten personal histories: no interaction or decision is run.
        change = Change('gave', (0, 0, 1, 0), (('fruit', -1),))
        events = tuple(Event(stocked(t), old, change) for t in (0, 12, 24, 36))
        known, other = forecast(Memory('Q', events), stocked(48), (old, new))
        self.assertGreater(other.unresolved, known.unresolved)
        self.assertTrue(any(('peer',) in c.cues and not c.matches for c in other.contrasts))
        self.assertGreater(dict(other.outcomes)[change], 0)  # a possible analogy remains

    def test_novel_label_does_not_multiply_evidence_for_an_old_partition(self):
        from forecast import forecast
        for cue in ('X', 'Y'):
            p, = forecast(history(), seen(48, cue), (A,))
            base, = [c for c in p.contrasts if () in c.cues]
            self.assertEqual(base.share, Fraction(2, 7))
            self.assertEqual(sum(c.share for c in p.contrasts), 1)

    def test_contrary_observations_change_the_estimate(self):
        from forecast import forecast
        extra = tuple(Event(seen(t, 'X'), A, HIT) for t in (48, 60))
        prior, = forecast(history(), seen(72, 'X'), (A,))
        revised, = forecast(Memory('Q', (*history().events, *extra)), seen(72, 'X'), (A,))
        self.assertGreater(dict(prior.outcomes)[MISS], dict(prior.outcomes)[HIT])
        self.assertLess(dict(revised.outcomes)[MISS], dict(revised.outcomes)[HIT])

    def test_joint_cost_without_success_or_individual_cue_difference(self):
        from forecast import forecast
        from dataclasses import replace
        act = Act('turn')  # new symbol for the estimator, not a supported body command
        damage = Change('turned', (0, 0, 1, -1))
        safe = Change('turned', (0, 0, 1, 0))
        for flip in (False, True):
            events = []
            for i, (stock, heard) in enumerate(((0, 0), (0, 1), (1, 0), (1, 1)) * 3):
                v = seen(i * 12, '')
                b = replace(v.body, bag=('t',) if stock ^ flip else ())
                v = replace(v, body=b, heard=('P',) if heard else ())
                events.append(Event(v, act, damage if stock ^ heard else safe))
            p, = forecast(Memory('Q', tuple(events)), seen(156, ''), (act,))
            self.assertEqual(dict(p.outcomes)[damage] > dict(p.outcomes)[safe], flip)
            self.assertTrue(any(('heard', 'inventory') in c.cues for c in p.contrasts))

    def test_reject_foreign_future_and_repeated_observations(self):
        from forecast import forecast
        with self.assertRaises(ValueError):
            forecast(Memory('Y'), seen(48, 'X'), (A,))
        with self.assertRaises(ValueError):
            forecast(history(), seen(36, ''), (A,))
        with self.assertRaises(ValueError):
            Memory('Q', (Event(seen(2, ''), A, HIT), Event(seen(2, 'X'), A, MISS)))
