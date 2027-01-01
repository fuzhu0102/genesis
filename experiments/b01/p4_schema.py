"""仅局部字典、形状与精确数。"""
import json
import math
from fractions import Fraction

CELLS = (4096, 4096, 4145, 0, 4096, 4096)
U = 65535


def need(ok):
    if not ok:
        raise ValueError('outside projection')


def blob(x):
    need(type(x) is bytes and 0 < len(x) <= 4096)
    return x


def _unique(items):
    result = dict(items)
    need(len(items) == len(result))
    return result


def _reject(x):
    raise ValueError('integer only')


def load(raw):
    data = blob(raw).removesuffix(b'\n')
    need(b'\n' not in data and b'\r' not in data)
    try:
        obj = json.loads(data.decode('utf8'), object_pairs_hook=_unique,
                         parse_constant=_reject, parse_float=_reject)
    except RecursionError:
        raise ValueError('nesting') from None
    need(type(obj) is dict)
    return obj


def emit(x):
    return blob(json.dumps(x, separators=(',', ':'), allow_nan=False).encode())


def keys(q, names):
    need(type(q) is dict and q.keys() == set(names.split()))


def arr(x, lo, hi=None):
    need(type(x) is list and lo <= len(x) <= (lo if hi is None else hi))
    return x


def num(x, hi, lo=0):
    need(type(x) is int and lo <= x <= hi)
    return x


def flag(x):
    need(type(x) is bool)
    return x


def enum(x, names):
    need(type(x) is str and x in names.split())
    return x


def root(x):
    return num(x, 65534, 1)


def fraction(x, bound=1 << 64, top=1):
    n, d = arr(x, 2)
    num(d, bound, 1)
    num(n, d * top)
    need(math.gcd(n, d) == 1)
    return Fraction(n, d)


def draw(x):
    a = fraction(x)
    need(a < 1)
    return a


def rat(x):
    return None if x is None else [x.numerator, x.denominator]


COMBO = 'base literal same off'
WINDOW = 'base left last total'
CAT = 'recent all mix'
BLOCK = 12
PUBLISH = 2*BLOCK


def card(raw):
    q = load(raw)
    keys(q, 'op v at x')
    need(type(q['op']) is str and type(q['v']) is str)
    num(q['at'], 516)
    return q


def result(q, value):
    return emit(dict(op=q['op'], v=q['v'], at=q['at'], x=value))


def beta(i, j):
    return Fraction(1, (i+j+1)*math.comb(i+j, i))


def rho(m):
    a, b, c, d = m
    if not (a+b and c+d):
        return None
    l0, l1 = beta(a+c, b+d), beta(a, b)*beta(c, d)
    return max(0, (l1-l0)/(l1+l0))


def share(tables):
    ab = [(a+d, b+c) for a, b, c, d in tables if a+b and c+d]
    if len(ab) < 2:
        return None
    return beta(sum(a for a, b in ab), sum(b for a, b in ab)) / math.prod(
        beta(a, b) for a, b in ab)


def parity(shape):
    return shape//2 ^ (shape % 2)


def exposure(values):
    lo = hi = Fraction(0)
    for v in values:
        lo, hi = (lo + (v is True))/2, (hi + (v is not False))/2
    return [rat(lo), rat(hi)]
