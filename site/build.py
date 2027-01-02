"""Build a self-contained, progressively enhanced project status page."""
import argparse
import base64
from html import escape
import json
from pathlib import Path
import re
import shutil
from string import Template
import subprocess
from urllib.parse import urlencode
import progress
import dashboard

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RECORDS = ROOT / 'docs' / 'progress'
REPO = progress.REPO
STATES = {"checked": "部分验证", "design": "已有设计", "open": "尚待解决"}
SOURCES = {
    "docs/authority.md": "决定权重审：从候选到存档",
    "docs/architecture.md": "现行架构总纲：世界、身体与心智怎样分工",
    "experiments/frame02/README.md": "个人观察、记事与事前预测的独立检查",
    "research/forecast.md": "预期为何改变？线索配对、反证与局限",
    "research/associations.md": "从河岸想到果树：两次经历的出处",
    "experiments/associations/README.md": "给定线索的检索与四份独立反例",
    "research/experience_edges.md": "谁听见了、谁付了代价、撤回赶上了吗？",
    "experiments/frame01/README.md": "Frame 01 旧骨架与独立对照",
    "experiments/frame01/test_agenda.py": "同一身体拦截，不同的选择",
    "experiments/frame01/test_adoption.py": "值得再试，也可以这次不试吗？",
    "experiments/frame01/test_control.py": "本人反对的是哪一步？",
    "experiments/frame01/test_curiosity.py": "同一片水面，各自想查什么？",
    "experiments/frame01/test_challenge.py": "不渴时，怎样给最后的猜想找反例？",
    "docs/concern.md": "查证的依据与个人关切的区别",
    "experiments/frame01/test_planning.py": "邻居摘果，找水的人要从头想吗？",
    "experiments/frame01/test_thread.py": "从手写整帧核对每个人的依据",
    "research/cognition.md": "直觉与思考的分歧：纸面推演",
    "research/habits.md": "走惯的路，为什么还能改道？",
    "research/experience_reappraisal.md": "没再走老路，对它的想象也能变吗？",
    "docs/experience_reappraisal.md": "个人经历在判断前能改变什么？",
    "experiments/experience_reappraisal/README.md": "情景借用和向量联系的独立检查",
    "research/goal_formation.md": "没人布置任务，为什么仍会惦记？",
    "docs/goal_formation.md": "从手段到目的：候选解释和反证条件",
    "experiments/goal_formation/README.md": "未见组合、竞争解释与同景提及的独立对照",
    "research/choice.md": "会用的办法，为什么这次没用？",
    "README.md": "项目首页",
    "docs/final-v1/body.md": "身体与世界",
    "docs/final-v1/loop.md": "认知循环",
    "docs/final-v1/histories.md": "联合推演",
    "docs/final-v1/runtime.md": "学习与运行",
    "docs/final-v1/review.md": "独立复核",
    "docs/final-v1/index.md": "第一版设计",
    "docs/decisions/index.md": "设计约束",
    "docs/continuity/decision-path.md": "桥的反例",
    "docs/continuity/world-cases.md": "多方事实与知情对照",
    "docs/continuity/reconsideration.md": "本人复议与许可对照",
    "experiments/b01/README.md": "P0 参考实现",
    **{f"experiments/b01/p{i}.md": f"P{i} 参考实现" for i in range(1, 5)},
    "experiments/final-v1/index.md": "验收摘要",
    "experiments/window_v2/README.md": "两窗修订与对照",
    "experiments/final-v1/protocol.md": "实验规程",
    "research/final-v1/index.md": "研究依据",
    "research/b02/sleep.md": "乙睡着的那一夜",
    "research/b02/measures.md": "学习与撤回的研究依据",
    "experiments/b02/README.md": "B02 原实验设计稿与开发数据（路线暂停）",
    "experiments/b02/preflight.md": "B02 离线预检",
    "experiments/b02/wave01.md": "B02 首轮：记录相同，结论相反",
    "experiments/b02/checkpoint.md": "B02 接续反例：哪件事还没做完？",
    "experiments/b02/contact.md": "历史记录：偏离主线的物理例",
    "docs/continuity/subject.md": "主体接续：已有依据与待验证的问题",
}
RESULTS = "experiments/final-v1/index.md"


