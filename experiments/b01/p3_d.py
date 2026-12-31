"""独立的拍首问题；仅比对当拍已交付的条件。"""
from fractions import Fraction
import p3_schema as s


BASE = 'op version at '


def _idle(q, k):
    menu = s.num(q.get('menu'), 15)
    a = s.draw(q.get('a'))
    ways = [i + 1 for i in range(4) if menu & (1 << i)]
    out = dict(bits=1, action=0, ref=None, sizes=[], pick=None, menu=menu)
    if ways and 2 * a >= 1:
        s.keys(q, BASE + 'menu a j')
        index = int(len(ways) * s.draw(q['j']))
        out.update(bits=3, reason='free', action=ways[index])
        return out
    keys = s.array(q.get('keys'), 0, s.SITES)
    if not keys:
        s.keys(q, BASE + 'menu a keys')
        out.update(reason='empty')
        return out
    s.keys(q, BASE + 'menu a keys g u')
    groups, seen, roots, times = [], set(), set(), set()
    for item in keys:
        place, rows = s.array(item, 2)
        s.require(s.site(place) not in seen)
        seen.add(place)
        group = []
        for row in s.array(rows, 1, k):
            t, key, action, shape = s.array(row, 4)
            ref = s.ref([t, key, place, action, shape], k)
            s.require(t not in times and key not in roots and (not group or group[-1][0] < t))
            times.add(t)
            roots.add(key)
            group.append(ref)
        s.require(not groups or groups[-1][0][0] < group[0][0])
        groups.append(group)
    i = int(s.draw(q['g']) * len(groups))
    j = int(s.draw(q['u']) * len(groups[i]))
    out.update(bits=13, reason='recall', ref=groups[i][j], sizes=[len(g) for g in groups], pick=[i, j])
    return out


def _hold(q, f):
    s.keys(q, BASE + 'state action')
    state, action = q['state'], s.num(q['action'], 4)
    s.enum(state, ('intent', 'cooldown', 'released', 'rest', 'empty', 'unsupported', 'declined', 'unknown'))
    if state == 'intent':
        s.require(f == 0 and action != 0)
    elif state == 'cooldown':
        s.require(f == 1 and action in (1, 2))
    else:
        s.require(action == 0 and f != 0)
        if state in ('declined', 'unknown'):
            s.require(f == 3)
        if state == 'unsupported':
            s.require(f >= 2)
    return dict(reason=state, bits=0, action=action if state == 'intent' else 0)


def _pair(q, k):
    refs = s.array(q['refs'], 2)
    left, right = [s.ref(r, k) for r in refs]
    s.require(left[0] != right[0] and left[1] != right[1])
    mode, choice, which, times, contact, complete = s.array(q['slot'], 6)
    s.enum(mode, ('none', 'choice', 'gaze'))
    s.flag(choice)
    s.num(which, 1)
    for ticks in s.array(times, 2):
        s.num(ticks, 3, 1)
    s.require(sorted(times) == [1, 3])
    s.flag(contact)
    s.flag(complete)
    return refs


def _slot(q, k):
    s.keys(q, BASE + 'refs slot spent')
    refs = _pair(q, k)
    mode, choice, which, times, contact, complete = q['slot']
    spent = s.flag(q['spent'])
    favored = None
    if not spent:
        if mode == 'choice' and choice:
            favored = which
        if mode == 'gaze':
            favored = times.index(3)
    p = [[1, 2], [1, 2]] if favored is None else [[3 if i == favored else 1, 4] for i in range(2)]
    return dict(bits=0, reason='spent' if spent else 'uniform' if favored is None else mode,
                refs=refs, p=p, favored=favored, consumed=favored is not None,
                contact=contact, complete=complete, observed=contact and complete)


def _read(q, k):
    fixed = q['op'] == 'fixed'
    fields = 'refs slot index m' if fixed else 'ref m'
    if q['op'] != 'direction':
        fields += ' h offsets v'
    s.keys(q, BASE + fields)
    ref = _pair(q, k)[s.num(q['index'], 1)] if fixed else s.ref(q['ref'], k)
    m = s.counts(q['m'], k)
    s.require(m[ref[4]] > 0)
    out = s.evidence(m, ref[4])
    reason = 'one_row' if not out['both'] else 'direction' if out['direction'] else 'opposed'
    out.update(reason=reason, bits=0, ref=ref)
    if q['op'] == 'direction':
        return out
    lo, hi = s.interval(q['h'])
    w, local, last, trend = s.array(q['offsets'], 4)
    w, local, trend = (s.fraction(x, -1) for x in (w, local, trend))
    if last is not None:
        last = s.fraction(last, -1)
    else:
        s.require(w == local == trend == 0)
    used = s.offset(q['version'], w, local, last, trend)
    out.update(h=q['h'], gate=None, used=s.ratio(used), frozen=None, adopt=False)
    if not out['direction']:
        s.require(q['v'] is None)
        return out
    if q['version'] == 'no_h':
        lo = hi = 0
    rho = s.fraction(out['rho'])
    lower, upper = rho * (1 - hi), rho * (1 - lo)
    v = s.draw(q['v'])
    out.update(bits=16, gate=[s.ratio(lower), s.ratio(upper)])
    if v < lower:
        out.update(adopt=True, frozen=s.ratio(used), reason='adopt')
    elif v < upper:
        out.update(adopt=None, reason='exposure')
    else:
        out.update(reason='threshold')
    return out


