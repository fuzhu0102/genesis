"""局部规划候选。手写接口示例（不启动）：

    deliberate(Body('Q', (0, 0), 6, 0), Mind(),
               View(2, (0, 0), (((1, 0), '*'),), ()), 'food', None, ())

按步数、可见目标的乐观余程和受阻经历排序。每片最多新展开 SLICE 个节点，
另核对有界旧树；Work 是本人在旧 tick 的未决尝试，不是动作许可。
未决和放弃都没有计划，后者 work 为空。veto 只用于本拍。Choice.reason
给出成功时的预期回执名；Trace 只够核对动作常识，不证明曾采纳哪条计划。

局限：只看当前小视野，假设本人的前置步骤成功、占据不变，不模拟体力消耗、
争抢或他人意向。限深和剪枝会漏解。社交只提议当拍，后续仍需本人重审。
Mind、View、lessons 不带归属字段，必须由调用方保证同源。
"""
from dataclasses import dataclass, field, replace
from control import Program, SOCIAL
from frame import Body, Choice, Mind, Point, Tile, View, distance, grid_point


Path = tuple[Choice, ...]
# 逻辑片、总展开数和深度都是工程假设（我定，无出处）。
SLICE, LIMIT, DEPTH = 2, 24, 6
WALK = ('.', '*', '=', '+')
EXPECTED = (('move', 'moved'), ('eat', 'ate'), ('pick', 'picked'), ('drink', 'drank'),
            ('cut', 'cut'), ('build', 'built'), ('rest', 'rested'), ('offer', 'offered'),
            ('give', 'gave'), ('take', 'received'), ('wait', 'still'))


def _step(verb, target=None, peer=''):
    return Choice(verb, target, peer, dict(EXPECTED)[verb])


@dataclass(frozen=True)
class Work:
    owner: str
    tick: int
    goal: str
    origin: Point | None = None
    frontier: tuple[Path, ...] = ()
    expanded: tuple[Path, ...] = ()
    tiles: tuple[Tile, ...] = ()
    occupied: tuple[Point, ...] = ()
    bag: tuple[str, ...] = ()
    veto: tuple[str, ...] = ()
    recent: tuple[Point, ...] = ()


@dataclass(frozen=True)
class Influence:
    """Source of a change in candidate order. Not a grant or a payoff."""
    tick: int
    purpose: str


@dataclass(frozen=True)
class Decision:
    """A judgement about one candidate and the actual alternative it would displace."""
    mode: str
    topic: str
    candidate: Path
    alternative: Program
    progress: int | None = None
    precedent: int | None = None
    refutes: str = ''
    influence: Influence | None = None


def _key(c):
    return c.verb, c.target, c.peer


def _source(idea, body, view, events):
    at = idea.bypassed
    if at is None:
        return None
    sites = sorted(p for p, tile in view.tiles if tile == '~' and distance(body.at, p) <= 1)
    if (idea.topic != 'water' or not body.thirst or 'drink' in idea.veto or len(idea.plan) != 1
            or not grid_point(at) or not sites or at != sites[0] or idea.plan[0].verb != 'drink'
            or idea.plan[0].target not in sites[1:]):
        raise ValueError('unbound comparison')
    # Retrieval collapses equal sentences. Even if only one passed a context
    # filter, do not guess a date from the sentence alone.
    matches = [e for e in events if (e.verb, e.at, e.outcome) == ('drink', at, 'blocked')]
    if not matches or any(not grid_point(e.at) or type(e.tick) is not int or e.tile != '~' or e.peer
                          or e.goal not in ('probe', 'water') for e in matches):
        raise ValueError('unbound source')
    return Influence(matches[0].tick, matches[0].goal) if len(matches) == 1 else None


def _bound_probe(owner, tick, plan, question):
    q = question.probe
    if (question.goal != 'probe' or not q or q not in question.puzzles or q.owner != owner
            or q.latest >= tick - 1 or len(plan) != 1 or _key(q.action) != _key(plan[0])
            or (len(q.guesses) == 1) != bool(question.refutes)
            or question.refutes not in ('', 'blocked', dict(EXPECTED)[q.action.verb])):
        raise ValueError('unbound probe')
    return q


