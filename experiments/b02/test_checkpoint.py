"""公开静态反例；不访问任何存档。"""
from itertools import permutations
from pathlib import Path
import runpy
import unittest


class Checkpoint(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).with_name('checkpoint.py')
        self.assertTrue(path.is_file(), '缺少公开对照实现')
        self.m = runpy.run_path(str(path))

    def test_pending(self):
        for optional, count, minima in [(False, 210, {'phase'}),
                                        (True, 246, {'phase+allow', 'phase+owner'})]:
            size, current, scheduled = self.m['enumerate_fields'](optional)
            self.assertEqual(size, count)
            self.assertEqual(current, minima | {'allow+owner'})
            self.assertEqual(scheduled, minima)

    def test_grant(self):
        orders = [p for p in permutations(('Ar', 'Br', 'Ac', 'Bc'))
                  if all(p.index(k+'r') < p.index(k+'c') for k in 'AB')]
        for rule, errors in [('local', 6), ('split', 4), ('once', 0)]:
            runs = [self.m['claim'](p, rule) for p in orders]
            self.assertTrue(all(runs))
            self.assertEqual(sum(len(x) > 1 for x in runs), errors)

    def test_inbox(self):
        run = self.m['inbox']
        self.assertEqual(run(('take','crash','slot','retry','close')), 'done')
        self.assertEqual(run(('take','crash','slot','close')), 'wait')
        self.assertEqual(run(('close','slot')), 'invalid')
        self.assertEqual(run(('slot','take','close','slot')), 'invalid')
        self.assertEqual(run(('slot','retry','slot','close')), 'done')
        self.assertEqual(self.m['counts'](), (5040, 2772, 4788, 252, 5040))

    def test_reconsider(self):
        run = self.m['decisions']
        for stream, answer in [('offer offer', (1, False)),
                               ('allow refuse ship', (0, False)),
                               ('allow defer ship', (0, False)),
                               ('allow stop_notice ship', (0, True)),
                               ('offer ship', (1, False)),
                               ('refuse allow ship', (0, True))]:
            events = stream.split()
            for i in range(len(events)+1):
                self.assertEqual(run(events, i), answer)


if __name__ == '__main__':
    unittest.main()
