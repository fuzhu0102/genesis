"""V 的 R/D 字段白名单。只规范化已给出的分数，不产生预期。"""
from schema import array, boolean, choice, integer, must, require_keys
from p1_base import ACTIONS, ARMS, DIRECTIONS, METHODS, UNIT, body, evidence, number, temp


def _amount(c):
    n = integer(c[0], 0, 128)
    complete = integer(c[1], 0, n)
    c[2] = number(c[2], 0, complete)
    if len(c) > 3:
        integer(c[3], n-complete, n-complete)
    return n


def _arm(a):
    n = _amount(array(a, 6, 6))
    for count in array(a[4], 2, 2):
        integer(count, 0, n)
    must(sum(a[4]) == n, 'source count')
    for cell in array(a[5], 4, 4):
        _amount(array(cell, 3, 3))


def visible(x):
    op = choice(x.get('op'), ('thermal', 'history'))
    fields = 'op cut cold care relief measured current '
    suffix = 'trace' if op == 'thermal' else 'ledger stats pairs gaps silent writes w'
    require_keys(x, fields+suffix)
    size = integer(x['cut'], 0, 511)+1
    integer(x['cold'], 0, size)
    boolean(x['care'])
    must(boolean(x['measured']) == (temp(x['current']) is not None), 'mask')
    if x['relief'] is not None:
        x['relief'] = number(x['relief'])
    if op == 'thermal':
        for t in array(x['trace'], size, size):
            temp(t)
        return dict(ticks=size, missing=x['trace'].count(None))
    must(size % 4 == 0, 'cut')
    rows = evidence(x['ledger'], size//4)
    for key in ('pairs', 'gaps', 'silent', 'writes'):
        integer(x[key], 0, len(rows))
    x['w'] = number(x['w'])
    seen = set()
    for row in array(x['stats'], 1, 4):
        key, a, b = array(row, 3, 3)
        must(temp(key) not in seen, 'duplicate stratum')
        seen.add(key)
        _arm(a)
        _arm(b)
    must(seen == {r[1] for r in rows}, 'strata')
    return dict(ticks=size, opportunities=len(rows), missing=sum(r[5] is None for r in rows),
                unconfirmed=sum(r[4] is None for r in rows), gaps=x['gaps'],
                pairs=x['pairs'], writes=x['writes'])


def _predict(x):
    require_keys(x, 'op at method request temp own other valid mu reason')
    choice(x['method'], METHODS)
    choice(x['request'], ARMS)
    temp(x['temp'])
    choice(x['reason'], ('ok', 'missing', 'source', 'context', 'coverage', 'unknown',
                         'mismatch', 'unconfirmed'))
    for side in ('own', 'other'):
        row = array(x[side], 6, 6)
        n = _amount(row)
        for v in row[4:]:
            integer(v, 0, n)
    must(boolean(x['valid']) == (x['mu'] is not None), 'prediction mask')
    if x['valid']:
        x['mu'] = number(x['mu'], 0)
    return dict(own=x['own'][:2]+x['own'][3:], other=x['other'][:2]+x['other'][3:],
                valid=x['valid'])


def _care(x):
    require_keys(x, 'op at method stage choice checked direction discarded usable eta '
                    'expected prior forecast real care cold')
    choice(x['stage'], ('before', 'after'))
    choice(x['method'], ('active', 'late'))
    choice(x['choice'], ('KEEP', 'STOP', 'GO', 'LOOK', 'HELP'))
    boolean(x['checked'])
    boolean(x['care'])
    integer(x['cold'], 0, x['at'])
    temp(x['prior'])
    if x['direction'] is not None:
        choice(x['direction'], DIRECTIONS)
    for key in ('discarded', 'usable'):
        for d in array(x[key], 0, 3):
            choice(d, DIRECTIONS)
        must(len(x[key]) == len(set(x[key])), 'direction')
    if x['eta'] is not None:
        integer(x['eta'], 1, 17)
    for key in ('expected', 'real', 'forecast'):
        if x[key] is not None:
            x[key] = number(x[key])
    return dict(usable=len(x['usable']), discarded=len(x['discarded']))


def decision(x):
    op = choice(x.get('op'), ('predict', 'motion', 'effort', 'care', 'offset', 'sound'))
    at = integer(x.get('at'), 0, 512)
    if op == 'predict':
        must(at % 4 == 0, 'cut')
        return _predict(x)
    if op == 'care':
        return _care(x)
    if op == 'effort':
        require_keys(x, 'op at method request end head tail baseline raw c peak final '
                        'recovered released safe')
        choice(x['method'], ('full', 'short'))
        choice(x['request'], ACTIONS[:4])
        must(integer(x['end'], 3, 14) in (3, 14), 'end')
        for key in ('head', 'tail', 'baseline', 'raw', 'c'):
            x[key] = number(x[key], 0, 1 if key == 'c' else 14)
        for key in ('peak', 'final'):
            integer(x[key], 0, UNIT)
        for key in ('recovered', 'released', 'safe'):
            boolean(x[key])
        return dict(ticks=x['end'])
    if op == 'motion':
        require_keys(x, 'op at request choice reason spent moved confirmed current next actual')
        choice(x['request'], ('STEP', 'JUMP', 'DRINK', 'EAT'))
        if x['actual'] is not None:
            choice(x['actual'], ('STEP', 'JUMP', 'DRINK', 'EAT', 'WAIT'))
        choice(x['choice'], ('STEP', 'JUMP', 'DRINK', 'EAT', 'WAIT', 'MORE'))
        choice(x['reason'], ('ok', 'unknown', 'blocked', 'fatigue', 'pending',
                             'rejected', 'done', 'busy', 'substitute'))
        boolean(x['confirmed'])
        for key in ('spent', 'moved'):
            if x[key] is not None:
                integer(x[key], 0, 2)
        body(x['current'])
        body(array(x['next'], 7, 7)+[0])
        return dict(confirmed=x['confirmed'])
    if op == 'offset':
        require_keys(x, 'op at gate care limit w passes')
        for key in ('gate', 'care', 'passes'):
            boolean(x[key])
        # b 与 w 相加后的分母至多为两个输入分母之积。
        x['limit'] = number(x['limit'], 0, max_den=2**128)
        x['w'] = number(x['w'])
        return {}
    require_keys(x, 'op at cells effect valid reason')
    choice(x['reason'], ('missing', 'no_overlap', 'unidentified'))
    must(not boolean(x['valid']) and x['effect'] is None, 'attribution')
    for c in array(x['cells'], 6, 6):
        _amount(array(c, 3, 3))
    return dict(opportunities=sum(c[0] for c in x['cells']),
                complete=sum(c[1] for c in x['cells']))
