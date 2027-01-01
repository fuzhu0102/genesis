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
            self.assertEqual(doc['current']['status'], 'subject_design')
            self.assertEqual(doc['current']['batch'], 'B02')
            self.assertIn('经历', doc['current']['experiment'])
            self.assertIn('尚未开跑', doc['current']['scope'])
            self.assertIn('MC', doc['current']['scope'])
            source = 'docs/continuity/subject.md'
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
