"""两窗 D：同一张拍首卡内作有限比较，不产生后续输入。"""
from fractions import Fraction
import p4_schema as s
import p4_d_choice as choice


def _account(rows, k):
    n = 0
    for row in s.arr(rows, 3):
        total, valid, hits, done = s.arr(row, 4)
        n += s.num(total, k)
        s.num(valid, total)
        s.num(hits, valid)
        s.num(done, hits)
    s.need(n <= k)
    return n


def _subset(base, groups):
    for i, row in enumerate(base):
        diff = [v-sum(g[i][j] for g in groups) for j, v in enumerate(row)]
        s.need(diff[0] >= diff[1] >= diff[2] >= diff[3] >= 0)


def _choose(rows, z, b, paid, limit=None):
    cost = Fraction(1+paid, 4)
    wait = rows[0]
    options, audit = [], []
    uncertain = False
    for a, account in enumerate(rows[1:], 3):
        m, lo, hi = choice.advantage(account, wait)
        audit.append([m, s.rat(lo), s.rat(hi)])
        if lo is None or (limit is not None and a != limit):
            continue
        if z < lo:
            options.append((-lo, a))
        elif z < hi:
            uncertain = True
    action = 0
    if not wait[1]:
        reason = 'wait'
    elif cost >= b:
        reason = 'cost'
    elif not options:
        reason = 'gap' if uncertain else 'advantage'
    else:
        reason = 'pay'
        action = min(options)[1]
    n, valid, hits, _ = rows[action-2 if action else 0]
    freq = Fraction(hits, valid) if valid and n == valid else None
    return [action, reason, s.rat(freq), s.rat(cost), rows, audit]


def _env(value, due):
    deadline, common, covered, safe = s.arr(value, 4)
    s.num(deadline, 128)
    s.flag(common)
    s.flag(covered)
    s.flag(safe)
    if not safe:
        return 'unsafe'
    if not common:
        return 'isolation'
    if not covered:
        return 'coverage'
    if deadline < due:
        return 'time'
    return None


def _publication(v, k, pub):
    if v == 'total' or k < s.PUBLISH:
        s.need(pub is None)
        return 0, None
    errors, eligible, info = s.arr(pub, 3)
    scores = [None if a is None else s.fraction(a, top=2) for a in s.arr(errors, 3)]
    for i, ok in enumerate(s.arr(eligible, 3)):
        s.need(not s.flag(ok) or scores[i] is not None)
    candidates = [i for i in ((1,) if v == 'left' else (1, 2))
                  if eligible[0] and eligible[i] and scores[i] < scores[0]]
    if not candidates or (len(candidates) == 2 and scores[1] == scores[2]):
        s.need(info is None)
        return 0, None
    return min(candidates, key=lambda i: scores[i]), s.arr(info, 9)


def _contract(col, data, due):
    side, available, ticks, chance, until, drive, separate, unbiased = s.arr(data, 8)
    s.need(s.num(side, 2, 1) == col)
    s.flag(available)
    for x in (separate, unbiased):
        if x is not None:
            s.flag(x)
    for x in (until, drive):
        if x is not None:
            s.num(x, 128)
    if ticks is not None:
        s.num(ticks, 4, 1)
    p = None if chance is None else s.fraction(chance)
    if not available:
        why = 'absent'
    elif not separate:
        why = 'isolation'
    elif not unbiased or p is None or ticks != 1:
        why = 'basis'
    elif not p:
        why = 'zero'
    elif until is None or drive is None or min(until, drive) < due:
        why = 'stale'
    else:
        why = None
    return p, why


