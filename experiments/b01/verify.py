"""V 唯一入口 compare。两份原字节由外部封存，不导入 W、R、D。"""
import base64
import struct
from fractions import Fraction

from schema import array, boolean, choice, emit, integer, must, parse, require_keys


def _fraction(x, signed=False):
    a, b = array(x, 2, 2)
    # R 的 h、w 分母可超过输入 Draw 的界限，整份记录仍受 4096 字节限制。
    must(type(a) is int and type(b) is int and b > 0, 'fraction')
    must((-b if signed else 0) <= a <= b, 'fraction range')
    return Fraction(a, b)


def _interval(x):
    lo, hi = array(x, 2, 2)
    result = [_fraction(lo), _fraction(hi)]
    must(result[0] <= result[1], 'interval')
    return result


def _relation(key):
    must(type(key) is str and len(key) == 3 and key[0] in 'LSG'
         and key[1] in 'LSG' and key[0] != key[1] and key[2] in '12', 'relation')


def _shape(x):
    choice(x, ('00', '01', '10', '11'))


def _mapping(x):
    must(type(x) is dict, 'mapping')
    return x.items()


def _decision(data):
    if 'adopt' in data:
        require_keys(data, 'adopt')
        boolean(data['adopt'])
    else:
        require_keys(data, 'state completed consumed')
        choice(data['state'], ('eligible', 'stop', 'conflict', 'receipt_only'))
        boolean(data['completed'])
        must(integer(data['consumed'], 0, 15) in (0, 1, 3, 7, 15), 'mask')
    return {}


def _breaks(data, cut, scope):
    for item in array(data['breaks']):
        t, cover, over, events = array(item, 4, 4)
        integer(t, 0, cut)
        integer(cover, 0, scope)
        must(not cover & ~scope, 'scope')
        boolean(over)
        for event in array(events, 0, 8):
            ch, side = array(event, 2, 2)
            choice(ch, ('L', 'S', 'G'))
            if side is not None:
                integer(side, 0, 1)


def _book(data, segments):
    book = array(data['k'], segments, segments)
    for row in book:
        require_keys(row, 'state actual mixed hits confirmed comparable')
        choice(row['state'], ('missing', 'pending', 'none', 'pair'))
        if row['actual'] is not None:
            choice(row['actual'], ('WAIT', 'DONE', 'BLOCKED', 'REJECTED'))
        must(boolean(row['confirmed']) == (row['actual'] is not None), 'actual mask')
        boolean(row['mixed'])
        boolean(row['comparable'])
        for key, shape in _mapping(row['hits']):
            _relation(key)
            _shape(shape)
    return {'opportunities': segments,
            'unconfirmed': sum(not x['confirmed'] for x in book),
            'missing': sum(x['state'] == 'missing' for x in book),
            'pending': sum(x['state'] == 'pending' for x in book),
            'incomparable': sum(not x['comparable'] for x in book)}


