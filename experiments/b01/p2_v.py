"""V：只对照两份封存字节；没有对 W、R、D 的依赖。"""
import base64
import struct

from p2_schema import CELLS, array, emit, fraction, integer, keys, need, parse


def _binary(blob, reference):
    ticks, rest = divmod(len(blob) - 256, 120)
    need(not rest and 4 <= ticks <= 32 and not ticks % 4, 'layout')
    fields = list(struct.unpack_from('<128H', blob))
    start = fields[1]
    if reference:
        need(start % 4 == 0 and start + ticks <= 512 and
             fields == [1, start, ticks, 3, 2] + [0] * 123, 'header')
    gaps = missing = 0
    for t in range(ticks):
        row = struct.unpack_from('<8I32B28H', blob, 256 + 120*t)
        fields.extend(row)
        tail = row[40:]
        gaps += tail[9] != 3
        missing += tail[14] == 65535
        if not reference:
            continue
        at = start + t
        phase = t % 4
        if not phase:
            action = integer(tail[13], 0, 4)
        cover = integer(tail[9], 0, 3)
        count = integer(tail[27], 0, 1)
        need(max(row[:8]) <= 400000 and not any(row[2:4] + row[5:8]), 'body')
        if count:
            need(action and phase < 2 and cover & (phase + 1) and row[8] == phase + 1
                 and row[9] == row[11] == 1 and row[10] in (16, 17), 'edge')
        need(not any(row[8 + 4*count:40]), 'unused')
        busy = int(phase == 0 and action in (1, 2))
        used = int(action != 0 and (phase == 0 or (phase == 1 and action <= 2)))
        need(tail == (*CELLS, 0, 0, 3, cover, 1, at // 4 + 1, phase,
                      0 if phase else action, 1, at, at, 0, 1, 0, busy, 3, used,
                      65535, 65535, 65535, 0, count), 'slots')
    return dict(enumerate(fields)), dict(ticks=ticks, gaps=gaps, missing_ack=missing)


