"""本人局部的情景记忆和一步提议；两个入口独立，均不发令。

remember 取动作前的身体、视野和同拍回执。近四条保留细节，更早的只保留
按动作、地形、交互对象分组的净值（最近十六组，每组四次），不还原遗漏事实。
incline 按当前线索重估候选。lessons 是亲历短句（新到旧），recall 区分
亲历、类比、概括及短时余波。veto 只对本拍有效；give/take 仍需本人当下批准。

局限：身体同期变化不等于动作的因果效果；相似地形可能误导，延迟后果无从归因。
注意、情绪为候选取舍和活跃记忆的可查标签，不是主观体验证据。
容量、折算、时长和打分均为工程临时假设（我定，无出处），不训练参数。
"""
from dataclasses import dataclass
from itertools import pairwise

from effects import Effect
from frame import Body, Choice, Mind, Point, View, distance


@dataclass(frozen=True)
class Episode:
    tick: int
    verb: str
    at: Point
    tile: str
    outcome: str
    relief: int
    expected: str = ''
    peer: str = ''

    @property
    def value(self) -> int:
        # 未预测不算猜错；意外只放大实得的方向，不指定哪个结果值得喜欢。
        return self.relief * (2 if self.expected and self.expected != self.outcome else 1)


@dataclass(frozen=True)
class Gist:
    verb: str
    tile: str
    peer: str
    values: tuple[int, ...]


@dataclass(frozen=True)
class Archive:
    owner: str
    episodes: tuple[Episode, ...] = ()
    gists: tuple[Gist, ...] = ()


def _chronology(ticks: tuple[int, ...], now: int) -> None:
    if any(x >= y for x, y in pairwise((-1, *ticks, now))):
        raise ValueError('经历必须严格有序且早于本拍')


def _check(a: Archive, b: Body, v: View) -> None:
    if not b.key or a.owner != b.key or b.at != v.at or b.health <= 0:
        raise ValueError('本人、位置或身体状态不符')
    _chronology(tuple(t.tick for t in a.episodes), v.tick)


def _tile(v: View, at: Point) -> str:
    for p, kind in v.tiles:
        if p == at:
            return kind
    raise ValueError('位置不在视野内')


def anticipate(a: Archive, v: View, order: Choice) -> str:
    """Nearest personal precedent; a different peer is not interchangeable."""
    from invariants import SUCCESS
    _chronology(tuple(t.tick for t in a.episodes), v.tick)
    point = order.target or v.at
    kind = _tile(v, point)
    cases = [t for t in a.episodes if (t.verb, t.peer, t.tile) == (order.verb, order.peer, kind)]
    if not cases:
        return SUCCESS[order.verb]
    return max(cases, key=lambda t: (t.at == point, t.tick)).outcome


def remember(a: Archive, b: Body, v: View, order: Choice, e: Effect, expected: str) -> Archive:
    _check(a, b, v)
    outcomes = {'move': 'moved', 'pick': 'picked', 'cut': 'cut', 'build': 'built',
                'drink': 'drank', 'eat': 'ate', 'rest': 'rested', 'wait': 'still',
                'offer': 'offered', 'give': 'gave', 'take': 'received'}
    verb = order.verb
    at = order.target if order.target is not None else b.at
    tile = _tile(v, at)
    after = e.body
    if (after.key != b.key or e.tick != v.tick or e.order != order or verb not in outcomes
            or (order.target is not None) != (verb in ('move', 'pick', 'cut', 'build', 'drink'))
            or bool(order.peer) != (verb in ('offer', 'give', 'take'))
            or (order.peer and (order.peer not in v.near or order.peer == b.key))
            or distance(b.at, at) > 1 or after.at != (at if e.outcome == 'moved' else b.at)
            or (e.outcome != outcomes[verb] and not (e.outcome == 'blocked' and verb not in ('wait', 'rest')))
            or expected not in ('', 'blocked', *outcomes.values())):
        raise ValueError('回执与本人本拍动作不匹配或预测不在枚举内')
    # 只估尚未满足的饥饿能从库存中得到多少缓冲，避免把吃掉的果子再扣一次。
    stock = (min(after.hunger, 7 * after.bag.count('fruit'))
             - min(after.hunger, 7 * b.bag.count('fruit')))
    relief = (b.hunger - after.hunger + b.thirst - after.thirst + b.tired - after.tired
              + 8 * (after.health - b.health) + stock)
    event = Episode(v.tick, order.verb, at, tile, e.outcome, relief, expected, order.peer)
    episodes = (*a.episodes, event)
    gists = a.gists
    for old in episodes[:-4]:
        key = old.verb, old.tile, old.peer
        values = next((g.values for g in gists if (g.verb, g.tile, g.peer) == key), ())
        others = tuple(g for g in gists if (g.verb, g.tile, g.peer) != key)
        gists = (*others[-15:], Gist(*key, (*values[-3:], old.value)))
    return Archive(a.owner, episodes[-4:], gists)


