import json
from html.parser import HTMLParser
import unittest
from urllib.parse import urlparse

import build


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.urls = []

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if "id" in data:
            self.ids.append(data["id"])
        if tag in ("a", "use"):
            self.urls.append(data["href"])


class SiteTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(build.read(build.RECORDS / "overview.json"))
        self.topics = json.loads(build.read(build.RECORDS / "topics.json"))
        self.readme = build.read(build.ROOT / "README.md")
        self.results = build.read(build.ROOT / build.RESULTS)

    def validate(self):
        return build.validated(self.data, self.topics, self.readme, self.results)

    def test_references(self):
        parser = Links()
        parser.feed(build.render())
        self.assertEqual(len(set(parser.ids)), len(parser.ids))
        for url in parser.urls:
            if url == 'status.json':
                continue
            if url.startswith("#"):
                self.assertIn(url[1:], parser.ids)
            else:
                dest = urlparse(url)
                self.assertEqual((dest.scheme, dest.hostname), ("https", "github.com"))
                self.assertTrue(dest.path.startswith("/fuzhu0102/genesis"))
        for topic in self.topics:
            self.assertIn(topic["id"], parser.ids)
        for c in self.data["experiments"]:
            self.assertIn(c["id"], parser.ids)

    def test_portable(self):
        html = build.render(True)
        self.assertIn("data:image/webp;base64,", html)
        self.assertNotIn('src="river.webp"', html)
        self.assertIn(self.data["phase"], html)

    def test_settled_batch(self):
        index = self.validate()
        self.assertEqual(index['C5']['state'], 'checked')
        self.assertEqual(sum(c.get('pairs', 0) for c in self.data['experiments']), 5283)
        self.assertEqual(self.data['experiments'][-1]['status'], 'sealed')
        html = build.render()
        for text in ('5,283', '16 对未启封', '接续与连续性', 'P1 至 P4', 'AGPL-3.0-only'):
            self.assertIn(text, html)
        self.assertNotIn('项待检验', html)

    def test_seal_drift(self):
        self.results = self.results.replace('16 对留出材料未启封', '旧记录')
        with self.assertRaisesRegex(ValueError, '留出'):
            self.validate()

    def test_duplicate_id(self):
        self.topics.append(self.topics[0])
        with self.assertRaisesRegex(ValueError, "编号重复"):
            self.validate()

    def test_unknown_link(self):
        self.topics[0]["related"] = ["Z1"]
        with self.assertRaisesRegex(ValueError, "无效关联"):
            self.validate()

    def test_unknown_source(self):
        self.topics[0]["sources"] = ["../../secret"]
        with self.assertRaisesRegex(ValueError, "未知来源"):
            self.validate()

    def test_unreported_result(self):
        self.data["experiments"][-1].pop("question")
        with self.assertRaisesRegex(ValueError, "分项结论"):
            self.validate()

    def test_missing_evidence(self):
        self.topics[0].update(state="checked", checks=["P5"])
        with self.assertRaisesRegex(ValueError, "缺少已核对分项"):
            self.validate()

    def test_mismatch(self):
        self.results = self.results.replace("对通过", "对未核对")
        with self.assertRaisesRegex(ValueError, "与实验总览不符"):
            self.validate()

    def test_table_format_change(self):
        self.readme = self.readme.replace(" 对 |", " 次 |")
        with self.assertRaisesRegex(ValueError, "验收表"):
            self.validate()
