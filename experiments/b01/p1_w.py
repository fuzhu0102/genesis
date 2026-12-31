"""W。只计算外给动作带的一片。"""
import struct

from schema import array, boolean, choice, integer, must, require_keys
from p1_base import ACTIONS, UNIT, advance, body, obstacle, read, view

_CELL = (0x1000, 0x1011, 0x1022, 0x1031, 0x1040, 0x1050)
_U = 65535


def physical(raw):
    q = read(raw)
    require_keys(q, 'start state view link tape')
    start = integer(q['start'], 0, 511)
    state = body(q['state'])
    scene = view(q['view'])
    link = boolean(q['link'])
    tape = array(q['tape'], 1, min(32, 512-start))
    data = bytearray(256+120*len(tape))
    struct.pack_into('<5H', data, 0, 1, start, len(tape), 3, 3)
    left = 0
    shield = False
    for i, row in enumerate(tape):
        t = start+i
        op, blocked, supply, weather, exposed, cover, lamp, sound, after = array(row, 9, 9)
        for flag in (blocked, supply, exposed, lamp, sound):
            boolean(flag)
        integer(weather, 0, 2)
        integer(cover, 0, 3)
        if t % 4 == 0:
            shield = False
        if left:
            must(op == 'MORE', 'unfinished motion')
            allowed = True
        else:
            action = choice(op, ACTIONS)
            root = t
            allowed = obstacle(action, scene, supply) == 'ok'
            left = 3 if action == 'JUMP' else 2 if action == 'STEP' else 1
        must(not supply or action in ('EAT', 'DRINK'), 'supply')
        must(not blocked or (allowed and action in ('STEP', 'JUMP', 'PRESS')), 'block')
        must(action != 'PRESS' or t % 4 == 0, 'activation phase')
        done = allowed and not blocked and left == 1
        left = left-1 if allowed and not blocked else 0
        status = 4 if not allowed else 3 if blocked else 2 if left else 1
        move = (1 if action == 'STEP' else 2 if action == 'JUMP' else 0) if done else 0
        turn = 1 if action == 'LEFT' else 2 if action == 'RIGHT' else 0
        if move or turn:
            must(after is not None, 'new view')
        if after is not None:
            scene = view(after)
        # 私有传动只改变后续局部暴露。钟灯、外声分列，不回写动作。
        temperature = weather*(UNIT//2) if exposed and not shield else 0
        if done and action == 'PRESS':
            shield = link
        state = advance(state, action if allowed else 'WAIT', done, temperature)
        pos = 256+120*i
        struct.pack_into('<8I', data, pos, *state)
        count = 0
        for channel, event in ((1, lamp), (2, sound)):
            if event and cover & channel:
                struct.pack_into('<4B', data, pos+32+4*count, channel, 1, 16, 1)
                count += 1
        cells = [0 if c is None else _CELL[c] for c in scene[:6]]
        slots = [*cells, 0, 0, 3, cover, 1, root+1, t-root,
                 ACTIONS.index(action), status, root, t, 0, move, turn, left, 3,
                 int(allowed and action != 'WAIT'), _U, _U,
                 _U if scene[6] is None else scene[6], 0, count]
        struct.pack_into('<28H', data, pos+64, *slots)
    must(not left, 'open action at clip end')
    return bytes(data)
