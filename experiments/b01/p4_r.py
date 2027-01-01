"""R · 只核已到的局部材料。"""
from fractions import Fraction
import p4_schema as s
import p4_r_pair
import p4_r_view


def _catalog(q):
    v = s.enum(q['v'], s.CAT)
    signed, rows = s.arr(q['x'], 2)
    s.arr(signed, 0, 128)
    s.arr(rows, 1, 128)
    s.need(not signed or (len(signed) == 128 and len(rows) == 1))
    s.need(q['at'] == 4*(len(signed)+len(rows))-1)
    data, roots = {}, set()
    for k, row in enumerate(signed + rows):
        if k < len(signed):
            key, rank, ref = s.arr(row, 3)
            s.need(s.num(key, 255) not in data)
        elif row is None:
            continue
        else:
            key, rank, ref, shape = s.arr(row, 4)
            s.num(shape, 3)
        s.need(s.root(ref) not in roots)
        roots.add(ref)
        entry = data.setdefault(s.num(key, 255), [k, k, s.num(rank, 255)])
        s.need(rank == entry[2])
        entry[1] = k
    latest = sorted(data, key=lambda key: -data[key][1])
    cold = sorted(latest[32:], key=lambda key: (data[key][2], data[key][0]))
    chosen = latest if v == 'all' else latest[:32] + (cold[:32] if v == 'mix' else [])
    return [[[key, data[key][0]] for key in data if key in chosen], len(data),
            len(latest[:32]), len(cold), len(chosen)]


def _repeat(q):
    s.enum(q['v'], 'base')
    shape, rows = s.arr(q['x'], 2)
    s.num(shape, 3)
    seen = {}
    h = Fraction(0)
    copies = quiet = n = 0
    for row in s.arr(rows, 1, 128):
        if row is None:
            quiet += 1
            h /= 2
        else:
            ref, value = s.arr(row, 2)
            s.num(value, 3)
            if s.root(ref) in seen:
                s.need(seen[ref] == value)
                copies += 1
                continue
            seen[ref] = value
            quiet = 0
            h = (h + (value == shape))/2
        n += 1
    s.need(q['at'] == 4*n-1)
    return [len(seen), copies, quiet, s.rat(h), list(seen)]


def record(raw):
    q = s.card(raw)
    op = s.enum(q['op'], 'catalog repeat pair score forecast')
    if op == 'catalog':
        answer = _catalog(q)
    elif op == 'repeat':
        answer = _repeat(q)
    elif op in ('score', 'forecast'):
        answer = p4_r_view.project(q)
    else:
        answer = p4_r_pair.project(q)
    return s.result(q, answer)
