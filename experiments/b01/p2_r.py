"""R：从空锚点重算段首前缀，仅有固定台面 LS1。"""
from fractions import Fraction

from p2_schema import (array, bounds, dominates, emit, integer, keys, likelihood,
                       need, parse, ratio)


def _read(row):
    act, aim, status, mask, lamp, sound = array(row, 6)
    integer(act, 0, 4)
    integer(aim, 0, int(act != 0))
    integer(status, 0, 3)
    need(status in ((1, 3) if act else (0,)), 'receipt')
    integer(mask, 0, 255)
    trace = act | aim << 3 | int(status == 3) << 4 | mask << 5
    for i, side in enumerate((lamp, sound)):
        if side is not None:
            integer(side, 0, 1)
            need(status == 1 and mask & (1 if i == 0 else 8), 'coverage')
            trace |= (1 + side) << (13 + 2 * i)
    # f0、f1 两帧均无断点才能切对。后两帧缺测不撤已知对。
    shape = 4
    if mask & 15 == 15 and lamp is not None and sound is not None:
        shape = 2 * lamp + sound
    return trace, act, aim, status, mask, shape


def _counts(window):
    hits, actual = [0] * 5, [0] * 5
    blocked = 0
    for status, mask, shape in window:
        blocked += status == 3
        if mask == 255:
            hits[shape] += 1
            if status != 3:
                actual[shape] += 1
    n = len(window)
    return [n, sum(hits), n - sum(hits), n - blocked, blocked, hits, actual]


def record(raw):
    q = parse(raw)
    keys(q, 'k rows at' if 'at' in q else 'k rows')
    k = integer(q['k'], 0, 128)
    at = q.get('at', 'end')
    need(at in ('end', 'last_start'), 'boundary')
    stats_k = k - int(at == 'last_start')
    need(stats_k >= 0, 'no last segment')
    trace, pairs, votes = [], [], []
    windows = [[] for _ in range(5)]
    h = [(Fraction(0), Fraction(0))] * 4
    for root, row in enumerate(array(q['rows'], k), 1):
        word, act, aim, status, mask, shape = _read(row)
        trace.append(word)
        if root > stats_k:
            # 核完整末段并留在 trace 中，不给它记等待或做曝光衰减。
            need(act == 0 and mask == 255, 'complete quiet segment')
            continue
        windows[act].append((status, mask, shape))
        if shape < 4:
            pairs.append(4 * (root - 1) + shape)
            if not aim:
                votes.append((root, shape))
        for i, (lo, hi) in enumerate(h):
            h[i] = ((lo + int(shape == i)) / 2,
                    (hi + int(shape == i or mask != 255)) / 2)
    votes = votes[-32:]
    m = [0] * 4
    for root, shape in votes:
        m[shape] += 1
    eligible = [dominates(m, i) for i in range(4)]
    l0, l1, rho = likelihood(m)
    tau = [(rho * (1 - hi), rho * (1 - lo)) if eligible[i] else (0, 0)
           for i, (lo, hi) in enumerate(h)]
    # 每张票一份质量；零门槛也占一份分母。
    mean = None
    if votes:
        mean = bounds(*(sum((n * t[j] for n, t in zip(m, tau)), Fraction(0)) / len(votes)
                        for j in (0, 1)))
    return emit(dict(k=k, stats_k=stats_k, trace=trace, pairs=pairs,
                     roots=[r for r, _ in votes], m=m,
                     support=[sum(m[:2]), sum(m[2:])], eligible=eligible,
                     L0=ratio(l0), L1=ratio(l1), rho=ratio(rho),
                     h=[bounds(*x) for x in h], tau=[bounds(*x) for x in tau], Q=mean,
                     K=[_counts(w[-32:]) for w in windows]))