@dataclass(frozen=True)
class Thought:
    owner: str
    tick: int
    work: Work | None
    plan: Path
    veto: tuple[str, ...]
    reason: str
    rejected: Path = ()
    topic: str = field(kw_only=True)
    decision: Decision | None = None
    held: Work | None = None
    bypassed: Point | None = None  # First direct option displaced in this search, not an earlier intention.

    @property
    def pending(self):
        return self.work or self.held

    def weigh(self, body, view, archive, draft, question):
        """Compare personal evidence after finding a route, before granting it.

        Use the latest matching episode, not a fixed bonus for a particular action.
        A productive commitment has a presumption of continuity, not a veto.
        One beat of hesitation after an unexpected loss is an engineering hypothesis.
        """
        dates = tuple(e.tick for e in archive.episodes)
        if ((self.owner, self.tick) != (body.key, view.tick) or body.at != view.at
                or (draft.owner, draft.tick) != (self.owner, self.tick) or archive.owner != body.key
                or draft.source not in ('ongoing', 'habit', 'idle') or self.topic != question.goal
                or self.decision or self.held or (self.work and self.plan)
                or any(x >= y for x, y in zip((-1, *dates), (*dates, self.tick)))):
            raise ValueError('unbound proposal or evidence')
        influence = _source(self, body, view, archive.episodes)
        if not self.plan:
            return self
        first = self.plan[0]
        denied = {_key(c) for c in question.objections + self.rejected}
        target = first.target or body.at
        kind = dict(view.tiles).get(target)
        if self.topic == 'probe':
            q = _bound_probe(self.owner, self.tick, self.plan, question)
            if q.tile != kind or draft.aim or first.verb in self.veto or _key(first) in denied:
                raise ValueError('unavailable probe')
            now = dict(near=bool(view.near), tired=bool(body.tired), hunger=bool(body.hunger),
                       thirst=bool(body.thirst))
            yes = sum(now[name] == sign for name, sign in q.guesses)
            challenge = question.refutes
            if challenge:
                if challenge != q.counterexample(archive.episodes, now):
                    raise ValueError('unsupported counterexample')
            elif not 0 < yes < len(q.guesses):
                raise ValueError('no competing predictions')
            # A personal cost can outlive the original purpose. A question
            # alone, however, is not evidence for a dated cost.
            prior = next((e for e in reversed(archive.episodes) if e.tick == q.latest
                          and (e.verb, e.at, e.tile, e.peer) == (first.verb, target, kind, '')), None)
            burden = prior and (prior.changes[3] < 0 or any(
                need and change < 0 for need, change in zip((body.hunger, body.thirst, body.tired),
                                                           prior.changes[:3])))
            if challenge:
                # Repeating the last outcome would disprove the guess only
                # when the personal precedent and the guess disagree now.
                if not prior:
                    raise ValueError('missing personal precedent')
                weak = prior.outcome != challenge
            else:
                weak = prior and prior.outcome == 'blocked' and yes < len(q.guesses) - yes
            mode = 'pass' if burden and weak else 'adopt'
            return replace(self, decision=Decision(mode, self.topic, self.plan, draft,
                                                   precedent=prior.tick if prior else None, refutes=challenge))
        example = next((e for e in reversed(archive.episodes)
                        if (e.goal, e.verb, e.peer, e.at, e.tile) ==
                        (self.topic, first.verb, first.peer, target, kind)), None)
        last = archive.episodes[-1] if archive.episodes else None
        progress = None
        if (draft.source == 'ongoing' and draft.grant and draft.aim and last
                and (last.tick, last.goal) == (self.tick - 1, draft.aim)
                and last.relief > 0 and last.outcome not in ('blocked', 'still')
                and _key(draft.grant[0]) != _key(first) and draft.grant[0].verb not in self.veto
                and _key(draft.grant[0]) not in denied):
            progress = last
        if first.verb in self.veto or _key(first) in denied:
            mode = 'oppose'
        elif progress and (not example or example.outcome == 'blocked' or example.relief <= progress.relief):
            mode = 'keep'
        elif (example and example.tick == self.tick - 1 and example.outcome == 'blocked'
              and example.expected and example.expected != example.outcome and example.relief < 0):
            mode = 'defer'
        else:
            mode = 'adopt'
        decision = Decision(mode, self.topic, self.plan, draft, progress.tick if progress else None,
                            example.tick if example else None, influence=influence)
        held = None
        if mode in ('keep', 'defer') and not any(c.peer or c.verb in SOCIAL for c in self.plan):
            # A completed path re-enters the search frontier. _resume must
            # revalidate its assumptions before it can be considered again.
            held = Work(self.owner, self.tick, self.topic, body.at, (self.plan,), (),
                        tuple(sorted(view.tiles)), tuple(sorted(view.occupied)), body.bag, self.veto)
        return replace(self, decision=decision, held=held)

    def amend(self, draft, question):
        """主动改写同一动作程序。没有新的指示，就不作改写。"""
        if ((self.owner, self.tick) != (draft.owner, draft.tick) or self.topic != question.goal
                or draft.source not in ('idle', 'ongoing', 'habit')
                or self.work and (self.plan or (self.work.owner, self.work.tick, self.work.goal)
                                  != (self.owner, self.tick, question.goal))):
            raise ValueError('stale or conflicting instruction')

        d = self.decision
        if (bool(self.plan) != bool(d) or d and (
                (d.topic, d.candidate, d.alternative) != (self.topic, self.plan, draft)
                or d.refutes != question.refutes or d.refutes and self.topic != 'probe'
                or d.mode not in ('adopt', 'oppose', 'keep', 'defer', 'pass')
                or d.mode == 'keep' and (draft.source != 'ongoing' or not draft.grant or d.progress != self.tick - 1)
                or d.mode == 'defer' and d.precedent != self.tick - 1)):
            raise ValueError('candidate lacks a matching decision')
        if d and (self.topic == 'probe' or d.mode == 'pass'):
            q = _bound_probe(self.owner, self.tick, self.plan, question)
            if (d.mode not in ('adopt', 'pass') or self.held or draft.aim or d.progress is not None
                    or (d.mode == 'pass' or d.refutes) and d.precedent != q.latest):
                raise ValueError('invalid probe decision')
        denied = {_key(c) for c in self.rejected + question.objections}
        if 'wait' in self.veto or _key(Choice('wait')) in denied:
            raise ValueError('cannot remove abstention')
        if d and d.mode == 'oppose' and self.plan[0].verb not in self.veto and _key(self.plan[0]) not in denied:
            raise ValueError('unsupported objection')
        # Opposing the candidate is not an instruction to abandon the old
        # program. Apply actual objections to that program at their own cut.
        override = d and d.mode == 'adopt'
        path = self.plan if override else draft.grant
        for i, c in enumerate(path):
            paused = i == 0 and d and d.mode in ('defer', 'pass') and _key(c) == _key(self.plan[0])
            if c.verb in self.veto or _key(c) in denied or paused:
                path = path[:i]
                break
            if c.verb in SOCIAL or c.peer:
                selected = question.exchange
                if (i == 0 and override and question.goal == 'social' and selected and c.peer
                        and c.verb in SOCIAL and _key(c) == _key(selected)):
                    path = path[:1]
                else:
                    path = path[:i]
                break
        correction = None
        if draft.source == 'habit' and (not path or _key(path[0]) != _key(draft.grant[0])):
            correction = draft.grant[0].target
        if not path and (denied or override or draft.grant or d and d.mode == 'oppose'):
            return Program(self.owner, self.tick, 'decline', (), '', correction)
        if override:
            return Program(self.owner, self.tick, 'thought', path, question.goal, correction)
        return draft if path == draft.grant else replace(draft, grant=path)


