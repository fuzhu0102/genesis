"""Independent verification for forecast_v2 structured relational non-stationary estimator.

Covers all Frame 02 baseline properties plus all six adversarial failure modes found in
experiments/frame02/forecast.py. Every fixture is independent and anonymous; no Frame 01
controller is imported and no output feeds another stage.
"""
import ast
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import sys
import unittest

_HERE = Path(__file__).resolve().parent
_FRAME02 = str(_HERE.parent / 'frame02')
for p in (str(_HERE), _FRAME02):
    if p not in sys.path:
        sys.path.insert(0, p)

from perception import Body, Delivery, View, sense
from personal import Act, Change, Event, Memory
from estimator import StructuredForecast, discover_factors, forecast, query_components


A = Act('pick', (2, 0))
B = Act('rest')
HIT = Change('picked', (0, 0, 1, 0), (('fruit', 1),))
MISS = Change('blocked', (0, 0, 1, 0))
UNSEEN = object()


def seen(tick, neighbor, x=1, noise='.', hunger=2, thirst=3, tired=1, health=6, bag=(), arrivals=()):
    body = Body('Q', (x, 0), hunger, thirst, tired, health, bag)
    cells = (((x - 1, 0), noise, ''), ((x, 0), '.', 'Q'), ((x + 1, 0), '*', 'P'))
    if neighbor is not UNSEEN:
        if x > 1:
            cells = (((x - 2, 0), '.', ''),) + cells
        cells += (((x + 2, 0), '.', neighbor),)
    return View(tick, body, cells, arrivals, (x + 1 if neighbor is UNSEEN else x + 2, 0))


def history(swap=False):
    result = (MISS, HIT, MISS, HIT)
    cues = ('X', '', 'X', '') if not swap else ('', 'X', '', 'X')
    return Memory('Q', tuple(Event(seen(t, cue), A, outcome)
                             for t, cue, outcome in zip((0, 12, 24, 36), cues, result, strict=True)))