def _accounts(history, k, site, ref):
    accounts = [[0, 0, 0, 0, 0, 0, []] for _ in range(5)]
    seen, previous = set(), -1
    for item in s.array(history, 0, k):
        t, root, here, action, ack, pair, complete = s.array(item, 7)
        s.require(s.num(t, k - 1) > previous and s.root(root) not in seen)
        previous = t
        seen.add(root)
        s.require(s.site(here) == site)
        s.num(action, 4)
        s.require(s.num(ack, 3, 1) == 1 or (ack == 3 and action != 0))
        if pair is not None:
            s.num(pair, 4)
        s.require(not s.flag(complete) or pair is not None)
        if t == ref[0] or root == ref[1]:
            s.require([t, root, here, action, pair] == ref)
        a = accounts[action]
        a[0] += 1
        a[1] += int(complete)
        a[2] += int(complete and pair == ref[4])
        a[3] += int(not complete)
        a[4] += int(ack == 1)
        a[5] += int(complete and pair == ref[4] and ack == 1)
        a[6].append(root)
    return accounts


def _advantage(a, wait):
    m = min(a[1], wait[1])
    if not m:
        return None, None
    scale = Fraction(m, m + 1)
    low = Fraction(a[2], a[0]) - Fraction(wait[2] + wait[3], wait[0])
    high = Fraction(a[2] + a[3], a[0]) - Fraction(wait[2], wait[0])
    return max(0, low) * scale, max(0, high) * scale


def _method(way, a, wait, version, ref, frozen, z, b):
    action, safe, scope = way
    cost = Fraction(2 if action <= 2 else 1, 4)
    limit = max(0, min(1, b + (frozen if scope == 'independent' else 0)))
    lo, hi = _advantage(a, wait)
    gate = None if lo is None else [s.ratio(lo), s.ratio(hi)]
    if safe is not True:
        why = 'unsafe' if safe is False else 'safety'
    elif version == 'repeat' and action != ref[3]:
        why = 'repeat'
    elif not wait[1]:
        why = 'wait'
    elif not a[1]:
        why = 'unmeasured'
    elif not a[5]:
        why = 'no_hit'
    elif z >= hi:
        why = 'advantage'
    elif cost >= limit:
        why = 'cost'
    elif z >= lo:
        why = 'gap'
    else:
        why = 'ok'
    eligible = None if why in ('safety', 'wait', 'unmeasured', 'gap') else why == 'ok'
    return dict(action=action, account=a, m=min(a[1], wait[1]), c=s.ratio(cost), d=gate,
                limit=s.ratio(limit), eligible=eligible, why=why)


def _pay(q, k):
    single = q['op'] == 'one'
    menu = s.array(q.get('ways'), 0, 4)
    s.keys(q, BASE + 'ref site frozen ways history' + (' z b' if menu else '')
           + (' ask' if single else ''))
    ref, site = s.ref(q['ref'], k), s.site(q['site'])
    s.require(site == ref[2])
    version = q['version']
    frozen = s.fraction(q['frozen'], -1)
    s.require(version not in ('off', 'old') or frozen == 0)
    if menu:
        z, b = s.draw(q['z']), s.draw(q['b'])
    accounts = _accounts(q['history'], k, site, ref)
    ways = {}
    for item in menu:
        action, safe, scope = s.array(item, 3)
        s.require(s.num(action, 4, 1) not in ways)
        if safe is not None:
            s.flag(safe)
        s.enum(scope, ('independent', 'possible', 'unknown'))
        ways[action] = item
    order = sorted(ways)
    if single:
        ask = s.num(q['ask'], 4, 1)
        s.require(ask in ways)
        order = [ask]
    methods, candidates = [], []
    for action in order:
        result = _method(ways[action], accounts[action], accounts[0], version, ref, frozen, z, b)
        methods.append(result)
        if result['eligible']:
            candidates.append((s.fraction(result['c']), -s.fraction(result['d'][0]), action))
    choice = min(candidates)[2] if candidates else 0
    if choice:
        reason = 'pay'
    elif not methods:
        reason = 'empty'
    elif any(row['eligible'] is None for row in methods):
        reason = 'unknown'
    else:
        reason = 'unpaid'
    return dict(ref=ref, reason=reason, bits=96 if methods else 0, frozen=q['frozen'],
                choice=choice, wait=accounts[0], methods=methods, z=q.get('z'), b=q.get('b'))


def decide(raw):
    q = s.load(raw)
    version = s.enum(q.get('version'), s.VERSIONS)
    at = s.num(q.get('at'), 4 * s.HISTORY + 3)
    k, f = divmod(at, 4)
    phases = {'idle': 0, 'slot': 0, 'direction': 1, 'adopt': 2, 'fixed': 2,
              'pay': 3, 'one': 3, 'hold': f}
    op = s.enum(q.get('op'), phases)
    s.require(f == phases[op])
    if op == 'idle':
        out = _idle(q, k)
    elif op == 'hold':
        out = _hold(q, f)
    elif op == 'slot':
        out = _slot(q, k)
    elif op in ('pay', 'one'):
        out = _pay(q, k)
    else:
        out = _read(q, k)
    return s.emit(dict(op=op, version=version, at=at, **out))