@dataclass(frozen=True)
class Impulse:
    owner: str
    tick: int
    goal: str
    proposal: Choice
    veto: tuple[str, ...]
    lessons: tuple[str, ...]
    attention: str
    emotion: str
    recall: tuple[str, ...] = ()


def _options(b: Body, m: Mind, v: View):
    steps = tuple(at for at, tile in sorted(v.tiles) if distance(at, b.at) == 1
                  and tile in ('.', '*', '+', '=') and at not in v.occupied)
    if (b.at, '!') in v.tiles:
        for at in steps:
            yield 'shelter', Choice('move', at, score=8)
        return
    if b.tired:
        yield 'rest', Choice('rest', score=b.tired)
    if b.hunger and 'fruit' in b.bag:
        yield 'food', Choice('eat', score=b.hunger)
    last = m.past[-1] if m.past else None
    for peer in sorted(v.near):
        if not peer or peer == b.key:
            continue
        recent = (last and last.tick == v.tick - 1 and last.peer == peer
                  and last.action == 'offer' and last.outcome == 'offered')
        if 'fruit' in b.bag:
            # 上次表态只改变可提议的动作，本次仍要与自用竞争；提议不算批准。
            yield 'social', Choice('give' if recent else 'offer', peer=peer, score=3 - b.hunger)
        if 'fruit' not in b.bag and peer in m.inbox:
            yield 'social', Choice('take', peer=peer, score=b.hunger)
    for at, tile in sorted(v.tiles):
        if distance(at, b.at) <= 1 and tile == '*' and 'fruit' not in b.bag:
            yield 'food', Choice('pick', at, score=b.hunger)
        if distance(at, b.at) <= 1 and tile == '~' and b.thirst:
            yield 'water', Choice('drink', at, score=b.thirst)
    for at in steps:
        visits = sum(t.at == at for t in m.past[-4:])
        goal, score = 'explore', 2 - visits
        for dest, kind in v.tiles:
            if distance(b.at, dest) != 2 or distance(at, dest) != 1:
                continue
            if kind == '*' and 'fruit' not in b.bag and 'pick' not in m.veto and b.hunger - 1 > score:
                goal, score = 'food', b.hunger - 1
            if kind == '~' and 'drink' not in m.veto and b.thirst - 1 > score:
                goal, score = 'water', b.thirst - 1
        yield goal, Choice('move', at, score=score)


def _lesson(t: Episode) -> str:
    return f'{t.verb}:{t.outcome}@{t.at[0]},{t.at[1]}'


