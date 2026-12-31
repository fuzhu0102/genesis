"""局部格式、公共码表和精确数。没有读口或数据源。"""
import json
import math
from fractions import Fraction


VERSIONS = ('base', 'off', 'last', 'trend', 'no_h', 'include', 'repeat', 'local', 'old')
CELLS = (0x1000, 0x1000, 0x1031, 0, 0x1000, 0x1000)
# 以下局部投影界限自定。
HISTORY = 16
ROOT = 65534
SITES = 4
DEN = 1 << 64


def require(ok):
    if not ok:
        raise ValueError('outside projection')


def blob(value):
    require(type(value) is bytes and 0 < len(value) <= 4096)
    return value


def _reject(value):
    raise ValueError('not an integer')


def _unique(items):
    obj = dict(items)
    require(len(obj) == len(items))
    return obj


def load(raw):
    data = blob(raw).removesuffix(b'\n')
    require(b'\n' not in data and b'\r' not in data)
    try:
        obj = json.loads(data.decode('utf-8'), object_pairs_hook=_unique,
                         parse_float=_reject, parse_constant=_reject)
    except RecursionError:
        raise ValueError('nesting') from None
    require(type(obj) is dict)
    return obj


def emit(value):
    return blob(json.dumps(value, separators=(',', ':'), allow_nan=False).encode('utf-8'))


def keys(obj, names):
    require(type(obj) is dict and obj.keys() == set(names.split()))


def array(value, low, high=None):
    require(type(value) is list and low <= len(value) <= (low if high is None else high))
    return value


def num(value, high, low=0):
    require(type(value) is int and low <= value <= high)
    return value


def flag(value):
    require(type(value) is bool)
    return value


def enum(value, choices):
    require(type(value) is str and value in choices)
    return value


def site(value):
    return num(value, SITES - 1)


def root(value):
    return num(value, ROOT, 1)


def command(action, directed):
    num(action, 4)
    require(not flag(directed) or action != 0)


def ratio(value):
    return [value.numerator, value.denominator]


def fraction(value, low=0, high=1, bound=DEN):
    n, d = array(value, 2)
    num(d, bound, 1)
    num(n, high * d, low * d)
    result = Fraction(n, d)
    require(result.denominator == d)
    return result


def draw(value):
    q = fraction(value)
    require(q < 1)
    return q


def offset(version, w, local, last, trend):
    return {'off': 0, 'old': 0, 'last': last or 0, 'local': local, 'trend': trend}.get(version, w)


def ref(value, k):
    segment, key, place, action, shape = array(value, 5)
    num(segment, k - 1)
    root(key)
    site(place)
    num(action, 4)
    num(shape, 3)
    return value


def counts(value, k):
    for n in array(value, 4):
        num(n, k)
    require(sum(value) <= k)
    return value


def interval(value):
    lo, hi = array(value, 2)
    a, b = fraction(lo), fraction(hi)
    require(a <= b)
    return a, b


def _likelihood(i, j):
    return Fraction(1, (i + j + 1) * math.comb(i + j, i))


def evidence(m, shape):
    """二元列联表的精确算术，频率按目标所在行、另一行排列。"""
    a, b, c, d = m
    l0 = _likelihood(a + c, b + d)
    l1 = _likelihood(a, b) * _likelihood(c, d)
    totals = [a + b, c + d]
    raw, smooth = [], []
    for index in (shape, shape ^ 2):
        n = totals[index // 2]
        raw.append(Fraction(m[index], n) if n else None)
        smooth.append(Fraction(m[index] + 1, n + 2))
    both = min(totals) > 0
    return dict(m=m, totals=totals, both=both, l0=ratio(l0), l1=ratio(l1),
                raw=[ratio(p) if p is not None else None for p in raw],
                smooth=[ratio(p) for p in smooth],
                direction=both and raw[0] > raw[1] and smooth[0] > smooth[1],
                rho=ratio(max(0, (l1 - l0) / (l1 + l0))) if both else None)
