"""D：只读一个已裁剪的段首快照；无状态、无执行口。"""
from fractions import Fraction

from p2_schema import (array, bounds, dominates, emit, fraction, integer, keys,
                       likelihood, need, parse, rates, ratio)


def _lookup(q, k, mode):
    piece = action = root = None
    if mode == 'off':
        keys(q, 'k f mode')
        n, why = 0, 'off'
    elif mode == 'recent':
        keys(q, 'k f mode done')
        done = array(q['done'], 0, k)
        last = 0
        for item in done:
            root, action = array(item, 2)
            last = integer(root, last + 1, k)
            integer(action, 1, 4)
        n, why = len(done), 'recent' if done else 'empty'
    else:
        keys(q, 'k f mode g u book')
        fraction(q['g'])  # 只有 LS1 一键。
        u = fraction(q['u'])
        book = array(q['book'], 0, min(k, 32))
        last = -1
        for item in book:
            last = integer(item, 4 * (last + 1), 4 * k - 1) // 4
        n, why = len(book), 'found' if book else 'empty'
        if n:
            piece = book[int(n * u)]
            root = piece // 4 + 1
    return dict(piece=piece, root=root, action=action, n=n, comparable=bool(n),
                result=bool(n), why=why)


def _counts(q, k, i):
    m = array(q['m'], 4)
    for x in m:
        integer(x, 0, 32)
    need(m[i] and sum(m) <= min(k, 32), 'support')
    return m


def _direction(q, k, i):
    keys(q, 'k f mode piece m')
    m = _counts(q, k, i)
    totals, raw, smooth = rates(m, i)
    result = dominates(m, i)
    why = 'one_row' if not all(totals) else ('direction' if result else 'not_strict')
    return dict(m=m, totals=totals, raw=[None if x is None else ratio(x) for x in raw],
                smooth=[ratio(x) for x in smooth], comparable=all(totals),
                result=result, why=why)


