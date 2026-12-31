"""一片外给的露天开关台；P0 局部字典 2。"""
import struct
import p3_schema as s


def _body(old, active, weather):
    e, w, f, d, pressure, load, _, _ = old
    food = min(f, 2000, 400000 - e)
    water = min(d, 4000, 400000 - w)
    return (max(0, e + food - (35 if active else 20)),
            max(0, w + water - (44 if active else 32)), f - food, d - water,
            min(400000, pressure + 40), max(0, load - (2000 if active else 8000)),
            0, weather * 200000)


def physical(raw):
    q = s.load(raw)
    s.keys(q, 'start state commands routes tape')
    start = s.num(q['start'], 508)
    state = s.array(q['state'], 8)
    for x in state:
        s.num(x, 400000)
    s.require(state[6] == 0 and state[7] in (0, 200000, 400000))
    commands = s.array(q['commands'], 1, 8)
    n = 4 * len(commands)
    s.require(start % 4 == 0 and start + n <= 512)
    tape = s.array(q['tape'], n)
    routes = s.array(q['routes'], 4)
    for link in routes:
        if link is not None:
            for side in s.array(link, 2):
                if side is not None:
                    s.num(side, 1)
    out = bytearray(struct.pack('<5H246x', 1, start, n, 3, 2))
    roots = set()
    for k, row in enumerate(commands):
        root, action, directed = s.array(row, 3)
        s.require(s.root(root) not in roots)
        roots.add(root)
        s.command(action, directed)
        link = routes[action - 1] if action else [None, None]
        s.require(link is not None)
        for f in range(4):
            index = 4 * k + f
            t, weather, mask = s.array(tape[index], 3)
            s.require(s.num(t, 511) == start + index)
            s.num(mask, 3)
            active = f == 0 and action != 0
            state = _body(state, active, s.num(weather, 2))
            events = bytes(32)
            if f < 2 and link[f] is not None and mask & (1 << f):
                events = bytes((f + 1, 1, 16 + link[f], 1)) + bytes(28)
            busy = int(f == 0 and action in (1, 2))
            occupied = int(active or (f == 1 and action in (1, 2)))
            tail = (*s.CELLS, 0, 0, 3, mask, 1, root, f, action if active else 0,
                    1, t, t, 0, 1, 0, busy, 3, occupied, 65535, 65535, 65535, 0,
                    int(events[0] != 0))
            out.extend(struct.pack('<8I32s28H', *state, events, *tail))
    return s.blob(bytes(out))
