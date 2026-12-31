"""P2：只放线格式、字典常量和精确算术。"""
import json
from fractions import Fraction
from math import factorial


def ratio(x):
    return [x.numerator, x.denominator]


def bounds(lo, hi):
    return [ratio(lo), ratio(hi)]


def _beta(i, j):
    return Fraction(factorial(i) * factorial(j), factorial(i + j + 1))


def likelihood(m):
    a, b, c, d = m
    common = _beta(a + c, b + d)
    split = _beta(a, b) * _beta(c, d)
    return common, split, max(Fraction(0), (split - common) / (split + common))


def rates(m, i):
    # 本行、另一行，比较同一个 y。
    totals = [m[j] + m[j ^ 1] for j in (i, i ^ 2)]
    hits = [m[i], m[i ^ 2]]
    raw = [Fraction(h, n) if n else None for h, n in zip(hits, totals)]
    smooth = [Fraction(h + 1, n + 2) for h, n in zip(hits, totals)]
    return totals, raw, smooth


def dominates(m, i):
    totals, raw, smooth = rates(m, i)
    return all(totals) and raw[0] > raw[1] and smooth[0] > smooth[1]


CELLS = (0x1000, 0x1000, 0x1031, 0, 0x1000, 0x1000)


def need(test, reason='format'):
    if not test:
        raise ValueError(reason)


def keys(obj, names):
    need(type(obj) is dict and set(obj) == set(names.split()), 'keys')


def array(x, low, high=None):
    need(type(x) is list and low <= len(x) <= (low if high is None else high), 'array')
    return x


def integer(x, low, high):
    need(type(x) is int and low <= x <= high, 'integer')
    return x


def fraction(pair, closed=False):
    n, d = array(pair, 2)
    integer(d, 1, 1 << 192)
    integer(n, 0, d if closed else d - 1)
    x = Fraction(n, d)
    need(x.denominator == d, 'not reduced')
    return x


def _object(pairs):
    obj = dict(pairs)
    need(len(obj) == len(pairs), 'duplicate')
    return obj


def _reject(_):
    raise ValueError('number')


def parse(raw):
    need(type(raw) is bytes and 0 < len(raw) <= 4096, 'size')
    line = raw.removesuffix(b'\n')
    need(b'\n' not in line and b'\r' not in line, 'line')
    try:
        obj = json.loads(line.decode('utf-8'), object_pairs_hook=_object,
                         parse_float=_reject, parse_constant=_reject)
    except RecursionError:
        raise ValueError('depth') from None
    need(type(obj) is dict, 'object')
    return obj


def emit(obj):
    line = json.dumps(obj, allow_nan=False, separators=(',', ':')).encode('ascii') + b'\n'
    need(len(line) <= 4096, 'output size')
    return line