@dataclass(frozen=True)
class _State:
    at: Point
    fruit: bool
    wood: bool
    opened: tuple[Point, ...] = ()
    trail: tuple[Point, ...] = ()


def _tile(w, point):
    return next((t for p, t in w.tiles if p == point), None)


def _options(w, s, p):
    """只在假设成功的分支里增加材料、改变通路；不写入视野。"""
    if p is None:
        if w.goal == 'rest':
            yield _step('rest'), s
        if w.goal == 'food' and s.fruit:
            yield _step('eat'), s
        return
    if distance(s.at, p) > 1:
        return
    tile = '.' if p in s.opened else _tile(w, p)
    # A body occupies the square, not the ground resource. Picking never touches its bag.
    if p not in w.occupied and p != s.at and p not in s.trail and tile in WALK:
        yield _step('move', p), replace(s, at=p, trail=s.trail + (s.at,))
    if tile == '*' and w.goal in ('food', 'probe') and not s.fruit:
        yield _step('pick', p), replace(s, fruit=True)
    if tile == '~' and w.goal in ('water', 'probe'):
        yield _step('drink', p), s
    if tile == 'T' and not s.wood:
        yield _step('cut', p), replace(s, wood=True, opened=s.opened + (p,), trail=())
    if tile == '~' and s.wood and p not in w.occupied:
        yield _step('build', p), replace(s, wood=False, opened=s.opened + (p,), trail=())


