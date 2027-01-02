import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import build


class Progress(unittest.TestCase):
    def test_export(self):
        with TemporaryDirectory(dir=build.HERE) as temp:
            subprocess.run([sys.executable, '-B', str(build.HERE / 'build.py'), '--output', temp], check=True)
            feed = Path(temp) / 'status.json'
            self.assertTrue(feed.is_file())
            doc = json.loads(build.read(feed))
            self.assertEqual(doc['revision'], build.git('rev-parse', 'HEAD'))
            self.assertEqual(doc['current']['status'], 'frame_only')
            self.assertEqual(doc['current']['batch'], 'B02')
            self.assertIn('骨架', doc['current']['experiment'])
            self.assertIn('闭环未运行', doc['current']['scope'])
            self.assertIn('MC', doc['current']['scope'])
            from html import unescape
            html = build.read(Path(temp) / 'index.html')
            self.assertIn('href="#frame"', html)
            self.assertIn('<iframe sandbox', html)
            page = unescape(html.split('srcdoc="', 1)[1].split('"', 1)[0])
            self.assertIn('静态样景', page)
            self.assertNotIn('<script', page.lower())
            source = 'experiments/frame01/README.md'
            personal = 'experiments/frame02/README.md'
            architecture = 'docs/architecture.md'
            sources = [s['source'] for s in doc['timeline']]
            self.assertIn(personal, sources)
            self.assertIn(architecture, sources)
            self.assertLess(sources.index(personal), sources.index(architecture))
            self.assertIn(f'{build.REPO}/blob/main/{architecture}', doc['guidelines'])
            self.assertIn('旧链路仅留文本反例', next(s['text'] for s in doc['timeline']
                                               if s['title'] == '究竟是谁决定采纳？' and s['source'] == source))
            topics = {t['id']: t for t in doc['topics']}
            for topic in ('C3', 'C4', 'D1', 'E3'):
                self.assertIn(architecture, topics[topic]['sources'])
            for topic in ('C3', 'C4', 'D1'):
                self.assertIn(personal, topics[topic]['sources'])
            for topic in ('C3', 'C4'):
                self.assertEqual(topics[topic]['state'], 'open')
                self.assertIn('research/forecast.md', topics[topic]['sources'])
            self.assertIn('未分配', topics['C3']['known'])
            self.assertIn('收件人', topics['D1']['known'])
            history = 'experiments/b02/contact.md'
            self.assertTrue(any(s['source'] == history and '不计入' in s['text']
                                for s in doc['timeline']))
            self.assertFalse(any(history in t['sources'] for t in doc['topics']))
            self.assertTrue(all(source in t['sources'] for t in doc['topics']
                                if t['id'] in doc['current']['focus']))
            self.assertIn('experiments/b02/checkpoint.md', [s['source'] for s in doc['timeline']])
            self.assertIn('experiments/b02/wave01.md', [s['source'] for s in doc['timeline']])
            self.assertEqual(doc['baseline']['held'], 16)
            self.assertEqual(doc['baseline']['pairs'], 5283)
            self.assertIsNone(doc['activity'])
            html = build.read(Path(temp) / 'index.html')
            for step in doc['timeline']:
                self.assertIn(step['title'], html)
            for key in doc['current']['focus']:
                self.assertIn(f'href="#{key}"', html)
            self.assertIn('AGENTS.md', html)
            self.assertIn('status.json', html)
            self.assertTrue(any(p['path'].endswith('p4.md') for p in doc['documents']))

    def test_static_views_expose_only_local_cells(self):
        from html import unescape
        from test_site import PageFacts
        html, _ = build.publish()
        sketch = unescape(html.split('srcdoc="', 1)[1].split('"', 1)[0])
        facts = PageFacts()
        facts.feed(sketch)
        self.assertEqual([e['attrs']['id'] for e in facts.elements if e['tag'] == 'input'],
                         ['all', 'A', 'B', 'C'])
        self.assertFalse(any(e['tag'] in ('script', 'img', 'a', 'form') for e in facts.elements))
        cells = [e['attrs'] for e in facts.elements if 'data-cell' in e['attrs']]
        self.assertEqual(len(cells), 45)
        for k, (cx, cy) in {'A': (2, 2), 'B': (4, 2), 'C': (8, 4)}.items():
            expected = {f'{x},{y}' for y in range(5) for x in range(9)
                        if abs(x-cx) + abs(y-cy) <= 2}
            self.assertEqual({c['data-cell'] for c in cells if k in c['data-view']}, expected)
        self.assertEqual([c['data-view'] for c in cells if c['data-cell'] == '3,2'], ['AB'])

    def test_frame_board(self):
        html, feed = build.publish()
        self.assertIn('frame', feed.keys())
        board = feed['frame']
        self.assertEqual([s['id'] for s in board['systems']], list('WBCMSJO'))
        self.assertFalse(board['executed'])
        for s in board['systems']:
            for value in ('name', 'done', 'gap', 'state'):
                self.assertIn(s[value], html)
            for path in s['evidence']:
                self.assertTrue((build.ROOT / path).is_file())
                self.assertIn('/blob/' + feed['revision'] + '/' + path, html)
        for field in ('now', 'intervention', 'milestone', 'chain'):
            self.assertIn(field, board.keys())
            self.assertIn(board[field], html)
        for path in ('docs/frame01.md', 'experiments/frame01/wiring.py'):
            self.assertIn(feed['source_root'] + path, html)

    def test_frame_decisions_and_local_feedback(self):
        from urllib.parse import parse_qs, urlsplit
        from html import unescape
        import re
        html, feed = build.publish()
        board = feed['frame']
        self.assertIn('work', board)
        self.assertEqual([w['area'] for w in board['work']], ['产品', '研发', '研究', '管理', '可视化'])
        self.assertNotIn('交终审', board['now'])
        for w in board['work']:
            for key in ('area', 'decision', 'risk'):
                self.assertTrue(w[key] and w[key] in html)
        urls = re.findall(r'href="([^"]+)" data-feedback="frame"', html)
        self.assertEqual(len(urls), len(board['systems']))
        for s, url in zip(board['systems'], urls):
            u = urlsplit(unescape(url))
            self.assertEqual(u.path, '/fuzhu0102/genesis/issues/new')
            q = parse_qs(u.query)
            self.assertIn(s['name'], q['title'][0])
            self.assertIn(feed['revision'], q['body'][0])
            self.assertIn(s['gap'], q['body'][0])
        self.assertIn('三个视角', html)
        self.assertIn('手写对照', html)
        self.assertIn('初态', board['intervention'])

    def test_board_fails_closed(self):
        from copy import deepcopy
        original = json.loads(build.read(build.RECORDS / 'frame.json'))
        for mistake in ('executed', 'cycle', 'unknown', 'overclaim'):
            board = deepcopy(original)
            if mistake == 'executed':
                board['executed'] = True
            elif mistake == 'cycle':
                board['systems'][0]['needs'] = ['J']
            elif mistake == 'unknown':
                board['systems'][1]['evidence'] = ['../private']
            else:
                board['systems'][2]['state'] = '运行通过'
            with self.subTest(mistake=mistake), self.assertRaises(ValueError):
                build.dashboard.render(board, build.ROOT, build.REPO + '/blob/' + 'a' * 40 + '/')

    def test_categories(self):
        self.assertTrue(hasattr(build, 'progress'))
        group = build.progress.category
        self.assertEqual(group({'state':'closed', 'state_reason':'not_planned'}), 'other_closed')
        self.assertEqual(group({'state':'closed', 'state_reason':'completed'}), 'resolved')
        self.assertEqual(group({'state':'open', 'labels':[{'name':'进行中'}]}), 'active')
        self.assertEqual(group({'state':'open', 'milestone':{'title':'B02'}}), 'planned')
        self.assertEqual(group({'state':'open'}), 'open')

    def test_no_inference_from_issue(self):
        self.assertTrue(hasattr(build, 'progress'))
        data = build.progress.organize([dict(number=7, title='<b>实验已通过</b>', state='open',
                                             updated_at='2027-01-01T00:00:00Z', labels=[])], [], [])
        html = build.render(activity=data)
        self.assertNotIn('<b>实验已通过</b>', html)
        self.assertIn('&lt;b&gt;实验已通过&lt;/b&gt;', html)
        self.assertIn('16 对未启封', html)
        self.assertIn('14 张', html)
        self.assertIn('离线首轮', html)
        self.assertNotIn('尚未正式计分', html)
