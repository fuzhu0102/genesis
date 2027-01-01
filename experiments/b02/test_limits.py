"""Public stress examples, separate from scored materials."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from judge import judge
import limits


class Limits(unittest.TestCase):
    def test_material_scope_cannot_replace_conservation(self):
        good, duplicate, missing = limits.houses()
        self.assertEqual([limits.conserved(x) for x in (good, duplicate, missing)],
                         [True, False, False])
        self.assertEqual(limits.cover(good), limits.cover(duplicate))
        self.assertEqual(limits.cover(good), limits.cover(missing))
        self.assertEqual(judge(limits.cover(good))[0], 'ok')

    def test_condition_and_cut(self):
        dry, wet, override = limits.rain()
        self.assertEqual([x['estimate'] for x in (dry, wet, override)], [2, 2, 2])
        self.assertEqual([limits.matches(x) for x in (dry, wet, override)], [True, True, False])
        self.assertEqual([judge(limits.balance(x))[0] for x in (dry, wet, override)], ['ok'] * 3)
        self.assertEqual([judge(limits.permission(x))[0] for x in (dry, override)], ['ok', 'fault'])
        self.assertEqual(judge(limits.cut(wet))[3], 'continuity')
        self.assertEqual(limits.cut(wet), limits.cut(override))

    def test_signal_before_full_location(self):
        packet = limits.twice()
        self.assertEqual(judge(packet)[0], 'unknown')
        self.assertTrue(limits.duplicate(packet))
        self.assertFalse(limits.duplicate(dict(packet, events=packet['events'][:1])))
        for start, expected in ((2, 2), (4, 7)):
            result = judge(dict(packet, basis={'start': start, 'stop': 9, 'blocked': []}))
            self.assertEqual(result, ['fault', '甲', expected, ''])


if __name__ == '__main__':
    unittest.main()
