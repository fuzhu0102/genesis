"""原始读出与独立同格式签值。只验结构和比较，不生成答案。"""
import base64
import struct
import p3_schema as s


EVIDENCE = 'm totals both l0 l1 raw smooth direction rho'
COMMON = 'op version at reason bits '


def _signed_world(data):
    s.require(len(data) >= 736 and (len(data) - 256) % 480 == 0)
    n = (len(data) - 256) // 120
    header = struct.unpack_from('<128H', data)
    start = header[1]
    s.require(start % 4 == 0 and start + n <= 512)
    s.require(header[:5] == (1, start, n, 3, 2) and not any(header[5:]))
    seen = set()
    for i, row in enumerate(struct.iter_unpack('<8I32B28H', data[256:])):
        t, f = start + i, i % 4
        s.require(max(row[:8]) <= 400000 and row[6] == 0 and row[7] in (0, 200000, 400000))
        tail = row[40:]
        mask = s.num(tail[9], 3)
        if f == 0:
            root, action = s.root(tail[11]), s.num(tail[13], 4)
            s.require(root not in seen)
            seen.add(root)
        event = row[8:12]
        s.require(not any(row[12:40]))
        if any(event):
            s.require(action != 0 and f < 2 and mask & (1 << f))
            s.require(event[0] == f + 1 and event[1] == event[3] == 1 and event[2] in (16, 17))
        busy = int(f == 0 and action in (1, 2))
        occupied = int((not f and action != 0) or (f == 1 and action in (1, 2)))
        s.require(tail == (*s.CELLS, 0, 0, 3, mask, 1, root, f, action if not f else 0,
                           1, t, t, 0, 1, 0, busy, 3, occupied, 65535, 65535, 65535, 0,
                           int(any(event))))


def _world(data):
    # 只看实际长度。残缺字保留原字节，绝不补齐或按实片自述的长度跳读。
    values = {}
    offset = 0
    for width in (2,) * 128 + ((4,) * 8 + (1,) * 32 + (2,) * 28) * 32:
        if offset >= len(data):
            break
        values[len(values)] = data[offset:offset + width]
        offset += width
    ticks, partial = divmod(max(0, len(data) - 256), 120)
    gaps = sum(struct.unpack_from('<H', data, 256 + 120 * i + 82)[0] != 3 for i in range(ticks))
    return values, dict(ticks=ticks, gaps=gaps, partial=partial, short_header=len(data) < 256)


def _proof(q, n):
    s.counts(q['m'], n)
    for total in s.array(q['totals'], 2):
        s.num(total, n)
    s.flag(q['both'])
    s.flag(q['direction'])
    for name in ('l0', 'l1'):
        s.require(s.fraction(q[name]) > 0)
    if q['rho'] is not None:
        s.fraction(q['rho'])
    for p in s.array(q['raw'], 2):
        if p is not None:
            s.fraction(p)
    for p in s.array(q['smooth'], 2):
        s.fraction(p)


def _roots(values, n, minimum=0):
    for root in s.array(values, minimum, n):
        s.root(root)
    s.require(len(set(values)) == len(values))


def _account(a, n):
    total, complete, hits, gap, done, actual_hits, roots = s.array(a, 7)
    for v in a[:6]:
        s.num(v, n)
    _roots(roots, n)
    s.require(total == len(roots) == complete + gap and actual_hits <= hits <= complete
              and actual_hits <= done <= total)
    return a[:6]