def _done(w, path):
    if not path:
        return False
    c = path[-1]
    if w.goal == 'explore':
        return c.verb == 'move' and c.target not in w.recent and c.target != w.origin
    if w.goal == 'shelter':
        return c.verb == 'move'
    return c.verb in ('eat', 'drink', 'rest')  # _options 限定对应目标


def _risk(c, at, lessons):
    # 同地同动作的相反例相抵；一次净失败多算一步（我定，无出处）。
    x, y = c.target or at
    misses = lessons.count(f'{c.verb}:blocked@{x},{y}')
    hits = lessons.count(f'{c.verb}:{c.reason}@{x},{y}')
    return max(0, misses - hits)


def _rank(w, path, s, lessons):
    """先比已用步数加乐观余程，同分时离完成更近者先。"""
    if _done(w, path):
        left = 0
    elif w.goal == 'food' and s.fruit:
        left = 1
    elif w.goal in ('food', 'water'):
        target, cost = ('*', 2) if w.goal == 'food' else ('~', 1)
        left = cost + min((max(0, distance(p, s.at) - 1) for p, t in w.tiles
                           if t == target and p not in s.opened), default=DEPTH)
    else:
        left = 1
    # 无目标动作只可能在路径末尾，事发地即该分支的终点。
    return len(path) + left + sum(_risk(c, s.at, lessons) for c in path), left


def _project(w, path):
    """逐步核对旧路径，只查已选的目标；不得插入额外动作。"""
    if len(path) > DEPTH:
        return None
    s = _State(w.origin, 'fruit' in w.bag, 'wood' in w.bag)
    for i, action in enumerate(path):
        if type(action) is not Choice or (action.target is not None and not grid_point(action.target)):
            return None
        if _done(w, path[:i]) or action.verb in w.veto:
            return None
        s = next((after for c, after in _options(w, s, action.target) if c == action), None)
        if s is None:
            return None
    return s


def _branches(w, path, state):
    if len(path) < DEPTH:
        for point in (None,) + tuple(p for p, _ in w.tiles):
            for action, after in _options(w, state, point):
                if action.verb not in w.veto:
                    yield action, after


def _covered(w, path, state, old, saved):
    """只比两次假设下可用的下一步，不延伸路径。失效的旧子路另行逐条剔除。"""
    previous = _project(old, saved)
    if previous is None or _done(old, saved):
        return False
    known = {c for c, _ in _branches(old, saved, previous)}
    return all(c in known for c, _ in _branches(w, path, state))


