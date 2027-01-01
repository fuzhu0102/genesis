"""D · 单次、单拍首。不保存快照，不生成下一张卡。"""
import p4_schema as s
import p4_d_choice as choice
import p4_d_pair as pair
import p4_d_view as view


def _chance(v, k, x):
    s.enum(v, s.CAT)
    ask, entries = s.arr(x, 2)
    s.num(ask, 255)
    keys, times = set(), set()
    prev = -1
    for row in s.arr(entries, 1, min(129, k)):
        key, first, last, rank = s.arr(row, 4)
        s.need(s.num(key, 255) not in keys and s.num(first, k-1) > prev)
        s.need(first not in times and s.num(last, k-1, first) not in times)
        s.num(rank, 255)
        keys.add(key)
        times.update((first, last))
        prev = first
    s.need(ask in keys)
    by_time = sorted(entries, key=lambda r: -r[2])
    selected = by_time if v == 'all' else by_time[:32]
    if v == 'mix':
        selected += sorted(by_time[32:], key=lambda r: (r[3], r[1]))[:32]
    ids = [r[0] for r in entries if r in selected]
    i = ids.index(ask) if ask in ids else None
    return [len(ids), i, [0, 1] if i is None else [1, len(ids)]]


def decide(raw):
    q = s.card(raw)
    op, v, x = q['op'], q['v'], q['x']
    k, f = divmod(q['at'], 4)
    if op == 'chance':
        s.need(f == 0)
        answer = _chance(v, k, x)
    elif op in ('pick', 'reserve', 'recall', 'wrecall', 'content', 'wcontent', 'adopt', 'wadopt'):
        answer = choice.project(op, v, k, f, x)
    elif op in ('work', 'pay', 'review', 'first', 'second', 'hold'):
        s.enum(v, s.COMBO)
        s.need(k <= 20)
        answer = pair.project(op, v, k, f, x)
    else:
        s.enum(v, s.WINDOW)
        s.need(k <= 27)
        answer = view.project(op, v, k, f, x)
    return s.result(q, answer)