def _record(q):
    s.keys(q, 'version cut site shape ledger keys k h writes w local trend last used ' + EVIDENCE)
    s.site(q['site'])
    s.num(q['shape'], 3)
    n = len(s.array(q['ledger'], 1, s.HISTORY))
    s.require(s.num(q['cut'], 511) == 4 * n - 1)
    _proof(q, n)
    s.interval(q['h'])
    for key in ('w', 'local', 'used', 'trend'):
        s.fraction(q[key], -1)
    if q['last'] is not None:
        s.fraction(q['last'], -1)
    segments, sites, pairs, no_r, gaps = set(), set(), 0, 0, 0
    for row in q['ledger']:
        root, place, action, directed, ack, pair, complete, vote, change = s.array(row, 9)
        s.require(s.root(root) not in segments)
        segments.add(root)
        s.site(place)
        s.command(action, directed)
        s.require(s.num(ack, 3, 1) == 1 or (ack == 3 and action != 0))
        if pair is not None:
            s.num(pair, 4)
        s.require(not s.flag(complete) or pair is not None)
        s.flag(vote)
        if change is not None:
            s.fraction(change, -1)
        if pair not in (None, 4):
            pairs += 1
            no_r += int(change is None)
        gaps += int(not complete)
    for item in s.array(q['keys'], 0, s.SITES):
        place, roots = s.array(item, 2)
        s.require(s.site(place) not in sites)
        sites.add(place)
        _roots(roots, n, 1)
        s.require(segments.issuperset(roots))
    _roots(q['writes'], n)
    s.require(segments.issuperset(q['writes']))
    accounts = [_account(a, n) for a in s.array(q['k'], 5)]
    for a in q['k']:
        s.require(segments.issuperset(a[6]))
    return dict(segments=n, gaps=gaps, pairs=pairs, no_r=no_r, writes=len(q['writes']),
                rows=q['totals'], accounts=accounts, no_rows=not q['both'])


def _idle(q, k):
    s.keys(q, COMMON + 'action ref sizes pick menu')
    s.enum(q['reason'], ('free', 'recall', 'empty'))
    s.num(q['menu'], 15)
    s.num(q['action'], 4)
    for count in s.array(q['sizes'], 0, s.SITES):
        s.num(count, k, 1)
    s.require(sum(q['sizes']) <= k)
    if q['ref'] is not None:
        s.ref(q['ref'], k)
    if q['pick'] is not None:
        i, j = s.array(q['pick'], 2)
        s.num(i, len(q['sizes']) - 1)
        s.num(j, q['sizes'][i] - 1)
    return dict(sizes=q['sizes'], menu=q['menu'].bit_count(), recalled=q['ref'] is not None)


def _read(q, k):
    extra = '' if q['op'] == 'direction' else ' h gate used frozen adopt'
    s.keys(q, COMMON + 'ref ' + EVIDENCE + extra)
    s.ref(q['ref'], k)
    _proof(q, k)
    reasons = ('one_row', 'opposed', 'direction')
    counts = dict(rows=q['totals'], no_rows=not q['both'])
    if extra:
        reasons += ('adopt', 'exposure', 'threshold')
        s.interval(q['h'])
        s.fraction(q['used'], -1)
        if q['gate'] is not None:
            a, b = s.array(q['gate'], 2)
            s.require(s.fraction(a, bound=s.DEN**2) <= s.fraction(b, bound=s.DEN**2))
        if q['adopt'] is not None:
            s.flag(q['adopt'])
        if q['frozen'] is not None:
            s.fraction(q['frozen'], -1)
        counts.update(unknown=q['adopt'] is None, no_gate=q['gate'] is None)
    s.enum(q['reason'], reasons)
    return counts


def _pay(q, k):
    s.keys(q, COMMON + 'ref frozen choice wait methods z b')
    s.enum(q['reason'], ('pay', 'unpaid', 'empty', 'unknown'))
    s.ref(q['ref'], k)
    s.fraction(q['frozen'], -1)
    if q['methods']:
        s.draw(q['z'])
        s.draw(q['b'])
    else:
        s.require(q['z'] is None and q['b'] is None)
    s.num(q['choice'], 4)
    wait = _account(q['wait'], k)
    methods, seen, unknown = [], set(), 0
    rows = s.array(q['methods'], 1) if q['op'] == 'one' else s.array(q['methods'], 0, 4)
    for item in rows:
        s.keys(item, 'action account m c d limit eligible why')
        action = s.num(item['action'], 4, 1)
        s.require(action not in seen)
        seen.add(action)
        a = _account(item['account'], k)
        s.num(item['m'], k)
        s.fraction(item['c'])
        s.fraction(item['limit'], bound=s.DEN**2)
        if item['d'] is not None:
            s.interval(item['d'])
        if item['eligible'] is not None:
            s.flag(item['eligible'])
        else:
            unknown += 1
        s.enum(item['why'], ('unsafe', 'safety', 'repeat', 'wait', 'unmeasured', 'no_hit',
                             'advantage', 'cost', 'gap', 'ok'))
        methods.append([action, *a, item['m']])
    return dict(wait=wait, methods=methods, unknown=unknown, no_wait=wait[1] == 0)


