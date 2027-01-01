"""Only the three published pairs. No private inputs or candidate answers."""
import copy
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import views


class Visibility(unittest.TestCase):
    def setUp(self):
        self.pairs = json.loads((HERE / 'examples.json').read_bytes())['pairs']

    def test_public_collisions(self):
        self.assertEqual(views.signatures(self.pairs),
                         {'S4': [True, False, False], 'W7': [True, True, False],
                          'S5': [True, True, True]})


    def test_hidden_labels(self):
        for pair in self.pairs:
            for variant in pair['variants']:
                for level in 'ABC':
                    original = views.project(pair, variant, level)
                    edited = copy.deepcopy(variant)
                    edited['review'] = {'verdict': 'CANARY', 'hidden_source': 'CANARY'}
                    self.assertEqual(original, views.project(dict(pair, family='CANARY'), edited, level))
                    keys = ['question', 'end', 'events', 'independent']
                    self.assertEqual(set(json.loads(original)), set(keys[:2 + 'ABC'.index(level)]))

    def test_no_unreviewed_keys(self):
        pair = self.pairs[0]
        with self.assertRaises(ValueError):
            views.project(pair, dict(pair['variants'][0], solution='CANARY'), 'C')


if __name__ == '__main__':
    unittest.main()
