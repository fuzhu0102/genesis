"""D12 测试替身：情景记忆和一步提议；两个入口独立，均不发令。

remember 取动作前的身体、视野和同拍回执。近四条保留细节，更早的只保留
按动作、地形、交互对象分组的得失、情境和身体变化（最近十六组，每组四次）。
incline 按当前线索重估候选。lessons 是亲历短句（新到旧），recall 区分
亲历、类比、概括及短时余波。aversion 表示抵触，不是本人的否决。

局限：同期变化和短时后续得失都不证明因果；类比可能误导。
注意、情绪为候选取舍和活跃记忆的可查标签，不是主观体验证据。
容量、折算、时长和打分均为工程临时假设（我定，无出处），不训练参数。
"""
from dataclasses import dataclass
from itertools import pairwise
from fractions import Fraction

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
    context: tuple[bool, ...] = ()
    goal: str = ''
    changes: tuple[int, int, int, int] = (0, 0, 0, 0)
    stride: Point | None = None
    interrupted: Point | None = None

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
    contexts: tuple[tuple[bool, ...], ...] = ()
    effects: tuple[tuple[str, tuple[int, int, int, int]], ...] = ()


@dataclass(frozen=True)
class Attempt:
    tick: int
    attempted: Choice
    readings: tuple[int, int, int, int]
    barrier: str  # Empty means dispatched, not necessarily successful.


@dataclass(frozen=True)
class Practice:
    """A local displacement tendency, never a remembered journey or purpose."""
    tile: str
    stride: Point
    strength: int

    def __post_init__(self):
        if (self.tile not in ('.', '*', '+', '=') or self.stride not in ((0, 1), (0, -1), (1, 0), (-1, 0))
                or type(self.strength) is not int or not 1 <= self.strength <= 4):
            raise ValueError('invalid practice cue')


@dataclass(frozen=True)
class Archive:
    owner: str
    episodes: tuple[Episode, ...] = ()
    gists: tuple[Gist, ...] = ()
    attempts: tuple[Attempt, ...] = ()
    practice: tuple[Practice, ...] = ()

    def __post_init__(self):
        if len({(p.tile, p.stride) for p in self.practice}) != len(self.practice):
            raise ValueError('duplicate practice cue')


def _chronology(ticks: tuple[int, ...], now: int) -> None:
    if any(x >= y for x, y in pairwise((-1, *ticks, now))):
        raise ValueError('经历必须严格有序且早于本拍')


def _check(a: Archive, b: Body, v: View) -> None:
    if not b.key or a.owner != b.key or b.at != v.at or b.health <= 0:
        raise ValueError('本人、位置或身体状态不符')
    _chronology(tuple(t.tick for t in a.episodes), v.tick)
    _chronology(tuple(t.tick for t in a.attempts), v.tick)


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


def _context(b, v):
    return bool(v.near), bool(b.tired), bool(b.hunger), bool(b.thirst)


def remember(a: Archive, b: Body, v: View, order: Choice, e: Effect, expected: str, goal='',
             attempted: Choice | None = None, barrier: str = '', interrupted: Point | None = None) -> Archive:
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
    delta = (b.hunger - after.hunger, b.thirst - after.thirst, b.tired - after.tired, after.health - b.health)
    stride = (at[0] - b.at[0], at[1] - b.at[1]) if e.outcome == 'moved' else None
    if interrupted and (interrupted == stride or distance(interrupted, (0, 0)) != 1):
        raise ValueError('invalid correction')
    event = Episode(v.tick, order.verb, at, tile, e.outcome, relief, expected, order.peer,
                    _context(b, v), goal, delta, stride, interrupted)
    episodes = (*a.episodes, event)
    gists = a.gists
    for old in episodes[:-4]:
        key = old.verb, old.tile, old.peer
        group = next((g for g in gists if (g.verb, g.tile, g.peer) == key), Gist(*key, ()))
        contexts = (*(group.contexts or ((),) * len(group.values))[-3:], old.context)
        effects = (*group.effects[-3:], (old.goal, old.changes))
        others = tuple(g for g in gists if (g.verb, g.tile, g.peer) != key)
        gists = (*others[-15:], Gist(*key, (*group.values[-3:], _return(old, a.episodes)),
                                     contexts if any(contexts) else (), effects if any(g for g, _ in effects) else ()))
    if (bool(barrier) != (attempted is not None) or
            attempted and (verb != 'wait' or goal or attempted.verb == 'wait')):
        raise ValueError('inconsistent motor feedback')
    attempts = a.attempts
    if attempted or verb != 'wait':
        sample = Attempt(v.tick, attempted or order, (b.hunger, b.thirst, b.tired, b.health), barrier)
        attempts = (*attempts[-7:], sample)
    # Learn from the actual displacement, not from what was proposed. An
    # interruption concerns the abandoned target's terrain, not the new one.
    weights = {(p.tile, p.stride): p.strength for p in a.practice}
    if interrupted:
        dest = (b.at[0] + interrupted[0], b.at[1] + interrupted[1])
        cue = (_tile(v, dest), interrupted)
        if cue in weights:
            weights[cue] -= 1
    if stride:
        cue = (tile, stride)
        weights[cue] = min(4, weights.get(cue, 0) + 1)
    practice = tuple(Practice(t, d, n) for (t, d), n in sorted(weights.items()) if n)
    return Archive(a.owner, episodes[-4:], gists, attempts, practice)