def _decision(q):
    op = q.get('op')
    k, f = divmod(s.num(q.get('at'), 4 * s.HISTORY + 3), 4)
    specs = {'idle': (0, (1, 3, 13)), 'hold': (f, (0,)), 'slot': (0, (0,)),
             'direction': (1, (0,)), 'adopt': (2, (0, 16)), 'fixed': (2, (0, 16)),
             'pay': (3, (0, 96)), 'one': (3, (96,))}
    phase, bits = specs[s.enum(op, specs)]
    s.require(phase == f and s.num(q.get('bits'), 127) in bits)
    if op == 'idle':
        return _idle(q, k)
    if op == 'hold':
        s.keys(q, COMMON + 'action')
        s.enum(q['reason'], ('intent', 'cooldown', 'released', 'rest', 'empty', 'unsupported',
                             'declined', 'unknown'))
        action = s.num(q['action'], 4)
        reason = q['reason']
        if reason == 'intent':
            s.require(f == 0 and action != 0)
        else:
            s.require(f > 0 and action == 0)
            if reason == 'cooldown':
                s.require(f == 1)
            if reason in ('declined', 'unknown'):
                s.require(f == 3)
            if reason == 'unsupported':
                s.require(f >= 2)
        return dict(unknown=reason == 'unknown')
    if op == 'slot':
        s.keys(q, COMMON + 'refs p favored consumed contact complete observed')
        s.enum(q['reason'], ('choice', 'gaze', 'spent', 'uniform'))
        for ref in s.array(q['refs'], 2):
            s.ref(ref, k)
        if q['favored'] is not None:
            s.num(q['favored'], 1)
        for key in ('consumed', 'contact', 'complete', 'observed'):
            s.flag(q[key])
        for p in s.array(q['p'], 2):
            s.fraction(p)
        return dict(items=2, observed=q['observed'])
    if op in ('pay', 'one'):
        return _pay(q, k)
    return _read(q, k)


def _leaves(value, path, result):
    # 依据字段角色标出分数，不能把两项分母、索引或根表误折成一个数。
    if type(value) is list and (path[-1] in ('l0', 'l1', 'rho', 'last', 'trend', 'w', 'local',
                                             'used', 'frozen', 'c', 'limit', 'z', 'b')
                                or (len(path) > 1 and path[-2] in ('p', 'raw', 'smooth', 'h', 'gate', 'd'))
                                or (path[0] == 'ledger' and len(path) == 3 and path[-1] == 8)):
        result[path] = ('fraction', tuple(value))
    elif type(value) is dict and value:
        for key, child in value.items():
            _leaves(child, path + (key,), result)
    elif type(value) is list and value:
        for i, child in enumerate(value):
            _leaves(child, path + (i,), result)
    else:
        result[path] = (type(value), value)


def _json(port, raw):
    q = s.load(raw)
    s.enum(q.get('version'), s.VERSIONS)
    summary = _record(q) if port == b'R' else _decision(q)
    leaves = {}
    _leaves(q, (), leaves)
    return leaves, summary, q.get('op')


def _compare(actual, expected):
    paths = sorted(actual.keys() | expected.keys())
    out = dict(n=len(expected), actual_n=len(actual), union=len(paths))
    for count, key in (('different', 'bits'), ('missing', 'missing_bits'), ('extra', 'extra_bits')):
        bitmap = bytearray((len(paths) + 7) // 8)
        total = 0
        for i, path in enumerate(paths):
            if count == 'missing':
                hit = path not in actual
            elif count == 'extra':
                hit = path not in expected
            else:
                hit = path not in actual or path not in expected or actual[path] != expected[path]
            if hit:
                total += 1
                bitmap[i // 8] |= 1 << (i % 8)
        out[count] = total
        out[key] = base64.b64encode(bitmap).decode('ascii')
    return out


def verify(port, sealed, signed):
    s.require(s.blob(port) in (b'W', b'R', b'D'))
    s.blob(sealed)
    s.blob(signed)
    if port == b'W':
        _signed_world(signed)
        expected, right = _world(signed)
        actual, left = _world(sealed)
    else:
        expected, right, op = _json(port, signed)
        actual, left, query = _json(port, sealed)
        s.require(op == query)
    result = _compare(actual, expected)
    result.update(port=port.decode('ascii'), sealed_bytes=len(sealed), signed_bytes=len(signed),
                  observed=left, expected=right)
    return s.emit(result)
