"""P1 局部字典、数值及记录约束。不持有任何读口。"""
from fractions import Fraction

from schema import array, choice, integer, must, parse

UNIT = 400000
ACTIONS = ('WAIT', 'STEP', 'JUMP', 'REST', 'DRINK', 'EAT', 'LEFT', 'RIGHT',
           'LOOK', 'PRESS')
ARMS = ('PRESS', 'WAIT')
STATES = ('DONE', 'BLOCKED', 'REJECTED', None)
DIRECTIONS = ('F', 'L', 'R')
METHODS = ('split', 'pool', 'unknown')


def read(raw):
    must(type(raw) is bytes and 0 < len(raw) <= 4096, 'input bytes')
    return parse(raw)


def frac(x):
    return [x.numerator, x.denominator]


def number(x, lo=-1, hi=1, max_den=2**64):
    a, b = array(x, 2, 2)
    must(type(a) is int and type(b) is int and 0 < b <= max_den, 'fraction')
    must(lo*b <= a <= hi*b, 'range')
    return Fraction(a, b)


def temp(x):
    if x is not None:
        integer(x, 0, 2)
    return x


def body(x):
    for value in array(x, 8, 8):
        integer(value, 0, UNIT)
    must(x[6] == 0 and x[7] in (0, UNIT//2, UNIT), 'body')
    return x


def view(x):
    for i, cell in enumerate(array(x, 7, 7)):
        if cell is not None:
            integer(cell, 0, 3 if i == 6 else 5)
    for i in (0, 2, 4):
        if x[i] in (None, 2, 3):
            must(x[i+1] is None, 'occlusion')
    return x


def obstacle(action, scene, supply):
    if action == 'STEP':
        slots = scene[2:3]
    elif action == 'JUMP':
        if scene[2] is not None and scene[2] != 1:
            return 'blocked'
        slots = scene[3:4]
        if scene[6] is not None and scene[6] != 3:
            return 'blocked'
        if slots[0] not in (0, 4, 5, None):
            return 'blocked'
        if scene[2] is None or scene[6] is None:
            return 'unknown'
    elif action in ('DRINK', 'EAT'):
        return 'ok' if supply else 'blocked'
    elif action == 'PRESS':
        if scene[2] is None:
            return 'unknown'
        return 'ok' if scene[2] == 3 else 'blocked'
    else:
        return 'ok'
    if None in slots:
        return 'unknown'
    return 'ok' if slots[0] in (0, 4, 5) else 'blocked'


def advance(state, action, done, temperature):
    # 强度以四分之一为单位。只吸收拍首已有的缓冲。
    e, w, food, drink, sleep, load, _, _ = state
    a = min(food, 2000, UNIT-e)
    d = min(drink, 4000, UNIT-w)
    if done and action == 'EAT':
        food += max(0, min(16000, UNIT-e-food))
    if done and action == 'DRINK':
        drink += max(0, min(16000, UNIT-w-drink))
    u = 4 if action == 'JUMP' else 2 if action == 'STEP' else int(
        action in ('DRINK', 'EAT', 'LEFT', 'RIGHT', 'PRESS'))
    rest = done and action == 'REST'
    load += 4000*u - (4000 if rest else 2000)*(4-u)
    values = [e+a-20-15*u, w+d-32-12*u, food-a, drink-d,
              sleep+(-320 if rest else 40), load, 0, temperature]
    return [min(UNIT, max(0, v)) for v in values]


def cold(trace):
    run = 0
    for t in trace:
        temp(t)
        run = run+1 if t == 1 else 0
    last = trace[-1]
    relief = None
    if len(trace) >= 2 and None not in trace[-2:]:
        relief = frac(Fraction(trace[-2]-last, 2))
    return dict(cold=run, care=run >= 4 or last == 2, relief=relief,
                measured=last is not None, current=last)


def evidence(rows, size):
    for k, row in enumerate(array(rows, size, size)):
        segment, pre, request, source, result, y, heard = array(row, 7, 7)
        integer(segment, k, k)
        temp(pre)
        choice(request, ARMS)
        choice(source, ('lot', 'fixed'))
        if result is not None:
            choice(result, STATES[:3])
        temp(y)
        if heard is not None:
            integer(heard, 0, 1)
    return rows


def totals(rows):
    readings = [r[5] for r in rows if r[5] is not None]
    return [len(rows), len(readings), frac(Fraction(sum(readings), 2))]
