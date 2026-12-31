"""D：只判当前许可前提或空参照。无授权、发令或重试能力。"""
from schema import array, boolean, choice, emit, integer, must, parse, ratio, require_keys


def _ticket(x):
    epoch, tick, action = array(x, 3, 3)
    integer(epoch, 1)
    integer(tick, 0, 512)
    choice(action, ('WAIT', 'A0', 'A1', 'B0', 'B1'))
    return epoch, tick, action


def judge(raw):
    q = parse(raw)
    require_keys(q, 'k bits world epoch locked request cached pending')
    k = integer(q['k'], 0, 127)
    bits = integer(q['bits'], 0, 15)
    must(bits in (0, 1, 3, 7, 15), 'noncontiguous')
    tick = 4*k + bits.bit_count()
    if q['world'] is not None:
        integer(q['world'], -1, tick-1)
    epoch = integer(q['epoch'], 1)
    boolean(q['locked'])
    ticket = _ticket(q['request'])
    must(ticket[1] == tick, 'cut')
    cached = q['cached']
    if cached is not None:
        previous = _ticket(cached)
        must(previous[:2] == ticket[:2], 'unrelated ticket')
    pending = array(q['pending'], 0, 128)
    for root in pending:
        integer(root, 1, 128)
    must(len(set(pending)) == len(pending), 'duplicate root')
    # 满段卡只结账。即使同为拍 8，也须另有新段 bits=0 的独立快照。
    if bits == 15 or q['locked'] or ticket[0] != epoch or q['world'] != tick - 1:
        state = 'stop'
    elif cached is not None:
        state = 'receipt_only' if previous == ticket else 'stop'
    elif pending:
        state = 'conflict'
    else:
        state = 'eligible'
    return emit({'state': state, 'completed': bits == 15, 'consumed': bits})


def empty(raw):
    q = parse(raw)
    require_keys(q, 'k bits fragments draw')
    integer(q['k'], 0, 0)
    integer(q['bits'], 3, 3)
    array(q['fragments'], 0, 0)
    for x in array(q['draw'], 7, 7):
        ratio(x)
    return emit({'adopt': False})
