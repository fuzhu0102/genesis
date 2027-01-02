"""Independent anonymous unit tests for credal_forecast.py.

Verifies:
1. All Frame 02 baseline epistemic invariants are preserved.
2. All four counterexamples (blindness inversion, singleton/fragmentation overfitting,
   2-cue combinatorial dilution, regime-shift blindness) are resolved cleanly.
3. Strict D12 non-normativity: no ranking, no option pruning, no permits, exact rationals.
"""
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import sys
import unittest

_HERE = Path(__file__).resolve().parent
_FRAME02 = _HERE.parent / 'frame02'
for _p in (_HERE, _FRAME02):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from credal_forecast import action_coupled_projection, credal_forecast
from perception import Body, Delivery, View, sense
from personal import Act, Change, Event, Memory

A = Act('pick', (2, 0))
B = Act('rest')
HIT = Change('picked', (0, 0, 1, 0), (('fruit', 1),))
MISS = Change('blocked', (0, 0, 1, 0))


def _row_view(tick, neighbor, hunger=2, thirst=3, tired=1, x=1, unseen=False):
    body = Body('Q', (x, 0), hunger, thirst, tired, 6, ())
    cells = (((x - 1, 0), '.', ''), ((x, 0), '.', 'Q'), ((x + 1, 0), '*', 'P'))
    if not unseen:
        if x > 1:
            cells = (((x - 2, 0), '.', ''),) + cells
        cells += (((x + 2, 0), '.', neighbor),)
    return View(tick, body, cells, (), (x + 1 if unseen else x + 2, 0))


def _history(swap=False):
    cues = ('X', '', 'X', '') if not swap else ('', 'X', '', 'X')
    return Memory('Q', tuple(Event(_row_view(t, cue), A, out)
                             for t, cue, out in zip((0, 12, 24, 36), cues, (MISS, HIT, MISS, HIT))))


def _bound_map(f):
    return {b.outcome: b for b in f.bounds}


