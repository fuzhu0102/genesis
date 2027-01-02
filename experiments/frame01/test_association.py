"""No network in discovery. Fixed anonymous records test the selector alone."""
import sys
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


class Association(unittest.TestCase):
    def test_a_generated_question_uses_local_witnesses_not_an_unmeasured_semantic_rank(self):
        import inspect
        import association as a
        from frame import Choice
        self.assertIn('probe', inspect.signature(a.retrieve).parameters)
        from agenda import Puzzle
        puzzle = Puzzle('K', 1, 2, Choice('drink', (2, 0)), '~', (('near', True), ('thirst', True)))
        records = ('drink:blocked@2,0', 'drink:drank@2,1', 'move:blocked@2,0', 'drink:drank@2,0')
        self.assertEqual(a.retrieve('probe', records, puzzle), (records[-1], records[0]))
        self.assertEqual(a.retrieve('probe', (), puzzle), ())
        self.assertNotIn('probe', a.RANKS)
        with self.assertRaises(ValueError):
            a.retrieve('probe', records)

    def test_local_ranker(self):
        import os
        if os.environ.get('CHECK_LOCAL_RANKER') != '1':
            self.skipTest('explicit local-only model probe')
        import association as a
        self.assertTrue(hasattr(a, 'measure'), 'missing real inference')
        import json
        actual = a.measure()
        print(json.dumps(actual, ensure_ascii=False))
        self.assertEqual(actual['ranks']['water'][0], 'drink')
        self.assertEqual(actual['ranks']['rest'][0], 'rest')
        self.assertIn(actual['ranks']['food'][0], ('eat', 'pick'))
        self.assertEqual(len(set(tuple(v) for v in actual['ranks'].values())), 6)
        self.assertEqual(actual['ranks'], a.RANKS, 'model order changed; review, never regenerate on resume')

    def test_semantics_does_not_discard_recent_counterevidence(self):
        import association as a
        self.assertTrue(hasattr(a, 'retrieve'), 'missing bounded recall')
        records = ('rest:rested@0,1', 'pick:blocked@2,0', 'drink:drank@1,1',
                   'offer:offered@0,1', 'eat:ate@0,1')
        self.assertEqual(a.retrieve('water', records), (records[2], records[1], records[4]))
        self.assertEqual(a.retrieve('rest', records)[0], records[0])
        self.assertEqual(a.retrieve('social', ()), ())
        self.assertEqual(a.retrieve('food', ('eat:ate@0,1',)*4), ('eat:ate@0,1',))
        self.assertEqual(set(a.RANKS), set(a.CUES))
        for row in a.RANKS.values():
            self.assertCountEqual(row, a.ACTIONS.keys())

    def test_reject_partial_rankings(self):
        self.assertTrue((HERE / 'association.py').is_file(), 'missing semantic retrieval')
        from association import scores
        for rows in ([], [{'index': 0, 'relevance_score': 1}] * 2,
                     [{'index': 1, 'relevance_score': float('nan')}, {'index': 0, 'relevance_score': 1}],
                     [{'index': True, 'relevance_score': 1}, {'index': 0, 'relevance_score': 2}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                scores(rows, 2)
        self.assertEqual(scores([{'index': 1, 'relevance_score': -3.5},
                                 {'index': 0, 'relevance_score': -5}], 2), (-5, -3.5))