def _resume(w, old, past):
    """核对缓存路径；有新选择才重开旧节点，独立分支仍可接续。"""
    root = (((), _project(w, ())),)
    if not old or old.goal != w.goal or old.origin is None:
        return root, ()
    # 每次展开至多四个邻格各两种操作，加原地操作。
    if len(old.expanded) > LIMIT or len(old.frontier) > LIMIT * 10:
        raise ValueError('未决树越界')
    moved = old.origin != w.origin
    if moved:
        # 只在紧邻两拍间有本人移动记录时，才卸掉相符前缀；新起点也可另寻路。
        last = past[-1] if past else None
        if not (last and last.tick == old.tick == w.tick - 1 and last.at == w.origin
                and last.action == 'move' and last.outcome == 'moved'
                and distance(old.origin, w.origin) == 1):
            return root, ()
    queue = root if moved else ()
    expanded = ()
    for saved in old.expanded + old.frontier:
        if moved and (len(saved) < 2 or saved[0] != _step('move', w.origin)):
            continue
        path = saved[1:] if moved else saved
        s = _project(w, path)
        if s is None:
            continue
        if saved in old.expanded and not _done(w, path) and _covered(w, path, s, old, saved):
            expanded += (path,)
        else:
            queue += ((path, s),)
    return (queue, expanded) if queue else (root, ())


def _possible(w):
    if w.goal == 'food':
        return 'eat' not in w.veto and ('fruit' in w.bag or
                ('pick' not in w.veto and any(t == '*' for _, t in w.tiles)))
    if w.goal == 'water':
        return 'drink' not in w.veto and any(t == '~' for _, t in w.tiles)
    if w.goal == 'rest':
        return 'rest' not in w.veto
    if w.goal == 'shelter':
        return _tile(w, w.origin) == '!' and 'move' not in w.veto
    return 'move' not in w.veto


def _reflect(b, m, v, goal):
    """Trace.at 是事后位置，不能用它杜撰受阻的目标格。"""
    veto, note, offered = m.veto, '', ''
    last = m.past[-1] if m.past else None
    if last and last.tick == v.tick - 1:
        success = dict(EXPECTED).get(last.action)
        if last.expected and last.outcome != last.expected:
            note = f'{last.action} 预计 {last.expected}，实得 {last.outcome}；'
        elif last.outcome == 'blocked':
            note = ('受阻，预料之内；' if last.expected else
                    f'{last.action} 未达到 {success}，实得 blocked，原预测未知；')
        if last.outcome == 'blocked':
            # 协作落空另按对象审议，不能因一人拒绝而否决所有人。
            prev = m.past[-2] if len(m.past) > 1 else None
            repeat = (prev and prev.tick == last.tick - 1 and prev.action == last.action
                      and prev.at == last.at and prev.outcome == 'blocked')
            if repeat and last.action not in ('wait', 'offer', 'give', 'take'):
                if not (goal == 'shelter' and last.action == 'move'):
                    veto += (last.action,)
        if last.action == 'offer' and last.outcome == 'offered':
            offered = last.peer
    if offered:
        if offered not in v.near:
            note += '表态对象不在视野；'
        elif 'fruit' not in b.bag:
            note += '已无果子可交付；'
        elif goal != 'social':
            note += '上次表态本拍未续授权；'
    return tuple(dict.fromkeys(veto)), note, offered


def _social(w, m, v, offered, candidate):
    """仅提出本拍一个动作，不将双方同意或交付写入未来。"""
    visible = tuple(sorted(k for k in v.near if k and k != w.owner))
    if 'fruit' in w.bag:
        options = [Choice('give' if k == offered else 'offer', peer=k) for k in visible]
    else:
        options = [Choice('take', peer=k) for k in visible if k in m.inbox]
    if candidate is None and options:
        candidate = next((c for c in options if c.peer == offered), options[0])
    if candidate not in options or candidate.verb in w.veto:
        return (), ()
    # Short semantic cues have no peer identity. Consult personal traces instead.
    matches = [t.outcome for t in m.past[-4:] if (t.action, t.peer) == (candidate.verb, candidate.peer)]
    c = _step(candidate.verb, peer=candidate.peer)
    if matches.count('blocked') > matches.count(c.reason):
        return (), (candidate,)
    return (c,), ()


