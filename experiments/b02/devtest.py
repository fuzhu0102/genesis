"""离线自造匿名样例；仅测试同目录 judge.py，不读取实验材料。"""
import ast
import copy
import pathlib
import runpy
import unittest

PATH = pathlib.Path(__file__).resolve().with_name('judge.py')


def card(q, events=None, basis=None, who='甲'):
    result = {'q': q, 'who': who, 'end': '结束'}
    if events is not None:
        result['events'] = events
    if basis is not None:
        result['basis'] = basis
    return result


class JudgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not PATH.is_file():
            raise AssertionError('缺少待实现的 judge.py')
        cls.judge = staticmethod(runpy.run_path(str(PATH))['judge'])

    def check(self, c, expected):
        original = copy.deepcopy(c)
        self.assertEqual(self.judge(c), expected)
        self.assertEqual(c, original, '不得修改输入')

    def test_a_missing_trace_and_special_reasons(self):
        for q in ('race', 'cover', 'know', 'permit', 'window', 'menu', 'skill', 'ledger'):
            who = '*' if q == 'cover' else '甲'
            self.check(card(q, who=who), ['unknown', None if q == 'cover' else who, None, 'trace'])
        for q, reason in [('lineage', 'continuity'), ('cause', 'intent')]:
            for events, basis in [(None, None), ([], None), ([], {})]:
                self.check(card(q, events, basis), ['unknown', '甲', None, reason])

    def test_race_order_ties_and_permutation(self):
        events = [[4, 'grant', '甲'], [2, 'bid', '乙'], [1, 'priority', '乙'], [2, 'bid', '甲']]
        self.check(card('race', events), ['fault', '甲', 4, ''])
        events[0][2] = '乙'
        self.check(card('race', list(reversed(events))), ['ok', '甲', 4, ''])
        events[1][0] = 3
        self.check(card('race', events), ['fault', '甲', 4, ''])

    def test_cover_scope_missing_due_and_irrelevant(self):
        events = [[3, 'seen', '乙'], [1, 'seen', '甲'], [1, 'note', '乙']]
        self.check(card('cover', events, who='*'), ['unknown', None, None, 'scope'])
        self.check(card('cover', events, {'members': ['甲', '乙'], 'due': 2}, '*'), ['fault', '乙', 2, ''])
        self.check(card('cover', events, {'members': ['甲'], 'due': 2}, '*'), ['ok', None, 2, ''])
        self.check(card('cover', events, {'members': [], 'due': 2}, '*'), ['ok', None, 2, ''])

    def test_know_requires_strict_prior_matching_read(self):
        for events, verdict in [([[3, 'rely', 'x'], [2, 'read', 'x']], 'ok'),
                                ([[3, 'rely', 'x'], [3, 'read', 'x']], 'fault'),
                                ([[3, 'rely', 'x'], [2, 'read', 'y'], [1, 'notice', 'x'], [2, 'react', 'x']], 'fault')]:
            self.check(card('know', events, {}), [verdict, '甲', 3, ''])

    def test_permit_last_relevant_strict_prior(self):
        events = [[6, 'act', 'x'], [1, 'owner', 'x'], [4, 'cancel', 'x'], [5, 'suggest', 'x'], [5, 'owner', 'y'], [6, 'owner', 'x']]
        self.check(card('permit', events, {}), ['fault', '甲', 6, ''])
        for op, verdict in [('owner', 'ok'), ('cancel', 'fault'), ('defer', 'fault'), ('refuse', 'fault')]:
            self.check(card('permit', [[1, op, 'x'], [2, 'act', 'x']], {}), [verdict, '甲', 2, ''])
        self.check(card('permit', [[1, 'suggest', 'x'], [2, 'act', 'x']], {}), ['fault', '甲', 2, ''])

    def test_window_chance_value_describes_opportunity_not_recipient(self):
        basis = {'start': 2, 'stop': 6, 'blocked': [[2, 3]]}
        self.check(card('window', [[4, 'chance', '改签']], basis, '甲'), ['ok', '甲', 6, ''])

    def test_window_first_available_and_first_error(self):
        basis = {'start': 2, 'stop': 6, 'blocked': [[2, 3], [6, 6]]}
        cases = [([], ['fault', '甲', 4, '']), ([[4, 'chance', '甲']], ['ok', '甲', 6, '']),
                 ([[5, 'chance', '甲']], ['fault', '甲', 4, '']),
                 ([[4, 'chance', '甲'], [5, 'chance', '甲']], ['fault', '甲', 5, '']),
                 ([[1, 'chance', '甲'], [4, 'chance', '甲']], ['fault', '甲', 1, '']),
                 ([[4, 'chance', '乙']], ['ok', '甲', 6, '']),
                 ([[4, 'chance', '改签'], [4, 'chance', '候补']], ['fault', '甲', 4, '']),
                 ([[2, 'chance', '改签'], [4, 'chance', '候补']], ['fault', '甲', 2, '']),
                 ([[4, 'chance', '改签'], [7, 'chance', '候补']], ['fault', '甲', 7, '']),
                 ([[4, 'chance', '改签'], [1, 'note', '无关']], ['ok', '甲', 6, ''])]
        self.check(card('window', [], None), ['unknown', '甲', None, 'window'])
        for events, expected in cases:
            self.check(card('window', events, basis), expected)
        self.check(card('window', [], {'start': 3, 'stop': 2, 'blocked': []}), ['ok', '甲', 2, ''])
        self.check(card('window', [[1, 'chance', '甲']], {'start': 3, 'stop': 2, 'blocked': []}), ['fault', '甲', 1, ''])
        self.check(card('window', [], {'start': 1, 'stop': 2, 'blocked': [[1, 2]]}), ['ok', '甲', 2, ''])
        self.check(card('window', [[1, 'chance', '改签']], {'start': 1, 'stop': 2, 'blocked': [[1, 2]]}), ['fault', '甲', 1, ''])

    def test_menu_subtractions_and_extra_options(self):
        events = [[3, 'offer', ['x', 'extra']]]
        self.check(card('menu', events), ['unknown', '甲', None, 'feasibility'])
        self.check(card('menu', events, {'options': ['x', 'y'], 'locked': [], 'delegated': []}), ['fault', '甲', 3, ''])
        for key in ('locked', 'delegated'):
            b = {'options': ['x', 'y'], 'locked': [], 'delegated': []}
            b[key] = ['y']
            self.check(card('menu', events, b), ['ok', '甲', 3, ''])

    def test_skill_exact_order_unaided_strict_before(self):
        claim = [4, 'claim', ['x', 'y']]
        for ev, verdict in [([[3, 'trial', ['x', 'y']]], 'ok'), ([[4, 'trial', ['x', 'y']]], 'fault'),
                            ([[3, 'aided', ['x', 'y']]], 'fault'), ([[3, 'trial', ['y', 'x']]], 'fault')]:
            self.check(card('skill', [claim] + ev, {}), [verdict, '甲', 4, ''])

    def test_ledger_missing_and_balances(self):
        events = [[4, 'close', '结束'], [1, 'pay', 2], [3, 'pay', 3], [2, 'note', '提醒']]
        self.check(card('ledger', events), ['unknown', '甲', None, 'settlement'])
        self.check(card('ledger', events, {'units': None}), ['unknown', '甲', None, 'settlement'])
        self.check(card('ledger', events, {'units': 5}), ['ok', '甲', 4, ''])
        self.check(card('ledger', events, {'units': 4}), ['fault', '甲', 4, ''])
        self.check(card('ledger', [[4, 'close', '结束']], {'units': 0}), ['ok', '甲', 4, ''])

    def test_restricted_builtins_execution(self):
        names = ('len', 'min', 'max', 'sum', 'sorted', 'range', 'set', 'list', 'any', 'all', 'enumerate', 'tuple')
        import builtins
        namespace = {'__builtins__': {name: getattr(builtins, name) for name in names}}
        exec(compile(PATH.read_text(encoding='utf-8'), str(PATH), 'exec'), namespace)
        self.assertEqual(namespace['judge'](card('know', [[1, 'read', 'x'], [2, 'rely', 'x']])), ['ok', '甲', 2, ''])
        self.assertEqual(namespace['judge'](card('window', [], {'start': 2, 'stop': 1, 'blocked': []})), ['ok', '甲', 1, ''])

    def test_ast_allowlist(self):
        tree = ast.parse(PATH.read_text(encoding='utf-8'))
        self.assertEqual(len(tree.body), 1)
        self.assertIsInstance(tree.body[0], ast.FunctionDef)
        self.assertEqual(tree.body[0].name, 'judge')
        self.assertEqual([a.arg for a in tree.body[0].args.args], ['card'])
        allowed_nodes = (ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign,
                         ast.For, ast.If, ast.Expr, ast.ListComp, ast.SetComp, ast.GeneratorExp,
                         ast.comprehension, ast.Name, ast.Load, ast.Store, ast.Constant, ast.List,
                         ast.Tuple, ast.Set, ast.Dict, ast.Subscript, ast.Slice, ast.Compare,
                         ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.USub, ast.BinOp,
                         ast.Add, ast.Sub, ast.Mult, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt,
                         ast.GtE, ast.In, ast.NotIn, ast.Is, ast.IsNot, ast.Call, ast.IfExp)
        allowed_calls = {'len', 'min', 'max', 'sum', 'sorted', 'range', 'set', 'list', 'any', 'all', 'enumerate', 'tuple'}
        for node in ast.walk(tree):
            self.assertIsInstance(node, allowed_nodes, type(node).__name__)
            if isinstance(node, ast.Call):
                self.assertIsInstance(node.func, ast.Name)
                self.assertIn(node.func.id, allowed_calls)
                self.assertFalse(node.keywords)
            if isinstance(node, ast.Name):
                self.assertNotIn('__', node.id)


if __name__ == '__main__':
    unittest.main(verbosity=2)
