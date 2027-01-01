"""D · 一个工作格，或一个组合意图的当拍问题。"""
import p4_schema as s
import p4_d_choice as choice
from fractions import Fraction


def _roles(data):
    first, shape, t1, t2 = s.arr(data, 4)
    s.num(first, 4, 3)
    s.num(shape, 3)
    s.num(t1, 3)
    s.num(t2, 3)
    return data


def _intervals(values):
    previous, shift = 0, None
    for item in s.arr(values, 0, 3):
        j, gap = s.arr(item, 2)
        s.need(s.num(j, 3, 1) > previous)
        s.num(gap, 3, 1)
        s.need(shift is None or shift == gap-j)
        previous, shift = j, gap-j
    return values


def _work(v, k, x):
    site, rev, now, stage, data = s.arr(x, 5)
    s.num(site, 3)
    stale = s.root(rev) != s.root(now)
    s.num(stage, 3)
    if v == 'off' or stale:
        s.need(data is None)
        return [0, 'off' if v == 'off' else 'changed', None]
    if stage < 2:
        samples, old = (data, None) if not stage else s.arr(data, 2)
        roots, times, cues = set(), set(), []
        for i, row in enumerate(s.arr(samples, 2)):
            t, ref, code, delay = s.arr(row, 4)
            s.need(s.num(t, k-1) not in times and s.root(ref) not in roots)
            times.add(t)
            roots.add(ref)
            s.num(code, 4, 1)
            s.num(delay, 3)
            s.need(4*t + delay+3 < 4*k)
            cues.append([3+i, code, delay])
        if not stage:
            return [1, 'offsets', [r[2] for r in cues]]
        t, ref, shape = s.arr(old, 3)
        s.need(s.num(t, k-1) not in times and s.root(ref) not in roots)
        s.num(shape, 3)
        a, b = sorted(cues, key=lambda r: r[1])
        if not a[1] <= 2 < b[1]:
            return [0, 'conflict', None]
        return [2, 'roles', [a[0], 2*(a[1]-1)+b[1]-3, a[2], b[2]]]
    roles, value = s.arr(data, 2)
    first, shape, t1, t2 = _roles(roles)
    if stage == 2:
        mask = s.num(value, 15)
        gaps = [[j, j+t2-t1] for j in (1, 2, 3)
                if mask & 1 and mask & (1 << j) and t1 < j+t2 < 4]
        return [3, 'gaps', gaps]
    for j, gap in _intervals(value):
        s.need(j+t2 < 4 and j+t2-t1 == gap)
    if not value:
        return [0, 'conflict', None]
    return [4, 'sketch', [site, rev, first, shape, value, [1, 2], None]]


def _draft(v, data, target):
    stage, rev, now, first, shape, gaps = s.arr(data, 6)
    s.num(stage, 4)
    changed = s.root(rev) != s.root(now)
    if stage < 4 or v == 'off':
        s.need(first is None and shape is None and gaps is None and (v != 'off' or stage == 0))
        return 0, 'off' if v == 'off' else 'short'
    s.num(first, 4, 3)
    s.num(shape, 3)
    _intervals(gaps)
    if changed:
        return 0, 'changed'
    if not target & (1 << shape):
        return 0, 'side'
    for j, gap in gaps:
        if gap == 1:
            return 4 + 3*(first-3) + j, 'probe'
    return 0, 'late'


def _accounts(rows, k, target, origin):
    accounts, roots, blocked = {}, set(), set()
    last = -1
    for row in s.arr(rows, 0, k):
        t, ref, method, status, y = s.arr(row, 5)
        s.need(s.num(t, k-1) > last and s.root(ref) not in roots)
        if t == origin[0] or ref == origin[1]:
            s.need(t == origin[0] and ref == origin[1] and y == origin[3] and method == 0)
        last = t
        roots.add(ref)
        s.need(s.num(method, 10) == 0 or method >= 5)
        s.need(s.num(status, 4) in ((0, 1, 3, 4) if method else (1,)))
        acc = accounts.setdefault(method, [0]*4)
        acc[0] += 1
        if status != 1:
            blocked.add(method)
        if y is not None:
            acc[1] += 1
            if target & (1 << s.num(y, 4)):
                acc[2] += 1
                acc[3] += status == 1
    return accounts, blocked


