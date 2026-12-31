"""W：局部台面短片。只消费预列带，不读统计和判断。"""
import struct

from schema import array, check_schedule, choice, integer, must, parse, require_keys

CHANNEL = {'L': 1, 'S': 2}
ACTION = {'WAIT': 0, 'A0': 1, 'A1': 2, 'B0': 3, 'B1': 4}
U = 65535


def _home_cells(cells):
    # 每条视线近、远各一格。台面在正前，本局部视点止于台面。
    words = []
    for i, cell in enumerate(array(cells, 6, 6)):
        occ, appearance, item, visible = array(cell, 4, 4)
        integer(visible, 0, 1)
        if not visible:
            must(i == 3 and occ is appearance is item is None, 'occluded')
            words.append(0)
            continue
        must(i != 3, 'behind table')
        integer(occ, 0, 1)
        integer(appearance, 0, 3)
        integer(item, 0, 0)
        must((occ, appearance) == ((1, 3) if i == 2 else (0, 0)), 'home')
        words.append(occ | appearance << 4 | item << 8 | visible << 12)
    return words


def _validate(q):
    require_keys(q, 'layout scope cells tape routes delays cover weather blocked')
    choice(q['layout'], ('HOME',))
    integer(q['scope'], 3, 3)
    cells = _home_cells(q['cells'])
    tape = array(q['tape'], 1, 8)
    n = 4 * len(tape)
    for action in tape:
        choice(action, ACTION)
    routes = q['routes']
    must(type(routes) is dict and set(routes) == set(tape) - {'WAIT'}, 'routes')
    for effects in routes.values():
        channels = set()
        for event in array(effects, 0, 2):
            ch, direction, lag = array(event, 3, 3)
            choice(ch, CHANNEL)
            integer(direction, 0, 1)
            integer(lag, 0, 1)
            must(ch not in channels and (ch != 'L' or lag == 0), 'route')
            channels.add(ch)
    for coverage in array(q['cover'], n, n):
        integer(coverage, 0, 3)
    for weather in array(q['weather'], n, n):
        integer(weather, 0, 0)  # 此口仅家位无天气变化的公开材料
    for lag in array(q['delays'], len(tape), len(tape)):
        if lag is not None:
            integer(lag, 0, 511)
    for t in array(q['blocked'], 0, len(tape)):
        integer(t, 0, n-1)
        must(t % 4 == 0 and tape[t//4] != 'WAIT', 'obstacle')
    must(len(set(q['blocked'])) == len(q['blocked']), 'duplicate obstacle')
    check_schedule((4*k, None if delay is None else 4*k+delay)
                   for k, delay in enumerate(q['delays']) if tape[k] != 'WAIT')
    return n, cells


def physical(raw):
    q = parse(raw)
    n, cells = _validate(q)
    data = bytearray(256 + 120*n)
    struct.pack_into('<5H', data, 0, 1, 0, n, q['scope'], 2)
    energy, water, sleep, load = 320000, 320000, 80000, 0
    for t in range(n):
        k, f = divmod(t, 4)
        start = 4*k
        action = q['tape'][k]
        doing = action != 'WAIT' and f == 0
        blocked = start in q['blocked']
        busy = int(doing and not blocked and action.startswith('A'))
        # 一个实际尝试拍的强度为 1/4，冷却只占用。
        energy -= 20 + 15*doing
        water -= 32 + 12*doing
        sleep += 40
        load = max(0, load - (2000 if doing else 8000))
        pos = 256 + 120*t
        struct.pack_into('<8I', data, pos, energy, water, 0, 0, sleep, load, 0, 0)
        coverage = q['cover'][t]
        count = 0
        if not blocked:
            for ch, side, lag in q['routes'].get(action, ()):
                code = CHANNEL[ch]
                if lag == f and coverage & code:
                    struct.pack_into('<4B', data, pos+32+4*count, code, 1, 16+side, 1)
                    count += 1
        # 未交付回执不泄露未来是否会到。静态布局与动态起沿分列。
        delay = q['delays'][k] if doing else 0
        arrived = delay is not None and t + delay < n
        # result 是物理端事实，仅供独立核对。ack/delay 是片内可交付信息。
        result = 3 if blocked and doing else 1
        status = result if arrived else U
        used = doing or (f == 1 and action.startswith('A') and not blocked)
        slots = [*cells, 0, 0, q['scope'], coverage, 1,
                 k+1, f, ACTION[action] if doing else 0, status,
                 t, t, delay if arrived else U, result, 0, busy, 3, int(used),
                 U, U, U, 0, count]
        struct.pack_into('<28H', data, pos+64, *slots)
    return bytes(data)
