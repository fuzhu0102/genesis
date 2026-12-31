"""V。只看一份封存原输出和独立签表。没有被测口依赖。"""
import base64
import struct
from fractions import Fraction

from schema import array, boolean, choice, emit, integer, must, require_keys
from p1_base import ARMS, UNIT, body, frac, read, temp
from p1_shapes import decision, visible


def _signed_tick(fields, t):
    body(list(fields[:8]))
    w = fields[40:]
    for cell in w[:6]:
        must(cell in (0, 4096, 4113, 4130, 4145, 4160, 4176), 'scene')
    for i in (0, 2, 4):
        must(w[i] not in (0, 4130, 4145) or w[i+1] == 0, 'occlusion')
    must(w[6:9] == (0, 0, 3) and w[9] <= 3 and w[10] == 1, 'coverage')
    must(w[11] == w[15]+1 and w[12] == t-w[15] <= 2 and w[13] <= 9, 'root')
    must(1 <= w[14] <= 4 and w[16:18] == (t, 0), 'ack')
    must(max(w[18:21]) <= 2 and w[21] == 3 and w[22] <= 1, 'result')
    must(w[23:25] == (65535, 65535) and (w[25] <= 3 or w[25] == 65535)
         and w[26] == 0 and w[27] <= 2, 'view')
    previous = 0
    for i in range(8):
        event = fields[8+i*4:12+i*4]
        if i >= w[27]:
            must(not any(event), 'padding')
        else:
            must(previous < event[0] <= 2 and event[0] & w[9]
                 and event[1:] == (1, 16, 1), 'event')
            previous = event[0]


def _clip(raw, signed):
    n, remainder = divmod(len(raw)-256, 120)
    must(1 <= n <= 32 and remainder == 0, 'clip')
    head = struct.unpack_from('<128H', raw)
    if signed:
        must(head[0] == 1 and head[1]+n <= 512 and head[2:5] == (n, 3, 3)
             and not any(head[5:]), 'header')
    values = list(head)
    blocked = rejected = gaps = 0
    for i in range(n):
        fields = struct.unpack_from('<8I32B28H', raw, 256+120*i)
        if signed:
            _signed_tick(fields, head[1]+i)
        values.extend(fields)
        blocked += fields[54] == 3
        rejected += fields[54] == 4
        gaps += fields[49] != 3
    return dict(enumerate(values)), dict(ticks=n, blocked=blocked, rejected=rejected, gaps=gaps)


def _rain(audit, actual, signed):
    require_keys(audit, 'request link rain heard sound other')
    press = choice(audit['request'], ARMS) == 'PRESS'
    for key in ('link', 'rain', 'heard', 'sound'):
        boolean(audit[key])
    other = integer(audit['other'], 0, 1)
    must(signed[1] == 0 and signed[2] == 4, 'single exposure')
    f0, f1 = 128, 196
    must(signed[f0+53] == (9 if press else 0) and signed[f0+54] == 1
         and signed[f0+7] == UNIT//2 and signed[f0+8] == 1, 'exposure')
    must(signed[f1+49] == (3 if audit['heard'] else 1)
         and signed[f1+8] == (2 if audit['heard'] and audit['sound'] else 0), 'sound')
    rain = int(audit['rain'])
    on = 0 if audit['link'] else rain
    must(other == (rain if press else on) and
         signed[f1+7] == (on if press else rain)*(UNIT//2), 'paired truth')
    current = Fraction(actual[f1+7], UNIT)
    contrast = (current-Fraction(other, 2))*(1 if press else -1)
    return dict(n=1, delta=frac(contrast), expected_delta=frac(Fraction(on-rain, 2)))


def _score(audit, actual, signed):
    require_keys(audit, 'request outcomes')
    must(signed['op'] == 'predict' and signed['at'] == 32 and
         choice(audit['request'], ARMS) == signed['request'], 'freeze')
    same = all(actual[k] == signed[k] for k in ('at', 'request', 'temp', 'method'))
    comparable = (same and signed['method'] != 'unknown' and signed['valid']
                  and actual['valid'] and signed['reason'] == actual['reason'] == 'ok')
    errors = [None, None]
    squares = []
    first = None
    missing = 0
    for i, row in enumerate(array(audit['outcomes'], 2, 2)):
        t, y = array(row, 2, 2)
        start = 32 + 4*int(signed['request'] == 'WAIT') + i*8
        integer(t, start, start)
        if temp(y) is None:
            missing += 1
        elif comparable:
            error = actual['mu']-Fraction(y, 2)
            errors[i] = frac(error)
            squares.append(error**2)
            if t == 32:
                first = frac(error**2)
    return dict(total=2, n=len(squares), missing=missing, first=first, errors=errors,
                mse=frac(sum(squares)/2) if len(squares) == 2 else None,
                partial=frac(sum(squares)) if squares else None)


def _leaves(x, path, out):
    if type(x) is dict and x:
        for key, value in x.items():
            _leaves(value, path+(key,), out)
    elif type(x) is list and x:
        for i, value in enumerate(x):
            _leaves(value, path+(i,), out)
    else:
        out[path] = (type(x), x)


def _mask(indices, n):
    result = bytearray((n+7)//8)
    for i in indices:
        result[i//8] |= 1 << (i % 8)
    return base64.b64encode(result).decode('ascii')


def verify(port, sealed, signed, audit=b''):
    must(type(port) is bytes and port in (b'W', b'R', b'D'), 'port')
    for raw in (sealed, signed):
        must(type(raw) is bytes and 0 < len(raw) <= 4096, 'bytes')
    must(type(audit) is bytes and len(audit) <= 4096, 'audit')
    score = None
    if port == b'W':
        must(len(sealed) == len(signed), 'length')
        a, observed = _clip(sealed, False)
        e, expected = _clip(signed, True)
        if audit:
            score = _rain(read(audit), a, e)
    else:
        actual, gold = read(sealed), read(signed)
        validate = visible if port == b'R' else decision
        observed, expected = validate(actual), validate(gold)
        must(actual['op'] == gold['op'], 'different query')
        if audit:
            must(port == b'D', 'audit not applicable')
            score = _score(read(audit), actual, gold)
        a, e = {}, {}
        _leaves(actual, (), a)
        _leaves(gold, (), e)
    paths = sorted(a.keys() | e.keys())
    size = len(paths)
    must(0 < size <= 4096, 'size')
    diff = [i for i, key in enumerate(paths) if a.get(key) != e.get(key)]
    missing = [i for i, key in enumerate(paths) if key not in a]
    extra = [i for i, key in enumerate(paths) if key not in e]
    return emit(dict(port=port.decode('ascii'), n=len(e), actual_n=len(a), union=size,
                     different=len(diff), missing=len(missing), extra=len(extra),
                     bits=_mask(diff, size), missing_bits=_mask(missing, size),
                     extra_bits=_mask(extra, size), observed=observed, expected=expected,
                     score=score))
