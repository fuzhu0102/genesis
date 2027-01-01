"""R 两窗：先冻结上一块，按请求评分；实做单列。"""
from fractions import Fraction
import p4_schema as s

BLOCK = s.BLOCK
ACTIONS = (0, 3, 4)


def _bins(a, left, right):
    s.need(s.num(a, 4) in ACTIONS)
    return [0, None if left is None else 1 + s.num(left, 1),
            None if right is None else 3 + s.num(right, 1)]


def _history(rows):
    roots, history, checks = set(), [], []
    for k, row in enumerate(rows):
        s.arr(row, 4, 9)
        ref, a = row[:2]
        s.need(s.root(ref) not in roots)
        roots.add(ref)
        if s.num(a, 6) >= 5:
            _, _, value, mask = s.arr(row, 4)
            if value is not None:
                s.num(value, 1)
            checks.append([ref, a, value, s.num(mask, 15)])
            continue
        _, _, aim, status, left, right, mask, lamp, sound = s.arr(row, 9)
        bins = _bins(a, left, right)
        s.need(not s.flag(aim) or a)
        s.need(s.num(status, 3) in ((0, 1, 3) if a else (1,)))
        s.num(mask, 15)
        for bit, side in ((2, lamp), (4, sound)):
            if side is not None:
                s.need(mask & bit)
                s.num(side, 1)
        y = None if mask != 15 else 4
        seen = None if mask & 6 != 6 else 4
        if lamp is not None and sound is not None:
            seen = 2*lamp + sound
            if mask == 15:
                y = seen
        history.append((k, a, bins, y, status, aim, seen))
    return roots, history, checks


def _count(history):
    tables = [[[0]*8 for _ in ACTIONS] for _ in range(5)]
    for _, a, bins, y, status, _, _ in history:
        for b in bins:
            if b is None:
                continue
            r = tables[b][ACTIONS.index(a)]
            r[0] += 1
            r[2] += status == 1
            if y is not None:
                r[1] += 1
                r[3+y] += 1
    return tables


def _predict(tables, a, bins):
    counts, predictions = [], []
    for b in bins:
        if b is None:
            counts.append(None)
            predictions.append(None)
        else:
            r = tables[b][ACTIONS.index(a)]
            counts.append(r[1])
            predictions.append([Fraction(n+1, r[1]+5) for n in r[3:]])
    return counts, predictions


def _coverage(tables):
    return [sum(1 << (3*i+j) for i in range(width) for j in range(3)
                if tables[start+i][j][1]) for start, width in ((0, 1), (1, 2), (3, 2))]


def _score(history, version):
    train, valid = history[:BLOCK], history[BLOCK:2*BLOCK]
    frozen = _count(train)
    coverage = [_coverage(frozen), _coverage(_count(valid))]
    n, totals = [0]*3, [Fraction(0)]*3
    for _, a, bins, y, _, _, _ in valid:
        if y is None:
            continue
        for i, p in enumerate(_predict(frozen, a, bins)[1]):
            if p is not None:
                totals[i] += sum((v-(j == y))**2 for j, v in enumerate(p))
                n[i] += 1
    means = [total/count if count else None for total, count in zip(totals, n)]
    eligible = [len(valid) == BLOCK and n[i] == n[0] and n[i] > 0
                and coverage[0][i] == coverage[1][i] == full
                for i, full in enumerate((7, 63, 63))]
    allowed = {'base': (1, 2), 'left': (1,), 'last': (), 'total': ()}[version]
    best = None
    if eligible[0]:
        choices = [i for i in allowed if eligible[i] and means[i] < means[0]]
        best = 0
        if choices:
            low = min(means[i] for i in choices)
            winners = [i for i in choices if means[i] == low]
            if len(winners) == 1:
                best = winners[0]
    return [coverage, n, [s.rat(x) for x in means], eligible, best]


def project(q):
    v = s.enum(q['v'], s.WINDOW)
    before = q['op'] == 'forecast'
    a, b = s.arr(q['x'], 2)
    rows, ask = (a, b) if before else (b, a)
    s.arr(rows, 0 if before else 1, 26 if before else 27)
    s.need(q['at'] == 4*len(rows)+(1 if before else -1))
    roots, history, checks = _history(rows)
    if before:
        ref, a, left, right = s.arr(ask, 4)
        s.need(s.root(ref) not in roots)
        end = len(history)//BLOCK*BLOCK
        train = history[max(0, end-BLOCK):end]
        n, predictions = _predict(_count(train), a, _bins(a, left, right))
        return [len(train), n, [None if p is None else [s.rat(x) for x in p]
                                for p in predictions]]
    shape = s.num(ask, 3)
    m, seen, last = [0]*4, [False]*len(rows), None
    done = [[0]*3 for _ in range(5)]
    for k, a, bins, y, status, aim, pair in history:
        seen[k] = None if pair is None else pair == shape
        if pair is not None and pair < 4 and not aim:
            m[pair] += 1
        if a and status == 1:
            last = [k, a, y]
        if y == shape and status == 1:
            for b in bins:
                if b is not None:
                    done[b][ACTIONS.index(a)] += 1
    for k, row in enumerate(rows):
        if row[1] >= 5 and row[3] != 15:
            seen[k] = None
    return [_count(history), *_score(history, v), m, s.exposure(seen), done, last, checks]