def _diff(actual, target, observed, expected):
    paths = sorted(actual.keys() | target.keys())
    size = (len(paths) + 7) // 8
    result = dict(n=len(target), observed_n=len(actual), union=len(paths),
                  observed=observed, expected=expected)
    masks = [bytearray(size) for _ in range(3)]
    for index, path in enumerate(paths):
        missing = path not in actual
        extra = path not in target
        different = missing or extra or actual[path] != target[path]
        for mask, flag in zip(masks, (different, missing, extra)):
            if flag:
                mask[index // 8] |= 1 << (index % 8)
    for mask, name, count in zip(masks, ('diff_bits', 'missing_bits', 'extra_bits'),
                                 ('different', 'missing', 'extra')):
        result[name] = base64.b64encode(mask).decode('ascii')
        result[count] = sum(b.bit_count() for b in mask)
    return emit(result)


def _vector(values, length):
    return [integer(x, 0, 32) for x in array(values, length)]


def _boolean(x):
    need(type(x) is bool, 'boolean')


def _interval(pair, closed=True):
    lo, hi = [fraction(v, closed) for v in array(pair, 2)]
    need(lo <= hi, 'interval')


def _record(q):
    keys(q, 'k stats_k trace pairs roots m support eligible L0 L1 rho h tau Q K')
    k = integer(q['k'], 0, 128)
    cut = integer(q['stats_k'], max(0, k - 1), k)
    trace = array(q['trace'], k)
    if cut < k:
        need(trace[-1] == 255 << 5, 'last WAIT')
    pieces, sources = [], []
    seen, gaps = [0]*4, 0
    for t, word in enumerate(trace):
        integer(word, 0, (1 << 17) - 1)
        act, mask = word & 7, (word >> 5) & 255
        need(act <= 4 and (act or not word & 24), 'action')
        for shift, bit in ((13, 1), (15, 8)):
            code = (word >> shift) & 3
            need(code < 3 and (not code or (act and mask & bit and not word & 16)), 'side')
        if t == cut:
            continue
        if mask != 255:
            gaps |= 1 << t
        lamp, sound = (word >> 13) & 3, word >> 15
        if lamp and sound and mask & 15 == 15:
            i = 2 * (lamp - 1) + sound - 1
            seen[i] |= 1 << t
            pieces.append(4*t + i)
            if not word & 8:
                sources.append(t + 1)
    for item in array(q['pairs'], len(pieces)):
        integer(item, 0, 4*cut - 1)
    sources = sources[-32:]
    for root in array(q['roots'], len(sources)):
        integer(root, 1, cut)
    need(q['pairs'] == pieces and q['roots'] == sources, 'trace roots')
    m = _vector(q['m'], 4)
    totals = _vector(q['support'], 2)
    window = sum(1 << (root - 1) for root in sources)
    need(m == [(bits & window).bit_count() for bits in seen]
         and totals == [sum(m[:2]), sum(m[2:])], 'M size')
    for value in array(q['eligible'], 4):
        _boolean(value)
    for name in ('L0', 'L1', 'rho'):
        fraction(q[name], True)
    # h 的两端乘以原时间分母，直接核已见位和缺测位，不逐段递推。
    for value, bits in zip(array(q['h'], 4), seen):
        lo, hi = array(value, 2)
        need(fraction(lo) * (1 << cut) == bits and
             fraction(hi) * (1 << cut) == (bits | gaps), 'h time')
    for value in array(q['tau'], 4):
        _interval(value)
    if sum(m):
        _interval(q['Q'])
    else:
        need(q['Q'] is None, 'empty')
    for act, row in enumerate(array(q['K'], 5)):
        array(row, 7)
        n, complete, missing, done, blocked = _vector(row[:5], 5)
        hits, actual = _vector(row[5], 5), _vector(row[6], 5)
        need(n == complete + missing == done + blocked and sum(hits) == complete
             and sum(actual) <= done and all(a <= h for a, h in zip(actual, hits)), 'K size')
        samples = [word for word in trace[:cut] if word & 7 == act][-32:]
        need(n == len(samples) and complete == sum((w >> 5) & 255 == 255 for w in samples)
             and blocked == sum(bool(w & 16) for w in samples), 'K time')
    return dict(k=k, stats_k=cut, support=totals, votes=sum(m), pairs=len(q['pairs']),
                opportunities=[r[0] for r in q['K']], done=[r[3] for r in q['K']],
                complete=[r[1] for r in q['K']], gaps=[r[2] for r in q['K']])


def _samples(q, k, many):
    rows = [q['wait']] + (array(q['methods'], 4) if many else [q['method']])
    total = 0
    for i, row in enumerate(rows):
        n, u, hits = _vector(row, 4 if i else 3)[:3]
        need(n + u <= 32 and hits <= n and (not i or row[3] <= hits), 'sample')
        total += n + u
    need(total <= k, 'sample time')
    return dict(complete=[r[0] for r in rows], gaps=[r[1] for r in rows])


def _empty_projection(q, common, k, f):
    keys(q, common + ('m totals raw smooth' if f == 1 else 'm n rho threshold v'))
    need(not any(_vector(q['m'], 4)) and q['why'] == 'empty'
         and q['comparable'] is False and q['result'] is False, 'empty M')
    if f == 1:
        need(not any(_vector(q['totals'], 2)) and q['raw'] == [None, None]
             and q['smooth'] == [None, None], 'empty rows')
    else:
        integer(q['n'], 0, 0)
        fraction(q['v'])
        need(fraction(q['rho']) == 0 and q['threshold'] is None, 'empty gate')
    return dict(k=k, f=f, comparable=False, n=0, support=[0, 0])


def _decision(q):
    common = 'k f mode piece comparable result why '
    k = integer(q.get('k'), 0, 127)
    f = integer(q.get('f'), 0, 3)
    mode = q.get('mode')
    need(mode in ('base', 'flat', 'control') or (not f and mode in ('recent', 'off')), 'mode')
    if mode == 'base' and f in (1, 2) and q.get('piece') is None:
        return _empty_projection(q, common, k, f)
    if f:
        integer(q.get('piece'), 0, 4*k - 1)
    if f == 0:
        keys(q, common + 'root action n')
        n = integer(q['n'], 0, k if mode == 'recent' else min(32, k))
        if n:
            need(mode != 'off', 'lookup')
            integer(q['root'], 1, k)
            if mode == 'recent':
                need(q['piece'] is None, 'recent')
                integer(q['action'], 1, 4)
            else:
                integer(q['piece'], 0, 4*k - 1)
                need(q['action'] is None, 'lookup')
        else:
            need(q['root'] is q['piece'] is q['action'] is None, 'empty')
        if mode == 'off':
            reasons = ('off',)
        elif mode == 'recent':
            reasons = ('recent',) if n else ('empty',)
        else:
            reasons = ('found',) if n else ('empty',)
        info = dict(n=n)
    elif f == 1:
        keys(q, common + 'm totals raw smooth')
        totals = _vector(q['totals'], 2)
        m = _vector(q['m'], 4)
        i = q['piece'] % 4
        need(m[i] and sum(m) <= min(k, 32) and totals ==
             [m[j] + m[j ^ 1] for j in (i, i ^ 2)], 'rows')
        for x, n in zip(array(q['raw'], 2), totals):
            if n:
                fraction(x, True)
            else:
                need(x is None, 'missing row')
        for x in array(q['smooth'], 2):
            fraction(x)
        reasons = ('one_row', 'direction', 'not_strict')
        info = dict(support=totals, n=sum(m))
    elif f == 2 and mode != 'control':
        keys(q, common + 'm n rho threshold v')
        n = integer(q['n'], 1, min(32, k))
        m = _vector(q['m'], 4)
        need(m[q['piece'] % 4] and n == sum(m), 'votes')
        fraction(q['rho'], True)
        fraction(q['v'])
        _interval(q['threshold'])
        reasons = ('one_row', 'not_strict', 'zero_rho', 'uncertain', 'v', 'adopt')
        info = dict(n=n, support=[sum(m[:2]), sum(m[2:])])
    elif f == 2:
        keys(q, common + 'wait methods threshold')
        info = _samples(q, k, True)
        if q['threshold'] is not None:
            need(fraction(q['threshold'], True) in (0, 1), 'binary')
        need((q['threshold'] is None) == (q['result'] is None), 'unknown')
        reasons = ('no_wait', 'no_method', 'uncertain', 'positive', 'not_positive')
    else:
        keys(q, common + 'action wait method m d interval z advantage busy c b afford')
        info = _samples(q, k, False)
        integer(q['action'], 1, 4)
        integer(q['busy'], 1, 2)
        integer(q['m'], 0, 32)
        if all(info['complete']):
            fraction(q['d'])
            _interval(q['interval'])
        else:
            need(q['d'] is q['interval'] is None, 'unknown')
        for name in ('z', 'b', 'c'):
            fraction(q[name])
        _boolean(q['afford'])
        need((q['advantage'] is None) == (q['result'] is None), 'unknown')
        if q['advantage'] is not None:
            _boolean(q['advantage'])
        reasons = ('no_wait', 'no_method', 'uncertain', 'advantage', 'z', 'cost', 'no_hit')
    _boolean(q['comparable'])
    need(q['why'] in reasons, 'reason')
    need((q['result'] is None) == (q['why'] in ('no_wait', 'no_method', 'uncertain')),
         'unknown reason')
    if q['result'] is None:
        need(f >= 2 and not q['comparable'] and q['why'] in ('no_wait', 'no_method', 'uncertain'),
             'unknown result')
    else:
        _boolean(q['result'])
    return dict(k=k, f=f, comparable=q['comparable'], **info)


def _leaves(obj, path=()):
    if type(obj) is dict:
        for name, value in obj.items():
            yield from _leaves(value, path + (name,))
    elif type(obj) is list and obj:
        for i, value in enumerate(obj):
            yield from _leaves(value, path + (i,))
    else:
        yield path, obj


def verify(port, sealed, signed):
    need(type(port) is bytes and port in (b'W', b'R', b'D'), 'port')
    for data in (sealed, signed):
        need(type(data) is bytes and 0 < len(data) <= 4096, 'size')
    if port == b'W':
        need(len(sealed) == len(signed), 'binary length')
        target, expected = _binary(signed, True)
        actual, observed = _binary(sealed, False)
    else:
        a, b = parse(sealed), parse(signed)
        if port == b'R':
            observed, expected = _record(a), _record(b)
        else:
            observed, expected = _decision(a), _decision(b)
            need((a['f'], a['mode']) == (b['f'], b['mode']), 'projection')
            if a['f'] in (1, 2):
                need((a['piece'] is None) == (b['piece'] is None), 'empty projection')
        actual, target = dict(_leaves(a)), dict(_leaves(b))
    return _diff(actual, target, observed, expected)
