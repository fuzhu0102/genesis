"""R。给定已交付的局部投影。输出按请求与原可读温度分层。"""
from fractions import Fraction

from schema import array, boolean, choice, emit, integer, must, require_keys
from p1_base import ARMS, STATES, cold, frac, number, read, temp, totals


def _arm(rows):
    n, complete, s = totals(rows)
    lottery = sum(r[3] == 'lot' for r in rows)
    return [n, complete, s, n-complete, [lottery, n-lottery],
            [totals([r for r in rows if r[4] == status]) for status in STATES]]


def _command(row, t, cut):
    root, act, source, a, j, p, receipt, frames = array(row, 8, 8)
    integer(root, 1, 128)
    choice(act, ARMS)
    choice(source, ('lot', 'fixed'))
    if source == 'lot':
        draw = number(a, 0)
        must(draw < 1 and number(j, 0) < 1 and number(p, 0) == Fraction(1, 2), 'draw')
        must((draw >= Fraction(1, 2)) == (act == 'PRESS'), 'assignment')
    else:
        must(a is j is p is None, 'fixed source')
    status = arrived = None
    if receipt is not None:
        arrived, status = array(receipt, 2, 2)
        integer(arrived, t, cut)
        choice(status, STATES[:3])
    return root, act, source, arrived, status, array(frames, 4, 4)


def _history(q, cut):
    require_keys(q, 'op cut initial rows')
    must(cut % 4 == 3, 'whole exposure')
    n = (cut+1)//4
    pre = temp(q['initial'])
    ledger, trace, roots = [], [], set()
    pairs = gaps = silent = writes = 0
    w = Fraction(0)
    lock = -1
    for k, row in enumerate(array(q['rows'], n, n)):
        t = k*4
        root, act, source, arrived, status, frames = _command(row, t, cut)
        must(root not in roots, 'duplicate opportunity')
        roots.add(root)
        if act == 'PRESS':
            must(t > lock, 'pending command')
            lock = cut if arrived is None else arrived
        elif t <= lock:
            must(source == 'fixed', 'forced wait')
        # 本投影只接收段首左灯、下一拍可有左声、其后静止。缺测不补事件。
        for f, frame in enumerate(frames):
            seen, value, mask, lamp, sound = array(frame, 5, 5)
            integer(seen, t+f, cut)
            trace.append(temp(value))
            integer(mask, 0, 3)
            boolean(lamp)
            boolean(sound)
            must(lamp == (f == 0 and bool(mask & 1)), 'clock edge')
            must(not sound or (f == 1 and mask & 2), 'hidden sound')
        y = trace[-3]
        heard = int(frames[1][4]) if frames[1][2] & 2 else None
        if frames[0][2] != 3 or frames[1][2] != 3:
            gaps += 1
        elif heard:
            pairs += 1
            if trace[-4] is not None and y is not None:
                w = (w + Fraction(trace[-4]-y, 2))/2
                writes += 1
        else:
            silent += 1
        ledger.append([k, pre, act, source, status, y, heard])
        pre = trace[-1]
    stats = [[h, *(_arm([r for r in ledger if r[1] == h and r[2] == act])
                   for act in ARMS)] for h in (0, 1, 2, None) if any(r[1] == h for r in ledger)]
    return dict(ledger=ledger, stats=stats, pairs=pairs, silent=silent, gaps=gaps,
                writes=writes, w=frac(w), **cold(trace))


def record(raw):
    q = read(raw)
    op = choice(q.get('op'), ('history', 'thermal'))
    cut = integer(q.get('cut'), 0, 511)
    if op == 'history':
        result = _history(q, cut)
    else:
        require_keys(q, 'op cut samples')
        trace = []
        for t, sample in enumerate(array(q['samples'], cut+1, cut+1)):
            seen, value = array(sample, 2, 2)
            integer(seen, t, cut)
            trace.append(temp(value))
        result = dict(trace=trace, **cold(trace))
    return emit(dict(op=op, cut=cut, **result))
