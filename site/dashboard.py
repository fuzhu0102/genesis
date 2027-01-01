"""Render reviewed engineering facts, never import the prototype."""
from html import escape
import re


def render(board, root, base):
    systems = board['systems']
    if board['executed'] is not False or [s['id'] for s in systems] != list('WBCMSJO'):
        raise ValueError('复核运行边界与系统清单')
    names = {}
    cards = []
    for s in systems:
        if s['state'] not in {'待建', '部分', '单测', '静查'}:
            raise ValueError('未知工程状态')
        if not s['evidence'] or not set(s['needs']) <= names.keys():
            raise ValueError('缺少依据或前置系统')
        refs = []
        for path in s['evidence']:
            if not re.fullmatch(r'(?:experiments/frame01|docs|research)/[a-zA-Z0-9_]+\.(?:py|md)', path) or not (root / path).is_file():
                raise ValueError('未知工程依据')
            refs.append(f'<a href="{escape(base+path)}">{path.split("/")[-1]}</a>')
        needs = '、'.join(names[k] for k in s['needs']) or '基础规则'
        names[s['id']] = escape(s['name'])
        cards.append(f'''<article><h3>{names[s['id']]} <small>{escape(s['state'])}</small></h3>
            <p>{escape(s['done'])}</p><p><b>待验</b> {escape(s['gap'])}</p>
            <small>依赖 · {needs}</small><div class="refs">{''.join(refs)}</div></article>''')
    # Hand-drawn example; no image, navigation, scripts, requests or world data.
    sketch = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <style>body{margin:0;color:#20564e;font:14px/1.6 system-ui;text-align:center}
    pre{background:#eaf1e9;border-radius:12px;padding:10px;margin:0 0 6px;
    font:bold 18px/1.1 monospace;letter-spacing:.4em}</style>
    <pre>##...~..#
.....~...
..A*B....
.#...~~..
.....~..C</pre>静态样景 · A 和 B 看得见果子 *，C 看不见。</html>'''
    return f'''<div class="head"><h2>世界骨架</h2><b>{escape(board['milestone'])}</b></div>
      <h3 class="chain">{escape(board['chain'])}</h3>
      <p>{escape(board['now'])}</p><p class="gate">{escape(board['intervention'])}</p>
      <div class="systems"><iframe sandbox title="静态样景：同一片河岸，三种视野" srcdoc="{escape(sketch)}"></iframe>
      {''.join(cards)}</div>
      <div class="refs"><a href="{escape(base)}docs/frame01.md">分工、风险与里程碑</a>
      <a href="{escape(base)}experiments/frame01/wiring.py">接线源码</a>
      <a href="{escape(base)}experiments/frame01/README.md">怎样复核</a></div>'''