def _exposure(value, k, piece, i, n):
    lo, hi = [fraction(v) for v in array(value, 2)]
    ticks = 1 << k
    left, right = lo * ticks, hi * ticks
    need(left.denominator == right.denominator == 1, 'exposure time')
    known, possible = int(left), int(right)
    need(known & possible == known and known.bit_count() >= n, 'exposure')
    if piece % 4 == i:
        need(known & (1 << (piece // 4)), 'absent piece')
    return lo, hi


def _gate(draw, lo, hi):
    if draw < lo:
        return True
    if draw >= hi:
        return False
    return None


def _adopt(q, k, piece, mode):
    keys(q, 'k f mode piece m h v')
    i = piece % 4
    m = _counts(q, k, i)
    v = fraction(q['v'])
    rho = likelihood(m)[2]
    lo = hi = Fraction(0)
    if mode == 'base':
        a, b = _exposure(q['h'], k, piece, i, m[i])
        if dominates(m, i):
            lo, hi = rho * (1 - b), rho * (1 - a)
    else:
        seen = 0
        for j, value in enumerate(array(q['h'], 4)):
            a, b = _exposure(value, k, piece, j, m[j])
            bits = int(a * (1 << k))
            need(not bits & seen, 'overlap')
            seen |= bits
            if dominates(m, j):
                weight = Fraction(m[j], sum(m))
                lo += weight * rho * (1 - b)
                hi += weight * rho * (1 - a)
    result = _gate(v, lo, hi)
    why = 'uncertain' if result is None else ('adopt' if result else 'v')
    if mode == 'base' and not dominates(m, i):
        why = 'one_row' if not all(rates(m, i)[0]) else 'not_strict'
    elif not rho:
        why = 'zero_rho'
    return dict(m=m, n=sum(m), rho=ratio(rho), threshold=bounds(lo, hi),
                v=q['v'], comparable=result is not None and all(rates(m, i)[0]),
                result=result, why=why)


def _sample(row, waiting=False):
    n, missing, hits = array(row, 3 if waiting else 4)[:3]
    integer(n, 0, 32)
    integer(missing, 0, 32 - n)
    integer(hits, 0, n)
    if not waiting:
        integer(row[3], 0, hits)
    return n + missing


def _advantage(method, wait, z):
    n, u, hits, done_hits = method
    w, v, baseline = wait
    m = min(n, w)
    if not m:
        return None, None, None, 'no_wait' if not w else 'no_method'
    scale = Fraction(m, m + 1)
    d = max(0, Fraction(hits, n) - Fraction(baseline, w)) * scale
    lo = max(0, Fraction(hits, n + u) - Fraction(baseline + v, w + v)) * scale
    hi = max(0, Fraction(hits + u, n + u) - Fraction(baseline, w + v)) * scale
    result = _gate(z, lo, hi)
    why = 'uncertain' if result is None else ('advantage' if result else 'z')
    if not done_hits:
        result = None if u and hi > z else False
        why = 'uncertain' if result is None else 'no_hit'
    return ratio(d), bounds(lo, hi), result, why


def _control(q, k):
    keys(q, 'k f mode piece wait methods')
    wait = q['wait']
    methods = array(q['methods'], 4)
    need(_sample(wait, True) + sum(_sample(a) for a in methods) <= k, 'future')
    # 只问是否存在实测正优势。不在这个时点抽 z、看 b 或选办法。
    positive = [_advantage(a, wait, 0)[2] for a in methods if a[0] + a[1]]
    if not wait[0] or not positive:
        result, why = None, 'no_wait' if not wait[0] else 'no_method'
    elif any(positive):
        result, why = True, 'positive'
    elif None in positive:
        result, why = None, 'uncertain'
    else:
        result, why = False, 'not_positive'
    return dict(wait=wait, methods=methods, threshold=None if result is None else [int(result), 1],
                result=result, comparable=result is not None, why=why)


def _payment(q, k):
    keys(q, 'k f mode piece action wait method z b')
    act = integer(q['action'], 1, 4)
    wait, method = q['wait'], q['method']
    need(_sample(wait, True) + _sample(method) <= k, 'future')
    z, b = fraction(q['z']), fraction(q['b'])
    d, interval, advantage, why = _advantage(method, wait, z)
    busy = 2 if act <= 2 else 1
    c = Fraction(busy, 4)
    afford = c < b
    if advantage and not afford:
        why = 'cost'
    return dict(action=act, wait=wait, method=method, m=min(method[0], wait[0]),
                d=d, interval=interval, z=q['z'], advantage=advantage, busy=busy,
                c=ratio(c), b=q['b'], afford=afford, comparable=advantage is not None,
                result=advantage and afford, why=why)


def _empty(q, f):
    keys(q, 'k f mode piece m' if f == 1 else 'k f mode piece m v')
    for x in array(q['m'], 4):
        integer(x, 0, 0)
    answer = dict(piece=None, m=q['m'], comparable=False, result=False, why='empty')
    if f == 1:
        answer.update(totals=[0, 0], raw=[None, None], smooth=[None, None])
    else:
        fraction(q['v'])
        answer.update(n=0, rho=[0, 1], v=q['v'], threshold=None)
    return answer


def decide(raw):
    q = parse(raw)
    k = integer(q.get('k'), 0, 127)
    f = integer(q.get('f'), 0, 3)
    mode = q.get('mode')
    need(mode in ('base', 'flat', 'control') or (f == 0 and mode in ('recent', 'off')), 'mode')
    if f == 0:
        answer = _lookup(q, k, mode)
    elif mode == 'base' and f in (1, 2) and q.get('piece') is None:
        answer = _empty(q, f)
    else:
        piece = integer(q.get('piece'), 0, 4 * k - 1)
        if f == 1:
            answer = _direction(q, k, piece % 4)
        elif f == 2:
            answer = _control(q, k) if mode == 'control' else _adopt(q, k, piece, mode)
        else:
            answer = _payment(q, k)
        answer['piece'] = piece
    return emit(dict(k=k, f=f, mode=mode, **answer))
