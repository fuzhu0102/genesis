"""R：只读单一前境、单一视点的已交付前缀，按实际拍重切。"""
from collections import defaultdict, deque
from fractions import Fraction

from schema import array, boolean, check_schedule, choice, emit, integer, must, parse, require_keys

BLOCK_ACTIONS = ('PLACE', 'RECOVER')
MASK = {'L': 1, 'S': 2, 'G': 4}


def _visible(q, cut, scope):
    frames, versions = {}, {}
    for f in array(q['frames'], 1, 1024):
        require_keys(f, 't seen rev cover over events T')
        t = integer(f['t'], 0, cut)
        integer(f['seen'], t, cut)
        rev = integer(f['rev'])
        mask = integer(f['cover'], 0, scope)
        must(not mask & ~scope, 'scope')
        over = boolean(f['over'])
        if f['T'] is not None:
            integer(f['T'], 0, 2)
        events = array(f['events'], 0, 8)
        must(not over or not events, 'overload')
        for item in events:
            ch, side = array(item, 2, 2)
            choice(ch, MASK)
            must(mask & MASK[ch], 'hidden event')
            if side is not None:
                integer(side, 0, 1)
        # 同版重投可换送达拍，不能换帧内容。更正永远按整帧覆盖。
        content = (mask, over, events, f['T'])
        must(versions.setdefault((t, rev), content) == content, 'revision conflict')
        if t not in frames or rev > frames[t]['rev']:
            frames[t] = f
    must(len(frames) == cut + 1, 'missing world tick')
    return [frames[t] for t in range(cut + 1)]


def _receipt(cmd, row, cut):
    # 本投影只接收已交付的终态。按钮只尝试一拍，搬动须显式给实做止拍。
    at = cmd['at']
    moving = cmd['action'] in BLOCK_ACTIONS
    must(len(row) == (5 if moving else 3), 'receipt fields')
    delivered = integer(row[1], at, cut)
    status = choice(row[2], ('DONE', 'BLOCKED', 'REJECTED'))
    last = None if status == 'REJECTED' else at
    persists = False
    if moving:
        last, persists = row[3], boolean(row[4])
        if status == 'REJECTED':
            must(last is None, 'no attempt')
        else:
            integer(last, at, min(at+1, delivered))
            must(status != 'DONE' or last == at+1, 'incomplete action')
        must(not persists or status == 'DONE', 'no change')
    return delivered, (status, last, persists)


def _influence(cmd, receipt, cut):
    # 两沿的来源并集和等待段共用同一个含端点上界。
    if receipt is None:
        return None, cut, 'ack'
    status, last, persists = receipt
    if status == 'REJECTED':
        return status, -1, None
    if persists:
        return status, cut, 'persists'
    if cmd['bound'] is None:
        return status, cut, 'bound'
    return status, last + cmd['bound'], None


def _roots(q, cut):
    count = cut//4 + 1
    commands = array(q['commands'], count, count)
    by_id = {}
    for k, cmd in enumerate(commands):
        must(type(cmd) is dict, 'command')
        moving = cmd.get('action') in BLOCK_ACTIONS
        fields = 'root at action purpose affects bound'
        require_keys(cmd, fields if moving else fields+' persists')
        root = integer(cmd['root'], 1, 128)
        must(root not in by_id, 'duplicate request')
        by_id[root] = cmd
        integer(cmd['at'], 4*k, 4*k)
        action = choice(cmd['action'], ('WAIT', 'B0', 'B1', *BLOCK_ACTIONS))
        choice(cmd['purpose'], ('free', 'aim', 'probe'))
        integer(cmd['affects'], 0, 7)
        if cmd['bound'] is not None:
            integer(cmd['bound'], 0, 3)
        if not moving:
            must(not boolean(cmd['persists']), 'static command')
        if action == 'WAIT':
            must(cmd['affects'] == 0 and cmd['purpose'] == 'free'
                 and cmd['bound'] == 0, 'wait')
        else:
            must(cmd['affects'] != 0, 'scope')
    ack, arrival = {}, {}
    for row in array(q['receipts']):
        name = integer(array(row, 3, 5)[0], 1, 128)
        must(name in by_id and by_id[name]['action'] != 'WAIT', 'unknown ack')
        delivered, record = _receipt(by_id[name], row, cut)
        must(ack.setdefault(name, record) == record, 'ack conflict')
        arrival[name] = min(arrival.get(name, delivered), delivered)
    check_schedule((cmd['at'], arrival.get(cmd['root']))
                   for cmd in commands if cmd['action'] != 'WAIT')
    effects = {root: _influence(cmd, ack.get(root), cut)
               for root, cmd in by_id.items() if cmd['action'] != 'WAIT'}
    return commands, effects, arrival


