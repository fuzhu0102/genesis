"""D。一次只答一种静态问题。不读取物理带或核对端后果。"""
from fractions import Fraction

from schema import array, boolean, choice, emit, integer, must, require_keys
from p1_base import (ARMS, DIRECTIONS, METHODS, STATES, UNIT, advance, body, cold,
                     evidence, frac, number, obstacle, read, temp, totals, view)


def _effort(q, at):
    require_keys(q, 'op at method request L')
    must(at == 0, 'start')
    method = choice(q['method'], ('full', 'short'))
    act = choice(q['request'], ('WAIT', 'STEP', 'JUMP', 'REST'))
    length = {'WAIT': 0, 'STEP': 2, 'JUMP': 3, 'REST': 4}[act]
    load = integer(q['L'], 0, UNIT)
    bound = UNIT//2
    control = load
    peak = load
    head = tail = baseline = raw = 0
    # 固定的强制表，前三拍消融在第三拍截断，完整表保留第十四拍。
    end = 3 if method == 'short' else 14
    for i in range(end):
        step = act if i < length else 'WAIT'
        load = advance([0, 0, 0, 0, 0, load, 0, 0], step, True, 0)[5]
        control = max(0, control-8000)
        peak = max(peak, load)
        x, y = max(0, load-bound), max(0, control-bound)
        if i < 3:
            head += x
        else:
            tail += x
        baseline += y
        raw += max(0, x-y)
    c = min(Fraction(1), max(Fraction(raw, UNIT), Fraction(length, 4)))
    return dict(method=method, request=act, end=end, head=frac(Fraction(head, UNIT)),
                tail=frac(Fraction(tail, UNIT)), baseline=frac(Fraction(baseline, UNIT)),
                raw=frac(Fraction(raw, UNIT)), c=frac(c), peak=peak, final=load,
                recovered=max(load, control) <= bound, released=load <= 160000,
                safe=peak <= bound)


def _motion(q, at):
    require_keys(q, 'op at request state view supply receipt')
    request = choice(q['request'], ('STEP', 'JUMP', 'DRINK', 'EAT'))
    state = body(q['state'])
    scene = view(q['view'])
    supply = boolean(q['supply'])
    actual = status = None
    spent = moved = 0
    if at == 0:
        must(q['receipt'] is None, 'future receipt')
        reason = obstacle(request, scene, supply)
        if reason == 'ok':
            load = state[5]
            for _ in range({'STEP': 2, 'JUMP': 3}.get(request, 1)):
                load = advance([0, 0, 0, 0, 0, load, 0, 0], request, True, 0)[5]
                if load > 200000:
                    reason = 'fatigue'
        chosen = request if reason == 'ok' else 'WAIT'
    else:
        must(at == (2 if request == 'STEP' else 1), 'motion cut')
        chosen = 'WAIT'
        if q['receipt'] is None:
            reason = 'pending'
            spent = moved = None
        else:
            delivered, status, spent, moved, actual = array(q['receipt'], 5, 5)
            integer(delivered, 0, at-1)
            choice(status, (*STATES[:3], 'BUSY'))
            integer(spent, 0, delivered+1)
            integer(moved, 0, 2)
            if status == 'REJECTED':
                must(spent == 0 and actual is None, 'rejected')
            elif actual == 'WAIT':
                must(status == 'DONE' and spent == 0 and request == 'JUMP', 'substitution')
            elif actual != request:
                raise ValueError('actual action')
            elif status == 'BLOCKED':
                must(spent > 0 and request in ('STEP', 'JUMP'), 'no attempt')
            elif status == 'BUSY':
                must(request == 'JUMP' and spent == 1, 'busy')
                chosen = 'MORE'
            else:
                must(request != 'JUMP' and spent == at, 'premature')
            must(moved == int(request == 'STEP' and status == 'DONE'), 'displacement')
            reason = 'substitute' if actual == 'WAIT' else status.lower()
    # 只预测已知的七个分量，未来天气不进入快照。
    effective = request if chosen == 'MORE' else chosen
    nxt = advance(state, effective, True, 0)[:7]
    return dict(request=request, choice=chosen, reason=reason, spent=spent,
                actual=actual, moved=moved, confirmed=status is not None, current=state, next=nxt)