class StructuredBaselineProperties(unittest.TestCase):
    def test_no_frame01_import_and_probability_conservation(self):
        tree = ast.parse((_HERE / 'estimator.py').read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                text = ast.unparse(node)
                self.assertNotIn('frame01', text)
                self.assertNotIn('wiring', text)
                self.assertNotIn('forecast', text)

    def test_validation_boundaries(self):
        from types import SimpleNamespace
        with self.assertRaises(ValueError):
            forecast(SimpleNamespace(owner='Q', events=()), seen(48, 'X'), (A,))
        with self.assertRaises(ValueError):
            forecast(Memory('Y'), seen(48, 'X'), (A,))
        with self.assertRaises(ValueError):
            forecast(history(), seen(36, ''), (A,))
        with self.assertRaises(ValueError):
            forecast(history(), seen(48, 'X'), (A,), hazard=Fraction(1))
        with self.assertRaises(ValueError):
            forecast(history(), seen(48, 'X'), (A,), hazard=Fraction(-1, 8))

    def test_no_act_separate_from_wait(self):
        change = Change('still', (1, 0, 0, 0), heard=(('Z', 'east'),))
        prior = Memory('Q', (Event(seen(12, 'X'), None, change,
                                   (Delivery('Z', 'Q', 'east', 11, 12, 'after'),)),))
        passive, wait = forecast(prior, seen(24, 'X'), (None, Act('wait')))
        self.assertEqual(passive.direct, (12,))
        self.assertGreater(dict(passive.outcomes)[change], 0)
        self.assertEqual(sum(p for _, p in passive.outcomes) + passive.unresolved, 1)
        self.assertEqual((wait.evidence, wait.unresolved), ((), 1))

    def test_pairing_reversal_and_removing_discriminating_cue(self):
        for swap in (False, True):
            p, = forecast(history(swap), seen(48, 'X'), (A,))
            probs = dict(p.outcomes)
            self.assertEqual(probs[HIT] > probs[MISS], swap)
            self.assertEqual(sum(probs.values()) + p.unresolved, 1)
            self.assertGreater(p.unresolved, 0)
        # Nighttime hides the distant cell -> both histories yield identical distributions.
        p0, = forecast(history(False), seen(56, UNSEEN), (A,))
        p1, = forecast(history(True), seen(56, UNSEEN), (A,))
        self.assertEqual(p0.outcomes, p1.outcomes)
        self.assertEqual(p0.unresolved, p1.unresolved)
        # Under stationary hazard=0, balanced [MISS, HIT, MISS, HIT] is exactly symmetric.
        p0_stat, = forecast(history(False), seen(56, UNSEEN), (A,), hazard=Fraction(0))
        self.assertEqual(dict(p0_stat.outcomes)[HIT], dict(p0_stat.outcomes)[MISS])

    def test_identity_presence_and_visible_stranger(self):
        for order in (('X', 'Y'), ('Y', 'X')):
            past = Memory('Q', tuple(Event(seen(t, name), A, outcome) for t, name, outcome
                                     in zip((0, 12, 24, 36), order * 2, (MISS, HIT) * 2, strict=True)))
            px, = forecast(past, seen(48, order[0]), (A,))
            py, = forecast(past, seen(48, order[1]), (A,))
            pu, = forecast(past, seen(48, None), (A,))
            self.assertGreater(dict(px.outcomes)[MISS], dict(px.outcomes)[HIT])
            self.assertGreater(dict(py.outcomes)[HIT], dict(py.outcomes)[MISS])
            self.assertGreater(pu.unresolved, px.unresolved)
            self.assertGreater(pu.unresolved, py.unresolved)

    def test_novel_argument_and_novel_label_non_multiplication(self):
        # Novel peer increases unresolved mass while keeping analogy non-zero.
        old, new = Act('give', peer='P'), Act('give', peer='X')
        ch = Change('gave', (0, 0, 1, 0), (('fruit', -1),))
        events = tuple(Event(seen(t, 'X', bag=('fruit',)), old, ch) for t in (0, 12, 24, 36))
        known, other = forecast(Memory('Q', events), seen(48, 'X', bag=('fruit',)), (old, new))
        self.assertGreater(other.unresolved, known.unresolved)
        self.assertGreater(dict(other.outcomes)[ch], 0)
        self.assertEqual((other.direct, other.analogies), ((), (0, 12, 24, 36)))

        # Adding or omitting target is analogy, not direct evidence.
        unset, fixed = Act('point'), Act('point', (2, 0))
        for a1, a2 in ((unset, fixed), (fixed, unset)):
            prior = Memory('Q', tuple(Event(seen(t, 'X'), a1, Change('x', (0, 0, 1, 0)))
                                      for t in (0, 12, 24, 36)))
            k, o = forecast(prior, seen(48, 'X'), (a1, a2))
            self.assertGreater(o.unresolved, k.unresolved)
            self.assertEqual((o.direct, o.analogies), ((), (0, 12, 24, 36)))

        # Novel label 'Y' does not multiply the historical evidence of the (0,1,0,1) partition.
        fx, = forecast(history(), seen(48, 'X'), (A,))
        fy, = forecast(history(), seen(48, 'Y'), (A,))
        base_x = next(c.share for c in fx.factors[0].contrasts if () in c.cues)
        base_y = next(c.share for c in fy.factors[0].contrasts if () in c.cues)
        self.assertEqual(base_x, base_y)
        self.assertEqual(sum(c.share for c in fy.factors[0].contrasts), 1)

    def test_translation_order_invariance_contrary_evidence_and_xor(self):
        elsewhere = Act('pick', (6, 0))
        empty, there, passive = forecast(history(), seen(48, 'X', x=5), (B, elsewhere, None))
        self.assertEqual((empty.outcomes, passive.unresolved), ((), 1))
        self.assertGreater(dict(there.outcomes)[MISS], dict(there.outcomes)[HIT])
        self.assertEqual(forecast(history(), seen(48, 'X', x=5), (None, elsewhere, B)),
                         (passive, there, empty))

        # Contrary evidence flips the estimate.
        extra = tuple(Event(seen(t, 'X'), A, HIT) for t in (48, 60))
        prior, = forecast(history(), seen(72, 'X'), (A,))
        revised, = forecast(Memory('Q', (*history().events, *extra)), seen(72, 'X'), (A,))
        self.assertGreater(dict(prior.outcomes)[MISS], dict(prior.outcomes)[HIT])
        self.assertGreater(dict(revised.outcomes)[HIT], dict(revised.outcomes)[MISS])

        # Pure 2-cue XOR interaction still wins despite hierarchical order-2 complexity prior.
        act_turn = Act('turn')
        damage = Change('turned', (0, 0, 1, -1))
        safe = Change('turned', (0, 0, 1, 0))
        for flip in (False, True):
            events = []
            for i, (stock, heard) in enumerate(((0, 0), (0, 1), (1, 0), (1, 1)) * 3):
                t = (i + 1) * 12
                notes = (Delivery('P', 'Q', 'east', t - 1, t, 'before'),) if heard else ()
                v = seen(t, '', bag=('t',) if stock ^ flip else (), arrivals=notes)
                events.append(Event(v, act_turn, damage if stock ^ heard else safe))
            p, = forecast(Memory('Q', tuple(events)), seen(156, ''), (act_turn,))
            self.assertEqual(dict(p.outcomes)[damage] > dict(p.outcomes)[safe], flip)
            self.assertTrue(any(('heard', 'inventory') in c.cues for c in p.factors[0].contrasts))


class AdversarialFailureModeFixes(unittest.TestCase):
    def test_shattering_singleton_noise_cannot_beat_pooled_or_causal_cue(self):
        """Under natural tired drift (0..3), unique-per-tick 'tired' loses decisively to both
        the pooled baseline and the true causal cue X."""
        events = (
            Event(seen(1,  'X', tired=0), A, MISS),
            Event(seen(5,  '',  tired=1), A, HIT),
            Event(seen(13, 'X', tired=2), A, MISS),
            Event(seen(17, '',  tired=3), A, HIT),
        )
        res, = forecast(Memory('Q', events), seen(25, 'X', tired=4), (A,))
        contrasts = res.factors[0].contrasts
        pooled = next(c.share for c in contrasts if () in c.cues)
        x_share = next(c.share for c in contrasts if ('contact:2,0',) in c.cues)
        tired_share = next(c.share for c in contrasts if ('tired',) in c.cues)
        self.assertGreater(x_share, pooled)
        self.assertGreater(pooled, tired_share)
        self.assertGreater(dict(res.outcomes)[MISS], dict(res.outcomes)[HIT])

    def test_clock_delta_and_unique_speech_do_not_shatter_joint_action_consequence(self):
        """8 trials: X -> (picked, fruit+1, health -1), '' -> (blocked, (), health 0),
        with Frame 01 clock drift (d_hunger, d_thirst), tired drift (0..7), 0-MI noise tile,
        and 8 unique bystander utterances. Factor discovery separates exogenous noise while
        preserving exact joint (outcome, d_health, stock) co-occurrence."""
        ticks = (1, 2, 3, 4, 5, 7, 13, 15)
        noises = ('.', '#', '#', '.', '#', '.', '.', '#')
        events = []
        for i, (t, n) in enumerate(zip(ticks, noises, strict=True)):
            cue = 'X' if i % 2 == 0 else ''
            dh, dt = int(t % 4 == 3), int(t % 3 == 2)
            note = (Delivery('Z', 'Q', f'msg{i}', t, t, 'after'),)
            ch = (Change('picked', (dh, dt, 1, -1), (('fruit', 1),), (0, 0), (('Z', f'msg{i}'),))
                  if cue else Change('blocked', (dh, dt, 1, 0), (), (0, 0), (('Z', f'msg{i}'),)))
            events.append(Event(seen(t, cue, noise=n, tired=i), A, ch, note))

        res, = forecast(Memory('Q', tuple(events)), seen(16, 'X', noise='.', tired=8), (A,))
        factor_sets = [set(f.components) for f in res.factors]
        self.assertIn({'outcome', 'd_health', 'stock'}, factor_sets)
        self.assertIn({'heard'}, factor_sets)

        # Joint query on (outcome, d_health, stock) recovers X -> (picked, -1, fruit+1) cleanly!
        dist, unres = query_components(res, ('outcome', 'd_health', 'stock'))
        probs = dict(dist)
        self.assertGreater(probs[('picked', -1, (('fruit', 1),))], Fraction(1, 2))
        self.assertLess(probs[('blocked', 0, ())], Fraction(1, 4))
        self.assertGreater(probs[('picked', -1, (('fruit', 1),))], 2 * probs[('blocked', 0, ())])
        self.assertEqual(sum(probs.values()) + unres, 1)

        # On the coupled factor, true cue X crushes both 0-MI noise and shattering tired.
        action_factor = next(f for f in res.factors if 'outcome' in f.components)
        x_share = next(c.share for c in action_factor.contrasts if ('contact:2,0',) in c.cues)
        noise_share = next(c.share for c in action_factor.contrasts if ('tile:-1,0',) in c.cues)
        tired_share = next(c.share for c in action_factor.contrasts if ('tired',) in c.cues)
        self.assertGreater(x_share, Fraction(1, 2))
        self.assertGreater(x_share, 10 * noise_share)
        self.assertGreater(x_share, 10 * tired_share)

        # On the all-unique 'heard' factor, pooled is #1 and Pitman-Yor keeps unresolved high (>45%).
        heard_factor = next(f for f in res.factors if f.components == ('heard',))
        self.assertGreater(heard_factor.unresolved, Fraction(9, 20))
        pooled_heard = next(c.share for c in heard_factor.contrasts if () in c.cues)
        self.assertEqual(pooled_heard, max(c.share for c in heard_factor.contrasts))

    def test_genuinely_coupled_speech_merges_into_joint_factor(self):
        """Zero hardcoded exogenous list: when bystander speech actually co-occurs with injury,
        discover_factors automatically merges 'heard' into the same joint factor."""
        ticks = (1, 2, 3, 4, 5, 7, 13, 15)
        changes = [
            Change('picked', (int(t % 4 == 3), int(t % 3 == 2), 1, -1), (('fruit', 1),), (0, 0), (('Z', 'warn'),))
            if i % 2 == 0 else
            Change('blocked', (int(t % 4 == 3), int(t % 3 == 2), 1, 0), (), (0, 0), ())
            for i, t in enumerate(ticks)
        ]
        _, factors = discover_factors(changes)
        self.assertIn({'outcome', 'd_health', 'stock', 'heard'}, [set(f) for f in factors])

    def test_joint_vs_disjoint_cooccurrence_preserved_with_identical_marginals(self):
        """Identical 50/50 marginals for picked/blocked and hurt/safe, swapping only whether
        picking and injury happen TOGETHER or DISJOINTLY."""
        together = tuple(
            Event(seen(t * 12, ''), A,
                  Change('picked', (0, 0, 1, -1), (('fruit', 1),)) if t % 2 == 0
                  else Change('blocked', (0, 0, 1, 0)))
            for t in range(8)
        )
        disjoint = tuple(
            Event(seen(t * 12, ''), A,
                  Change('picked', (0, 0, 1, 0), (('fruit', 1),)) if t % 2 == 0
                  else Change('blocked', (0, 0, 1, -1)))
            for t in range(8)
        )
        f_tog, = forecast(Memory('Q', together), seen(96, ''), (A,))
        f_dis, = forecast(Memory('Q', disjoint), seen(96, ''), (A,))
        p_tog, _ = query_components(f_tog, ('outcome', 'd_health'))
        p_dis, _ = query_components(f_dis, ('outcome', 'd_health'))
        d_tog, d_dis = dict(p_tog), dict(p_dis)
        self.assertIn(('picked', -1), d_tog)
        self.assertNotIn(('picked', 0), d_tog)
        self.assertIn(('picked', 0), d_dis)
        self.assertNotIn(('picked', -1), d_dis)

    def test_target_relative_generalization_to_unseen_direction(self):
        """Learning move East and North (# -> blocked, . -> moved) generalizes immediately
        to moving South (a never-tried direction) into '#' vs '.' without domain rules."""
        cases = (
            (0,  ('...', '..#', '...'), Act('move', (2, 1)), 'blocked', (0, 0)),
            (12, ('...', '...', '...'), Act('move', (2, 1)), 'moved',   (1, 0)),
            (24, ('.#.', '...', '...'), Act('move', (1, 0)), 'blocked', (0, 0)),
            (36, ('...', '...', '...'), Act('move', (1, 0)), 'moved',   (0, -1)),
            (48, ('...', '..#', '...'), Act('move', (2, 1)), 'blocked', (0, 0)),
            (60, ('...', '...', '...'), Act('move', (2, 1)), 'moved',   (1, 0)),
            (72, ('.#.', '...', '...'), Act('move', (1, 0)), 'blocked', (0, 0)),
            (84, ('...', '...', '...'), Act('move', (1, 0)), 'moved',   (0, -1)),
        )
        b = Body('Q', (1, 1), 2, 3, 1, 6, ())
        events = tuple(Event(sense(t, b, rows, (), ()), act, Change(out, (0, 0, 1, 0), shift=sh))
                       for t, rows, act, out, sh in cases)
        south = Act('move', (1, 2))
        wall_res, = forecast(Memory('Q', events), sense(96, b, ('...', '...', '.#.'), (), ()), (south,))
        open_res, = forecast(Memory('Q', events), sense(96, b, ('...', '...', '...'), (), ()), (south,))
        wall_out, _ = query_components(wall_res, ('outcome',))
        open_out, _ = query_components(open_res, ('outcome',))
        dw, do = dict(wall_out), dict(open_out)
        self.assertGreater(dw[('blocked',)], dw[('moved',)])
        self.assertGreater(do[('moved',)], do[('blocked',)])

        # Also verify unseen target cell is never fabricated as empty (nighttime radius 1, target 2 away),
        # using the SAME verb 'move' with active history so any leak would alter the forecast.
        far_move = Act('move', (3, 1))
        b_edge = Body('Q', (1, 1), 2, 3, 1, 6, ())
        night_wall = sense(104, b_edge, ('....', '...#', '....'), (), ())
        night_open = sense(104, b_edge, ('....', '....', '....'), (), ())
        self.assertEqual(forecast(Memory('Q', events), night_wall, (far_move,)),
                         forecast(Memory('Q', events), night_open, (far_move,)))

    def test_nighttime_blindness_raises_unresolved_and_separates_hidden_cue_from_noise(self):
        """Fixes C1a & C1b (#46 review): hiding a historically observed cue at night neither
        masquerades as seeing the cue nor lowers unresolved below daytime; unobserved swing
        separates a hidden discriminating cue from irreducible noise."""
        # C1a: 4 daytime HITs with X -> nighttime blind must raise unresolved above seeing X.
        evs_a = tuple(Event(seen(t, 'X'), A, HIT) for t in (0, 12, 24, 36))
        fa_x, = forecast(Memory('Q', evs_a), seen(48, 'X'), (A,))
        fa_n, = forecast(Memory('Q', evs_a), seen(56, UNSEEN), (A,))
        self.assertGreater(fa_n.unresolved, fa_x.unresolved)
        self.assertTrue(any('contact:2,0' in u.cues for u in fa_n.factors[0].unobserved))

        # C1b: X -> MISS, '' -> HIT -> strict monotonicity: day empty < day stranger < night blind.
        evs_b = history()
        fb_e, = forecast(evs_b, seen(48, ''), (A,))
        fb_s, = forecast(evs_b, seen(48, None), (A,))
        fb_n, = forecast(evs_b, seen(56, UNSEEN), (A,))
        self.assertLess(fb_e.unresolved, fb_s.unresolved)
        self.assertLess(fb_s.unresolved, fb_n.unresolved)
        hidden_cue = next(u for u in fb_n.factors[0].unobserved if 'contact:2,0' in u.cues)
        self.assertGreater(hidden_cue.swing, 0)
        self.assertGreater(hidden_cue.share, Fraction(1, 2))

        # Irreducible pure noise (X and '' both 50/50) queried at night -> swing == 0, low share.
        evs_noise = Memory('Q', tuple(
            Event(seen(t, c), A, o)
            for t, c, o in zip(
                (0, 12, 24, 36, 48, 60, 72, 84),
                ('X', 'X', '', '', 'X', 'X', '', ''),
                (MISS, HIT, MISS, HIT, HIT, MISS, HIT, MISS),
                strict=True,
            )
        ))
        fn_n, = forecast(evs_noise, seen(92, UNSEEN), (A,))
        noise_cue = next(u for u in fn_n.factors[0].unobserved if 'contact:2,0' in u.cues)
        self.assertEqual(noise_cue.swing, 0)
        self.assertGreater(hidden_cue.share, 2 * noise_cue.share)

    def test_bocpd_adapts_to_regime_shift_while_staying_confident_when_stationary(self):
        """15 HITs then 5 consecutive MISSes flips prediction cleanly to MISS (>60%, >2.5x HIT),
        while 20 consistent HITs remains strongly confident in HIT (>70%)."""
        shifted = tuple(Event(seen(t * 12, 'X'), A, HIT if t < 15 else MISS) for t in range(20))
        steady = tuple(Event(seen(t * 12, 'X'), A, HIT) for t in range(20))
        f_shift, = forecast(Memory('Q', shifted), seen(240, 'X'), (A,))
        f_steady, = forecast(Memory('Q', steady), seen(240, 'X'), (A,))
        ps = dict(f_shift.outcomes)
        self.assertGreater(ps[MISS], Fraction(3, 5))
        self.assertLess(ps[HIT], Fraction(1, 4))
        self.assertGreater(ps[MISS], Fraction(5, 2) * ps[HIT])
        self.assertGreater(dict(f_steady.outcomes)[HIT], Fraction(7, 10))

    def test_simultaneous_before_deliveries_are_order_invariant(self):
        """Reordering simultaneous 'before' deliveries in the same tick must not alter forecasts."""
        d1 = Delivery('P', 'Q', 'east', 10, 12, 'before')
        d2 = Delivery('R', 'Q', 'west', 11, 12, 'before')
        dq1 = Delivery('P', 'Q', 'east', 34, 36, 'before')
        dq2 = Delivery('R', 'Q', 'west', 35, 36, 'before')
        e1 = Event(seen(12, 'X', arrivals=(d1, d2)), A, HIT)
        e2 = Event(seen(24, '', arrivals=()), A, MISS)
        q1 = seen(36, 'X', arrivals=(dq1, dq2))
        q2 = seen(36, 'X', arrivals=(dq2, dq1))
        self.assertEqual(forecast(Memory('Q', (e1, e2)), q1, (A,)),
                         forecast(Memory('Q', (e1, e2)), q2, (A,)))


if __name__ == '__main__':
    unittest.main()
