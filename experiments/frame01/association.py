"""Semantic cue ordering, not reward. Model input is a closed, impersonal vocabulary."""
import math
import http.client
import json
import time

MODEL = 'bge-reranker-base'
CUES = {'water': '现在口渴，以前怎样解渴？', 'food': '肚子饿时怎样获得食物？',
        'rest': '累了，怎样恢复体力？', 'explore': '去没到过的地方看看。',
        'social': '想和附近的人打交道。', 'shelter': '面临危险时怎么躲开？'}
ACTIONS = {'move': '走到另一个地方。', 'drink': '在河边喝水。', 'wait': '留在原地等一等。',
           'rest': '停下来休息。', 'eat': '吃掉随身带的果子。', 'pick': '摘取长在地上的果实。',
           'cut': '从树上获取木料。', 'build': '在水面上铺一段路。', 'offer': '告诉邻居愿意分享。',
           'give': '把东西递给另一个人。', 'take': '接过别人递来的东西。'}


def _local(method, route, data=None):
    # Never send personal episodes. Direct loopback only; no proxy, redirects or retries.
    c = http.client.HTTPConnection('127.0.0.1', 8113, timeout=10)
    try:
        c.request(method, route, None if data is None else json.dumps(data).encode(),
                  {'Content-Type': 'application/json'})
        r = c.getresponse()
        if r.status != 200:
            raise RuntimeError(f'local ranker: HTTP {r.status}')
        return json.loads(r.read(65536))
    finally:
        c.close()


def measure():
    """Opt-in, one vocabulary pass. This is not a service startup or a world step."""
    props = _local('GET', '/props')
    if props['model_alias'] != MODEL or props['is_sleeping']:
        raise RuntimeError('expected resident ranker')
    ranks = {}
    tokens = 0
    for goal, cue in CUES.items():
        # Bound the payload per single shared slot and yield between requests.
        row = []
        for start in range(0, len(ACTIONS), 4):
            docs = list(ACTIONS.values())[start:start+4]
            data = _local('POST', '/v1/rerank', dict(model=MODEL, query=cue, documents=docs,
                                                       top_n=len(docs)))
            row.extend(scores(data['results'], len(docs)))
            tokens += data['usage']['total_tokens']
            time.sleep(0.2)
        ranks[goal] = [verb for _, verb in sorted(zip(row, ACTIONS), key=lambda x: (-x[0], x[1]))]
    return dict(model=MODEL, build=props['build_info'], tokens=tokens, ranks=ranks)


# Frozen order measured with bge-reranker-base, llama.cpp b12322-4fffab623.
# Do not recompute when resuming: an inference host is not a world clock.
RANKS = {
    'water': 'drink eat rest build offer give cut pick wait move take'.split(),
    'food': 'eat give cut take pick drink offer move wait build rest'.split(),
    'rest': 'rest eat wait move offer give build drink take cut pick'.split(),
    'explore': 'wait move take rest pick build offer give drink cut eat'.split(),
    'social': 'offer give take move wait drink eat pick cut rest build'.split(),
    'shelter': 'rest wait give move eat build offer take cut pick drink'.split(),
}


def retrieve(goal, records, probe=None):
    """Preserve a failure and a contextual alternative alongside the semantic cue."""
    if (goal == 'probe') != (probe is not None):
        raise ValueError('unbound recall question')
    if probe:
        x, y = probe.action.target
        return tuple(dict.fromkeys(r for r in reversed(records)
                                   if r.startswith(probe.action.verb + ':') and r.endswith(f'@{x},{y}')))
    rank = RANKS[goal]
    if not records:
        return ()
    newest = tuple(dict.fromkeys(reversed(records)))
    thematic = min(newest, key=lambda r: rank.index(r.partition(':')[0]))
    failed = next((r for r in newest if ':blocked@' in r), None)
    return tuple(dict.fromkeys(r for r in (thematic, failed, *newest) if r))[:3]


def scores(rows, count):
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError('incomplete ranking')
    by_index = {}
    for row in rows:
        k, n = row.get('index'), row.get('relevance_score')
        if (type(k) is not int or k not in range(count) or k in by_index or
                type(n) not in (int, float) or not math.isfinite(n)):
            raise ValueError('unusable ranking')
        by_index[k] = n
    return tuple(by_index[i] for i in range(count))
