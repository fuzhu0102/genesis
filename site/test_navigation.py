"""Read tracked public documentation only. Never import experiment code."""
import json
import posixpath
import re
import unittest
from urllib.parse import unquote, urlsplit

import build


MAP = 'docs/README.md'
SITE = 'https://fuzhu0102.github.io/genesis/'
BLOB = build.REPO + '/blob/main/'


def anchors(text):
    """The repository uses plain ATX headings and explicit <a id> anchors."""
    ids = set(re.findall(r'<a id="([^"]+)"', text))
    for title in re.findall(r'^#{1,6} +(.+)$', text, re.M):
        stem = re.sub(r'[^\w -]', '', title.strip().lower()).replace(' ', '-')
        key, index = stem, 0
        while key in ids:
            index += 1
            key = f'{stem}-{index}'
        ids.add(key)
    return ids


def references(path, text):
    # Inline links outside fenced code; repository links in the GitHub forms
    # use absolute URLs so they also work when copied into an issue or PR.
    text = re.sub(r'^```.*?^``` *$', '', text, flags=re.M | re.S)
    for ref in re.findall(r'\]\(([^)\s]+)\)', text):
        url = urlsplit(ref)
        if ref.startswith(BLOB):
            dest = unquote(url.path[len(urlsplit(BLOB).path):])
        elif url.scheme or url.netloc:
            continue
        elif url.path:
            dest = posixpath.normpath(posixpath.join(posixpath.dirname(path), unquote(url.path)))
        else:
            dest = path
        yield dest, unquote(url.fragment)


class Navigation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = set(build.git('ls-files', '-z', '--', '*.md', 'docs', 'experiments',
                                  'research', 'site', '.github', 'LICENSE', ':!archive/**').strip('\0').split('\0'))
        cls.docs = {}
        for path in sorted(cls.files):
            if path.endswith('.md'):
                src = build.ROOT / path
                if src.is_symlink() or not src.resolve().is_relative_to(build.ROOT):
                    raise ValueError(path)
                cls.docs[path] = build.read(src)
        cls.links = {p: list(references(p, t)) for p, t in cls.docs.items()}

    def test_paths_fragments_and_reachability(self):
        ids = {p: anchors(t) for p, t in self.docs.items()}
        reached = set()
        queue = ['README.md']
        while queue:
            path = queue.pop()
            if path not in reached:
                reached.add(path)
                queue.extend(dest for dest, _ in self.links.get(path, ()))
        self.assertFalse(self.docs.keys() - reached, sorted(self.docs.keys() - reached))
        for path, refs in self.links.items():
            for dest, fragment in refs:
                with self.subTest(source=path, target=dest, anchor=fragment):
                    self.assertIn(dest, self.files)
                    if fragment:
                        self.assertIn(fragment, ids.get(dest, set()))

    def test_no_dead_end_from_a_shared_document(self):
        # A link from the front page is not enough: readers often land on a
        # specific research note or historical example from search results.
        reached = {MAP}
        while True:
            back = {p for p, refs in self.links.items() if any(d in reached for d, _ in refs)}
            if back <= reached:
                break
            reached.update(back)
        self.assertFalse(self.docs.keys() - reached, sorted(self.docs.keys() - reached))

    def test_entries_share_one_work_map(self):
        for path in ('README.md', 'AGENTS.md', 'CONTRIBUTING.md', 'research/README.md',
                     'experiments/README.md', 'docs/architecture.md', 'site/README.md',
                     '.github/ISSUE_TEMPLATE/proposal.md', '.github/pull_request_template.md'):
            with self.subTest(path=path):
                self.assertIn((MAP, ''), self.links.get(path, []))

    def test_focus_has_a_route_to_named_systems(self):
        board = json.loads(build.read(build.RECORDS / 'frame.json'))
        systems = {item['id'] for item in board['systems']}
        current = json.loads(build.read(build.RECORDS / 'overview.json'))['current']
        topics = {q['id']: q for q in json.loads(build.read(build.RECORDS / 'topics.json'))}
        # Pin the reviewed handoffs, not just membership in the system list.
        routes = {
            'C3': ('CM', 'docs/authority.md'),
            'C4': ('CMB', 'research/habits.md'),
            'D1': ('SBCW', 'docs/continuity/decision-path.md'),
        }
        for key in current['focus']:
            with self.subTest(focus=key):
                lines = [line for line in self.docs[MAP].splitlines() if f']({SITE}#{key})' in line]
                self.assertEqual(len(lines), 1)
                codes = re.findall(r'系统 ([A-Z](?:、[A-Z])*)）', lines[0])
                self.assertEqual(len(codes), 1)
                self.assertIn(key, routes, '为新的焦点问题核对系统和依据')
                expected, source = routes[key]
                self.assertLessEqual(set(expected), systems)
                self.assertCountEqual(codes[0].split('、'), expected)
                self.assertIn(f"[{key} {topics[key]['title']}]({SITE}#{key})", lines[0])
                self.assertIn(source, topics[key]['sources'])
                self.assertIn((source, ''), list(references(MAP, lines[0])))

    def test_each_system_points_to_its_own_evidence(self):
        board = json.loads(build.read(build.RECORDS / 'frame.json'))
        text = self.docs.get(MAP, '')
        for system in board['systems']:
            with self.subTest(system=system['id']):
                url = SITE + '#frame-' + system['id']
                rows = [line for line in text.splitlines() if f']({url})' in line]
                self.assertEqual(len(rows), 1)
                self.assertIn(system['name'], rows[0])
                refs = {dest for dest, _ in references(MAP, rows[0])}
                self.assertTrue(refs.intersection(system['evidence']), system['evidence'])