def read(path):
    return path.read_text(encoding="utf-8-sig")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8").strip()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validated(data, topics, readme, results):
    groups, checks = data["groups"], data["experiments"]
    require([g["id"] for g in groups] == list("ABCDEF"), "方向应为 A–F")
    ids = {t["id"] for t in topics}
    require(len(topics) == len(ids), "问题编号重复")
    require({t[0] for t in ids} == set("ABCDEF"), "方向与问题不对应")
    cids = [c["id"] for c in checks]
    require(cids == [f"P{i}" for i in range(len(checks))], "分项编号应连续且不重复")
    for path in SOURCES:
        require((ROOT / path).is_file(), f"来源不存在 {path}")
    for field in ('stage', 'architecture', 'world', 'question', 'experiment', 'scope'):
        require(data['current'].get(field, '').strip(), f'缺少项目现状 {field}')
    require(data['current']['focus'] and set(data['current']['focus']) <= ids, '主线指向未知问题')
    require(data['phase'] in readme and data['current']['batch'] in readme, '主线与首页不同步')
    for step in data['timeline']:
        require(step['source'] in SOURCES and step['title'] and step['text'], '时间线缺少依据')
    for t in topics:
        key = t["id"]
        require(re.fullmatch(r"[A-F][1-9]\d*", key), f"无效编号 {key}")
        require(all(t[f].strip() for f in ("question", "known", "open", "title")), key)
        require(t["state"] in STATES, f"未知状态 {key}")
        require(t["sources"] and set(t["sources"]) <= SOURCES.keys(), f"未知来源 {key}")
        require(set(t["related"]) <= ids - {key}, f"无效关联 {key}")
        require(set(t["checks"]) <= set(cids), f"无效实验 {key}")

    # Keep counts in the public README table. Fail on schema drift or an
    # unreviewed change in status instead of treating missing results as zero.
    rows = re.findall(
        r"^\| (P\d+) · ([^|]+?) \| (\d+)/(\d+) 对 \| \[(\d+) 项\]\(([^)]+)\) \|$",
        readme, re.M)
    require(rows and len(rows) == len(re.findall(r"^\| P\d+ ", readme, re.M)),
            "README 验收表格式变动，请核对")
    require([r[0] for r in rows] == [c["id"] for c in checks if "question" not in c],
            "分项结论已变化，请同步 overview.json 及问题状态")
    for c, (key, question, passed, pairs, dev, path) in zip(checks, rows):
        require(SOURCES.get(path) == f'{key} 参考实现' and int(passed) == int(pairs) > 0, key)
        prefix = "验收 " if key == "P0" else rf"\[{key} 参考实现\].*? "
        require(re.search(prefix + rf"\*\*{passed}/{pairs} 对通过\*\*", results),
                f"{key} 与实验总览不符")
        c.update(question=question, pairs=int(pairs), dev=int(dev), path=path, status='passed')
    require(cids[len(rows):] == ['P5'], '分项结论缺少独立留出')
    seal = checks[-1]
    require(seal.get('status') == 'sealed' and seal.get('held') == 16 and
            'P5 的 16 对留出材料未启封，四类均未决' in results and
            '独立留出的 16 对未启封' in readme, '留出记录有变，请复核')
    total = sum(c['pairs'] for c in checks[:-1])
    require(f'P0 至 P4 共 {total} 对符合预期' in results, '合计与实验总览不符')
    completed = {row[0] for row in rows}
    for t in topics:
        if t["state"] == "checked":
            require(completed.intersection(t["checks"]), f'{t["id"]} 缺少已核对分项')
    return {t["id"]: t for t in topics}


def icon(name):
    return f'<svg aria-hidden="true" class="icon"><use href="#i-{name}"/></svg>'


def link(url, label, extra=""):
    return f'<a href="{escape(url)}">{escape(label)}{extra}</a>'


def source(path):
    return link(f"{REPO}/blob/main/{path}", SOURCES[path], icon("out"))


def topic(t, index, checks):
    key, state = t["id"], t["state"]
    refs = "".join(source(p) for p in t["sources"])
    related = "".join(link("#" + k, k + " " + index[k]["title"]) for k in t["related"])
    related += "".join(link("#" + k, k + " " + checks[k]) for k in t["checks"])
    issue = urlencode({"title": f'[{key}] {t["question"]}',
                       "body": f'相关资料：{REPO}/blob/main/{t["sources"][0]}\n\n'
                               '我想到的虚构情境或反例：\n\n另一种解释或建议：\n\n'
                               '请只填写公开资料，不要粘贴个人经历、密钥或运行记录。'})
    anchor = f'<span class="group-start" id="area-{key[0]}"></span>' if key[1:] == "1" else ""
    return f"""{anchor}
    <details id="{key}" data-group="{key[0]}" data-state="{state}">
      <summary><em>{key}</em><b>{escape(t['title'])}</b>
        <span class="question">{escape(t['question'])}</span>
        <span class="tag {state}">{STATES[state]}</span>{icon('plus')}</summary>
      <div class="answer">
        <p class="mobile-q">{escape(t['question'])}</p>
        <p><b>目前知道</b>{escape(t['known'])}</p>
        <p><b>还想弄清</b>{escape(t['open'])}</p>
        <div class="refs"><b>关联问题</b>{related}</div>
        <div class="refs"><b>查阅依据</b>{refs}</div>
        <div class="refs">{link(REPO+'/issues/new?'+issue, '提出反例或建议', icon('out'))}
        <a href="#{key}" class="anchor">定位此问题 {icon('link')}</a></div>
      </div>
    </details>"""


