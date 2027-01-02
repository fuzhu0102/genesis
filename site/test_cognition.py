"""纠偏面板的离线回归：只读取公开进度文本，不加载世界代码。"""
import copy
import json
from pathlib import Path
import unittest

import dashboard

CANDIDATE = Path(__file__).resolve().parents[1]
ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
BASE = 'https://github.com/fuzhu0102/genesis/blob/' + 'a' * 40 + '/'


class CognitionBoard(unittest.TestCase):
    def test_retired_controller_is_not_a_live_cognitive_path(self):
        html, b = dashboard.render(self.board, ROOT, BASE), self.board
        self.assertIn('旧控制链已隔离', b['milestone'])
        self.assertNotIn('认知部件已接线', html)
        cards = {c['name']: c for c in b['cognition']}
        for name in ('思考脑', '潜意识脑', '认知协同', '记忆与成长'):
            self.assertEqual(cards[name]['state'], '测试替身')
        decision = next(s for s in b['systems'] if s['id'] == 'C')
        self.assertIn('docs/authority.md', decision['evidence'])
        self.assertEqual(decision['state'], '待建')
        for term in ('默认采纳', '校验', '发令前', '#41', '#42', '不合格'):
            self.assertIn(term, b['now'] + b['intervention'])
            self.assertTrue(term in html, term)
        self.assertTrue(BASE + 'docs/authority.md' in html)
        self.assertLess(html.index('旧控制链已隔离'), html.index('同样往前走'))
        self.assertIn('旧控制器对照', html)
        self.assertNotIn('同样往前走，哪一步是刚决定的？看手写对照', html)
        self.assertFalse(b['executed'])

    def test_personal_evidence_is_not_a_choice(self):
        html = dashboard.render(self.board, ROOT, BASE)
        self.assertIn('Frame 02', self.board['now'])
        self.assertIn('未接通', self.board['chain'])
        self.assertIn('还没有在发令前使用预测的思考过程', self.board['intervention'])
        cards = {s['id']: s for s in self.board['systems']}
        for area, source in [('B', 'perception'), ('M', 'personal'), ('C', 'forecast')]:
            region = html.split(f'<article id="frame-{area}">', 1)[1].split('</article>', 1)[0]
            for prefix in ('', 'test_'):
                path = f'experiments/frame02/{prefix}{source}.py'
                self.assertIn(path, cards[area]['evidence'])
                self.assertIn(BASE + path, region)
        self.assertEqual(cards['C']['state'], '待建')
        self.assertIn('未发令', cards['M']['done'])
        self.assertIn('没认出', cards['B']['done'])
        self.assertIn('aria-label="个人预测对照"', html)
        section = html.split('aria-label="个人预测对照"', 1)[1].split('</section>', 1)[0]
        example = self.board['forecast_example']
        self.assertEqual([r['parts'] for r in example['rows']], [[13, 27, 9], [27, 13, 9], [3, 3, 1]])
        self.assertEqual(example['labels'], ['摘到', '落空', '未分配'])
        for row in example['rows']:
            line = section.split(row['condition'], 1)[1].split('</li>', 1)[0]
            for column, n in zip(example['labels'], row['parts'], strict=True):
                self.assertIn(f'{column} {n}/{sum(row["parts"])}', line)
        for term in ('13/49', '27/49', '3/7', '不能说明', '独立合成',
                     BASE + 'research/forecast.md', BASE + 'experiments/frame02/README.md'):
            self.assertTrue(term in section, term)
        self.assertNotIn('<script', section)
        self.assertLess(html.index('个人预测对照'), html.index('旧控制器对照'))

    def test_personal_evidence_cannot_be_moved_to_unrelated_cards(self):
        for index, path in ((0, 'experiments/frame02/forecast.py'),
                            (1, 'experiments/frame02/test_personal.py'),
                            (2, 'experiments/frame02/README.md')):
            board = copy.deepcopy(self.board)
            board['systems'][index]['evidence'].append(path)
            with self.subTest(path=path), self.assertRaises(ValueError):
                dashboard.render(board, ROOT, BASE)

    def test_retired_evidence_keeps_the_limits_of_each_example(self):
        cards = {c['name']: c for c in self.board['cognition']}
        with self.subTest(case='condensed practice only'):
            self.assertIn('只凭概括时，最强', cards['潜意识脑']['known'])
        with self.subTest(case='reading types, not all dates'):
            claim = cards['主体接续']['known']
            self.assertIn('亲历情境里的布尔值不能换成数字', claim)
            self.assertNotIn('布尔值不能冒充日期', claim)
        with self.subTest(case='historical call order, not the retired entry'):
            self.assertIn('experiments/frame01/test_boundary.py', cards['认知协同']['evidence'])

    def test_a_missed_chance_is_not_a_lost_question(self):
        html = dashboard.render(self.board, ROOT, BASE)
        for term, section in (('这次不试', self.board['cognition'][0]['known']),
                              ('疑问还在', self.board['cognition'][0]['known']),
                              ('不再在意', self.board['conflicts']),
                              ('漏报条件停步', self.board['thinking']),
                              ('未联试', self.board['intervention'])):
            self.assertIn(term, section)
            self.assertTrue(term in html, term)

    def test_opposition_is_local_and_the_unselected_plan_remains_auditable(self):
        html = dashboard.render(self.board, ROOT, BASE)
        for term in ('反对喝水', '原先准备的右移', '未采用的方案', '研究依据', 'research/choice.md'):
            self.assertTrue(term in html, term)

    def test_a_personal_question_is_not_an_external_task_or_an_order(self):
        html = dashboard.render(self.board, ROOT, BASE)
        for phrase in ('个人关切', '不同预测', '放下', '不能证明因果', 'test_curiosity.py', '待复核'):
            self.assertTrue(phrase in html, phrase)
        self.assertIn('个人关切', self.board['intervention'])
        self.assertIn('待复核', self.board['conflicts'])

    def test_procedural_evidence_is_not_a_reconstructed_journey(self):
        html = dashboard.render(self.board, ROOT, BASE)
        for phrase in ('步法不引用日期', '尝试表', '地形和方向', '强度相同', '主动改向会削弱',
                       '未续授权', '受阻依据', '否决来源'):
            self.assertTrue(phrase in html, phrase)
        self.assertNotIn('忘了哪天走过', html)
        self.assertIn('旧规则', self.board['cognition'][1]['known'])

    def test_open_capability_gaps_cannot_be_hidden_by_static_checks(self):
        html = dashboard.render(self.board, ROOT, BASE)
        for text in ('想出办法', '是否采纳', '个人关切', '长期步法', '未达认知试跑条件'):
            self.assertTrue(text in self.board['intervention'] and text in html, text)

    def setUp(self):
        self.board = json.loads((CANDIDATE / 'docs/progress/frame.json').read_text(encoding='utf8'))

    def test_public_progress_distinguishes_capabilities_and_gates(self):
        html = dashboard.render(self.board, ROOT, BASE)
        self.assertEqual(len(self.board['cognition']), 6)
        for item in self.board['cognition']:
            for key in ('name', 'state', 'known', 'gap'):
                self.assertIn(item[key], html)
        for phrase in ('测试替身', '未达认知试跑条件', '未决思考', '暂停', '冲突'):
            self.assertIn(phrase, html)
        for state in ('尚未研究', '已有方案', '测试替身', '真实实现', '独立验证', '静态接线', '实际联试'):
            self.assertIn(state, html)
        self.assertEqual(len(self.board['systems']), 7)
        self.assertIn('静态样景', html)
        self.assertIn('反馈这项', html)

    def test_independent_checks_name_the_component_in_the_heading(self):
        html = dashboard.render(self.board, ROOT, BASE)
        cards = {item['name']: item for item in self.board['cognition']}
        for name, scope in (('主体接续', '暂停门与整帧存取'), ('运动脑', '单步执行、中断与拦截')):
            with self.subTest(name=name):
                heading = html.split(f'<h4>{name} · ', 1)[1].split('</h4>', 1)[0]
                self.assertEqual(heading, f'仅{scope}获独立验证')
                self.assertEqual(cards[name].get('verified_scope'), scope)
                self.assertEqual(cards[name]['state'], '独立验证')
        for invalid in (None, '', '   '):
            board = copy.deepcopy(self.board)
            item = next(c for c in board['cognition'] if c['name'] == '主体接续')
            if invalid is None:
                item.pop('verified_scope', None)
            else:
                item['verified_scope'] = invalid
            with self.subTest(scope=invalid), self.assertRaises(ValueError):
                dashboard.render(board, ROOT, BASE)

    def test_six_systems_and_no_unearned_live_evidence(self):
        names = ['思考脑', '潜意识脑', '运动脑', '记忆与成长', '认知协同', '主体接续']
        self.assertEqual([c['name'] for c in self.board['cognition']], names)
        for key, value in [('state', '实际联试'), ('name', '占位')]:
            board = copy.deepcopy(self.board)
            board['cognition'][0][key] = value
            with self.assertRaises(ValueError):
                dashboard.render(board, ROOT, BASE)
        html = dashboard.render(self.board, ROOT, BASE)
        for term in ('当前在办', '需要干预', '研究分歧', '阻塞', 'BGE', '入口锁止'):
            self.assertIn(term, html)

    def test_stop_is_not_a_diagnosis(self):
        html = dashboard.render(self.board, ROOT, BASE)
        self.assertIn('同样没动，怎么区分原因', html)
        self.assertEqual([r['cause'] for r in self.board['still']], ['暂无指令', '本人暂缓', '明确反对', '身体拦截', '条件停步'])
        for phrase in ('本人暂缓', '重新确认', '未作新决定', '重查', 'test_adoption.py'):
            self.assertTrue(phrase in html, phrase)
        self.assertNotIn('找到方案后直接改写动作', html)
        self.assertIn('默认采纳', self.board['now'])
        self.assertIn('谁向谁表过态', html)
        self.assertIn('背包里还有果子', html)
        for row in self.board['still']:
            self.assertIn(row['signal'], html)
            self.assertIn(row['counterexample'], html)
            self.assertIn(BASE + row['source'], html)
        for key, value in [('cause', '存活'), ('counterexample', ''), ('source', '../unknown.py')]:
            bad = copy.deepcopy(self.board)
            bad['still'][1][key] = value
            with self.assertRaises(ValueError):
                dashboard.render(bad, ROOT, BASE)

    def test_saved_search_is_not_a_new_decision(self):
        text = self.board['thinking'] + self.board['intervention']
        html = dashboard.render(self.board, ROOT, BASE)
        for phrase in ('邻居摘果', '找水', '新路', '搜索额度', '主动改向', '未联试', '零进度', '亲历地点'):
            self.assertTrue(phrase in text and phrase in html, phrase)
        self.assertIn(BASE + 'experiments/frame01/test_planning.py', html)

    def test_one_remaining_explanation_is_a_limit_not_a_conclusion(self):
        gap = self.board['cognition'][0]['gap']
        html = dashboard.render(self.board, ROOT, BASE)
        for phrase in ('只剩一种猜想', '不能主动', '反证', '同一情境'):
            self.assertTrue(phrase in gap and phrase in html, phrase)
        for phrase in ('不渴', '行动前', '反例', '亲历'):
            self.assertTrue(phrase in self.board['cognition'][0]['known'] and phrase in html, phrase)
        self.assertIn(BASE + 'experiments/frame01/test_challenge.py', html)

    def test_an_unseen_path_changes_a_guess_prediction_not_the_stored_guess(self):
        text = self.board['thinking']
        html = dashboard.render(self.board, ROOT, BASE)
        for term in ('岔路', '同一个猜想', '看见邻居', '纸面推演', '未联试'):
            self.assertTrue(term in text and term in html, term)
        self.assertFalse(self.board['executed'])

    def test_why_someone_drank_needs_more_than_matching_labels(self):
        html = dashboard.render(self.board, ROOT, BASE)
        record = next(item for item in self.board['cognition'] if item['name'] == '主体接续')
        for term in ('解渴', '提议', '布尔', '不重算', '没有查证机会', '改题', '比较依据'):
            self.assertTrue(term in record['known'] + record['gap'] and term in html, term)
        self.assertIn('experiments/frame01/test_challenge.py', record['evidence'])

    def test_counterexample_is_not_just_a_label_on_a_retry(self):
        story = self.board['cognition'][0]['known']
        html = dashboard.render(self.board, ROOT, BASE)
        for term in ('同样累', '猜想和亲历', '采纳', '这次不试'):
            self.assertTrue(term in story and term in html, term)
        for term in ('历史证据', '纸面推演', '未联试'):
            self.assertTrue(term in self.board['thinking'] and term in html, term)

    def test_movement_and_thought_are_not_the_same_account(self):
        html = dashboard.render(self.board, ROOT, BASE)
        for term in ('习惯', '主动改向', '条件反射', '不替本人选目标', '静态接线'):
            self.assertTrue(term in html, term)

    def test_inspect_movement_without_inferring_purpose(self):
        html = dashboard.render(self.board, ROOT, BASE)
        self.assertTrue('同样往前走' in html)
        self.assertTrue(BASE + 'research/habits.md' in html)
        self.assertEqual([r['cause'] for r in self.board['movement']], ['原路线', '练习唤起', '主动改向', '条件停步'])
        for row in self.board['movement']:
            for text in (row['signal'], row['counterexample'], BASE + row['source']):
                self.assertTrue(text in html, text)
        for k, x in (('cause', '运动决定去哪里'), ('source', '../private'), ('signal', '')):
            board = copy.deepcopy(self.board)
            board['movement'][0][k] = x
            with self.assertRaises(ValueError):
                dashboard.render(board, ROOT, BASE)

    def test_autonomy_is_not_measured_by_survival(self):
        html = dashboard.render(self.board, ROOT, BASE)
        for term in ('演化的自主性', '生存率', '身体拦截', 'experiments/frame01/test_agenda.py'):
            self.assertIn(term, html)

    def test_unknown_or_unbacked_cognition_fails_closed(self):
        for change in ('unknown_state', 'bad_source', 'duplicate', 'blank_gap'):
            board = copy.deepcopy(self.board)
            if change == 'unknown_state':
                board['cognition'][0]['state'] = '运行通过'
            elif change == 'bad_source':
                board['cognition'][0]['evidence'] = ['experiments/frame01/missing.py']
            elif change == 'duplicate':
                board['cognition'][1]['name'] = board['cognition'][0]['name']
            else:
                board['cognition'][0]['gap'] = ''
            with self.subTest(change=change), self.assertRaises(ValueError):
                dashboard.render(board, ROOT, BASE)

    def test_gates_fail_closed(self):
        for field, value in [('executed', True), ('executed', 0)]:
            board = copy.deepcopy(self.board)
            board[field] = value
            with self.assertRaises(ValueError):
                dashboard.render(board, ROOT, BASE)


if __name__ == '__main__':
    unittest.main()
