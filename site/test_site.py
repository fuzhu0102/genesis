import json
from html.parser import HTMLParser
import unittest
from urllib.parse import parse_qs, urlparse

import build


class PageFacts(HTMLParser):
    """Collect rendered elements and their surrounding sections."""

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
            "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self):
        super().__init__()
        self.stack = []
        self.elements = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        item = {"tag": tag, "attrs": dict(attrs), "parents": tuple(self.stack)}
        self.elements.append(item)
        if tag not in self.VOID:
            self.stack.append((tag, item["attrs"]))

    def handle_startendtag(self, tag, attrs):
        self.elements.append({"tag": tag, "attrs": dict(attrs), "parents": tuple(self.stack)})

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, text):
        self.text.append((tuple(self.stack), text))

    @staticmethod
    def within(parents, tag, **attrs):
        return any(t == tag and all(a.get(k) == v for k, v in attrs.items())
                   for t, a in parents)


class SiteTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(build.read(build.RECORDS / "overview.json"))
        self.topics = json.loads(build.read(build.RECORDS / "topics.json"))
        self.readme = build.read(build.ROOT / "README.md")
        self.results = build.read(build.ROOT / build.RESULTS)

    def validate(self):
        return build.validated(self.data, self.topics, self.readme, self.results)

    def page_facts(self):
        page = PageFacts()
        page.feed(build.render())
        return page

    def test_overview_distinguishes_stage_from_baseline(self):
        page = self.page_facts()
        visible = " ".join(text for parents, text in page.text
                           if PageFacts.within(parents, "section", **{"class": "hero"})
                           or PageFacts.within(parents, "section", **{"class": "now"}))
        for field in ("stage", "architecture", "world", "experiment"):
            self.assertIn(self.data["current"][field], visible)
        self.assertNotIn("5,283", visible)
        self.assertNotRegex(visible, r"\d+\s*%")
        early = [e for e in page.elements if
                 PageFacts.within(e["parents"], "section", **{"class": "now"})]
        self.assertFalse(any(e["tag"] == "progress" or e["attrs"].get("role") == "progressbar"
                             for e in early))

    def test_direction_links_lead_to_existing_topic_groups(self):
        page = self.page_facts()
        links = [e for e in page.elements if e["tag"] == "a"
                 and "data-area" in e["attrs"]]
        self.assertEqual(len(links), len(self.data["groups"]))
        self.assertEqual({e["attrs"]["data-area"] for e in links},
                         {g["id"] for g in self.data["groups"]})
        ids = {e["attrs"].get("id") for e in page.elements}
        for link in links:
            area = link["attrs"]["data-area"]
            self.assertEqual(link["attrs"]["href"], "#area-" + area)
            self.assertIn("area-" + area, ids)
            self.assertTrue(any(e["tag"] == "use" and e["attrs"].get("href") == "#dir-" + area
                                and PageFacts.within(e["parents"], "a", **{"data-area": area})
                                for e in page.elements))
            self.assertTrue(any(t["id"].startswith(area) and t["id"] in ids
                                for t in self.topics))

    def test_collaboration_example_is_a_current_question(self):
        html, feed = build.publish()
        page = PageFacts()
        page.feed(html)
        prompts = [parse_qs(urlparse(e['attrs']['href']).query)
                   for e in page.elements if e['tag'] == 'a'
                   and e['attrs'].get('href', '').startswith(build.REPO + '/issues/new?')
                   and PageFacts.within(e['parents'], 'details', id='contribute')]
        current = [q['body'][0] for q in prompts if any(
            q['title'][0].startswith(f'[{key}]') for key in feed['current']['focus'])]
        self.assertTrue(current)
        self.assertTrue(any('docs/README.md' in body and '反例' in body for body in current))

    def test_work_map_is_in_each_entry_and_export(self):
        html, feed = build.publish()
        page = PageFacts()
        page.feed(html)
        url = build.REPO + '/blob/main/docs/README.md'
        for tag, section in (('section', 'frame'), ('section', 'join'), ('details', 'agents')):
            with self.subTest(entry=section):
                self.assertTrue(any('主线工作地图' in text and PageFacts.within(parents, tag, id=section)
                                    and PageFacts.within(parents, 'a', href=url)
                                    for parents, text in page.text))
        self.assertIn(url, feed['guidelines'])
        self.assertIn(build.REPO + '/blob/main/docs/decisions/index.md', feed['guidelines'])
        self.assertTrue(any(PageFacts.within(parents, 'section', id='join')
                            and PageFacts.within(parents, 'a', href=build.REPO + '/issues/38')
                            for parents, text in page.text))

    def test_current_architecture_is_visible_beside_the_historical_design(self):
        path = 'docs/architecture.md'
        url = f'{build.REPO}/blob/main/{path}'
        page = self.page_facts()
        for tag, section in (('section', 'frame'), ('section', 'join'),
                             ('details', 'timeline'), ('details', 'agents')):
            with self.subTest(entry=section):
                self.assertTrue(any('架构总纲' in text and PageFacts.within(parents, tag, id=section)
                                    and PageFacts.within(parents, 'a', href=url)
                                    for parents, text in page.text))
        for name in ('README.md', 'AGENTS.md', 'CONTRIBUTING.md'):
            with self.subTest(entry=name):
                self.assertIn(f']({path})', build.read(build.ROOT / name))
        self.assertIn('](docs/final-v1/index.md)', self.readme)
        self.assertTrue((build.ROOT / path).is_file())

    def test_pitfalls_guide_is_shared_by_contributors_and_agents(self):
        path = "docs/pitfalls.md"
        url = f"{build.REPO}/blob/main/{path}"
        html, feed = build.publish()
        page = PageFacts()
        page.feed(html)
        with self.subTest(entry="status.json"):
            for name in ("AGENTS.md", "CONTRIBUTING.md", path):
                self.assertIn(f"{build.REPO}/blob/main/{name}", feed["guidelines"])
        for tag, section in (("section", "join"), ("details", "agents")):
            with self.subTest(entry=section):
                self.assertTrue(any("避坑指南" in text and PageFacts.within(parents, tag, id=section)
                                    and PageFacts.within(parents, "a", href=url)
                                    for parents, text in page.text))
        for name in ("README.md", "AGENTS.md", "CONTRIBUTING.md"):
            with self.subTest(entry=name):
                self.assertIn(f"]({path})", build.read(build.ROOT / name))
        self.assertTrue((build.ROOT / path).is_file())

    def test_participation_links_contain_multiline_public_prompts(self):
        page = self.page_facts()
        links = [urlparse(e["attrs"].get("href", "")) for e in page.elements
                 if e["tag"] == "a" and PageFacts.within(e["parents"], "section", id="join")]
        drafts = [parse_qs(url.query) for url in links if url.path.endswith("/issues/new")]
        self.assertGreaterEqual(len(drafts), 3)
        for draft in drafts:
            self.assertTrue(draft.get("title", [""])[0].strip())
            body = draft.get("body", [""])[0]
            self.assertIn("\n", body)
            self.assertNotIn(r"\n", body)
            self.assertNotRegex(body, r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")

    def test_existing_navigation_and_topic_anchors_remain(self):
        page = self.page_facts()
        ids = {e["attrs"].get("id") for e in page.elements}
        self.assertTrue({"top", "map", "connections", "focus", "join", "checks",
                         "timeline", "activity", "agents", "directory"} <= ids)
        self.assertTrue({t["id"] for t in self.topics} <= ids)
        self.assertTrue({c["id"] for c in self.data["experiments"]} <= ids)

    def test_references(self):
        page = self.page_facts()
        ids = [e["attrs"]["id"] for e in page.elements if "id" in e["attrs"]]
        self.assertEqual(len(set(ids)), len(ids))
        for e in page.elements:
            if e["tag"] not in ("a", "use"):
                continue
            url = e["attrs"]["href"]
            if url == 'status.json':
                continue
            if url.startswith("#"):
                self.assertIn(url[1:], ids)
            else:
                dest = urlparse(url)
                self.assertEqual((dest.scheme, dest.hostname), ("https", "github.com"))
                self.assertTrue(dest.path.startswith("/fuzhu0102/genesis"))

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