def group(g, n):
    key = g["id"]
    return f"""
    <a class="group" href="#area-{key}" data-area="{key}">
      <h3><em>{key}</em>{escape(g['name'])}</h3>
      <svg aria-hidden="true"><use href="#dir-{key}"/></svg>
      <span>{escape(g['status'])} · {n} 题 {icon('arrow')}</span>
    </a>"""


def introduction(g):
    return f"""<div class="overview" data-area="{g['id']}" hidden>
      <h3>{escape(g['question'])}</h3>
      <p>{escape(g['known'])}{escape(g['open'])}</p>
    </div>"""


def proposal(title, prompts):
    # Only public, static prompts go in the URL. Visitors write on GitHub.
    return escape(REPO + '/issues/new?' + urlencode({
        "title": title,
        "body": prompts + "\n\n<!-- 请仅使用虚构情境和公开资料。 -->",
    }))


def check(c, topics):
    key = c["id"]
    count = f'{c["pairs"]:,} / {c["pairs"]:,} 对通过' if "pairs" in c else f'{c["held"]} 对未启封'
    result = f'另有 {c["dev"]} 项公开开发检查。' if "pairs" in c else ""
    refs = "".join(link("#" + t["id"], t["title"]) for t in topics if key in t["checks"])
    return f"""
    <details id="{key}">
      <summary><em>{key}</em><b>{escape(c['name'])}</b>
        <span class="question">{escape(c['question'])}</span>
        <span class="score">{count}</span>{icon('plus')}</summary>
      <div class="answer">
        <p class="mobile-q">{escape(c['question'])}</p>
        <p>{escape(c['story'])}</p><p>{escape(c['limit'])}{result}</p>
        <div class="refs">{source(c.get('path', RESULTS))}{refs}</div>
      </div>
    </details>"""


def history():
    records = git("log", "-5", "--format=%H%x09%cs%x09%s", "--",
                  "README.md", "experiments", "docs", "research", "site").splitlines()
    entries = []
    for record in records:
        sha, day, subject = record.split("\t", 2)
        subject = re.sub(r"^[a-z]+(?:\([^)]+\))?:\s*", "", subject)
        entries.append(f'<li><time>{day}</time>{link(REPO+"/commit/"+sha, subject)}'
                       f'<code>{sha[:7]}</code></li>')
    sha, day = git('log', '-1', '--format=%H %cs').split()
    return sha, day, "".join(entries)


