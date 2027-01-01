"""Each test supplies its own inert input. No test advances a world."""
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))


class Parts(unittest.TestCase):
    def test_private_view(self):
        self.assertTrue(Path(__file__).with_name('frame.py').exists(), 'missing frame')
        import frame as f
        s = f.sample()
        a, b, c = (f.sense(s, k) for k in 'ABC')
        self.assertEqual([a.at, b.at, c.at], [(2, 2), (4, 2), (8, 4)])
        self.assertEqual(dict(a.tiles)[3, 2], '*')
        self.assertEqual(dict(b.tiles)[3, 2], '*')
        self.assertNotIn((3, 2), dict(c.tiles))
        self.assertEqual(a.near, ('B',))
        self.assertEqual(c.near, ())
        self.assertFalse(hasattr(a, 'people'))
        self.assertTrue(all(0 <= x < 9 and 0 <= y < 5 for (x,y),_ in c.tiles))

    def test_no_assignment(self):
        import frame as f
        self.assertTrue(hasattr(f, 'choose'), 'missing local choice')
        v = f.View(6, (1, 1), (((2, 1), '*'),), ())
        body = f.Body('Q', (1, 1), 7, 0)
        self.assertEqual(f.choose(body, f.Mind(), v).verb, 'pick')
        self.assertEqual(f.choose(body, f.Mind(veto=('pick',)), v).verb, 'wait')
        self.assertEqual(f.choose(f.Body('Q', (1, 1), 0, 0), f.Mind(), v).verb, 'wait')
        self.assertEqual(f.choose(f.Body('Q', (1, 1), 0, 9), f.Mind(), v).verb, 'rest')
        self.assertEqual(f.choose(f.Body('Q', (1, 1), 3, 0, ('fruit',)), f.Mind(), v).verb, 'eat')
        self.assertEqual(f.choose(body, f.Mind(focus='休息'), v).verb, 'rest')
        self.assertEqual(f.choose(body, f.Mind(), f.View(6,(1,1),(((1,2),'.'),((1,3),'*')),())).target,(1,2))

    def test_place_history_and_curiosity(self):
        import frame as f
        self.assertTrue(hasattr(f, 'Choice'))
        v = f.View(8, (1, 1), (((0, 1), '.'), ((2, 1), '.')), ())
        b = f.Body('Q', (1, 1), 0, 0)
        self.assertEqual(f.choose(b, f.Mind(curiosity=4), v).verb, 'move')
        m = f.Mind(curiosity=4, places=(((0, 1), -5),))
        self.assertEqual(f.choose(b, m, v).target, (2, 1))
        self.assertEqual(f.choose(b, f.Mind(curiosity=4, veto=('move',)), v).verb, 'wait')

if __name__ == '__main__':
    unittest.main()
