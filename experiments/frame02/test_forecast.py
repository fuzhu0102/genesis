"""Only the estimator runs. Every history and query below is an independent fixture."""
from fractions import Fraction
import importlib.util
import unittest
from perception import Body, Delivery, View
from personal import Act, Change, Event, Memory


A = Act('pick', (2, 0))
B = Act('rest')
HIT = Change('picked', (0, 0, 1, 0), (('fruit', 1),))
MISS = Change('blocked', (0, 0, 1, 0))


UNSEEN = object()


def seen(tick, neighbor, x=1):
    body = Body('Q', (x, 0), 2, 3, 1, 6, ())
    # P also has access to the fruit regardless of the more distant cue.
    cells = (((x-1, 0), '.', ''), ((x, 0), '.', 'Q'), ((x+1, 0), '*', 'P'))
    if neighbor is not UNSEEN:
        if x > 1:
            cells = (((x-2, 0), '.', ''),) + cells
        cells += (((x+2, 0), '.', neighbor),)
    return View(tick, body, cells, (), (x+1 if neighbor is UNSEEN else x+2, 0))


def history(swap=False):
    result = (MISS, HIT, MISS, HIT)
    cues = ('X', '', 'X', '') if not swap else ('', 'X', '', 'X')
    return Memory('Q', tuple(Event(seen(t, cue), A, outcome)
                             for t, cue, outcome in zip((0, 12, 24, 36), cues, result)))


