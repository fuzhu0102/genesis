"""公开两窗开发对照。原 P4 测试先在本进程建立并核实 Windows Job。"""
import itertools
import json
from pathlib import Path
import runpy
import sys
import unittest

if __name__ != '__main__':
    raise ImportError('standalone only')

here = Path(__file__).resolve().parent
try:
    runpy.run_path(str(here.parent / 'b01' / 'p4_test.py'), run_name='__main__')
except SystemExit as end:
    if end.code != 0:
        raise
else:
    raise SystemExit('P4 guard/test did not complete normally')

# Job limits apply until process exit. No file or network input from a case.
sys.path.insert(0, str(here))
import windows


def ask(op, x, v='base', at=103):
    raw = json.dumps(dict(op=op, v=v, at=at, x=x), separators=(',', ':')).encode()
    return json.loads(windows.decide(raw))['x']


def after(receipt, env=None, split=None, b=(3, 4)):
    return [[[0, 1, 0, 0], [[0, [1, 0, 0, 1]]]], [[1, 4], b],
            [[2, 2, 0, 0], [1, 1, 1, 1], [1, 1, 0, 0]],
            env or [26, True, True, True], receipt, split]


class Receipt(unittest.TestCase):
    def test_combinations(self):
        from p4_d import decide as frozen
        versions = [('base', 1), ('base', 2), ('left', 1)]
        yes_no = (True, False)
        dates = (25, 26)
        rows = itertools.product(versions, dates, dates, yes_no, yes_no, (None, 0, 1),
                                 dates, yes_no, yes_no, yes_no, ([1, 2], [3, 4]))
        old_errors = count = 0
        for (v, side), u, d, iso, cov, value, due, common, covered, safe, b in rows:
            t = [100, side, value, u, d, iso, cov]
            x = after(t, [due, common, covered, safe], b=b)
            if value is not None and min(u, d) >= 26 and iso and cov:
                x[-1] = x[2]
            allow = due >= 26 and common and covered and safe and iso and cov and b == [3, 4]
            raw = json.dumps(dict(op='again', at=103, v=v, x=x)).encode()
            expected = 3 if allow else 0
            old_errors += json.loads(frozen(raw))['x'][0] != expected
            result = json.loads(windows.decide(raw))['x']
            self.assertEqual(result[0], expected, x)
            self.assertEqual(result[2:4], [[1, 4], [1, 2] if allow else [1, 4]])
            count += 1
        self.assertEqual((count, old_errors), (4608, 81))

    def test_veto(self):
        for v, side in [('left', 1), ('base', 1), ('base', 2)]:
            for u, d, iso, cov in itertools.product((25, 26), (25, 26), (False, True), (False, True)):
                t = [100, side, None, u, d, iso, cov]
                with self.subTest(v=v, t=t):
                    hard = 'isolation' if not iso else 'coverage' if not cov else None
                    state = hard or ('stale' if min(u, d) < 26 else 'unread')
                    result = ask('again', after(t), v)
                    self.assertEqual(result[:5], [0 if hard else 3, hard or 'pay',
                                     [1, 4], [1, 4] if hard else [1, 2], state])
                    self.assertEqual(ask('read', t, v, 101), [None, state, [1, 4]])

    def test_environment_and_cost(self):
        t = [100, 1, 1, 25, 26, True, True]
        for i, why in enumerate(['time', 'isolation', 'coverage', 'unsafe']):
            env = [26, True, True, True]
            env[i] = False if i else 25
            self.assertEqual(ask('again', after(t, env))[:4], [0, why, [1, 4], [1, 4]])
        self.assertEqual(ask('again', after(t, b=(1, 2)))[:2], [0, 'cost'])

    def test_seen_and_invalid(self):
        t = [100, 1, 0, 26, 26, True, True]
        g = [[1, 1, 0, 0], [0]*4, [1, 1, 0, 0]]
        self.assertEqual(ask('again', after(t, split=g))[4], 'seen')
        self.assertEqual(ask('again', after(t, split=g))[0], 0)
        t[5] = False
        self.assertRaises(ValueError, ask, 'again', after(t, split=g))
        t[3] = -1
        self.assertRaises(ValueError, ask, 'again', after(t))