def _statistics(data):
    require_keys(data, 'cut scope temperature breaks votes pairs isolated pending '
                       'k m two_rows h unseen_h w')
    cut = integer(data['cut'], 0, 511)
    scope = integer(data['scope'], 1, 7)
    segments = cut//4+1
    for t in array(data['temperature'], cut+1, cut+1):
        if t is not None:
            integer(t, 0, 2)
    _breaks(data, cut, scope)
    metrics = _book(data, segments)
    for name in ('isolated', 'pending'):
        for t in array(data[name]):
            integer(t, 0, cut)
    pairs = array(data['pairs'], 0, (cut+1)//2)
    for pair in pairs:
        first, last, key, shape, owner = array(pair, 5, 5)
        integer(first, 0, cut)
        integer(last, first+1, min(cut, first+3))
        _relation(key)
        _shape(shape)
        integer(owner, 0, segments-1)
    reasons = {'in': ('clear',), 'out': ('directed',),
               'pending': ('ack', 'bound', 'persists')}
    for item in array(data['votes'], len(pairs), len(pairs)):
        state, reason, roots = array(item, 3, 3)
        choice(state, reasons)
        choice(reason, reasons[state])
        for root in array(roots, 0, segments):
            integer(root, 0, segments-1)
        must(roots == sorted(set(roots)), 'source order')
    for key, frequencies in _mapping(data['m']):
        _relation(key)
        for value in array(frequencies, 4, 4):
            integer(value, 0, 32)
        must(1 <= sum(frequencies) <= 32, 'm window')
    boolean(data['two_rows'])
    for name in ('h', 'w'):
        for spec, value in _mapping(data[name]):
            must(len(spec) == 6 and spec[3] == ':', 'shape key')
            _relation(spec[:3])
            _shape(spec[4:])
            data[name][spec] = _interval(value) if name == 'h' else _fraction(value, True)
    data['unseen_h'] = _interval(data['unseen_h'])
    metrics.update(ticks=cut+1, missing_T=data['temperature'].count(None),
                   breaks=len(data['breaks']), pairs=len(pairs),
                   m_pending=sum(v[0] == 'pending' for v in data['votes']),
                   m_out=sum(v[0] == 'out' for v in data['votes']),
                   m_in=sum(v[0] == 'in' for v in data['votes']))
    return metrics


def _atoms(data, path, out):
    # 空容器也占一个位置，分数是一个精确值。路径包括每一层键或数组下标。
    if type(data) is dict and data:
        for key, value in data.items():
            _atoms(value, path+(key,), out)
    elif type(data) is list and data:
        for i, value in enumerate(data):
            _atoms(value, path+(i,), out)
    else:
        out[path] = (type(data), data)


def _json(raw, port):
    data = parse(raw)
    metrics = _decision(data) if port == 'D' else _statistics(data)
    atoms = {}
    _atoms(data, (), atoms)
    return atoms, metrics

def _clip(raw, signed):
    # 以实际字节长度切片，坏头部不能缩小核对范围。
    size, rest = divmod(len(raw)-256, 120)
    must(4 <= size <= 32 and size % 4 == 0 and rest == 0, 'clip length')
    header = struct.unpack_from('<128H', raw)
    if signed:
        must(header[:5] == (1, 0, size, 3, 2) and not any(header[5:]), 'signed header')
    values = list(header)
    missing_ack = 0
    missing_channel = 0
    for t in range(size):
        fields = struct.unpack_from('<8I32B28H', raw, 256+120*t)
        values.extend(fields)
        words = fields[40:]
        missing_ack += words[14] == 65535
        missing_channel += words[9] != 3
        if signed:
            must(max(fields[:8]) <= 400000 and fields[6] == 0, 'body')
            # 独立字典校验。隐藏格为全零，明确可见的空格为 0x1000。
            must(words[:6] == (0x1000, 0x1000, 0x1031, 0, 0x1000, 0x1000),
                 'home view')
            must(words[6:9] == (0, 0, 3) and words[9] <= 3 and words[10] == 1, 'scene')
            must(words[11:13] == (t//4+1, t%4) and words[13] <= 4
                 and words[15:17] == (t, t) and words[18] in (1, 3), 'execution')
            must((words[14] == words[18] and t + words[17] < size)
                 or words[14] == words[17] == 65535, 'receipt')
            must(words[19] == 0 and words[20] <= 1 and words[21] == 3 and words[22] <= 1
                 and words[23:27] == (65535, 65535, 65535, 0), 'projection')
            count = integer(words[27], 0, 8)
            for i in range(8):
                ch, kind, side, span = fields[8+4*i:12+4*i]
                if i < count:
                    must(ch in (1, 2) and words[9] & ch and kind == span == 1
                         and side in (16, 17), 'event')
                else:
                    must(not (ch or kind or side or span), 'padding')
    return dict(enumerate(values)), {'ticks': size, 'missing_ack': missing_ack,
                                     'incomplete_cover': missing_channel}


def _mask(indices, n):
    bits = bytearray((n+7)//8)
    for i in indices:
        bits[i//8] |= 1 << (i%8)
    return base64.b64encode(bits).decode('ascii')


def compare(port, sealed, signed):
    """单次 V。sealed 是唯一原输出，signed 是独立同格式签表。格式无效拒绝整次。"""
    choice(port, ('W', 'R', 'D'))
    for raw in (sealed, signed):
        must(type(raw) is bytes and 0 < len(raw) <= 4096, 'raw size')
    if port == 'W':
        expected, em = _clip(signed, True)
        observed, om = _clip(sealed, False)
        must(len(expected) == len(observed), 'clip length mismatch')
    else:
        expected, em = _json(signed, port)
        observed, om = _json(sealed, port)
        must(port != 'D' or expected.keys() == observed.keys(), 'decision variant')
    paths = sorted(expected.keys() | observed.keys())
    n = len(paths)
    must(0 < n <= 4096, 'empty or oversized comparison')
    missing = [i for i, key in enumerate(paths) if key not in observed]
    extra = [i for i, key in enumerate(paths) if key not in expected]
    diff = [i for i, key in enumerate(paths) if expected.get(key) != observed.get(key)]
    return emit({'port': port, 'n': len(expected), 'observed_n': len(observed),
                 'union': n, 'different': len(diff), 'missing': len(missing),
                 'extra': len(extra), 'diff_bits': _mask(diff, n),
                 'missing_bits': _mask(missing, n), 'extra_bits': _mask(extra, n),
                 'expected': em, 'observed': om})