class Forecasts(unittest.TestCase):
    def test_an_owner_label_is_not_a_checked_personal_store(self):
        from types import SimpleNamespace
        from forecast import forecast
        with self.assertRaises(ValueError):
            forecast(SimpleNamespace(owner='Q', events=()), seen(48, 'X'), (A,))
        with self.assertRaises(ValueError):
            forecast(Memory('Q'), SimpleNamespace(body=Body('Q', (1, 0), 0, 0, 0, 1, ()), tick=48), (A,))

    def test_no_act_has_its_own_history_not_a_wait_command(self):
        from forecast import forecast
        change = Change('still', (1, 0, 0, 0), heard=(('Z', 'east'),))
        prior = Memory('Q', (Event(seen(12, 'X'), None, change,
                                   (Delivery('Z', 'Q', 'east', 11, 12, 'after'),)),))
        passive, wait = forecast(prior, seen(24, 'X'), (None, Act('wait')))
        self.assertEqual((passive.direct, passive.outcomes), ((12,), ((change, Fraction(2, 3)),)))
        self.assertEqual((wait.evidence, wait.unresolved), ((), 1))

    def test_identity_and_presence_need_not_vary_together(self):
        from forecast import forecast
        for order in (('X', 'Y'), ('Y', 'X')):
            past = Memory('Q', tuple(Event(seen(t, name), A, outcome) for t, name, outcome
                                     in zip((0, 12, 24, 36), order * 2, (MISS, HIT) * 2, strict=True)))
            for who, mass in ((order[0], 13), (order[1], 27), (None, 6)):
                p, = forecast(past, seen(48, who), (A,))
                self.assertEqual(dict(p.outcomes)[HIT], Fraction(mass, 49))
                self.assertFalse(any(('occupied:2,0',) in c.cues for c in p.contrasts))
                if who is None:
                    self.assertEqual(p.unresolved, Fraction(37, 49))

    def test_visible_stranger_is_not_an_empty_or_missing_cell(self):
        from forecast import forecast
        for cue, unknown in ((None, Fraction(23, 49)), ('', Fraction(9, 49)), (UNSEEN, Fraction(1, 7))):
            p, = forecast(history(), seen(56 if cue is UNSEEN else 48, cue), (A,))
            self.assertEqual(p.unresolved, unknown)
        for cue, matched in ((None, (0, 24)), (UNSEEN, ())):
            past = Memory('Q', (Event(seen(8 if cue is UNSEEN else 0, cue), A, MISS),
                                 Event(seen(12, ''), A, HIT),
                                 Event(seen(32 if cue is UNSEEN else 24, cue), A, MISS),
                                 Event(seen(36, ''), A, HIT)))
            p, = forecast(past, seen(48, None), (A,))
            self.assertEqual([c.matches for c in p.contrasts if ('contact:2,0',) in c.cues], [matched])

    def test_adding_or_omitting_target_is_not_direct_experience(self):
        from forecast import forecast
        unset, fixed = Act('point'), Act('point', (2, 0))
        prior_dates = (0, 12, 24, 36)
        for old, new in ((unset, fixed), (fixed, unset)):
            prior = Memory('Q', tuple(Event(seen(t, 'X'), old, Change('x', (0, 0, 1, 0)))
                                      for t in prior_dates))
            known, other = forecast(prior, seen(48, 'X'), (old, new))
            with self.subTest(old=old):
                self.assertTrue(any(('offset',) in c.cues and not c.matches for c in other.contrasts))
                self.assertEqual((known.unresolved, other.unresolved), (Fraction(1, 6), Fraction(7, 12)))
                self.assertEqual((known.direct, known.analogies), (prior_dates, ()))
                self.assertEqual((other.direct, other.analogies), ((), prior_dates))

    def test_pairing_not_last_outcome_or_success_count(self):
        self.assertIsNotNone(importlib.util.find_spec('forecast'), 'missing before-action estimate')
        from forecast import forecast
        for swap in (False, True):
            p, = forecast(history(swap), seen(48, 'X'), (A,))
            mass = dict(p.outcomes)
            self.assertEqual(mass[HIT] > mass[MISS], swap)
            self.assertEqual((mass[HIT], mass[MISS], p.unresolved),
                             (Fraction(27 if swap else 13, 49), Fraction(13 if swap else 27, 49), Fraction(9, 49)))
            self.assertEqual(p.evidence, (0, 12, 24, 36))
            self.assertEqual(sum(mass.values()) + p.unresolved, Fraction(1))
            self.assertGreater(p.unresolved, 0)

    def test_remove_only_discriminating_cue(self):
        from forecast import forecast
        self.assertEqual(forecast(history(), seen(56, UNSEEN), (A,)),
                         forecast(history(True), seen(56, UNSEEN), (A,)))
        p, = forecast(history(), seen(56, UNSEEN), (A,))
        self.assertEqual(dict(p.outcomes), {MISS: Fraction(3, 7), HIT: Fraction(3, 7)})

    def test_translation_new_action_and_reordered_requests(self):
        from forecast import forecast
        elsewhere = Act('pick', (6, 0))
        empty, there, passive = forecast(history(), seen(48, 'X', x=5), (B, elsewhere, None))
        self.assertEqual((empty.act, there.act, passive.act), (B, elsewhere, None))
        self.assertEqual(empty.outcomes, ())
        self.assertEqual(passive.unresolved, 1)
        self.assertEqual((there.direct, there.analogies), ((), (0, 12, 24, 36)))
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
        self.assertEqual((known.unresolved, other.unresolved), (Fraction(1, 6), Fraction(7, 12)))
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
        self.assertEqual(dict(revised.outcomes), {MISS: Fraction(3, 8), HIT: Fraction(1, 2)})

    def test_joint_cost_without_success_or_individual_cue_difference(self):
        from forecast import forecast
        from dataclasses import replace
        act = Act('turn')  # new symbol for the estimator, not a supported body command
        damage = Change('turned', (0, 0, 1, -1))
        safe = Change('turned', (0, 0, 1, 0))
        for flip in (False, True):
            events = []
            for i, (stock, heard) in enumerate(((0, 0), (0, 1), (1, 0), (1, 1)) * 3):
                t = (i + 1) * 12
                v = seen(t, '')
                b = replace(v.body, bag=('t',) if stock ^ flip else ())
                notes = (Delivery('P', 'Q', 'east', t-1, t, 'before'),) if heard else ()
                v = replace(v, body=b, arrivals=notes)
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