def _pay(v, k, x):
    src, rows, sketch, safe, independent, limit, z = s.arr(x, 7)
    target = choice.content(v, k, src)[-1]
    s.need(target)
    accounts, blocked = _accounts(rows, k, target, src[0])
    probe, why = _draft(v, sketch, target)
    s.flag(safe)
    s.flag(independent)
    b = s.draw(limit)
    wait = accounts.get(0, [0]*4)
    known = any(m and a[3] for m, a in accounts.items())
    if known:
        z = s.draw(z)
    else:
        s.need(z is None)
    methods, passed = [], []
    uncertain = False
    for m in sorted(accounts):
        if m:
            a = accounts[m]
            n, lo, hi = choice.advantage(a, wait)
            methods.append([m, a, n, s.rat(lo), s.rat(hi), m in blocked])
            if lo is not None and z < lo:
                passed.append((-lo, m))
            elif hi is not None and z < hi:
                uncertain = True
    if not safe:
        probe, why = 0, 'unsafe'
    elif b <= Fraction(1, 2):
        probe, why = 0, 'cost'
    elif not wait[1]:
        probe, why = 0, 'wait'
    elif passed:
        probe, why = min(passed)[1], 'known'
    elif known:
        probe, why = 0, 'gap' if uncertain else 'advantage'
    elif probe:
        if probe in accounts:
            probe, why = 0, 'blocked' if probe in blocked else 'tried'
        elif wait[0] != wait[1] or wait[2]:
            probe, why = 0, 'wait'
        elif not independent:
            probe, why = 0, 'support'
    return [probe, why, target, wait, methods, [1, 2]]


def project(op, v, k, f, x):
    if op in ('work', 'pay'):
        s.need(f == 3)
        return _work(v, k, x) if op == 'work' else _pay(v, k, x)
    if op == 'hold':
        reason, = s.arr(x, 1)
        return [0, s.enum(reason, 'denied idle released busy')]
    s.need(k > 0)
    if op == 'review':
        s.need(v != 'off')
        method, facts = s.arr(x, 2)
        s.num(method, 10, 5)
        if f == 0:
            free, = s.arr(facts, 1)
            required = 1 | (1 << ((method-5) % 3+1))
            ok = s.num(free, 15) & required == required
        elif f == 1:
            rev, now, support = s.arr(facts, 3)
            ok = s.flag(support) and rev == now
            if s.root(rev) != s.root(now):
                return [0, 'changed']
        elif f == 2:
            safe, deadline, b = s.arr(facts, 3)
            ok = s.draw(b) > Fraction(1, 2)
            ok = s.num(deadline, 128) >= k+1 and ok
            ok = s.flag(safe) and ok
        else:
            confirmed, permit = s.arr(facts, 2)
            ok = all((s.flag(confirmed), s.flag(permit)))
        return [method if ok else 0, ('occupy', 'basis', 'margin', 'permit')[f] if ok else 'cancel']
    if op == 'first':
        s.need(f == 0)
        method, permit, valid, menu = s.arr(x, 4)
        s.num(method, 10, 5)
        ok = all((s.flag(permit), s.flag(valid), s.num(menu, 15) & 12 == 12))
        return [3+(method-5)//3, 'first'] if ok else [0, 'cancel']
    method, done, clear, valid = s.arr(x, 4)
    s.need(f == (s.num(method, 10, 5)-5) % 3 + 1)
    s.flag(done)
    s.flag(clear)
    s.flag(valid)
    if not done:
        return [0, 'failed']
    if not valid or not clear:
        return [0, 'changed' if not valid else 'lock']
    return [4-(method-5)//3, 'second']
