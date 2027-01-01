"""可见起沿按全片发生拍配一次；K 归首件，暴露归末件。"""
import p4_schema as s


def _check(rows):
    used, directed = set(), set()
    ledger = []
    for k, row in enumerate(rows):
        ref, site, a, aim, j, status, frames = s.arr(row, 7)
        s.need(s.root(ref) not in used)
        used.add(ref)
        s.num(site, 3)
        s.need(s.num(a, 4) or not aim)
        s.flag(aim)
        s.num(status, 4)
        if s.num(j, 3):
            s.need(a in (3, 4) and aim)
            method = 5 + 3*(a-3) + j-1
        else:
            s.need(status in ((1, 2, 3) if a else (1,)))
            method = a
        if aim and status != 2:
            last = 4*k + (j if status == 1 else 0)
            directed.update(range(4*k, last+4))
        for code in s.arr(frames, 4):
            s.num(code, 6)
        s.need(sum(1 <= code <= 4 for code in frames) <= 2)
        ledger.append([ref, site, method, status, 4])
    return ledger, directed


def _cut(rows, directed):
    queue, pairs, singles = [], [], []
    gaps, mixed = set(), set()
    for k, row in enumerate(rows):
        if queue and not row[2]:
            mixed.add(k)
        for f, code in enumerate(row[-1]):
            t = k*4 + f
            if code >= 5:
                gaps.add(k)
                gaps.update(i//4 for i, _ in queue)
                queue.clear()
                continue
            if code:
                match = next(((i, c) for i, c in queue if (c <= 2) != (code <= 2)), None)
                if match is None:
                    queue.append((t, code))
                else:
                    i, c = match
                    queue.remove(match)
                    shape = 2*((c-1) % 2) + (code-1) % 2
                    kind = shape + 4*(t-i > 1) + 8*(c > 2)
                    same = rows[i//4][1] == row[1]
                    vote = kind < 4 and same and i not in directed and t not in directed
                    pairs.append([i, t, kind, vote])
                    if i//4 != k:
                        mixed.add(k)
                        if row[2] or not same:
                            mixed.add(i//4)
            while queue and queue[0][0]+3 <= t:
                singles.append(queue.pop(0))
    return pairs, singles, queue, gaps, mixed


def project(q):
    s.enum(q['v'], s.COMBO)
    site, shape, rows = s.arr(q['x'], 3)
    s.num(site, 3)
    s.num(shape, 3)
    n = len(s.arr(rows, 1, 20))
    s.need(q['at'] == 4*n-1)
    ledger, directed = _check(rows)
    pairs, singles, pending, gaps, mixed = _cut(rows, directed)
    tables = {}
    visible = [[] for _ in rows]
    for i, t, kind, vote in pairs:
        if kind >= 4:
            continue
        origin = ledger[i//4]
        if origin[4] != 4 and origin[4] != kind:
            mixed.add(i//4)
        if origin[4] == 4:
            origin[4] = kind
        visible[t//4].append(kind)
        if vote:
            tables.setdefault(origin[1], [0]*4)[kind] += 1
    evidence = [[key, m, [sum(m[:2]), sum(m[2:])], s.rat(s.rho(m))]
                for key, m in tables.items()]
    h = []
    for match in ([shape], [shape, shape ^ 3]):
        h.append(s.exposure(True if any(y in match for y in ys) else
                            None if k in gaps else False for k, ys in enumerate(visible)))
    accounts = {}
    support = [None, None]
    for k, entry in enumerate(ledger):
        ref, where, method, status, y = entry
        if k in gaps or k in mixed or any(i//4 == k for i, c in pending):
            entry[4] = None
        if where != site or status == 2:
            continue
        a = accounts.setdefault(method, [method, 0, 0, 0, [0]*5, [0]*4, 0, 0])
        a[1] += 1
        a[3] += status == 1
        a[6] += status == 0
        a[7] += status in (3, 4)
        if entry[4] is not None:
            a[2] += 1
            a[4][y] += 1
            if status == 1 and y < 4:
                a[5][y] += 1
        if method in (3, 4):
            support[method-3] = None
            iso = [(t, c) for t, c in singles if t//4 == k]
            if (status == 1 and entry[4] == 4 and len(iso) == 1
                    and sum(bool(c) for c in rows[k][-1]) == 1):
                t, code = iso[0]
                support[method-3] = [ref, code, t % 4]
    ready = (any(y < 4 for i, t, y, vote in pairs) and all(support)
             and (support[0][1] <= 2) != (support[1][1] <= 2))
    return [pairs, singles, pending, ledger, evidence, s.rat(s.share(tables.values())),
            h, [accounts[m] for m in sorted(accounts)], support, ready]