@dataclass(frozen=True)
class Routine:
    owner: str
    tick: int
    step: Choice
    evidence: tuple[int, ...]
    practice: Practice | None = None


def _practiced_step(a, b, v, moves):
    """Fall back to condensed evidence only when the recent pair has faded."""
    if any(t.barrier and t.attempted.verb == 'move' and t.tick >= v.tick - 4 for t in a.attempts):
        return None
    recalled = []
    for cue in a.practice:
        d = cue.stride
        target = b.at[0] + d[0], b.at[1] + d[1]
        if (not 2 <= cue.strength <= v.tick or target in v.occupied or (target, cue.tile) not in v.tiles
                or any(e.interrupted == d for e in a.episodes)
                or any((e.stride, e.tile, e.at, e.outcome) != (d, cue.tile, b.at, 'moved') for e in moves)):
            continue
        recalled.append((cue, target))
    if not recalled:
        return None
    best = max(c.strength for c, _ in recalled)
    winners = [(c, dest) for c, dest in recalled if c.strength == best]
    if len(winners) == 1:
        cue, dest = winners[0]
        return Routine(b.key, v.tick, Choice('move', dest), (), cue)
    return None


def _stride(a, b, m, v):
    """Two practiced displacements, not a chosen destination or an urge score."""
    if 'move' in m.veto:
        return None
    moves = [t for t in a.episodes if t.verb == 'move']
    if len(moves) < 2:
        return _practiced_step(a, b, v, moves)
    first, last = moves[-2:]
    d = last.stride
    if (not d or first.stride != d or distance(d, (0, 0)) != 1 or first.tile != last.tile
            or first.outcome != 'moved' or last.outcome != 'moved' or last.at != b.at
            or any(e.tick > first.tick and e.interrupted == d for e in a.episodes)
            or any(t.tick > first.tick and t.barrier and t.attempted.verb == 'move' for t in a.attempts)):
        return None
    point = (b.at[0] + d[0], b.at[1] + d[1])
    if point not in v.occupied and (point, last.tile) in v.tiles:
        return Routine(b.key, v.tick, Choice('move', point), (first.tick, last.tick))
    return None


@dataclass(frozen=True)
class Flinch:
    owner: str
    tick: int
    at: Point
    evidence: int


def _flinch(a, b, v):
    """One-shot conditioned inhibition. No inferred cause or alternate target."""
    seen = set()
    for e in reversed(a.episodes):
        if e.verb != 'move' or e.at in seen:
            continue
        seen.add(e.at)
        if (e.expected == 'moved' and e.outcome == 'blocked' and e.relief < 0
                and e.context and e.context[0] == bool(v.near) and distance(b.at, e.at) == 1
                and (e.at, e.tile) in v.tiles and e.at not in v.occupied
                and not any(t.tick > e.tick and t.barrier == 'conditioned pause'
                            and t.attempted.target == e.at for t in a.attempts)):
            return Flinch(b.key, v.tick, e.at, e.tick)
    return None


@dataclass(frozen=True)
class Impulse:
    owner: str
    tick: int
    goal: str
    proposal: Choice
    aversion: tuple[str, ...]
    lessons: tuple[str, ...]
    attention: str
    emotion: str
    recall: tuple[str, ...] = ()
    alternatives: tuple[str, ...] = ()
    exchanges: tuple[Choice, ...] = ()
    routine: Routine | None = None
    flinch: Flinch | None = None


def _options(b: Body, m: Mind, v: View):
    steps = tuple(at for at, tile in sorted(v.tiles) if distance(at, b.at) == 1
                  and tile in ('.', '*', '+', '=') and at not in v.occupied)
    if (b.at, '!') in v.tiles:
        for at in steps:
            yield 'shelter', Choice('move', at, score=8)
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
            yield 'social', Choice('give' if recent else 'offer', peer=peer, score=3)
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


def _return(t: Episode, episodes: tuple[Episode, ...]):
    # Empirical discounted return from this person's own contiguous observations.
    # Never infer the missing portion of a history. No bonus for any verb.
    result = t.value
    for lag in range(1, 4):
        following = next((e for e in episodes if e.tick == t.tick + lag), None)
        if not following:
            break
        result += int(following.relief / (2 ** lag))
    return result


