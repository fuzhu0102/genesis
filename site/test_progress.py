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
            self.assertEqual(doc['timeline'][-1]['source'], source)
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
                build.dashboard.render(board, build.ROOT, 'https://github.com/')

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