def _care(q, at):
    require_keys(q, 'op at method stage state trace old ways prior')
    method = choice(q['method'], ('active', 'late'))
    stage = choice(q['stage'], ('before', 'after'))
    state = body(q['state'])
    trace = array(q['trace'], at, at)
    must(at > 0 and (stage == 'before' or at >= 2), 'history')
    facts = cold(trace)
    t = facts['current']
    must(t is None or state[7] == t*200000, 'current T')
    prior = temp(q['prior'])
    must(stage == 'after' or prior is None, 'prior')
    forecast = None
    if prior is not None and trace[-2] is not None:
        forecast = frac(Fraction(trace[-2]-prior, 2))
    # 本地短路线。old 从近到远，最多两条同前境真实缓解记录。
    old = {}
    for item in array(q['old'], 0, 2):
        direction, steps, fresh = array(item, 3, 3)
        choice(direction, DIRECTIONS)
        must(direction not in old, 'duplicate path')
        old[direction] = (integer(steps, 1, 8), boolean(fresh))
    ways = {}
    for item in array(q['ways'], 0, 3):
        direction, clear, roof, inspect = array(item, 4, 4)
        choice(direction, DIRECTIONS)
        must(direction not in ways, 'duplicate direction')
        for flag in (clear, roof):
            if flag is not None:
                boolean(flag)
        ways[direction] = (clear, roof, boolean(inspect))
    result = dict(method=method, stage=stage, choice='KEEP', checked=False,
                  direction=None, discarded=[], usable=[], eta=None, expected=None,
                  prior=prior, forecast=forecast, real=facts['relief'], care=facts['care'], cold=facts['cold'])
    uncertain = t is None or (t == 1 and None in trace[-4:])
    if (uncertain or min(state[:2]) <= 220000 or state[4] >= 240000
            or state[5] > 200000):
        return dict(result, choice='STOP')
    if not facts['care']:
        return result
    if method == 'late':
        return dict(result, choice='STOP')
    result['checked'] = True
    routes, looks = [], []
    slack = min((state[0]-160000)//80, (state[1]-160000)//80,
                (280000-state[4])//40) - 4
    for rank, direction in enumerate(DIRECTIONS):
        if direction not in ways:
            continue
        clear, roof, inspect = ways[direction]
        steps, fresh = old.get(direction, (1, False))
        if clear is False or roof is False:
            if direction in old:
                result['discarded'].append(direction)
            continue
        # 可见的当前遮蔽优先于旧路；遮蔽可见时只需走至近格。
        distance = 1 if roof is True else steps
        turns = int(direction != 'F')
        eta = 2*distance + turns
        if eta > slack or state[5]+distance*8000 > 200000:
            continue
        if clear is True and (roof is True or fresh):
            routes.append((eta, rank, direction))
        elif inspect and stage == 'before' and t != 2 and eta+1-turns <= slack:
            looks.append((eta+1-turns, rank, direction))
    result['usable'] = [x[2] for x in sorted(routes)]
    if routes:
        eta, _, direction = min(routes)
        result.update(choice='GO', direction=direction, eta=eta,
                      expected=frac(Fraction(t, 2)))
    elif looks:
        _, _, direction = min(looks)
        result.update(choice='LOOK', direction=direction)
    else:
        result['choice'] = 'HELP'
    return result


def _offset(q, at):
    require_keys(q, 'op at scope safe b c w trace')
    must(at > 0, 'no history')
    trace = array(q['trace'], at, at)
    facts = cold(trace)
    scope = choice(q['scope'], ('independent', 'possible', 'unknown'))
    safe = boolean(q['safe'])
    b, c, w = number(q['b'], 0), number(q['c'], 0), number(q['w'])
    must(b < 1, 'draw')
    gate = scope == 'independent' and safe
    limit = min(Fraction(1), max(Fraction(0), b+(w if gate else 0)))
    return dict(gate=gate, care=facts['care'], limit=frac(limit), w=frac(w),
                passes=safe and c < limit)


def _support(rows):
    n, complete, s = totals(rows)
    return [n, complete, s, n-complete, sum(r[3] == 'lot' for r in rows),
            sum(r[4] is not None for r in rows)]


def _predict(q, at):
    require_keys(q, 'op at request method temp ledger')
    method = choice(q['method'], METHODS)
    act = choice(q['request'], ARMS)
    h = temp(q['temp'])
    must(at % 4 == 0, 'pre-request cut')
    rows = evidence(q['ledger'], at//4)
    scope = [r for r in rows if r[1] == h and h is not None]
    own = _support([r for r in scope if r[2] == act])
    other = _support([r for r in scope if r[2] != act])
    reason = 'ok'
    if h is None or any(r[1] is None for r in rows):
        reason = 'context'
    elif min(own[0], other[0]) == 0:
        reason = 'coverage'
    elif any(r[3] != 'lot' for r in scope):
        reason = 'source'
    # 已测温度与实做吻合分开判断。两侧总账均保留，不能只取成功行。
    elif any(r[4] is not None and r[4] != 'DONE' for r in scope):
        reason = 'mismatch'
    elif any(r[4] is None for r in scope):
        reason = 'unconfirmed'
    elif own[3] or other[3]:
        reason = 'missing'
    elif method == 'unknown':
        reason = 'unknown'
    mu = None
    if reason == 'ok':
        n, s = own[1], number(own[2], 0, 128)
        if method == 'pool':
            n += other[1]
            s += number(other[2], 0, 128)
        mu = frac(s/n)
    return dict(method=method, request=act, temp=h, own=own, other=other,
                valid=mu is not None, mu=mu, reason=reason)


def _sound(q, at):
    require_keys(q, 'op at temp ledger')
    must(at and at % 4 == 0, 'sound cut')
    h = temp(q['temp'])
    rows = [r for r in evidence(q['ledger'], at//4) if r[1] == h and h is not None]
    cells = [totals([r for r in rows if r[2] == arm and r[6] == heard])
             for arm in ARMS for heard in (1, 0, None)]
    # 可读声音不是独立分配的证明。本口没有外部干预凭证。
    reason = 'unidentified'
    if not rows or any(r[5] is None or r[6] is None for r in rows):
        reason = 'missing'
    elif any(cells[i][0] == 0 for i in (0, 1, 3, 4)):
        reason = 'no_overlap'
    return dict(cells=cells, effect=None, valid=False, reason=reason)


def decide(raw):
    q = read(raw)
    methods = {'effort': _effort, 'motion': _motion, 'care': _care, 'offset': _offset,
               'predict': _predict, 'sound': _sound}
    op = choice(q.get('op'), methods)
    at = integer(q.get('at'), 0, 512)
    return emit(dict(op=op, at=at, **methods[op](q, at)))