def _contrast(samples, context):
    # Choose the most informative observed contrast, not a predefined cause.
    # Ambiguous or one-sided observations support no distinction.
    contrasts = []
    for i, name in enumerate(('近邻', '疲劳', '饥饿', '口渴')):
        groups = [[value for x, value in samples if x and x[i] == side] for side in (False, True)]
        if not all(groups):
            continue
        lo, hi = (Fraction(sum(g), len(g)) for g in groups)
        if lo != hi:
            contrasts.append((abs(hi - lo), i, name))
    contrasts.sort(reverse=True)
    if not contrasts or len(contrasts) > 1 and contrasts[0][0] == contrasts[1][0]:
        return None, ''
    _, axis, name = contrasts[0]
    return axis, f'{name}={context[axis]}，按个人经历区分，未证实因果'


def _associate(a: Archive, c: Choice, at: Point, tile: str, context):
    key = c.verb, tile, c.peer
    cue = f'{c.verb}/{tile}/{c.peer or at}'
    total = count = 0
    evidence, events = [], []
    recent = [(t, _return(t, a.episodes)) for t in reversed(a.episodes) if (t.verb, t.tile, t.peer) == key]
    pooled = [(x, y) for g in a.gists if (g.verb, g.tile, g.peer) == key
              for x, y in zip(g.contexts or ((),) * len(g.values), g.values, strict=True)]
    axis, reason = _contrast([(t.context, value) for t, value in recent] + pooled, context)
    if reason:
        evidence.append(f'{cue} {reason}')
    for t, revised in recent:
        if axis is not None and (not t.context or t.context[axis] != context[axis]):
            continue
        exact = t.at == at
        total += revised * (2 if exact else 1)
        count += 1
        events.append(t)
        source = '亲历' if exact else '类比'
        evidence.append(f'{cue} ← {source}#{t.tick} {_lesson(t)} 预期{t.expected or "未知"} 值{t.value:+d}')
        if revised != t.value:
            evidence.append(f'后续#{t.tick} 当时{t.value:+d} 现估{revised:+d}，未证实因果')
    values = [y for x, y in pooled if axis is None or (x and x[axis] == context[axis])]
    if values:
        total += sum(values)
        count += len(values)
        evidence.append(f'{cue} ← 概括 同类{len(values)}次 合计{sum(values):+d}')
    # 同地点的细节按原值、异地类比和概括折半，均值对称取整并限幅。
    magnitude = min(6, (abs(total) + count) // (2 * count)) if count else 0
    return (-magnitude if total < 0 else magnitude), events, evidence


def incline(a: Archive, b: Body, m: Mind, v: View, focus=None) -> Impulse:
    _check(a, b, v)
    if focus and (focus.owner != b.key or not 0 <= focus.tick == v.tick - 1 or not focus.frontier):
        raise ValueError('foreign or stale attentional set')
    _chronology(tuple(t.tick for t in m.past[-4:]), v.tick)
    danger = (b.at, '!') in v.tiles
    goal = 'shelter' if danger else 'explore'
    best = Choice('wait', reason='暂缓')
    retrieved, recall = [], []
    if focus:
        recall.append(f'未决#{focus.tick} {focus.goal} 同类线索优先')
    invitations, exchanges = [], []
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
    alternatives, assessed = {}, set()
    for aim, c in _options(b, m, v):
        at = c.target or b.at
        kind = _tile(v, at)
        assessed.add((c.verb, kind, c.peer))
        if c.verb not in m.veto:
            alternatives[aim] = None
            if c.peer:
                exchanges.append(Choice(c.verb, peer=c.peer))
        bias, events, evidence = _associate(a, c, at, kind, _context(b, v))
        retrieved.extend(events)
        recall.extend(evidence)
        if c.verb == 'take':
            invitations.append(c.score + bias)
        if abs(bias) > abs(tone):
            tone = bias
        score = c.score + bias + (carry if aim == 'explore' else 0) + int(bool(focus and focus.goal == aim))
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
            pressure += int(bool(focus and focus.goal == aim))
            if aim != goal and pressure - 1 > best.score:
                goal = aim
                best = Choice('wait', reason=f'寻找通路 {at}', score=pressure - 1)
    attention = f'{goal}:{best.verb}:{best.peer or best.target or b.at}'
    emotion = '期待' if tone > 0 else '戒备' if tone < 0 else '平静'
    if danger:
        emotion = '警觉'
    # 远处旧址已进入视野时可提醒规划，即使尚不能在那一格动手。
    for t in reversed(a.episodes):
        if not t.peer and (t.verb, t.tile, t.peer) not in assessed and (t.at, t.tile) in v.tiles:
            retrieved.append(t)
            recall.append(f'旧址#{t.tick} {_lesson(t)} 地形{t.tile}')
    lessons = tuple(_lesson(t) for t in reversed(a.episodes) if t in retrieved)
    aversion = ('take',) if invitations and max(invitations) <= 0 else ()
    return Impulse(b.key, v.tick, goal, best, aversion, lessons, attention, emotion, tuple(recall),
                   tuple(alternatives), tuple(exchanges), _stride(a, b, m, v), _flinch(a, b, v))
