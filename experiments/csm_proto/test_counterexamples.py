"""Reproducible counterexamples against Frame 02 experiments/frame02/forecast.py (read-only).

Each test supplies an independent handwritten anonymous fixture directly to
experiments/frame02/forecast.py and asserts the exact failure mode documented in
research/credal_microkernel.md. No outputs are chained between components.
"""
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import sys
import unittest

_FRAME02 = Path(__file__).resolve().parents[1] / 'frame02'
if str(_FRAME02) not in sys.path:
    sys.path.insert(0, str(_FRAME02))

from forecast import forecast as frame02_forecast
from perception import Body, Delivery, View, sense
from personal import Act, Change, Event, Memory

A = Act('pick', (2, 0))
HIT = Change('picked', (0, 0, 1, 0), (('fruit', 1),))
MISS = Change('blocked', (0, 0, 1, 0))


def _row_view(tick, neighbor, hunger=2, thirst=3, tired=1, unseen=False):
    body = Body('Q', (1, 0), hunger, thirst, tired, 6, ())
    cells = (((0, 0), '.', ''), ((1, 0), '.', 'Q'), ((2, 0), '*', 'P'))
    if not unseen:
        cells += (((3, 0), '.', neighbor),)
    return View(tick, body, cells, (), (2 if unseen else 3, 0))


