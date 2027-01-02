"""Executable counterexamples reproducing four structural failure modes of Frame 02 forecast.py.

Runs solely against the unchanged experiments/frame02/forecast.py with independent
anonymous synthetic inputs. Does not import Frame 01 or pass outputs between stages.
"""
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import sys
import unittest

_FRAME02 = str(Path(__file__).resolve().parent.parent / 'frame02')
if _FRAME02 not in sys.path:
    sys.path.insert(0, _FRAME02)

from perception import Body, Delivery, View, sense
from personal import Act, Change, Event, Memory
from forecast import forecast as frame02_forecast


A = Act('pick', (2, 0))
HIT = Change('picked', (0, 0, 1, 0), (('fruit', 1),))
MISS = Change('blocked', (0, 0, 1, 0))


def view_1d(tick, x_cue, noise_tile='.', hunger=2, thirst=3, tired=1, health=6, x=1):
    body = Body('Q', (x, 0), hunger, thirst, tired, health, ())
    cells = (((x - 1, 0), noise_tile, ''), ((x, 0), '.', 'Q'),
             ((x + 1, 0), '*', 'P'), ((x + 2, 0), '.', x_cue))
    return View(tick, body, cells, (), (x + 2, 0))


class Frame02ForecastAudit(unittest.TestCase):
    def test_dirichlet_multinomial_singleton_shattering_beats_pooled_baseline(self):
        """With alpha=1 and K=len(labels)+1, shattering 4 balanced outcomes into 4 singletons
        yields (1/3)^4 = 1/81, strictly beating the pooled no-split likelihood 4/360 = 1/90."""
        events = (
            Event(view_1d(1,  'X', tired=0), A, MISS),
            Event(view_1d(5,  '',  tired=1), A, HIT),
            Event(view_1d(13, 'X', tired=2), A, MISS),
            Event(view_1d(17, '',  tired=3), A, HIT),
        )
        res, = frame02_forecast(Memory('Q', events), view_1d(25, 'X', tired=4), (A,))
        shares = {c.cues: c.share for c in res.contrasts}
        pooled = next(v for k, v in shares.items() if () in k)
        shattered = next(v for k, v in shares.items() if ('tired',) in k)
        # Exact ratio: (1/81) / (1/90) = 10/9 > 1 (pure unique-per-tick noise beats pooled!)
        self.assertEqual(shattered / pooled, Fraction(10, 9))
        self.assertGreater(shattered, pooled)

    def test_clock_delta_shattering_ties_causal_cue_with_noise_and_overfits_pair(self):
        """Natural Frame 01 clock ticks (hunger on t%4==3, thirst on t%3==2) make all 4 atomic
        Change tuples unique; the 100%-causal cue X ties 0-MI noise and loses to an overfit pair."""
        events = (
            Event(view_1d(1,  'X', '.'), A, Change('blocked', (0, 0, 1, 0))),
            Event(view_1d(2,  '',  '#'), A, Change('picked',  (0, 1, 1, 0), (('fruit', 1),))),
            Event(view_1d(3,  'X', '#'), A, Change('blocked', (1, 0, 1, 0))),
            Event(view_1d(15, '',  '.'), A, Change('picked',  (1, 1, 1, 0), (('fruit', 1),))),
        )
        res, = frame02_forecast(Memory('Q', events), view_1d(24, 'X', '.'), (A,))
        x_share = next(c.share for c in res.contrasts if ('contact:2,0',) in c.cues)
        noise_share = next(c.share for c in res.contrasts if ('tile:-1,0',) in c.cues)
        pair_share = next(c.share for c in res.contrasts if ('contact:2,0', 'tile:-1,0') in c.cues)
        self.assertEqual(x_share, Fraction(700, 2783))
        self.assertEqual(noise_share, Fraction(700, 2783))
        self.assertEqual(pair_share, Fraction(1008, 2783))
        self.assertGreater(pair_share, x_share)

    def test_bystander_speech_and_tired_drift_let_singleton_noise_dominate_causal_cue(self):
        """Over 8 deterministic trials (X -> picked+hurt, '' -> blocked+safe) with Frame 01 clock,
        natural tired drift (0..7) and unique bystander utterances, pure noise 'tired' gets >3x
        the weight of the 100%-causal cue X, and X ties 0-MI noise."""
        ticks = (1, 2, 3, 4, 5, 7, 13, 15)
        noises = ('.', '#', '#', '.', '#', '.', '.', '#')
        events = []
        for i, (t, n) in enumerate(zip(ticks, noises, strict=True)):
            cue = 'X' if i % 2 == 0 else ''
            dh, dt = int(t % 4 == 3), int(t % 3 == 2)
            note = (Delivery('Z', 'Q', f'msg{i}', t, t, 'after'),)
            ch = (Change('picked', (dh, dt, 1, -1), (('fruit', 1),), (0, 0), (('Z', f'msg{i}'),))
                  if cue else Change('blocked', (dh, dt, 1, 0), (), (0, 0), (('Z', f'msg{i}'),)))
            events.append(Event(view_1d(t, cue, n, tired=i), A, ch, note))
        res, = frame02_forecast(Memory('Q', tuple(events)), view_1d(16, 'X', '.', tired=8), (A,))
        x_share = next(c.share for c in res.contrasts if ('contact:2,0',) in c.cues)
        noise_share = next(c.share for c in res.contrasts if ('tile:-1,0',) in c.cues)
        tired_share = next(c.share for c in res.contrasts if ('tired',) in c.cues)
        self.assertEqual(x_share, noise_share)
        self.assertGreater(tired_share, 3 * x_share)

    def test_target_relative_blindness_confuses_wall_with_open_ground(self):
        """Learning move East (# -> blocked, . -> moved) and move North (# -> blocked, . -> moved)
        fails to generalize to moving South: frame02/forecast.py predicts higher 'moved' than
        'blocked' into a solid wall '#' and even lower 'blocked' into '#' than into '.'."""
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
        wall_res, = frame02_forecast(Memory('Q', events), sense(96, b, ('...', '...', '.#.'), (), ()), (south,))
        open_res, = frame02_forecast(Memory('Q', events), sense(96, b, ('...', '...', '...'), (), ()), (south,))
        wall_blocked = sum(p for c, p in wall_res.outcomes if c.outcome == 'blocked')
        wall_moved = sum(p for c, p in wall_res.outcomes if c.outcome == 'moved')
        open_blocked = sum(p for c, p in open_res.outcomes if c.outcome == 'blocked')
        self.assertGreater(wall_moved, wall_blocked)
        self.assertLess(wall_blocked, open_blocked)

    def test_exchangeability_resists_regime_shift(self):
        """After 15 HITs followed by 5 consecutive MISSes in the exact same setting,
        exchangeable counts still assign >2.5x more probability to HIT than MISS."""
        events = tuple(Event(view_1d(t * 12, 'X'), A, HIT if t < 15 else MISS) for t in range(20))
        res, = frame02_forecast(Memory('Q', events), view_1d(240, 'X'), (A,))
        probs = dict(res.outcomes)
        self.assertEqual(probs[HIT], Fraction(16, 23))
        self.assertEqual(probs[MISS], Fraction(6, 23))
        self.assertGreater(probs[HIT], 2 * probs[MISS])

    def test_constant_then_changed_irrelevant_cue_asymmetrically_penalizes_baseline(self):
        """When an irrelevant constant field (hunger=2) ticks to 3 at query time, the no-split
        baseline share halves from 2/7 to 1/7 while contact:2,0 stays fixed at 5/7."""
        events = tuple(Event(view_1d(t, c), A, o)
                       for t, c, o in zip((0, 12, 24, 36), ('X', '', 'X', ''), (MISS, HIT, MISS, HIT)))
        base_res, = frame02_forecast(Memory('Q', events), view_1d(48, 'X', hunger=2), (A,))
        tick_res, = frame02_forecast(Memory('Q', events), view_1d(48, 'X', hunger=3), (A,))
        base_no_split = next(c.share for c in base_res.contrasts if () in c.cues)
        tick_no_split = next(c.share for c in tick_res.contrasts if () in c.cues)
        base_x = next(c.share for c in base_res.contrasts if ('contact:2,0',) in c.cues)
        tick_x = next(c.share for c in tick_res.contrasts if ('contact:2,0',) in c.cues)
        self.assertEqual((base_no_split, tick_no_split), (Fraction(2, 7), Fraction(1, 7)))
        self.assertEqual((base_x, tick_x), (Fraction(5, 7), Fraction(5, 7)))


if __name__ == '__main__':
    unittest.main()