class CredalForecastTests(unittest.TestCase):
    def test_baseline_pairing_reversal_and_symmetry(self):
        f_base, = credal_forecast(_history(False), _row_view(48, 'X'), (A,))
        f_swap, = credal_forecast(_history(True), _row_view(48, 'X'), (A,))
        b_base, b_swap = _bound_map(f_base), _bound_map(f_swap)

        self.assertGreater(b_base[MISS].lower, b_base[HIT].upper)
        self.assertGreater(b_swap[HIT].lower, b_swap[MISS].upper)
        # Exact symmetry between swapped pairings (no 1-event tail bias).
        self.assertEqual((b_base[MISS].lower, b_base[MISS].upper),
                         (b_swap[HIT].lower, b_swap[HIT].upper))
        self.assertEqual(f_base.unresolved, f_swap.unresolved)
        self.assertEqual(f_base.evidence, (0, 12, 24, 36))
        self.assertGreater(f_base.unresolved, 0)

    def test_baseline_identity_vs_presence_and_novel_label_invariance(self):
        for order in (('X', 'Y'), ('Y', 'X')):
            past = Memory('Q', tuple(Event(_row_view(t, name), A, out)
                                     for t, name, out in zip((0, 12, 24, 36), order * 2, (MISS, HIT) * 2)))
            f0, = credal_forecast(past, _row_view(48, order[0]), (A,))
            f1, = credal_forecast(past, _row_view(48, order[1]), (A,))
            fs, = credal_forecast(past, _row_view(48, None), (A,))
            self.assertGreater(_bound_map(f0)[MISS].lower, _bound_map(f0)[HIT].lower)
            self.assertGreater(_bound_map(f1)[HIT].lower, _bound_map(f1)[MISS].lower)
            self.assertGreater(fs.unresolved, f0.unresolved)
            self.assertFalse(any(('occupied:2,0',) in c.cues for c in f0.contrasts))

        # Querying novel label Y does not multiply evidence for an old historical partition.
        fx, = credal_forecast(_history(), _row_view(48, 'X'), (A,))
        fy, = credal_forecast(_history(), _row_view(48, 'Y'), (A,))
        base_x = next(c.share for c in fx.contrasts if () in c.cues)
        base_y = next(c.share for c in fy.contrasts if () in c.cues)
        self.assertEqual(base_x, base_y)
        self.assertEqual(sum(c.share for c in fy.contrasts), 1)

    def test_baseline_novel_arguments_translation_and_order_invariance(self):
        # Novel peer retains analogy while increasing unresolved mass.
        def stocked(t):
            v = _row_view(t, 'X')
            return replace(v, body=replace(v.body, bag=('fruit',)))
        old, new = Act('give', peer='P'), Act('give', peer='X')
        ch = Change('gave', (0, 0, 1, 0), (('fruit', -1),))
        mem = Memory('Q', tuple(Event(stocked(t), old, ch) for t in (0, 12, 24, 36)))
        known, other = credal_forecast(mem, stocked(48), (old, new))
        self.assertGreater(other.unresolved, known.unresolved)
        self.assertGreater(_bound_map(other)[ch].lower, 0)
        self.assertEqual((known.direct, known.analogies), ((0, 12, 24, 36), ()))
        self.assertEqual((other.direct, other.analogies), ((), (0, 12, 24, 36)))

        # Reordering possibilities does not alter any forecast; unfamiliar action returns unresolved=1.
        elsewhere = Act('pick', (6, 0))
        q = _row_view(48, 'X', x=5)
        res1 = credal_forecast(_history(), q, (B, elsewhere, None))
        res2 = credal_forecast(_history(), q, (None, elsewhere, B))
        self.assertEqual(res1, (res2[2], res2[1], res2[0]))
        self.assertEqual((res1[0].bounds, res1[0].unresolved), ((), Fraction(1)))
        self.assertEqual(res1[2].unresolved, Fraction(1))

    def test_baseline_xor_two_cue_joint_cost_preserved(self):
        act = Act('turn')
        dmg = Change('turned', (0, 0, 1, -1))
        safe = Change('turned', (0, 0, 1, 0))
        for flip in (False, True):
            evs = []
            for i, (st, hd) in enumerate(((0, 0), (0, 1), (1, 0), (1, 1)) * 3):
                t = (i + 1) * 12
                v = _row_view(t, '')
                v = replace(v, body=replace(v.body, bag=('t',) if st ^ flip else ()),
                            arrivals=(Delivery('P', 'Q', 'east', t - 1, t, 'before'),) if hd else ())
                evs.append(Event(v, act, dmg if st ^ hd else safe))
            f, = credal_forecast(Memory('Q', tuple(evs)), _row_view(156, ''), (act,))
            bm = _bound_map(f)
            if flip:
                self.assertGreater(bm[dmg].lower, bm[safe].upper)
            else:
                self.assertGreater(bm[safe].lower, bm[dmg].upper)
            self.assertTrue(any(('heard', 'inventory') in c.cues for c in f.contrasts))

    def test_fix_c1a_blindness_at_night_widens_bounds_on_constant_cue(self):
        mem = Memory('Q', tuple(Event(_row_view(t, 'X'), A, HIT) for t in (0, 12, 24, 36)))
        day_x, = credal_forecast(mem, _row_view(48, 'X'), (A,))
        day_empty, = credal_forecast(mem, _row_view(48, ''), (A,))
        night_blind, = credal_forecast(mem, _row_view(56, '', unseen=True), (A,))

        self.assertGreater(night_blind.unresolved, day_x.unresolved)
        self.assertEqual(night_blind.unresolved, day_empty.unresolved)
        self.assertGreater(_bound_map(night_blind)[HIT].width, _bound_map(day_x)[HIT].width)
        self.assertTrue(any(('contact:2,0',) in u.cues for u in night_blind.unobserved_cues))

    def test_fix_c1b_blindness_monotonicity_and_hidden_cue_vs_irreducible_noise(self):
        mem_cue = _history(False)
        mem_noise = Memory('Q', (
            Event(_row_view(0, 'X'), A, MISS),
            Event(_row_view(12, 'X'), A, HIT),
            Event(_row_view(24, ''), A, MISS),
            Event(_row_view(36, ''), A, HIT),
        ))
        day_empty, = credal_forecast(mem_cue, _row_view(48, ''), (A,))
        day_stranger, = credal_forecast(mem_cue, _row_view(48, None), (A,))
        night_cue, = credal_forecast(mem_cue, _row_view(56, '', unseen=True), (A,))
        night_noise, = credal_forecast(mem_noise, _row_view(56, '', unseen=True), (A,))

        # Monotonic uncertainty: known visible < unidentified stranger < blind at night.
        self.assertLess(day_empty.unresolved, day_stranger.unresolved)
        self.assertLess(day_stranger.unresolved, night_cue.unresolved)

        # Hidden discriminating cue is cleanly separated from irreducible noise!
        self.assertNotEqual(night_cue, night_noise)
        cue_entry = next(u for u in night_cue.unobserved_cues if ('contact:2,0',) in u.cues)
        noise_entry = next(u for u in night_noise.unobserved_cues if ('contact:2,0',) in u.cues)
        self.assertEqual(cue_entry.epistemic_swing, Fraction(2, 3))
        self.assertEqual(noise_entry.epistemic_swing, Fraction(0))
        self.assertGreater(cue_entry.share, Fraction(1, 2))
        self.assertLess(noise_entry.share, Fraction(1, 5))

    def test_fix_c2_normal_ticks_and_singleton_counter_no_longer_overfit(self):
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
        q = _row_view(5, '', hunger=2, thirst=3, tired=4)
        f_raw, = credal_forecast(mem, q, (A,))
        picked_raw_lo = sum((b.lower for b in f_raw.bounds if b.outcome.outcome == 'picked'), Fraction(0))
        self.assertGreater(picked_raw_lo, Fraction(7, 10))
        self.assertLess(f_raw.unresolved, Fraction(3, 10))

        # Action-coupled projection merges ambient speech while keeping full joint delta/stock/shift.
        f_proj, = credal_forecast(mem, q, (A,), project=action_coupled_projection)
        picked_proj_lo = sum((b.lower for b in f_proj.bounds if b.outcome[0] == 'picked'), Fraction(0))
        self.assertGreater(picked_proj_lo, picked_raw_lo)

        # On 2-class alternating data with monotonic counter, unsplit strictly beats singleton!
        mem_cnt = Memory('Q', tuple(
            Event(_row_view(t, cue, hunger=h, thirst=h, tired=h), A, out)
            for t, cue, h, out in ((0, 'X', 1, MISS), (12, '', 2, HIT),
                                   (24, 'X', 3, MISS), (36, '', 4, HIT))
        ))
        f_cnt, = credal_forecast(mem_cnt, _row_view(48, 'X', hunger=5, thirst=5, tired=5), (A,))
        unsplit_share = next(c.share for c in f_cnt.contrasts if () in c.cues)
        singleton_share = next(c.share for c in f_cnt.contrasts if ('hunger',) in c.cues)
        self.assertGreater(unsplit_share, singleton_share * 5)

    def test_fix_c3_orthogonal_2d_novelty_resists_combinatorial_dilution(self):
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
        f_seen, = credal_forecast(mem, mk2d(96, True, 0, 0, 0, (0, 0, 0, 0, 0)), (act,))
        f_novel, = credal_forecast(mem, mk2d(96, True, 2, 2, 2, (0, 0, 0, 0, 0)), (act,))

        self.assertGreater(_bound_map(f_novel)[MISS].lower, Fraction(2, 3))
        self.assertLess(f_novel.unresolved - f_seen.unresolved, Fraction(1, 20))
        self.assertLess(_bound_map(f_seen)[MISS].lower - _bound_map(f_novel)[MISS].lower, Fraction(1, 20))

    def test_fix_c4_changepoint_detects_peer_mind_change_while_preserving_stationary(self):
        act = Act('give', peer='P')
        gave = Change('gave', (0, 0, 1, 0), (('fruit', -1),))
        blocked = Change('blocked', (0, 0, 1, 0))

        def stocked(t):
            v = _row_view(t, '')
            return replace(v, body=replace(v.body, bag=('fruit',)))

        mem_shift = Memory('Q', tuple(Event(stocked(i * 12), act, gave if i < 12 else blocked)
                                      for i in range(16)))
        f_shift, = credal_forecast(mem_shift, stocked(204), (act,))
        bm = _bound_map(f_shift)
        self.assertGreater(bm[blocked].lower, Fraction(7, 10))
        self.assertLess(bm[gave].upper, Fraction(3, 10))
        self.assertGreater(f_shift.changepoint_share, Fraction(4, 5))

        # On stationary alternating history, stationary model dominates over changepoint.
        mem_stat = Memory('Q', tuple(Event(stocked(i * 12), act, gave if i % 2 == 0 else blocked)
                                     for i in range(12)))
        f_stat, = credal_forecast(mem_stat, stocked(156), (act,))
        self.assertLess(f_stat.changepoint_share, Fraction(1, 4))

    def test_baseline_no_act_vs_wait_stranger_vs_unseen_and_contrary_revision(self):
        # None (no issued act) is never pooled with Act('wait').
        change = Change('still', (1, 0, 0, 0), heard=(('Z', 'east'),))
        prior = Memory('Q', (Event(_row_view(12, 'X'), None, change,
                                   (Delivery('Z', 'Q', 'east', 11, 12, 'after'),)),))
        passive, wait = credal_forecast(prior, _row_view(24, 'X'), (None, Act('wait')))
        self.assertEqual(passive.direct, (12,))
        self.assertGreater(_bound_map(passive)[change].lower, 0)
        self.assertEqual((wait.evidence, wait.unresolved), ((), Fraction(1)))

        # Past unseen cell (night) never matches a visible stranger (None) in daytime.
        past_unseen = Memory('Q', (
            Event(_row_view(8, '', unseen=True), A, MISS),
            Event(_row_view(12, ''), A, HIT),
            Event(_row_view(32, '', unseen=True), A, MISS),
            Event(_row_view(36, ''), A, HIT),
        ))
        f_stranger, = credal_forecast(past_unseen, _row_view(48, None), (A,))
        c_matches = [c.matches for c in f_stranger.contrasts if ('contact:2,0',) in c.cues]
        self.assertEqual(c_matches, [()])

        # Contrary evidence revises credal bounds.
        extra = tuple(Event(_row_view(t, 'X'), A, HIT) for t in (48, 60))
        before, = credal_forecast(_history(), _row_view(72, 'X'), (A,))
        revised, = credal_forecast(Memory('Q', (*_history().events, *extra)), _row_view(72, 'X'), (A,))
        self.assertGreater(_bound_map(before)[MISS].lower, _bound_map(before)[HIT].lower)
        self.assertGreater(_bound_map(revised)[HIT].lower, _bound_map(revised)[MISS].lower)

    def test_input_boundaries_and_joint_correlation_preserved(self):
        # Joint correlation between getting fruit and getting injured is strictly preserved.
        act = Act('pick', (2, 0))
        both = Change('picked', (0, 0, 1, -1), (('fruit', 1),))
        neither = Change('blocked', (0, 0, 1, 0))
        mem_corr = Memory('Q', tuple(Event(_row_view(i * 12, ''), act, both if i % 2 == 0 else neither)
                                     for i in range(6)))
        f_corr, = credal_forecast(mem_corr, _row_view(72, ''), (act,),
                                  project=action_coupled_projection)
        outcomes = {b.outcome for b in f_corr.bounds}
        self.assertEqual(outcomes, {action_coupled_projection(both), action_coupled_projection(neither)})

        # Reject invalid inputs.
        with self.assertRaises(ValueError):
            credal_forecast(Memory('Y'), _row_view(48, ''), (A,))
        with self.assertRaises(ValueError):
            credal_forecast(_history(), _row_view(36, ''), (A,))
        with self.assertRaises(ValueError):
            credal_forecast(_history(), _row_view(48, ''), (A,), s_idm=0)
        with self.assertRaises(ValueError):
            credal_forecast(_history(), _row_view(48, ''), (A,), s_idm=True)


if __name__ == '__main__':
    unittest.main()