class Frame02ForecastCounterexamples(unittest.TestCase):
    def test_c1a_blindness_at_night_matches_daytime_certainty_on_constant_cue(self):
        """Four daytime X->HIT events: seeing empty/stranger raises unresolved to 7/12,
        but going blind at night drops unresolved back to 1/6 (identical to seeing X)."""
        mem = Memory('Q', tuple(Event(_row_view(t, 'X'), A, HIT) for t in (0, 12, 24, 36)))
        day_x, = frame02_forecast(mem, _row_view(48, 'X'), (A,))
        day_empty, = frame02_forecast(mem, _row_view(48, ''), (A,))
        day_stranger, = frame02_forecast(mem, _row_view(48, None), (A,))
        night_blind, = frame02_forecast(mem, _row_view(56, '', unseen=True), (A,))

        self.assertEqual(day_x.unresolved, Fraction(1, 6))
        self.assertEqual(day_empty.unresolved, Fraction(7, 12))
        self.assertEqual(day_stranger.unresolved, Fraction(7, 12))
        # Blindness ignores the missing cue and reproduces full daytime-X certainty.
        self.assertEqual(night_blind.unresolved, Fraction(1, 6))
        self.assertEqual(dict(night_blind.outcomes), dict(day_x.outcomes))

    def test_c1b_blindness_lowers_unresolved_and_erases_hidden_cue_vs_pure_noise(self):
        """On X->MISS / ''->HIT, going blind at night yields unresolved 1/7 < 9/49 (seen empty)
        and produces the exact same Forecast as irreducible random noise."""
        mem_cue = Memory('Q', tuple(
            Event(_row_view(t, c), A, o)
            for t, c, o in zip((0, 12, 24, 36), ('X', '', 'X', ''), (MISS, HIT, MISS, HIT))
        ))
        mem_noise = Memory('Q', (
            Event(_row_view(0, 'X'), A, MISS),
            Event(_row_view(12, 'X'), A, HIT),
            Event(_row_view(24, ''), A, MISS),
            Event(_row_view(36, ''), A, HIT),
        ))
        day_empty, = frame02_forecast(mem_cue, _row_view(48, ''), (A,))
        day_stranger, = frame02_forecast(mem_cue, _row_view(48, None), (A,))
        night_cue, = frame02_forecast(mem_cue, _row_view(56, '', unseen=True), (A,))
        night_noise, = frame02_forecast(mem_noise, _row_view(56, '', unseen=True), (A,))

        self.assertEqual(day_empty.unresolved, Fraction(9, 49))
        self.assertEqual(day_stranger.unresolved, Fraction(23, 49))
        self.assertEqual(night_cue.unresolved, Fraction(1, 7))
        self.assertLess(night_cue.unresolved, day_empty.unresolved)
        # Structurally indistinguishable from irreducible noise: hidden cue completely erased.
        self.assertEqual(night_cue, night_noise)

    def test_c2_atomic_change_fragmentation_and_singleton_counter_overfitting(self):
        """Four 100%-successful fruit picks across normal ticks (passive hunger/thirst ticks
        and one ambient greeting) plus rising tired=0..3 -> 4 collapse picked prob to 33.7%."""
        c0 = Change('picked', (0, 0, 1, 0), (('fruit', 1),))
        c1 = Change('picked', (1, 0, 1, 0), (('fruit', 1),))
        c2 = Change('picked', (0, 1, 1, 0), (('fruit', 1),))
        c3 = Change('picked', (0, 0, 1, 0), (('fruit', 1),), heard=(('P', 'hi'),))
        mem = Memory('Q', (
            Event(_row_view(0, '', hunger=0, thirst=0, tired=0), A, c0),
            Event(_row_view(2, '', hunger=0, thirst=1, tired=1), A, c2),
            Event(_row_view(3, '', hunger=1, thirst=2, tired=2), A, c1),
            Event(_row_view(4, '', hunger=2, thirst=2, tired=3), A, c3,
                  (Delivery('P', 'Q', 'hi', 4, 4, 'after'),)),
        ))
        f, = frame02_forecast(mem, _row_view(5, '', hunger=2, thirst=3, tired=4), (A,))
        picked_mass = sum((p for c, p in f.outcomes if c.outcome == 'picked'), Fraction(0))
        self.assertEqual(f.unresolved, Fraction(6089, 9189))
        self.assertEqual(picked_mass, Fraction(3100, 9189))
        self.assertGreater(f.unresolved, Fraction(3, 5))
        # Even on 2-class alternating data, monotonic counter singleton (1/81) beats unsplit (1/90).
        mem_cnt = Memory('Q', tuple(
            Event(_row_view(t, cue, hunger=h, thirst=h, tired=h), A, out)
            for t, cue, h, out in ((0, 'X', 1, MISS), (12, '', 2, HIT),
                                   (24, 'X', 3, MISS), (36, '', 4, HIT))
        ))
        f_cnt, = frame02_forecast(mem_cnt, _row_view(48, 'X', hunger=5, thirst=5, tired=5), (A,))
        shares = {c.cues: c.share for c in f_cnt.contrasts}
        unsplit_share = shares[((),)]
        singleton_share = next(sh for cues, sh in shares.items() if ('hunger',) in cues)
        self.assertGreater(singleton_share, unsplit_share)

    def test_c3_combinatorial_2cue_prior_dilution_under_orthogonal_novelty(self):
        """In an 8-event 2D grid where X predicts MISS 4/4 and '' predicts HIT 4/4,
        orthogonal body readings advancing to novel values (2,2,2) nearly double unresolved."""
        def mk2d(tick, x_here, h, th, ti, bg):
            b = Body('Q', (2, 2), h, th, ti, 6, ())
            grid = [list('.....') for _ in range(5)]
            grid[2][3] = '*'
            grid[1][2] = '.' if bg[0] == 0 else '+'
            grid[3][2] = '.' if bg[1] == 0 else '+'
            grid[2][1] = '.' if bg[2] == 0 else '+'
            grid[0][2] = '.' if bg[3] == 0 else 'T'
            grid[4][2] = '.' if bg[4] == 0 else 'T'
            others = [((3, 2), 'P')] + ([((4, 2), 'X')] if x_here else [])
            return sense(tick, b, tuple(''.join(r) for r in grid), tuple(others), ())

        act = Act('pick', (3, 2))
        spec = [
            (True,  0, 0, 0, (0, 0, 0, 0, 0)),
            (False, 0, 0, 0, (0, 0, 0, 0, 0)),
            (True,  1, 0, 1, (1, 0, 1, 0, 1)),
            (False, 1, 0, 1, (1, 0, 1, 0, 1)),
            (True,  0, 1, 1, (0, 1, 1, 1, 0)),
            (False, 0, 1, 1, (0, 1, 1, 1, 0)),
            (True,  1, 1, 0, (1, 1, 0, 1, 1)),
            (False, 1, 1, 0, (1, 1, 0, 1, 1)),
        ]
        mem = Memory('Q', tuple(Event(mk2d(i * 12, x, h, th, ti, bg), act, MISS if x else HIT)
                                for i, (x, h, th, ti, bg) in enumerate(spec)))
        f_seen, = frame02_forecast(mem, mk2d(96, True, 0, 0, 0, (0, 0, 0, 0, 0)), (act,))
        f_novel, = frame02_forecast(mem, mk2d(96, True, 2, 2, 2, (0, 0, 0, 0, 0)), (act,))
        self.assertLess(f_seen.unresolved, Fraction(1, 6))
        self.assertGreater(f_novel.unresolved, Fraction(3, 10))
        self.assertGreater(dict(f_seen.outcomes)[MISS] - dict(f_novel.outcomes)[MISS], Fraction(1, 10))

    def test_c4_exchangeable_counts_remain_trapped_after_peer_regime_shift(self):
        """After 12 consecutive 'gave' receipts followed by 4 consecutive 'blocked' receipts,
        Frame 02 forecast.py still assigns > 65% probability to 'gave'."""
        act = Act('give', peer='P')
        gave = Change('gave', (0, 0, 1, 0), (('fruit', -1),))
        blocked = Change('blocked', (0, 0, 1, 0))

        def stocked(t):
            v = _row_view(t, '')
            return replace(v, body=replace(v.body, bag=('fruit',)))

        mem = Memory('Q', tuple(Event(stocked(i * 12), act, gave if i < 12 else blocked)
                                for i in range(16)))
        f, = frame02_forecast(mem, stocked(204), (act,))
        probs = dict(f.outcomes)
        self.assertEqual(probs[gave], Fraction(13, 19))
        self.assertEqual(probs[blocked], Fraction(5, 19))
        self.assertGreater(probs[gave], Fraction(2, 3))


if __name__ == '__main__':
    unittest.main()
