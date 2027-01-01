"""D 的内容和门。此处没有操作后果或私有列。"""
from fractions import Fraction
import p4_schema as s


def _ref(ref, k):
    when, root, site, shape = s.arr(ref, 4)
    s.num(when, k-1)
    s.root(root)
    s.num(site, 3)
    s.num(shape, 3)
    return ref


def _menu(value, k, window):
    if value is None:
        return None, []
    at, view = s.arr(value, 2)
    s.need(s.num(at, 108) == 4*k)
    s.need(s.num(view, 63) == 12 or not window)
    return view, [i+1 for i in range(4) if view & (1 << i)]


def _idle(op, k, x, window):
    if op in ('pick', 'reserve'):
        menu, a, j = s.arr(x, 3)
        view, actions = _menu(menu, k, window)
        if actions and s.draw(a) >= Fraction(1, 2):
            i = int(s.draw(j)*len(actions))
            return [view, len(actions), i, actions[i]]
        s.draw(a)
        s.need(j is None)
        return [view, len(actions), None, 0]
    menu, a, refs, g, u = s.arr(x, 5)
    _, actions = _menu(menu, k, window)
    s.need(s.draw(a) < Fraction(1, 2) or not actions)
    keys, roots = {}, set()
    last = -1
    for ref in s.arr(refs, 0, k):
        when, root, site, _ = _ref(ref, k)
        s.need(when > last and root not in roots and (not window or not site))
        last = when
        roots.add(root)
        keys.setdefault(site, []).append(ref)
    if not keys:
        s.need(g is None and u is None)
        return [[], None, None]
    i = int(s.draw(g)*len(keys))
    rows = list(keys.values())[i]
    j = int(s.draw(u)*len(rows))
    return [[len(r) for r in keys.values()], [i, j], rows[j]]


def content(v, k, src, window=False):
    ref, tables = s.arr(src, 2)
    _, _, site, shape = _ref(ref, k)
    data = {}
    for row in s.arr(tables, 1, 1 if window else 4):
        key, m = s.arr(row, 2)
        s.need(s.num(key, 0 if window else 3) not in data)
        for a in s.arr(m, 4):
            s.num(a, k)
        s.need(sum(m))
        data[key] = m
    s.need(site in data and data[site][shape] and sum(map(sum, data.values())) <= k)
    m = data[site]
    raw, smooth = [], []
    for i in (shape, shape ^ 2):
        n = m[i] + m[i ^ 1]
        raw.append(Fraction(m[i], n) if n else None)
        smooth.append(Fraction(m[i]+1, n+2))
    rho = s.rho(m)
    share = s.share(data.values())
    target = 0
    if rho is not None and raw[0] > raw[1] and smooth[0] > smooth[1]:
        target = 1 << shape
        p = s.parity(shape)
        majority = all(sum(r[i] for i in range(4) if s.parity(i) == p)*2 > sum(r)
                       for r in data.values() if sum(r[:2]) and sum(r[2:]))
        if not window and v == 'same':
            target = 9 if not p else 0
        elif not window and v != 'literal' and share is not None and share > 1 and majority:
            target = 6 if p else 9
    return [ref, list(map(s.rat, raw)), list(map(s.rat, smooth)), s.rat(rho), s.rat(share), target]


def project(op, v, k, f, x):
    window = op in ('reserve', 'wrecall', 'wcontent', 'wadopt')
    s.enum(v, s.WINDOW if window else s.COMBO)
    s.need(k <= (27 if window else 20))
    if op in ('pick', 'reserve', 'recall', 'wrecall'):
        s.need(f == 0)
        return _idle(op, k, x, window)
    if op in ('content', 'wcontent'):
        s.need(f == 1)
        return content(v, k, x, window)
    s.need(f == 2)
    src, h, draw = s.arr(x, 3)
    _, _, _, rho, _, target = content(v, k, src, window)
    if not target:
        s.need(h is None and draw is None)
        return [0, None, False]
    low, high = map(s.fraction, s.arr(h, 2))
    s.need(low <= high)
    strength = s.fraction(rho)
    a, b = strength*(1-high), strength*(1-low)
    u = s.draw(draw)
    return [target, [s.rat(a), s.rat(b)], True if u < a else False if u >= b else None]


def advantage(action, wait):
    n, valid, hits, done = action
    w, complete, seen, _ = wait
    m = min(valid, complete)
    if not m or not done:
        return m, None, None
    scale = Fraction(m, m+1)
    lower = Fraction(hits, n) - Fraction(seen+w-complete, w)
    upper = Fraction(hits+n-valid, n) - Fraction(seen, w)
    return m, max(0, lower)*scale, max(0, upper)*scale
