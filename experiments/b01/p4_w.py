"""W · 一张已定物理片，无跨片状态。"""
import struct
import p4_schema as s


def _step(state, active):
    e, w, f, d, pressure, load, _, _ = state
    food = min(f, 2000, 400000 - e)
    water = min(d, 4000, 400000 - w)
    return (max(0, e + food - (35 if active else 20)),
            max(0, w + water - (44 if active else 32)), f - food, d - water,
            min(400000, pressure + 40), max(0, load - (2000 if active else 8000)), 0, 0)


def _panel(board, cmd, notice):
    site, links, lock, removed = s.arr(board, 4)
    visible = lock == 'visible'
    locked = visible or s.flag(lock)
    if removed is not None:
        s.num(removed, 3)
    menu = 0
    for i, link in enumerate(s.arr(links, 4)):
        if link is None:
            continue
        menu |= 1 << i
        seen = set()
        for event in s.arr(link, 0, 2):
            ch, side, delay = s.arr(event, 3)
            s.need(s.num(ch, 2, 1) not in seen)
            seen.add(ch)
            s.num(side, 1)
            s.num(delay, 3)
    actual = s.num(site, 3) * 16 + menu
    views = [actual if removed is None or f < removed else s.U for f in range(4)]
    if notice is not None:
        s.num(notice, 63)
    bind, a, directed, j, send = s.arr(cmd, 5)
    s.num(a, 4)
    s.need(not s.flag(directed) or a)
    s.flag(send)
    if bind is None:
        s.need(not a)
    else:
        s.need(not a or s.num(bind, 63) & (1 << (a - 1)))
        s.num(bind, 63)
    calls = [0] * 4
    calls[0] = a
    if j:
        s.need(a >= 3 and directed and bind & 12 == 12)
        if send:
            calls[s.num(j, 3, 1)] = 7 - a
    s.need(s.num(j, 3) != 0 or not send)
    status = [0] * 4
    events = [[] for _ in range(4)]
    for f, action in enumerate(calls):
        if not action:
            continue
        if f:
            s.need(status[0] == 1)
        if not f and views[f] != bind:
            status[f] = 2
        elif f and (locked or views[f] != bind):
            status[f] = 3
        else:
            status[f] = 1
            for ch, side, delay in links[action - 1]:
                s.need(f + delay < 4)
                events[f + delay].append((ch, side))
    # 绑定核对用拍首菜单；只在实做后的帧中公开对侧不可用。
    if visible and status[0] == 1 and a in (3, 4):
        other = 8 if a == 3 else 4
        views = [v if v == s.U else v & ~other for v in views]
    return calls, status, events, views, s.U, s.U, 0


def _window(board, cmd, notice):
    left, right, mask, swap = s.arr(board, 4)
    s.need(notice is None)
    marks = s.num(left, 1) + 2 * s.num(right, 1)
    visible = (s.num(mask, 3) << 2) | (marks & mask)
    s.num(swap, 1)
    a, send, directed, show = s.arr(cmd, 4)
    s.need(s.num(a, 6) not in (1, 2))
    s.need(not s.flag(directed) or a)
    s.need(not s.flag(send) or a)
    calls, status = [0]*4, [0]*4
    events = [[] for _ in range(4)]
    read = s.U
    if a >= 5:
        s.need(send and directed)
        read = (left, right)[a-5] if s.flag(show) else 2
        calls[0], status[0] = a, 1
    else:
        s.need(show is None)
        if send:
            calls[1], status[1] = a, 1
            side = (a-3) ^ swap
            events[1].append((1, side))
            events[2].append((2, side))
    return calls, status, events, [12]*4, visible, read, a


def physical(raw):
    q = s.load(raw)
    s.keys(q, 'op start state rows')
    op = s.enum(q['op'], 'panel window')
    start = s.num(q['start'], 508)
    state = s.arr(q['state'], 8)
    for x in state:
        s.num(x, 400000)
    s.need(state[6] == 0 and state[7] in (0, 200000, 400000))
    n = len(s.arr(q['rows'], 1, 8))*4
    s.need(start % 4 == 0 and start+n <= 512)
    out = bytearray(struct.pack('<5H246x', 1, start, n, 3, 4))
    roots = set()
    for k, row in enumerate(q['rows']):
        root, board, notice, cmd, masks = s.arr(row, 5)
        s.need(s.root(root) not in roots)
        roots.add(root)
        project = _panel if op == 'panel' else _window
        calls, status, events, views, marks, read, reserve = project(board, cmd, notice)
        if notice is not None:
            word = 1 + 2*(notice//16) + 8*(notice % 16)
            struct.pack_into('<H', out, 10+2*k, word)
        for f, mask in enumerate(s.arr(masks, 4)):
            s.num(mask, 3)
            t = start + 4*k + f
            state = _step(state, status[f] == 1)
            edges = b''.join(bytes([ch, 1, 16+side, 1]) for ch, side in events[f]
                             if mask & (1 << (ch-1)))
            cool = status[0] == 1 and calls[0] in (1, 2)
            tail = (*s.CELLS, 0, 0, 3, mask, 1, root, f, calls[f], status[f],
                    t, t, 0, int(status[f] == 1), 0, int(cool and not f), 3,
                    int(status[f] == 1 or (cool and f == 1)), read if not f else s.U,
                    marks, views[f], reserve if not f else 0, len(edges)//4)
            out.extend(struct.pack('<8I32s28H', *state, edges, *tail))
    return s.blob(bytes(out))
