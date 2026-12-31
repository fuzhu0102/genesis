"""一个严格 JSON 对象。各读口另作逐层字段、枚举、截点检查。"""
import json
from fractions import Fraction


def must(ok, code='domain'):
    if not ok:
        raise ValueError(code)


def require_keys(obj, fields):
    must(type(obj) is dict and obj.keys() == set(fields.split()), 'fields')


def integer(x, low=0, high=65534):
    must(type(x) is int and low <= x <= high, 'integer')
    return x


def boolean(x):
    must(type(x) is bool, 'boolean')
    return x


def choice(x, values):
    must(type(x) is str and x in values, 'enum')
    return x


def array(x, low=0, high=512):
    must(type(x) is list and low <= len(x) <= high, 'length')
    return x


def ratio(x, unit=True):
    a, b = array(x, 2, 2)
    f = Fraction(integer(a, -400000, 400000), integer(b, 1, 400000))
    must(0 <= f < 1 if unit else -1 <= f <= 1, 'fraction')
    return f


def _fields(items):
    must(len(items) <= 40, 'size')
    result = dict(items)
    must(len(items) == len(result), 'duplicate key')
    return result


def _reject(_):
    raise ValueError('numeric form')


def parse(raw):
    must(type(raw) is bytes and 0 < len(raw) <= 524288, 'record size')
    raw = raw.removesuffix(b'\n').removesuffix(b'\r')
    must(b'\n' not in raw and b'\r' not in raw, 'single record')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=_fields,
                          parse_constant=_reject, parse_float=_reject)
    except (RecursionError, UnicodeError, json.JSONDecodeError):
        raise ValueError('bad JSON') from None
    must(type(data) is dict, 'object')
    return data


def emit(data):
    out = json.dumps(data, allow_nan=False, separators=(',', ':')).encode() + b'\n'
    must(len(out) <= 4096, 'output limit')
    return out


def check_schedule(actions):
    """实做请求在拍首，回执在拍末。等待不占冲突请求位。"""
    prior = -1
    for at, received in actions:
        must(prior is not None and prior < at, 'pending conflict')
        if received is not None:
            must(received >= at, 'early receipt')
        prior = received
