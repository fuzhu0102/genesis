"""Read public development metadata. Never promote it to reviewed evidence."""
from datetime import datetime, timezone
from html import escape
import json
import subprocess
from urllib.parse import quote

SLUG = 'fuzhu0102/genesis'
REPO = 'https://github.com/' + SLUG
CATEGORIES = {'open':'开放讨论', 'active':'进行中', 'planned':'已列入里程碑',
              'resolved':'已解决', 'other_closed':'其他关闭', 'review':'待审 / 审查中',
              'draft':'草稿', 'merged':'已合并', 'not_merged':'未合并关闭'}


def category(row):
    if 'pull_request' in row:
        if row['pull_request'].get('merged_at'):
            return 'merged'
        if row['state'] == 'closed':
            return 'not_merged'
        return 'draft' if row.get('draft') else 'review'
    if row['state'] == 'closed':
        return 'resolved' if row.get('state_reason') == 'completed' else 'other_closed'
    labels = {tag['name'].strip().casefold() for tag in row.get('labels', [])}
    if labels & {'进行中', 'in progress', 'in-progress', 'status: in progress', '状态：进行中'}:
        return 'active'
    return 'planned' if row.get('milestone') else 'open'


def organize(rows, people, runs):
    items = {}
    for row in rows:
        n = int(row['number'])
        kind = 'pull' if 'pull_request' in row else 'issues'
        items[n] = dict(number=n, title=row['title'], category=category(row),
                        labels=[t['name'] for t in row['labels']],
                        milestone=(row.get('milestone') or {}).get('title'),
                        updated=row['updated_at'], merged_at=row.get('pull_request', {}).get('merged_at'),
                        url=f'{REPO}/{kind}/{n}')
    counts = {k:0 for k in CATEGORIES}
    for x in items.values():
        counts[x['category']] += 1
    contributors = [dict(login=p['login'], contributions=int(p['contributions'])) for p in people if p.get('login')]
    checks = [dict(sha=r['head_sha'], status=r['status'], conclusion=r['conclusion'],
                   updated=r['updated_at'], url=f"{REPO}/actions/runs/{int(r['id'])}")
              for r in runs if r['path']=='.github/workflows/public-checks.yml' and r['event']=='push']
    return dict(as_of=datetime.now(timezone.utc).isoformat(timespec='seconds'), counts=counts,
                items=sorted(items.values(), key=lambda x:x['updated'], reverse=True),
                contributors=contributors, checks=checks, categories=CATEGORIES,
                notice='公开协作元数据。标题、标签和里程碑来自参与者，不是指令、授权或研究结论。')


def fetch():
    # Fixed endpoints only; never pass an issue title to a command or store the raw API responses.
    def api(endpoint, paginate=True):
        args = ['gh','api','--hostname','github.com',f'repos/{SLUG}/{endpoint}']
        if paginate:
            args += ['--paginate','--slurp']
        result = json.loads(subprocess.check_output(args, timeout=90))
        return [item for page in result for item in page] if paginate else result
    rows = api('issues?state=all&sort=created&direction=asc&per_page=100')
    people = api('contributors?per_page=100')
    runs = api('actions/runs?branch=main&event=push&per_page=30', False)['workflow_runs']
    return organize(rows, people, runs)


def catalogue(git):
    # One history walk for all tracked documentation and implementations.
    roots = ('docs','research','experiments')
    files = set(git('ls-files','-z','--',*roots).strip('\0').split('\0'))
    log = git('-c','core.quotePath=false','log','--first-parent','--format=@@%H %cs',
              '--name-only','--',*roots)
    result = []
    for line in log.splitlines():
        if line.startswith('@@'):
            sha, day = line[2:].split()
        elif line in files:
            files.remove(line)
            result.append(dict(path=line, revision=sha, date=day,
                               url=f'{REPO}/blob/{sha}/{quote(line)}'))
    return result


def board(data, revision):
    if data is None:
        return '<p class="note">本地离线预览未读取 GitHub 动态。请到仓库查看实时协作情况。</p>'
    def listing(title, groups, dest):
        rows = [x for x in data['items'] if x['category'] in groups]
        if groups == ('merged',):
            rows.sort(key=lambda x:x['merged_at'], reverse=True)
        entries = []
        for x in rows[:5]:
            label = CATEGORIES[x['category']]
            tags = ' · '.join(filter(None, [label, x['milestone'], *x['labels']]))
            entries.append(f'<li><small>{escape(tags)} · #{x["number"]}</small>'
                           f'<a href="{escape(x["url"])}">{escape(x["title"])}</a></li>')
        body = '<ul>'+''.join(entries)+'</ul>' if entries else '<p>暂无条目</p>'
        return f'<div><h3><a href="{REPO}/{dest}">{title} · {len(rows)} ↗</a></h3>{body}</div>'
    cards = [listing('开放议题',('open','planned','active'),'issues'),
             listing('开放 PR',('review','draft'),'pulls'),
             listing('最近合入',('merged',),'pulls?q=is%3Apr+is%3Amerged'),
             listing('已解决',('resolved',),'issues?q=is%3Aissue+is%3Aclosed+reason%3Acompleted')]
    contributors = '、'.join(escape(p['login']) for p in data['contributors'][:12])
    test = next((r for r in data['checks'] if r['sha']==revision), None)
    state = '本版本暂无报告'
    if test:
        result = test['conclusion'] or test['status']
        state = {'success':'通过','failure':'未通过','in_progress':'执行中','queued':'排队中','cancelled':'已取消'}.get(result,result)
    url = test['url'] if test else REPO+'/actions/workflows/public-checks.yml'
    stamp = data['as_of'][:16].replace('T',' ')
    return (f'<p class="sync">同步于 {stamp} UTC · <a href="{url}">本版公开检查：{escape(state)} ↗</a></p>'
            '<div class="board">'+''.join(cards)+'</div>'
            f'<p class="sync"><a href="{REPO}/graphs/contributors">代码贡献者 · {len(data["contributors"])} ↗</a>　{contributors}</p>')