def _cut(frames, scope):
    waiting, pairs, alone, breaks, damaged = [], [], [], [], set()
    carried = set()
    for t, f in enumerate(frames):
        if t % 4 == 0 and waiting:
            carried.add(t//4)
        events = f['events']
        if (f['over'] or f['cover'] != scope or len(events) > 1
                or (events and events[0][1] is None)):
            breaks.append([t, f['cover'], f['over'], events])
            damaged.add(t//4)
            damaged.update(start//4 for start, _, _ in waiting)
            waiting.clear()
            continue
        if events:
            ch, side = events[0]
            for i, (start, old, value) in enumerate(waiting):
                if old != ch:
                    waiting.pop(i)
                    key = old + ch + ('1' if t-start == 1 else '2')
                    pairs.append([start, t, key, f'{value}{side}', start//4])
                    break
            else:
                waiting.append((t, ch, side))
        while waiting and waiting[0][0] + 3 <= t:
            alone.append(waiting.pop(0)[0])
    return pairs, alone, [item[0] for item in waiting], breaks, damaged, carried


def _source(pair, commands, effects):
    start, end, key, _, owner = pair
    roots, reasons, mixed = [], set(), False
    for k, cmd in enumerate(commands):
        at = cmd['at']
        if at > end:
            break
        if cmd['action'] == 'WAIT':
            continue
        _, until, reason = effects[cmd['root']]
        if not any(at <= tick <= until
                   and cmd['affects'] & MASK[channel]
                   for tick, channel in ((start, key[0]), (end, key[1]))):
            continue
        # 引用段序，不输出可改名的局部根。每个完整对只判一次。
        roots.append(k)
        if reason:
            reasons.add(reason)
        if cmd['purpose'] != 'free':
            reasons.add('directed')
        mixed |= reason is not None or k != owner
    for reason in ('ack', 'persists', 'bound'):
        if reason in reasons:
            return ['pending', reason, roots], mixed
    if 'directed' in reasons:
        return ['out', 'directed', roots], mixed
    return ['in', 'clear', roots], mixed


def _frac(f):
    return [f.numerator, f.denominator]


def _exposure(complete, gaps, observed):
    lo = hi = Fraction(0)
    for k in range(complete):
        seen = k in observed
        lo = (lo + seen)/2
        hi = (hi + (seen or k in gaps))/2
    return [_frac(lo), _frac(hi)]


def summary(raw):
    q = parse(raw)
    require_keys(q, 'cut scope frames commands receipts')
    cut = integer(q['cut'], 0, 511)
    scope = integer(q['scope'], 1, 7)
    commands, effects, arrival = _roots(q, cut)
    frames = _visible(q, cut, scope)
    pairs, alone, pending, breaks, damaged, carried = _cut(frames, scope)
    # h 按后沿发生段。断点不倒推上段暴露，K 原根仍需标缺。
    gaps = {t//4 for t, *_ in breaks}
    votes = []
    waiting = {t//4 for t in pending}
    book = []
    last_busy = -1
    for k, cmd in enumerate(commands):
        actual, until, _ = effects.get(cmd['root'], ('WAIT', -1, None))
        # 截点晚到的确认能补原根，但不能倒改段首为何必须等待。
        mixed = k in carried or cmd['at'] <= last_busy
        book.append({'state': 'none', 'actual': actual, 'mixed': mixed, 'hits': {}})
        if cmd['action'] != 'WAIT':
            last_busy = max(last_busy, arrival.get(cmd['root'], cut))
            if cmd['affects'] & scope:
                last_busy = max(last_busy, until)

    windows = defaultdict(lambda: deque(maxlen=32))
    exposure, weights = defaultdict(set), {}
    for pair in pairs:
        start, end, key, shape, owner = pair
        row = book[owner]
        if row['hits'].setdefault(key, shape) != shape:
            row['mixed'] = True
        vote, mixed = _source(pair, commands, effects)
        votes.append(vote)
        row['mixed'] |= mixed
        if end//4 != owner:
            book[end//4]['mixed'] = True
        if vote[0] == 'in':
            windows[key].append(int(shape, 2))
        spec = key + ':' + shape
        exposure[spec].add(end//4)
        old, new = frames[end-1]['T'], frames[end]['T']
        if old is not None and new is not None:
            weights[spec] = (weights.get(spec, 0) + Fraction(old-new, 2))/2

    for k, row in enumerate(book):
        if k in damaged:
            row['state'] = 'missing'
        elif k in waiting or 4*k+3 > cut:
            row['state'] = 'pending'
        elif row['hits']:
            row['state'] = 'pair'
        row['confirmed'] = row['actual'] is not None
        row['comparable'] = (row['confirmed'] and not row['mixed']
                             and row['state'] in ('none', 'pair'))

    counts = {key: [seq.count(i) for i in range(4)] for key, seq in windows.items()}
    completed = (cut+1)//4
    return emit({'cut': cut, 'scope': scope, 'temperature': [f['T'] for f in frames],
                 'breaks': breaks, 'votes': votes, 'pairs': pairs,
                 'isolated': alone, 'pending': pending,
                 'k': book, 'm': counts,
                 'two_rows': any(a+b and c+d for a, b, c, d in counts.values()),
                 'h': {key: _exposure(completed, gaps, seen)
                       for key, seen in exposure.items()},
                 'unseen_h': _exposure(completed, gaps, set()),
                 'w': {key: _frac(f) for key, f in weights.items()}})