def _compare(v, k, x):
    src, draws, base, env, pub = s.arr(x, 5)
    target = choice.content(v, k, src, True)[-1]
    s.need(target)
    z, b = map(s.draw, s.arr(draws, 2))
    _account(base, k)
    bad = _env(env, k+1)
    limit = None
    if v == 'last':
        limit = 0
        if pub is not None:
            t, limit = s.arr(pub, 2)
            s.num(t, k-1)
            s.num(limit, 4, 3)
        col, info = 0, None
    else:
        col, info = _publication(v, k, pub)
    direct = _choose(base, z, b, 0, limit)
    action, why, rate = direct[:3]
    expected, branches, weights, chance = None, [], [], None
    if col:
        chance, why = _contract(col, info[:8], k+2)
        split = s.arr(info[8], 2)
        weights = [_account(row, k) for row in split]
        _subset(base, split)
        why = why or _env(env, k+2)
        if not why and b <= Fraction(1, 2):
            why = 'cost'
        if not why and (rate is None or any(n != valid or not n for table in [base]+split
                                           for n, valid, hits, done in table)):
            why = 'coverage'
        if not why:
            branches = [_choose(rows, z, b, 1) for rows in split+[base]]
            rates = [s.fraction(row[2]) for row in branches]
            expected = (chance*sum(r*w for r, w in zip(rates, weights))/sum(weights)
                        + (1-chance)*rates[2])
            if expected > s.fraction(rate):
                action, why = 4+col, 'look'
            else:
                why = 'tie' if expected == s.fraction(rate) else 'lower'
    if bad:
        action, why, rate, expected, branches = 0, bad, None, None, []
    cost = [1, 2] if action >= 5 else [1, 4] if action else [0, 1]
    return [action, why, rate, s.rat(expected), cost, col, s.rat(chance), weights,
            direct, branches, target]


def _read(v, k, x):
    t, side, value, until, drive, separate, coverage = s.arr(x, 7)
    s.need(k >= s.PUBLISH+1 and s.num(t, 108) == k*4)
    s.num(side, 1 if v == 'left' else 2, 1)
    if value is not None:
        s.num(value, 1)
    s.flag(separate)
    s.flag(coverage)
    if min(s.num(until, 128), s.num(drive, 128)) < k+1:
        return None, 'stale'
    if not separate or not coverage:
        return None, 'isolation' if not separate else 'coverage'
    return value, 'unread' if value is None else 'seen'


def _again(v, k, x):
    src, draws, base, env, receipt, split = s.arr(x, 6)
    target = choice.content(v, k-1, src, True)[-1]
    s.need(target)
    z, b = map(s.draw, s.arr(draws, 2))
    _account(base, k)
    why = _env(env, k+1)
    value, status = _read(v, k, receipt)
    if value is None:
        s.need(split is None)
    else:
        _account(split, k)
        _subset(base, [split])
    if status in ('isolation', 'coverage'):
        why = status
    plan = _choose(base if value is None else split, z, b, 1)
    action = 0 if why else plan[0]
    return [action, why or plan[1], [1, 4], [1, 2] if action else [1, 4], status, plan, target]


def _confirm(v, k, f, x):
    reserved, paid, until, safe, fallback = s.arr(x, 5)
    s.num(reserved, 4, 3)
    s.flag(safe)
    if s.flag(paid):
        s.need(v in ('base', 'left') and k >= s.PUBLISH+2)
    if until is not None:
        s.need(paid)
        s.num(until, 128)
    stale = until is not None and until < k
    a, why, audit = reserved, 'issue' if f else 'prepare', None
    if not safe:
        a, why = 0, 'cancel'
    elif stale:
        a, why = 0, 'stale'
    if stale and safe and fallback is not None:
        rows, z, b = s.arr(fallback, 3)
        _account(rows, k)
        audit = _choose(rows, s.draw(z), s.draw(b), 1)
        a, why = audit[0], 'fallback'
    else:
        s.need(fallback is None)
    return [a, why, s.rat(Fraction(int(paid)+int(bool(a)), 4)), audit]


def project(op, v, k, f, x):
    s.enum(op, 'compare check read again prepare issue whold')
    if op == 'whold':
        reason, = s.arr(x, 1)
        return [0, s.enum(reason, 'denied idle released busy')]
    if op == 'compare':
        s.need(f == 3)
        return _compare(v, k, x)
    if op in ('prepare', 'issue'):
        s.need(k > 0 and f == (1 if op == 'issue' else 0))
        return _confirm(v, k, f, x)
    s.need(v in ('base', 'left') and k >= s.PUBLISH+1)
    if op == 'check':
        s.need(f == 0)
        contract, env = s.arr(x, 2)
        side = s.num(s.arr(contract, 8)[0], 1 if v == 'left' else 2, 1)
        _, why = _contract(side, contract, k+1)
        why = _env(env, k+1) or why
        return [0 if why else 4+side, why or 'look']
    if op == 'read':
        s.need(f == 1)
        value, status = _read(v, k, x)
        return [value, status, [1, 4]]
    s.need(f == 3)
    return _again(v, k, x)
