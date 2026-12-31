"""W：固定视点，外给逐段操作和物理作用带。"""
import struct

from p2_schema import CELLS, array, integer, keys, need, parse


def physical(raw):
    q = parse(raw)
    keys(q, 'pos start body tape')
    for value, expected in zip(array(q['pos'], 3), (4, 4, 0)):
        integer(value, expected, expected)
    start = integer(q['start'], 0, 508)
    tape = array(q['tape'], 1, 8)
    n = 4 * len(tape)
    need(start % 4 == 0 and start + n <= 512, 'slice')
    energy, water, sleep = [integer(v, 0, 400000) for v in array(q['body'], 3)]
    # 从公开初值起，只有操作首拍较静止多扣 15、12 单位。
    attempts, rem = divmod(320000 - start * 20 - energy, 15)
    need(not rem and 0 <= attempts <= start // 4 and sleep == 80000 + 40 * start
         and water == 320000 - 32 * start - 12 * attempts, 'initial body')
    data = bytearray(256 + 120 * n)
    struct.pack_into('<5H', data, 0, 1, start, n, 3, 2)
    for i, row in enumerate(tape):
        action, lamp, sound, mask = array(row, 4)
        integer(action, 0, 4)
        integer(mask, 0, 255)
        for side in (lamp, sound):
            if side is not None:
                integer(side, 0, 1)
                need(action != 0, 'idle')
        for f in range(4):
            offset = 4 * i + f
            t = start + offset
            pos = 256 + 120 * offset
            doing = action if f == 0 else 0
            busy = int(doing in (1, 2))
            used = int(bool(doing) or (f == 1 and action in (1, 2)))
            energy -= 20 + 15 * bool(doing)
            water -= 32 + 12 * bool(doing)
            sleep += 40
            struct.pack_into('<8I', data, pos, energy, water, 0, 0, sleep, 0, 0, 0)
            cover = (mask >> (2 * f)) & 3
            side = (lamp, sound, None, None)[f]
            channel = f + 1
            count = int(side is not None and bool(cover & channel))
            if count:
                struct.pack_into('<4B', data, pos + 32, channel, 1, 16 + side, 1)
            tail = (*CELLS, 0, 0, 3, cover, 1, t // 4 + 1, f, doing, 1, t, t,
                    0, 1, 0, busy, 3, used, 65535, 65535, 65535, 0, count)
            struct.pack_into('<28H', data, pos + 64, *tail)
    return bytes(data)