def publish(standalone=False, activity=None):
    data = json.loads(read(RECORDS / "overview.json"))
    topics = json.loads(read(RECORDS / "topics.json"))
    index = validated(data, topics, read(ROOT / "README.md"), read(ROOT / RESULTS))
    groups, checks = data["groups"], data["experiments"]
    counts = {g["id"]: sum(k.startswith(g["id"]) for k in index) for g in groups}
    revision, date, changes = history()
    done = sum("pairs" in c for c in checks)
    names = {c["id"]: c["name"] for c in checks}
    river = "river.webp"
    if standalone:
        river = "data:image/webp;base64," + base64.b64encode((HERE / river).read_bytes()).decode()
    logo = read(HERE / "mark.svg")
    current = data['current']
    documents = progress.catalogue(git)
    frame = json.loads(read(RECORDS / 'frame.json'))
    feed = dict(schema_version=1, repository=REPO, revision=revision, revision_date=date,
                source_root=f'{REPO}/blob/{revision}/', license='AGPL-3.0-only',
                guidelines=[f'{REPO}/blob/main/{p}' for p in
                            ('AGENTS.md', 'CONTRIBUTING.md', 'docs/architecture.md', 'docs/pitfalls.md',
                             'docs/README.md', 'docs/decisions/index.md')],
                rules='只用公开匿名合成材料。闭环未运行；各部件独立取材，禁止串联或回灌。讨论和合并不授予实验、部署或身份接入许可。',
                baseline=dict(batch='B01', status='closed', pairs=sum(c.get('pairs',0) for c in checks),
                              held=checks[-1]['held'], public_examples=sum(c.get('dev',0) for c in checks)),
                evidence_states=STATES, topics=topics, documents=documents, activity=activity, frame=frame, **data)
    timeline = ''.join(f'<li><time>{escape(s["date"])}</time><h3>{escape(s["title"])}</h3>'
                       f'<p>{escape(s["text"])}</p>{source(s["source"])}</li>' for s in data['timeline'])
    recent = []
    for folder, label in [('research','研究'), ('docs','设计'), ('experiments','实验')]:
        entries = [r for r in documents if r['path'].startswith(folder+'/')]
        links = ''.join(f'<li>{link(r["url"], r["path"])}</li>' for r in entries[:4])
        recent.append(f'<div><h3>{link(REPO+"/tree/main/"+folder, label+" ↗")}</h3><ul>{links}</ul></div>')
    html = Template(read(HERE / "page.html")).substitute(
        frame=dashboard.render(frame, ROOT, feed['source_root']),
        board=progress.board(activity, revision), recent=''.join(recent), timeline=timeline,
        **{k: escape(current[k]) for k in ('stage', 'architecture', 'world', 'batch',
                                          'question', 'experiment', 'scope')},
        focus=''.join(link('#'+k, k+' '+index[k]['title']) for k in current['focus']),
        status_url='https://fuzhu0102.github.io/genesis/status.json' if standalone else 'status.json',
        repo=REPO, logo=logo, icons=read(HERE / "icons.svg"), river=river,
        favicon="data:image/svg+xml;base64," + base64.b64encode(logo.encode()).decode(),
        css=read(HERE / "style.css"), script=read(HERE / "page.js"),
        directions=read(HERE / "directions.svg"), story=read(HERE / "story.svg"),
        arrow=icon("arrow"), out=icon("out"), giticon=icon("git"), down=icon("down"),
        draft=icon("draft"), study=icon("study"), ask=icon("ask"),
        search=icon("search"), chat=icon("chat"),
        phase=escape(data["phase"]),
        missing=proposal('[E1] 桥边还漏了谁？',
                         '河上有座桥 · E1 覆盖每个实体\n\n我想到的虚构角色是……\n\n桥变低后，改变了这件事……'),
        literature=proposal('[E3] 怎样辨认原来的决定者？',
                            '公开资料链接与段落：\n\n它能区分哪两种解释？\n\n还不能说明什么？'),
        testing=proposal('[D1] 乙没送来木料，哪些解释仍然成立？',
                         '参考 docs/README.md · D1。只写匿名纸面反例，不运行实验。\n\n甲、乙分别在什么时候知道什么？\n\n哪两种经过会留下同一结果？\n\n还缺哪份证据才能区分？\n\n相关议题、基线与拟改文件（如有）：'),
        count=len(topics), done=done,
        pairs=f'{sum(c.get("pairs", 0) for c in checks):,}', dev=sum(c.get("dev", 0) for c in checks),
        groups="".join(group(g, counts[g["id"]]) for g in groups),
        introductions="".join(introduction(g) for g in groups),
        options="".join(f'<option value="{g["id"]}">{escape(g["name"])}</option>' for g in groups),
        states="".join(f'<option value="{k}">{v}</option>' for k, v in STATES.items()),
        topics="".join(topic(t, index, names) for t in topics),
        checks="".join(check(c, topics) for c in checks),
        revision=revision, date=date, short=revision[:7], history=changes,
        results=f"{REPO}/blob/main/{RESULTS}", **{
            k: f"{REPO}/blob/main/{v}" for k, v in {
                "review": "docs/final-v1/review.md", "protocol": "experiments/final-v1/protocol.md",
                "research": "research/final-v1/index.md", "bridge": "docs/continuity/decision-path.md",
                "design": "docs/final-v1/index.md"}.items()})
    return html, feed


def render(standalone=False, activity=None):
    return publish(standalone, activity)[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=HERE / "_build")
    parser.add_argument("--standalone", action="store_true", help="Embed the illustration")
    parser.add_argument('--live', action='store_true', help='Read public GitHub metadata via gh')
    args = parser.parse_args()
    content, feed = publish(args.standalone, progress.fetch() if args.live else None)
    args.output.mkdir(parents=True, exist_ok=True)
    if not args.standalone:
        shutil.copyfile(HERE / "river.webp", args.output / "river.webp")
        (args.output / 'status.json').write_text(json.dumps(feed, ensure_ascii=False, indent=2)+'\n',
                                                 encoding='utf-8', newline='\n')
    (args.output / "index.html").write_text(content, encoding="utf-8", newline="\n")
    print(f"Built {args.output / 'index.html'} ({len(content.encode())} bytes)")
