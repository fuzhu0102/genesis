"""Render reviewed engineering facts, never import the prototype."""
from html import escape
import re
from urllib.parse import urlencode


def river_sketch():
    """A fixed illustrative diagram with CSS masks, independent of the prototype."""
    rows = ('##...~..#', '.....~...', '..A*B....', '.#...~~..', '.....~..C')
    people = {ch: (x, y) for y, row in enumerate(rows) for x, ch in enumerate(row) if ch in 'ABC'}
    tiles = {'.': ('grass', ''), '#': ('stone', '▪'), '~': ('water', '≈'), '*': ('fruit', '●')}
    cells = []
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            visible = ''.join(k for k, (a, b) in people.items() if abs(x-a) + abs(y-b) <= 2)
            kind, symbol = tiles.get(ch, ('person', ch))
            cells.append(f'<i data-cell="{x},{y}" data-view="{visible}"><b class="{kind}">{symbol}</b></i>')
    return '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>河岸视野对照</title>
    <style>
    body{margin:0;color:#174f46;font:14px/1.5 system-ui;text-align:center}
    input{position:absolute;opacity:0;width:1px;height:1px}
    label{cursor:pointer;display:inline-block;min-width:20%;line-height:38px;border-radius:10px;font-weight:bold}
    input:focus-visible+label{outline:2px solid #ba5000;outline-offset:-3px}
    input:checked+label{color:white;background:#14594a}
    div{margin:10px auto 6px;display:grid;width:min(100%,270px);grid-template-columns:repeat(9,1fr);gap:2px}
    i{background:#e1e3e1;border-radius:4px;aspect-ratio:1;overflow:hidden}
    b{display:grid;place-items:center;height:100%;font:bold 15px system-ui;color:#264d39;background:#d9ecd1}
    .stone{background:#86968d;color:white}.water{background:#9bd7e2;color:#185975}
    .person{color:white;background:#14594a}.fruit{color:#ab370a;background:#ffdfa7}
    #A:checked~div i:not([data-view*=A]) b,#B:checked~div i:not([data-view*=B]) b,
    #C:checked~div i:not([data-view*=C]) b{visibility:hidden}
    </style><body>
    <input id="all" type="radio" name="view" checked><label for="all">全图</label>
    <input id="A" type="radio" name="view"><label for="A">A</label>
    <input id="B" type="radio" name="view"><label for="B">B</label>
    <input id="C" type="radio" name="view"><label for="C">C</label>
    <div>''' + ''.join(cells) + '''</div>静态样景 · ● 果子　≈ 水<br>灰色表示视野之外</body></html>'''


def forecast_example(example, root, base):
    """Typeset a fixed published comparison. Do not run the estimator."""
    sources = ('experiments/frame02/README.md', 'research/forecast.md')
    if any(not (root / source).is_file() for source in sources):
        raise ValueError('缺少个人预测对照依据')
    lines = []
    for row in example['rows']:
        parts = row['parts']
        if len(parts) != 3 or any(type(n) is not int or n < 0 for n in parts) or not sum(parts):
            raise ValueError('检查后果份额')
        bars = ''.join(f'<i style="flex:{n}"></i>' for n in parts)
        text = ''.join(f'<span>{escape(label)} {n}/{sum(parts)}</span>'
                       for label, n in zip(example['labels'], parts, strict=True))
        lines.append(f'<li><b>{escape(row["condition"])}</b><div aria-hidden="true">{bars}</div>{text}</li>')
    return f'''<section class="forecast" aria-label="个人预测对照">
      <h3>{escape(example['question'])}</h3><p>{escape(example['setup'])}</p>
      <ul>{''.join(lines)}</ul><p>{escape(example['limit'])}</p>
      <div class="refs"><a href="{escape(base + sources[0])}">独立检查方法</a>
      <a href="{escape(base + sources[1])}">份额怎么算？还有哪些解释？</a></div></section>'''


def render(board, root, base):
    systems = board['systems']
    if board['executed'] is not False or [s['id'] for s in systems] != list('WBCMSJO'):
        raise ValueError('复核运行边界与系统清单')
    if [item['area'] for item in board['work']] != ['产品', '研发', '研究', '管理', '可视化']:
        raise ValueError('检查五项工作与风险')
    work = ''.join(f'<li><b>{escape(item["area"])}</b> {escape(item["decision"])}'
                   f'<span>{escape(item["risk"])}</span></li>' for item in board['work'])
    repo, revision = base.rstrip('/').rsplit('/blob/', 1)
    names = {}
    cards = []
    personal = {'B': 'perception', 'C': 'forecast', 'M': 'personal'}
    for s in systems:
        if s['state'] not in {'待建', '部分', '单测', '静查'}:
            raise ValueError('未知工程状态')
        if not s['evidence'] or not set(s['needs']) <= names.keys():
            raise ValueError('缺少依据或前置系统')
        refs = []
        module = personal.get(s['id'])
        local = {f'experiments/frame02/{prefix}{module}.py' for prefix in ('', 'test_')} if module else set()
        for path in s['evidence']:
            if (not (path in local or re.fullmatch(r'(?:experiments/frame01|docs|research)/[a-zA-Z0-9_]+\.(?:py|md)', path))
                    or not (root / path).is_file()):
                raise ValueError('未知工程依据')
            refs.append(f'<a href="{escape(base+path)}">{path.split("/")[-1]}</a>')
        needs = '、'.join(names[k] for k in s['needs']) or '基础规则'
        names[s['id']] = escape(s['name'])
        draft = urlencode(dict(title=f'B02 · {s["name"]}：',
                               body=f'版本：{revision}\n已有：{s["done"]}\n待验：{s["gap"]}\n\n'
                                    '我认为哪里不对：\n一个可复核的匿名例子：\n'))
        refs.append(f'<a href="{escape(repo)}/issues/new?{escape(draft)}" data-feedback="frame" '
                    f'aria-label="反馈：{names[s["id"]]}">反馈这项 ↗</a>')
        cards.append(f'''<article id="frame-{s['id']}"><h3>{names[s['id']]} <small>{escape(s['state'])}</small></h3>
            <p>{escape(s['done'])}</p><p><b>待验</b> {escape(s['gap'])}</p>
            <small>依赖 · {needs}</small><div class="refs">{''.join(refs)}</div></article>''')
    labels = ['尚未研究', '已有方案', '测试替身', '真实实现', '独立验证', '静态接线', '实际联试']
    areas = ['思考脑', '潜意识脑', '运动脑', '记忆与成长', '认知协同', '主体接续']
    if board['status_legend'] != labels or [c['name'] for c in board['cognition']] != areas:
        raise ValueError('检查认知能力及证据分类')
    cognitive_cards = []
    for item in board['cognition']:
        if (item['state'] not in labels[:-1] or not item['evidence']
                or any(not isinstance(item.get(k), str) or not item[k].strip() for k in ('known', 'gap'))):
            raise ValueError('检查认知状态及依据')
        refs = []
        for path in item['evidence']:
            if not (re.fullmatch(r'experiments/frame01/[a-zA-Z0-9_]+\.py', path)
                    or path == 'docs/decisions/index.md') or not (root / path).is_file():
                raise ValueError('未知认知依据')
            refs.append(f'<a href="{escape(base+path)}">{escape(path.split("/")[-1])}</a>')
        label = item['state']
        if label == '独立验证':
            scope = item.get('verified_scope')
            if not isinstance(scope, str) or not scope.strip():
                raise ValueError('独立验证须标明具体部件或操作')
            label = f'仅{scope}获独立验证'
        cognitive_cards.append(f'<article><h4>{escape(item["name"])} · {escape(label)}</h4>'
                               f'<p>{escape(item["known"])}</p><p><b>待解决</b> {escape(item["gap"])}</p>'
                               f'<div class="refs">{"".join(refs)}</div></article>')
    cognition = (f'<section aria-label="认知能力进度"><h3>思考没结束，身体还能行动吗？</h3>'
                 f'<p>{escape(board["status_explanation"])}</p><p>证据分类：{escape("、".join(labels))}</p>'
                 f'<p><b>未决思考与暂停接续：</b>{escape(board["thinking"])}</p>'
                 f'<p><b>冲突与决定权：</b>{escape(board["conflicts"])}</p>'
                 f'<div class="systems">{"".join(cognitive_cards)}</div></section>')
    def comparisons(rows, causes):
        if [row['cause'] for row in rows] != causes:
            raise ValueError('检查动作来源')
        items = []
        for row in rows:
            src = row['source']
            if (not re.fullmatch(r'experiments/frame01/test_[a-z_]+\.py', src) or not (root / src).is_file()
                    or not all(row[k].strip() for k in ('signal', 'counterexample'))):
                raise ValueError('动作对照缺少反例或依据')
            items.append(f'<li><a href="{escape(base+src)}">{escape(row["cause"])}</a> · {escape(row["signal"])}'
                         f'<span>{escape(row["counterexample"])}</span></li>')
        return ''.join(items)
    still = comparisons(board['still'], ['暂无指令', '本人暂缓', '明确反对', '身体拦截', '条件停步'])
    movement = comparisons(board['movement'], ['原路线', '练习唤起', '主动改向', '条件停步'])
    if not (root / 'research/habits.md').is_file():
        raise ValueError('缺少习惯研究依据')
    if not (root / 'research/choice.md').is_file():
        raise ValueError('缺少采纳与个人关切研究依据')
    sketch = river_sketch()
    return f'''<div class="head"><h2>世界骨架</h2><b>{escape(board['milestone'])}</b></div>
      <h3 class="chain">{escape(board['chain'])}</h3>
      <p>{escape(board['now'])}</p><p class="gate">{escape(board['intervention'])}</p>
      <p class="refs"><a href="{escape(base)}docs/authority.md">谁在替个体决定？看逐项复核和替代路线</a></p>
      {forecast_example(board['forecast_example'], root, base)}
      {cognition}
      <details class="tradeoffs"><summary>旧控制器对照 · 同样往前走，哪一步是刚决定的？</summary>
      <ul>{movement}</ul><p><a href="{escape(base+'research/habits.md')}">习惯与主动控制的研究分歧</a> ·
      <a href="{escape(base+'research/cognition.md')}">从空历史推演，未联试</a></p></details>
      <details class="tradeoffs"><summary>旧控制器对照 · 同样没动，怎么区分原因？</summary><ul>{still}</ul>
      <p><a href="{escape(base+'research/choice.md')}">研究依据：会用的办法，为什么这次没用？</a></p></details>
      <div class="river-case"><iframe sandbox title="静态样景：同一片河岸，三种视野" srcdoc="{escape(sketch)}"></iframe>
      <div><h3>一颗果子，三个视角</h3><p>点 A、B、C 切换视野。白天能看两格。A 很饿，B 很累，两人都能看见果子，但看不见对方的饥饿或疲劳。C 在河对岸，看不见他们，也有自己的时间。</p>
      <p><b>手写对照</b> · 假如两人都伸手，只有一人能拿到。另一人可以记得落空。若只是说愿意送，果子依旧在原来的背包里。</p></div></div>
      <details class="tradeoffs"><summary>这版做了哪些取舍？看五项工作与风险</summary><ul>{work}</ul></details>
      <div class="systems">
      {''.join(cards)}</div>
      <div class="refs"><a href="{escape(base)}docs/cognition.md">旧协作方案与局限</a>
      <a href="{escape(base)}docs/frame01.md">旧接口基线</a>
      <a href="{escape(base)}experiments/frame01/wiring.py">已退役的入口</a>
      <a href="{escape(base)}experiments/frame01/README.md">怎样复核旧例</a></div>'''
