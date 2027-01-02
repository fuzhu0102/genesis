"""Independent consistency checks over supplied records. Never call life components."""
from collections import Counter
from frame import Trace, distance

SUCCESS = {'move': 'moved', 'pick': 'picked', 'drink': 'drank', 'eat': 'ate',
           'rest': 'rested', 'wait': 'still', 'build': 'built', 'cut': 'cut',
           'offer': 'offered', 'take': 'received', 'give': 'gave'}
TILES = {'picked': ('*', '+'), 'built': ('~', '='), 'cut': ('T', '.'), 'drank': ('~', '~')}
GOODS = {'picked': ('fruit', 1), 'received': ('fruit', 1), 'gave': ('fruit', -1),
         'ate': ('fruit', -1), 'built': ('wood', -1), 'cut': ('wood', 1)}


def check(ok):
    if not ok:
        raise ValueError('inconsistent history delta')


def check_memory(tick, prior, next_mind, effect, damaged):
    order, outcome = effect.order, effect.outcome
    trace = Trace(tick, effect.body.at, order.verb, outcome, order.peer)
    check(next_mind.past == (*prior.past[-3:], trace) and next_mind.inbox == effect.heard)
    check(next_mind.veto == prior.veto)
    released = ((prior.focus == '休息' and effect.body.tired == 0)
                or (prior.focus == '果子' and outcome == 'ate'))
    check(next_mind.focus == ('' if released else prior.focus))
    shared = outcome in ('gave', 'received')
    check(next_mind.interest == (0 if shared else min(7, prior.interest + 1)))
    change = -2 if outcome == 'moved' else 1
    check(next_mind.curiosity == min(7, max(0, prior.curiosity + change)))
    relations = dict(prior.affinity)
    if shared:
        relations[order.peer] = min(6, relations.get(order.peer, 0) + 2)
    check(next_mind.affinity == tuple(sorted(relations.items())))
    places = dict(prior.places)
    if order.target is not None:
        gain = {'picked': 2, 'drank': 2, 'built': 1, 'blocked': -2}.get(outcome, 0)
        gain = -4 if damaged else gain
        places[order.target] = min(5, max(-5, places.get(order.target, 0) + gain))
    check(next_mind.places == tuple(sorted(places.items())))


def check_delta(scene, following, before, after, orders, effects, rules):
    check(rules in ('frame01-v1', 'cognition-04'))
    tick = scene.tick
    changes = {}
    # Check the witness for each contested cell independently of mapping order.
    # A valid losing order needs an earlier successful receipt, not just a rival.
    priority = {k: (i - tick) % len(orders) for i, k in enumerate(sorted(orders))}
    claimed = {}
    displaced = []
    messages = {k: [] for k in orders}
    occupied = {p.body.at for p in before.values()}
    for key, c in orders.items():
        e = effects[key]
        b, a, out = before[key].body, e.body, e.outcome
        check(e.tick == tick and e.order == c and c.verb in SUCCESS)
        check(out == SUCCESS[c.verb] or (out == 'blocked' and c.verb not in ('wait', 'rest')))
        check((c.target is not None) == (c.verb in ('move', 'cut', 'drink', 'build', 'pick')))
        check(bool(c.peer) == (c.verb in ('offer', 'give', 'take')))
        if c.peer:
            check(c.peer in orders and c.peer != key)
            check(distance(b.at, before[c.peer].body.at) <= (2 if tick % 12 < 8 else 1))
        if c.verb in ('offer', 'eat'):
            check((out != 'blocked') == ('fruit' in b.bag))
        if c.verb in ('give', 'take'):
            partner = orders[c.peer]
            giver = b if c.verb == 'give' else before[c.peer].body
            matched = (partner.peer == key and {c.verb, partner.verb} == {'give', 'take'}
                       and 'fruit' in giver.bag)
            check((out != 'blocked') == matched)
        if out == 'offered':
            check('fruit' in b.bag)
            messages[c.peer].append(key)
        if out in ('received', 'gave'):
            reciprocal = 'gave' if out == 'received' else 'received'
            check(effects[c.peer].outcome == reciprocal and orders[c.peer].peer == key)
        goods = Counter(b.bag)
        if out in GOODS:
            item, delta = GOODS[out]
            goods[item] += delta
        check(goods == Counter(a.bag))
        check(a.at == (c.target if out == 'moved' else b.at))
        if out == 'moved':
            check(a.at not in occupied)
        if c.target is not None:
            # A failed attempt still leaves a place impression, but claims no cell.
            check(type(c.target) is tuple and len(c.target) == 2)
            x, y = c.target
            check(type(x) is int and type(y) is int)
            check(0 <= y < len(scene.rows) and 0 <= x < len(scene.rows[0]))
            check(distance(c.target, b.at) <= 1)
            tile = scene.rows[y][x]
            if c.verb == 'move':
                eligible = tile not in '#~T' and c.target not in occupied
            else:
                eligible = tile == TILES[SUCCESS[c.verb]][0] and (c.verb != 'build' or 'wood' in b.bag)
            if out != 'blocked':
                check(eligible and c.target not in claimed)
                claimed[c.target] = priority[key]
            elif eligible:
                displaced.append((c.target, priority[key]))
            if out in TILES:
                old, new = TILES[out]
                check(scene.rows[y][x] == old)
                changes[c.target] = new
        check(a.hunger == max(0, b.hunger + (tick % 4 == 3) - 7 * (out == 'ate')))
        check(a.thirst == max(0, b.thirst + (tick % 3 == 2) - 8 * (out == 'drank')))
        spent = c.verb not in ('wait', 'rest', 'offer')
        check(a.tired == max(0, b.tired + spent - 4 * (out == 'rested')))
        damage = (max(a.hunger, a.thirst) >= 12) + (scene.rows[a.at[1]][a.at[0]] == '!')
        check(a.health == max(0, b.health - damage))
        if rules == 'frame01-v1':
            check(before[key].thread is after[key].thread is None)
            check_memory(tick, before[key].mind, after[key].mind, e, damage > 0)
        else:
            from continuity import check_record
            check_record(scene, before[key], after[key], e)
    for target, rank in displaced:
        check(target in claimed and claimed[target] < rank)
    for key, senders in messages.items():
        check(effects[key].heard == tuple(sorted(senders)))
    for y, row in enumerate(scene.rows):
        for x, tile in enumerate(row):
            default = '*' if tile == '+' and tick % 4 == 3 else tile
            check(following.rows[y][x] == changes.get((x, y), default))