def deliberate(b: Body, m: Mind, v: View, goal: str, prior: Work | None,
               lessons: tuple[str, ...], exchange: Choice | None = None, probe=None) -> Thought:
    if not b.key or b.at != v.at or b.health <= 0 or v.tick < 0:
        raise ValueError('身体或视野无效')
    points = tuple(p for p, _ in v.tiles)
    if not all(grid_point(p) for p in (b.at, v.at) + points + v.occupied):
        raise ValueError('非法位置')
    if any(p in points[:i] for i, p in enumerate(points)):
        raise ValueError('重复的视野格')
    if any(not 0 <= t.tick < v.tick for t in m.past[-4:]):
        raise ValueError('经历时刻无效')
    if goal not in ('food', 'water', 'rest', 'social', 'explore', 'shelter', 'probe'):
        raise ValueError('未知目标')
    if ((goal == 'probe') != (probe is not None) or probe and (probe.owner != b.key
            or probe.latest >= v.tick - 1 or exchange or prior)):
        raise ValueError('缺少本人的待查问题或夹带其他许可')
    if prior and (prior.owner != b.key or not 0 <= prior.tick < v.tick):
        raise ValueError('非本人旧片')
    veto, note, offered = _reflect(b, m, v, goal)
    w = Work(b.key, v.tick, goal, b.at, (), (), tuple(sorted(v.tiles)),
             tuple(sorted(v.occupied)), b.bag, veto, tuple(t.at for t in m.past[-4:]))
    if probe:
        # Look for a feasible observation, not a substitute that would answer a different question.
        target = probe.action.target
        start = _State(b.at, 'fruit' in b.bag, 'wood' in b.bag)
        plan = tuple(c for c, _ in _options(w, start, target) if _key(c) == _key(probe.action)
                     and c.verb not in veto and _tile(w, target) == probe.tile)
        why = '给最后的猜想找反例' if len(probe.guesses) == 1 else '检验相互冲突的预测'
        return Thought(b.key, v.tick, None, plan, veto, note + (why if plan else '这次无法检验'), topic=goal)
    if goal == 'social':
        plan, rejected = _social(w, m, v, offered, exchange)
        if (offered in v.near and 'fruit' in b.bag and not rejected
                and not any(c.verb == 'give' and c.peer == offered for c in plan)):
            note += '上次表态本拍未续授权；'
        why = '仅本拍提议，结果未知' if plan else '不提出交换'
        if rejected:
            why = f'与 {rejected[0].peer} 的同类行动落空较多，本拍反对'
        return Thought(b.key, v.tick, None, plan, veto, note + why, rejected, topic=goal)
    if not _possible(w):
        return Thought(b.key, v.tick, None, (), veto, note + '缺少可行前提', topic=goal)
    queue, expanded = _resume(w, prior, m.past)
    stop = len(expanded) + SLICE
    first_drink = None
    while queue:
        queue = tuple(sorted(queue, key=lambda pair: _rank(w, *pair, lessons)))
        path, s = queue[0]
        if _done(w, path):
            # Equal length, zero remaining distance. Only the local risk term
            # can change the stable order of these already generated choices.
            bypassed = first_drink if len(path) == 1 and path[0].target != first_drink else None
            return Thought(b.key, v.tick, None, path, veto, note + '按步数与同地受阻代价选路', topic=goal,
                           bypassed=bypassed)
        if len(expanded) >= LIMIT:
            break
        if len(expanded) == stop:
            work = replace(w, frontier=tuple(p for p, _ in queue), expanded=expanded)
            return Thought(b.key, v.tick, work, (), veto, note + '未决', topic=goal)
        queue = queue[1:]
        expanded += (path,)
        for action, after in _branches(w, path, s):
            child = path + (action,)
            if child not in expanded and (child, after) not in queue:
                queue += ((child, after),)
                if (not path and prior is None and goal == 'water' and b.thirst
                        and action.verb == 'drink' and first_drink is None):
                    first_drink = action.target
    return Thought(b.key, v.tick, None, (), veto, note + '搜索范围内未找到可行办法', topic=goal)