def _associate(a: Archive, c: Choice, at: Point, tile: str):
    key = c.verb, tile, c.peer
    cue = f'{c.verb}/{tile}/{c.peer or at}'
    total = count = 0
    evidence, events = [], []
    for t in reversed(a.episodes):
        if (t.verb, t.tile, t.peer) != key:
            continue
        exact = t.at == at
        total += t.value * (2 if exact else 1)
        count += 1
        events.append(t)
        source = '亲历' if exact else '类比'
        evidence.append(f'{cue} ← {source}#{t.tick} {_lesson(t)} 预期{t.expected or "未知"} 值{t.value:+d}')
    for g in a.gists:
        if (g.verb, g.tile, g.peer) == key:
            total += sum(g.values)
            count += len(g.values)
            evidence.append(f'{cue} ← 概括 同类{len(g.values)}次 合计{sum(g.values):+d}')
    # 同地点的细节按原值、异地类比和概括折半，均值对称取整并限幅。
    magnitude = min(6, (abs(total) + count) // (2 * count)) if count else 0
    return (-magnitude if total < 0 else magnitude), events, evidence


def incline(a: Archive, b: Body, m: Mind, v: View) -> Impulse:
    _check(a, b, v)
    _chronology(tuple(t.tick for t in m.past[-4:]), v.tick)
    danger = (b.at, '!') in v.tiles
    goal = 'shelter' if danger else 'explore'
    best = Choice('wait', reason='暂缓')
    retrieved, recall = [], []
    invitations = []
    # 意外的余波短暂改变尝试新事的意愿，不把过往对象当成仍在场。
    carry = 0
    for t in reversed(a.episodes):
        if t.expected and t.expected != t.outcome and t.relief:
            strength = max(0, 3 - (v.tick - t.tick))
            if strength:
                carry = strength if t.relief > 0 else -strength
                recall.append(f'余波#{t.tick} {_lesson(t)} 预期{t.expected} 探索{carry:+d}')
            break
    tone = carry
    for aim, c in _options(b, m, v):
        at = c.target or b.at
        bias, events, evidence = _associate(a, c, at, _tile(v, at))
        retrieved.extend(events)
        recall.extend(evidence)
        if c.verb == 'take':
            invitations.append(c.score + bias)
        if abs(bias) > abs(tone):
            tone = bias
        score = c.score + bias + (carry if aim == 'explore' else 0)
        if c.verb not in m.veto and score > best.score:
            goal = aim
            best = Choice(c.verb, c.target, c.peer, f'{aim} 经验{bias:+d}', score)
    # Visible needs may deserve search even if no immediate step goes there.
    # Waiting for a route is not authority to act on the distant tile.
    if not danger:
        for at, tile in sorted(v.tiles):
            if distance(b.at, at) != 2:
                continue
            if tile == '*' and 'fruit' not in b.bag and not {'pick', 'eat'}.intersection(m.veto):
                aim, pressure = 'food', b.hunger
            elif tile == '~' and 'drink' not in m.veto:
                aim, pressure = 'water', b.thirst
            else:
                continue
            if aim != goal and pressure - 1 > best.score:
                goal = aim
                best = Choice('wait', reason=f'寻找通路 {at}', score=pressure - 1)
    attention = f'{goal}:{best.verb}:{best.peer or best.target or b.at}'
    emotion = '期待' if tone > 0 else '戒备' if tone < 0 else '平静'
    if danger:
        emotion = '警觉'
    # 远处旧址已进入视野时可提醒规划，即使尚不能在那一格动手。
    for t in reversed(a.episodes):
        if not t.peer and t not in retrieved and (t.at, t.tile) in v.tiles:
            retrieved.append(t)
            recall.append(f'旧址#{t.tick} {_lesson(t)} 地形{t.tile}')
    lessons = tuple(_lesson(t) for t in reversed(a.episodes) if t in retrieved)
    # 否决接口只有动词粒度；全部在场邀请都拒绝才补本拍否决。
    veto = m.veto
    if invitations and max(invitations) <= 0 and 'take' not in veto:
        veto = (*veto, 'take')
    return Impulse(b.key, v.tick, goal, best, veto, lessons, attention, emotion, tuple(recall))
