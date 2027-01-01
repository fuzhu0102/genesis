"""V · 独立比较位置，不计算签值。"""
import base64
import struct
import p4_schema as s
import p4_v_json


def _signed(data):
    s.need(len(data) >= 256)
    header = struct.unpack_from('<128H', data)
    start, n = header[1:3]
    s.need(header[:5] == (1, start, n, 3, 4) and start % 4 == n % 4 == 0
           and 4 <= n <= 32 and start+n <= 512 and len(data) == 256+120*n)
    s.need(all(x == 0 or (x < 128 and x & 1) for x in header[5:5+n//4]))
    s.need(not any(header[5+n//4:]))
    roots = set()
    for i in range(n):
        frame = struct.unpack_from('<8I32B28H', data, 256+120*i)
        tail = frame[40:]
        s.need(max(frame[:8]) <= 400000 and not any(frame[6:8]))
        s.need(tail[:9] == (*s.CELLS, 0, 0, 3) and tail[9] <= 3 and tail[10] == 1)
        if not i % 4:
            root = s.root(tail[11])
            s.need(root not in roots)
            roots.add(root)
        s.need(tail[11] == root and tail[12] == i % 4 and tail[13] <= 6 and tail[14] <= 3)
        s.need(tail[15:18] == (start+i, start+i, 0) and tail[18] <= 1 and not tail[19]
               and tail[20] <= 1 and tail[21] == 3 and tail[22] <= 1)
        s.need(tail[23] in (0, 1, 2, s.U) and (tail[24] <= 15 or tail[24] == s.U)
               and (tail[25] <= 63 or tail[25] == s.U) and tail[26] in (0, 3, 4, 5, 6)
               and tail[27] <= 2)
        for j in range(tail[27]):
            c, kind, side, duration = frame[8+4*j:12+4*j]
            s.need(c in (1, 2) and kind == duration == 1 and side in (16, 17))
        s.need(not any(frame[8+4*tail[27]:40]))


def _physical(data):
    vals = {}
    start = 0
    widths = [2]*128 + ([4]*8+[1]*32+[2]*28)*32
    for i, width in enumerate(widths):
        if start >= len(data):
            break
        vals[i] = data[start:start+width]
        start += width
    n, rest = divmod(max(0, len(data)-256), 120)
    lost = sum(vals[128+68*i+49] != b'\x03\x00' for i in range(n))
    return vals, [n, lost, rest, max(0, 256-len(data))]


def _bits(flags):
    buf = bytearray((len(flags)+7)//8)
    for i, value in enumerate(flags):
        if value:
            buf[i//8] |= 1 << (i % 8)
    return base64.b64encode(buf).decode('ascii')


def verify(port, sealed, signed):
    s.need(s.blob(port) in (b'W', b'R', b'D'))
    s.blob(sealed)
    s.blob(signed)
    if port == b'W':
        _signed(signed)
        a, actual = _physical(sealed)
        b, expected = _physical(signed)
    else:
        a, actual = p4_v_json.positions(port, sealed)
        b, expected = p4_v_json.positions(port, signed)
        s.need(a[0,] == b[0,])
    union = sorted(a.keys() | b.keys())
    miss = [i not in a for i in union]
    extra = [i not in b for i in union]
    diff = [i not in a or i not in b or a[i] != b[i] for i in union]
    return s.emit(dict(port=port.decode('ascii'), sealed_bytes=len(sealed), signed_bytes=len(signed),
                       n=len(b), actual_n=len(a), union=len(union), different=sum(diff),
                       missing=sum(miss), extra=sum(extra), bits=_bits(diff), missing_bits=_bits(miss),
                       extra_bits=_bits(extra), observed=actual, expected=expected))