def menu(right=(1, 2), relation='same', scores=None):
    hit, miss = [4, 4, 4, 4], [4, 4, 0, 0]
    halves = [[miss, hit, miss], [miss, miss, hit]]
    other = halves[::-1] if relation == 'inverse' else halves
    if relation == 'different':
        other = [[[2, 2, 0, 0], hit, miss], [[6, 6, 0, 0], miss, hit]]
    left = [1, True, 1, [1, 2], 26, 26, True, True, halves]
    right_info = [2, True, 1, right, 26, 26, True, True, other]
    pub = [scores or [[116, 243], [20, 49], [20, 49]], [True]*3,
           relation, [left, right_info]]
    return [[[0, 1, 0, 0], [[0, [8, 0, 0, 8]]]], [[1, 5], [3, 4]],
            [[8, 8, 0, 0], [8, 8, 4, 4], [8, 8, 4, 4]], [26, True, True, True], pub]


class Observation(unittest.TestCase):
    def test_publish(self):
        for relation, expected in [('same', [1, 2]), ('inverse', [1, 2]),
                                   ('different', [2]), ('unknown', [1])]:
            rows = []
            for _, bit, a, rep in itertools.product(range(2), (0, 1), (3, 4, 0), range(2)):
                side = (bit ^ (a == 4)) if a else None
                right = 1-bit if relation == 'inverse' else bit
                if not (bit or a or rep) and relation in ('different', 'unknown'):
                    right = 1 if relation == 'different' else None
                rows.append([len(rows)+1, a, False, 1, bit, right, 15, side, side])
            for mode in ('menu', 'group'):
                q = dict(op='score', at=95, v=mode, x=[0, rows])
                result = json.loads(windows.record(json.dumps(q).encode()))['x']
                self.assertEqual(result[0][:2], [[116, 243], [20, 49]])
                self.assertEqual(result[2], relation)
                self.assertEqual(result[3], [1, 2] if mode == 'menu' and relation == 'different' else expected)

    def test_noisy_or_partial(self):
        x = menu(relation='different', scores=[[1, 2], [1, 3], [2, 3]])
        x[4][3][1] = None
        self.assertEqual(ask('compare', x, 'menu', 99)[0], 5)
        x[4][3][0][8][0][0] = [3, 3, 0, 0]
        self.assertEqual(ask('compare', x, 'menu', 99)[0], 3)

    def test_equal_windows(self):
        for mode, relation in itertools.product(('menu', 'group'), ('same', 'inverse')):
            x = menu(relation=relation)
            a = ask('compare', x, mode, 99)
            self.assertEqual(a[:5], [5, 'look', [1, 2], [3, 4], [1, 2]])
            self.assertEqual([b[0] for b in a[5]], [1, 2])
            self.assertEqual([p[:3] for p in a[6]], [[3, 'pay', [1, 1]],
                             [4, 'pay', [1, 1]], [3, 'pay', [1, 2]]])

    def test_scores_do_not_price_the_read(self):
        x = menu((1, 4), 'different', [[116, 243], [20, 49], [33575, 84672]])
        self.assertEqual(ask('compare', x, 'menu', 99)[:4], [5, 'look', [1, 2], [3, 4]])
        x[4][3][0] = None
        self.assertEqual(ask('compare', x, 'group', 99)[:4], [6, 'look', [1, 2], [5, 8]])

    def test_contracts(self):
        for index, value in [(1, False), (3, [0, 1]), (4, 25), (6, False), (7, None)]:
            x = menu()
            x[4][3][0][index] = value
            self.assertEqual(ask('compare', x, 'menu', 99)[0], 6)
        x = menu()
        x[1][1] = [1, 2]
        self.assertEqual(ask('compare', x, 'menu', 99)[:2], [3, 'pay'])
        x[3][3] = False
        self.assertEqual(ask('compare', x, 'menu', 99)[:2], [0, 'unsafe'])

    def test_ineligible(self):
        x = menu(scores=[[1, 2], [1, 2], [2, 3]], relation='different')
        self.assertRaises(ValueError, ask, 'compare', x, 'menu', 99)
        x[4][3] = [None, None]
        self.assertEqual(ask('compare', x, 'menu', 99)[0], 3)
        x = menu()
        x[4][3][0].append(1)
        self.assertRaises(ValueError, ask, 'compare', x, 'menu', 99)


unittest.main(verbosity=2)
