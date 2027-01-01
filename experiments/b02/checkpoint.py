"""有限的匿名记录变换；只用当前前缀判断，不读取实际存档。"""
from itertools import combinations, permutations
import json


FIELDS = ('wire', 'got', 'pos', 'phase', 'allow', 'owner')


def snapshot(prefix):
    drawn = [x[1] for x in prefix if x.startswith('r')]
    values = dict(zip(drawn, (7, 3)))
    delivered = [x[1] for x in prefix if x.startswith('d')]
    wire = tuple((k, values[k]) for k in drawn if k not in delivered)
    got = tuple((k, values[k]) for k in delivered)
    allow = 'cancel' not in prefix
    eligible = tuple(k for k, v in got if v >= 5 and (k != 'A' or allow))
    pending = 'lock' not in prefix
    owner = eligible[0] if eligible and not pending else 'store'
    state = dict(wire=wire, got=got, pos=len(drawn), phase=len(prefix), allow=allow, owner=owner)
    return state, (len(drawn), wire, got, allow, eligible, owner), pending


def enumerate_fields(optional):
    rows = []
    for extra in ([('cancel',), ()] if optional else [('cancel',)]):
        for seq in permutations(('rA', 'dA', 'rB', 'dB') + extra):
            if any(seq.index('r'+k) > seq.index('d'+k) for k in 'AB'):
                continue
            order = seq + ('lock',)
            rows.extend(snapshot(order[:i]) for i in range(len(order)+1))

    def minima(schedule):
        kept = []
        for n in range(len(FIELDS)+1):
            for keys in combinations(FIELDS, n):
                seen = {}
                for state, now, pending in rows:
                    key = tuple(state[k] for k in keys)
                    target = (now, pending) if schedule else now
                    if seen.setdefault(key, target) != target:
                        break
                else:
                    if not any(old.issubset(keys) for old in kept):
                        kept.append(set(keys))
        if not all({'wire', 'got'} <= x for x in kept):
            raise AssertionError('有无需两份清单的方案，应重审结论')
        return {'+'.join(k for k in FIELDS[2:] if k in x) for x in kept}
    return len(rows), minima(False), minima(True)


def claim(order, rule):
    """一次消费假设查验与占用不可分；只测同轮竞争。"""
    grants, read = [], {}
    for who, op in order:
        if op == 'r':
            read[who] = rule == 'local' or not grants
        elif read.pop(who, False) and (rule != 'once' or not grants):
            grants.append(who)
    return grants


def inbox(events, once=False):
    """初始已回执；维护事件不推进世界位次。一次性接收为给定前提。"""
    holders = {'upstream', 'old'}
    entered = done = closed = False
    for event in events:
        if event == 'slot':
            if closed:
                return 'invalid'
            entered = True
        elif event == 'close':
            if not entered:
                return 'invalid'
            if not done:
                return 'wait'
            closed = True
        elif event in ('take', 'retry'):
            if holders & {'old', 'upstream', 'stable'}:
                holders.add('cache')
        elif event == 'crash':
            holders.discard('cache')
        elif event == 'persist':
            if 'cache' in holders:
                holders.add('stable')
        elif event in ('release', 'retire'):
            if done or 'stable' in holders:
                holders.discard('old' if event == 'retire' else 'upstream')
        else:
            raise ValueError(event)
        if entered and not done and (not once or event == 'slot'):
            done = bool(holders & {'cache', 'stable'})
    return 'done' if closed else 'wait'


def counts():
    total = first = ready = waiting = retried = 0
    for order in permutations(('release', 'retire', 'take', 'retry', 'persist', 'crash', 'slot')):
        total += 1
        first += inbox(order + ('close',), once=True) == 'done'
        state = inbox(order + ('close',))
        ready += state == 'done'
        waiting += state == 'wait'
        retried += inbox(order + ('retry', 'close')) == 'done'
    return total, first, ready, waiting, retried


def decisions(events, cut):
    """单项已接纳的提醒；允许交货和取消提醒是两条独立记录。"""
    state = dict(notice=True, offered=0, permit=False, shipped=False)
    for i in range(len(events)+1):
        if i == cut:
            state = json.loads(json.dumps(state))
        if i == len(events):
            break
        event = events[i]
        if event == 'offer':
            if state['notice'] and not state['offered']:
                state['offered'] += 1
        elif event == 'stop_notice':
            state['notice'] = False
        elif event in ('allow', 'defer', 'refuse'):
            state['permit'] = event == 'allow'
        elif event == 'ship':
            if state['permit']:
                state.update(shipped=True, permit=False)
        else:
            raise ValueError(event)
    return state['offered'], state['shipped']
