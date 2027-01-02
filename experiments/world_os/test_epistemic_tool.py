"""Independent unit tests for epistemic_tool.py (optional read-only lookup helper)."""
from pathlib import Path
import sys
import unittest

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from epistemic_tool import Episode, summarize_experience
from protocol import Act, Body, Observation, ProtocolError, Receipt

PICK = Act('pick', (2, 0))


def _obs(tick, neighbor, unseen=False):
    b = Body('Q', (1, 0), 2, 1, 1, 6, ())
    cells = (((0, 0), '.', ''), ((1, 0), '.', 'Q'), ((2, 0), '*', 'P'))
    if not unseen:
        cells += (((3, 0), '.', neighbor),)
    return Observation(tick, b, cells, (), (2 if unseen else 3, 0))


class EpistemicToolTests(unittest.TestCase):
    def test_direct_vs_analogy_novel_cues_and_hidden_discriminating_cue(self):
        b_after = Body('Q', (1, 0), 2, 1, 2, 6, ('fruit',))
        b_miss = Body('Q', (1, 0), 2, 1, 2, 6, ())
        episodes = (
            Episode(_obs(0, 'X'), PICK, Receipt(0, 'Q', PICK, 'blocked', b_miss)),
            Episode(_obs(12, ''), PICK, Receipt(12, 'Q', PICK, 'picked', b_after)),
            Episode(_obs(24, 'X'), PICK, Receipt(24, 'Q', PICK, 'blocked', b_miss)),
            Episode(_obs(36, ''), PICK, Receipt(36, 'Q', PICK, 'picked', b_after)),
        )

        # Query same act in daylight seeing novel stranger 'Y': flags novel cue contact:2,0.
        s_day = summarize_experience(episodes, _obs(48, 'Y'), PICK)
        self.assertEqual(s_day.direct_counts, (('blocked', 2), ('picked', 2)))
        self.assertEqual(s_day.analogy_counts, ())
        self.assertIn('contact:2,0', s_day.novel_cues)
        self.assertEqual(s_day.hidden_discriminating_cues, ())

        # Query at night (2,0 outside vision radius): flags contact:2,0 as hidden discriminating cue!
        s_night = summarize_experience(episodes, _obs(56, '', unseen=True), PICK)
        self.assertIn('contact:2,0', s_night.hidden_discriminating_cues)

        # Pure random noise history at night does NOT flag contact:2,0 as discriminating.
        noise = (
            Episode(_obs(0, 'X'), PICK, Receipt(0, 'Q', PICK, 'blocked', b_miss)),
            Episode(_obs(12, 'X'), PICK, Receipt(12, 'Q', PICK, 'picked', b_after)),
            Episode(_obs(24, ''), PICK, Receipt(24, 'Q', PICK, 'blocked', b_miss)),
            Episode(_obs(36, ''), PICK, Receipt(36, 'Q', PICK, 'picked', b_after)),
        )
        s_noise = summarize_experience(noise, _obs(56, '', unseen=True), PICK)
        self.assertEqual(s_noise.hidden_discriminating_cues, ())

        # Different target uses same-verb analogy counts instead of direct counts.
        other_pick = Act('pick', (0, 0))
        s_ana = summarize_experience(episodes, _obs(48, 'X'), other_pick)
        self.assertEqual(s_ana.direct_counts, ())
        self.assertEqual(s_ana.analogy_counts, (('blocked', 2), ('picked', 2)))
        self.assertIn('offset', s_ana.novel_cues)

    def test_rejects_foreign_future_and_unordered_episodes(self):
        b = Body('Q', (1, 0), 2, 1, 1, 6, ())
        ep = Episode(_obs(12, ''), PICK, Receipt(12, 'Q', PICK, 'picked', b))
        with self.assertRaises(ProtocolError):
            summarize_experience((ep,), _obs(12, ''), PICK)  # tick not strictly later
        with self.assertRaises(ProtocolError):
            summarize_experience((ep, ep), _obs(24, ''), PICK)  # non-increasing ticks


if __name__ == '__main__':
    unittest.main()
