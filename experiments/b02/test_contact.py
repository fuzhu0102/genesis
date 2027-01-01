import json
from itertools import product
from pathlib import Path
import runpy
import unittest


class Contact(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).with_name('contact.py')
        self.m = runpy.run_path(str(path)) if path.exists() else {}

    def test_hands(self):
        # 故意错误的对照：把许可直接解释成松手。
        read = self.m.get('read', lambda permit, grip, transferred: (not permit, permit, False))
        for permit, grip, transferred in product((True, False), repeat=3):
            observed, moved, violation = read(permit, grip, transferred)
            self.assertEqual((observed, moved), (grip, transferred))
            self.assertEqual(violation, transferred and not permit)


    def test_response(self):
        step = self.m.get('step', lambda state, delta: {**state, 'load': state['load'] + delta})
        for k, initial in ((1, 2), (2, 1)):
            increments = (1, -1, 2)
            state = {'load': 2, 'k': k}
            for cut in range(4):
                restored = json.loads(json.dumps(state))
                for i in range(cut, 4):
                    self.assertEqual(restored['load'], k * (initial + sum(increments[:i])))
                    if i < 3:
                        restored = step(restored, increments[i])
                if cut < 3:
                    state = step(state, increments[cut])


    def test_light(self):
        sample = self.m.get('sample', lambda *args: (True, True, True, True, True))
        totals = [0] * 5
        for s, rev, clear, separate, ref, lag, screen in product((0, 1), repeat=7):
            result = sample(s, rev, clear, separate, ref, lag, screen)
            decodable = clear and separate and ref
            expected = (clear, clear and separate, decodable, decodable and not lag, screen)
            self.assertEqual(result, expected)
            totals = [n + hit for n, hit in zip(totals, result, strict=True)]
        self.assertEqual(totals, [64, 32, 16, 8, 64])
        self.assertFalse(sample(1, 1, 1, 1, 1, 0, 1, x=0)[-1])


    def test_partial(self):
        predict = self.m.get('predict', lambda prefix, last: bool(prefix))
        for strip in product((1, 2), repeat=2):
            for last in range(1, 6):
                self.assertEqual(predict(sum(strip), last), sum((*strip, last)) <= 6)
        self.assertIsNone(predict(None, 3))
        self.assertIs(predict(3, 3), True)
        self.assertIs(predict(4, 3), False)


if __name__ == '__main__':
    unittest.main()
