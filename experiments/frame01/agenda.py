"""Personal attention: compare remembered changes, not the world's damage schedule."""
from dataclasses import dataclass, replace
from fractions import Fraction
from frame import Body, Choice, Mind, View, distance, grid_point
from experience import Archive, Impulse
from planning import Work


@dataclass(frozen=True)
class Resistance:
    owner: str
    tick: int
    attempted: Choice
    reason: str


@dataclass(frozen=True)
class Inquiry:
    attempted: Choice
    axes: tuple[str, ...]
    evidence: tuple[int, ...]


AXES = ('near', 'tired', 'hunger', 'thirst')
LOCAL = ('move', 'drink', 'pick', 'cut', 'build')


@dataclass(frozen=True)
class Puzzle:
    """Which, if any, single observation predicts success here? Not a command."""
    owner: str
    opened: int
    latest: int
    action: Choice
    tile: str
    guesses: tuple[tuple[str, bool], ...]  # each value predicts success on its axis

    def __post_init__(self):
        if (not self.owner or not 0 <= self.opened <= self.latest or not self.guesses
                or self.action.verb not in LOCAL or not grid_point(self.action.target)
                or self.action != Choice(self.action.verb, self.action.target)
                or tuple(x for x, _ in self.guesses) != tuple(x for x in AXES if x in dict(self.guesses))
                or any(type(value) is not bool for _, value in self.guesses)):
            raise ValueError('malformed personal question')

    def counterexample(self, history, now):
        """Name a disconfirming receipt, not the expected or actual outcome."""
        from invariants import SUCCESS
        if len(self.guesses) != 1:
            return ''
        related = [e for e in history if (e.verb, e.at, e.tile, e.peer) ==
                   (self.action.verb, self.action.target, self.tile, '')]
        if not related or any(e.context == tuple(now[k] for k in AXES) for e in related):
            return ''
        last = related[-1]
        # A dedicated check does not by itself justify another check. A gist
        # does not witness a use at a particular place or time, either.
        if (last.tick != self.latest or not last.goal or last.goal == 'probe' or not any(last.changes)
                or len(last.context) != len(AXES) or any(type(x) is not bool for x in last.context)):
            return ''
        (axis, sign), = self.guesses
        success = SUCCESS[self.action.verb]
        if last.outcome != (success if last.context[AXES.index(axis)] == sign else 'blocked'):
            return ''
        return 'blocked' if now[axis] == sign else success


@dataclass(frozen=True)
class Unexplained:
    """Evidence that no tested sign fits. Not a goal or a judgement of interest."""
    owner: str
    action: Choice
    tile: str
    opened: int | None  # None: no puzzle ever survived this initial comparison.
    evidence: tuple[int, ...]


@dataclass(frozen=True)
class Question:
    goal: str
    objections: tuple[Choice, ...]
    reason: str
    exchange: Choice | None = None
    inquiry: Inquiry | None = None
    puzzles: tuple[Puzzle, ...] = ()
    released: tuple[Puzzle, ...] = ()
    probe: Puzzle | None = None
    refutes: str = ''  # For a single guess only; a receipt that would rule it out.
    unexplained: Unexplained | None = None


def _reconsider(owner, tick, history, prior):
    """Keep the version space, not an unbounded copy of the observations."""
    active = {(p.action, p.tile): p for p in prior}
    if (len(active) != len(prior) or len({p.opened for p in prior}) != len(prior)
            or any(p.owner != owner or p.latest >= tick - 1 for p in prior)):
        raise ValueError('duplicate, foreign or premature question')
    if not history or history[-1].tick != tick - 1:
        return prior, (), None
    event = history[-1]
    if event.peer or event.verb not in LOCAL or not event.context:
        return prior, (), None
    action = Choice(event.verb, event.at)
    key = action, event.tile
    old = active.get(key)
    if not old and (not event.expected or event.expected == event.outcome):
        return prior, (), None
    guesses = old.guesses if old else tuple((name, sign) for name in AXES for sign in (False, True))
    evidence = []
    for e in history:
        if (e.verb, e.at, e.tile) != (event.verb, event.at, event.tile) or e.peer or not e.context:
            continue
        if old and e.tick <= old.latest:
            continue
        evidence.append(e.tick)
        seen = dict(zip(AXES, e.context, strict=True))
        guesses = tuple((name, sign) for name, sign in guesses if (seen[name] == sign) == (e.outcome != 'blocked'))
    if not guesses:
        if old:
            del active[key]
        gap = Unexplained(owner, action, event.tile, old.opened if old else None, tuple(evidence))
        return tuple(active.values()), (old,) if old else (), gap
    active[key] = (replace(old, guesses=guesses, latest=event.tick) if old else
                   Puzzle(owner, event.tick, event.tick, action, event.tile, guesses))
    return tuple(active.values()), (), None


def _opportunity(b, m, v, puzzles, objections, brake, history):
    # With no learned prior over hypotheses, prefer the largest guaranteed
    # fraction eliminated by either answer. Dates break ties, never map order.
    now = dict(zip(AXES, (bool(v.near), bool(b.tired), bool(b.hunger), bool(b.thirst))))
    options = []
    for p in puzzles:
        c = p.action
        if (p.latest >= v.tick - 1 or c.verb in m.veto or c in objections or (c.target, p.tile) not in v.tiles
                or distance(c.target, b.at) > 1 or (c.verb in ('move', 'build') and c.target in v.occupied)
                or (c.verb == 'move' and (c.target == b.at or brake and brake.at == c.target))
                or (c.verb == 'build' and 'wood' not in b.bag) or (c.verb == 'cut' and 'wood' in b.bag)
                or (c.verb == 'pick' and 'fruit' in b.bag)):
            continue
        yes = sum(now[name] == sign for name, sign in p.guesses)
        n = len(p.guesses)
        if 0 < yes < n:
            options.append((Fraction(min(yes, n - yes), n), -p.opened, p, ''))
        elif refutes := p.counterexample(history, now):
            # A single guess guarantees no elimination; genuine splits come first.
            options.append((Fraction(0), -p.opened, p, refutes))
    return max(options)[2:] if options else (None, '')


def _inquire(b, target, samples):
    # Compare the same attempt, independent of the wording of the protection.
    action = Choice(target.verb, target.target, target.peer)
    related = [s for s in samples if (s.attempted.verb, s.attempted.target, s.attempted.peer)
               == (action.verb, action.target, action.peer)]
    if not any(s.barrier for s in related):
        return None, ()
    axes, against = [], []
    for i, name in enumerate(('hunger', 'thirst', 'tired', 'health')):
        passed = {s.readings[i] for s in related if not s.barrier}
        stopped = {s.readings[i] for s in related if s.barrier}
        if passed and (max(passed) < min(stopped) or max(stopped) < min(passed)):
            axes.append(name)
            against.append(getattr(b, name) in stopped)
    hypothesis = Inquiry(action, tuple(axes), tuple(s.tick for s in related))
    return hypothesis, (action,) if against and all(against) else ()


def consider(b: Body, m: Mind, v: View, urge: Impulse, tasks: tuple[Work, ...],
             commitment: str, refusal: Resistance | None, archive: Archive | None = None,
             puzzles: tuple[Puzzle, ...] = ()) -> Question:
    if (urge.owner, urge.tick) != (b.key, v.tick) or b.at != v.at:
        raise ValueError('foreign attention')
    if refusal and (refusal.owner, refusal.tick) != (b.key, v.tick - 1):
        raise ValueError('unbound resistance')
    if (any(t.owner != b.key or not 0 <= t.tick < v.tick for t in tasks)
            or len({t.goal for t in tasks}) != len(tasks)):
        raise ValueError('foreign or duplicate question')
    history = archive.episodes if archive else ()
    dates = tuple(t.tick for t in history)
    if archive and (archive.owner != b.key or any(i >= j for i, j in zip((-1, *dates), (*dates, v.tick)))):
        raise ValueError('unbound evidence')
    active, released, gap = _reconsider(b.key, v.tick, history, puzzles)
    note = f'{refusal.attempted.verb}: {refusal.reason}；' if refusal else ''
    samples = archive.attempts if archive else ()
    if any(not previous < s.tick < v.tick for previous, s in zip((-1, *(x.tick for x in samples)), samples)):
        raise ValueError('unordered motor feedback')
    target = refusal.attempted if refusal else urge.proposal
    inquiry, objections = _inquire(b, target, samples)
    if inquiry:
        note += f'尝试差异 {inquiry.axes or "未分清"}，未证实因果；'
    exchanges = {(c.verb, c.peer): c for c in urge.exchanges if c.peer in v.near and c.verb not in m.veto}
    current = (urge.goal, exchanges.get((urge.proposal.verb, urge.proposal.peer)))

    def question(goal, why, exchange=None, probe=None, refutes=''):
        return Question(goal, objections, note + why, exchange, inquiry, active, released, probe, refutes, gap)
    # Compare observed changes on separate axes. Revalue them in the present
    # body. A loss on one axis is not a universal ban on a particular verb.
    cases = {}
    records = []
    if archive:
        records.extend((e.goal, e.verb, e.peer, e.tick, e.changes) for e in archive.episodes)
        records.extend((goal, group.verb, group.peer, '概括', delta)
                       for group in archive.gists for goal, delta in group.effects)
    for goal, verb, peer, source, delta in records:
        if not goal or goal not in urge.alternatives or verb in m.veto or verb == 'wait':
            continue
        exchange = exchanges.get((verb, peer))
        if peer and exchange is None:
            continue
        *relief, health = delta
        gain = sum(min(now, delta) for now, delta in zip((b.hunger, b.thirst, b.tired), relief))
        cases.setdefault((goal, exchange), []).append((source, gain + 8 * health))
    # Unknown means unpriced. Reopen an alternative after resistance, or when
    # there is personal evidence for both sides. No reason -> remedy mapping.
    if cases and (refusal or current in cases):
        values = {g: Fraction(sum(x for _, x in rows), len(rows)) for g, rows in cases.items()}
        alternative = max(values, key=values.get)
        if values[alternative] > values.get(current, 0):
            goal, exchange = alternative
            return question(goal, f'重估 {cases}；改想 {goal}', exchange)
    if (urge.goal == 'explore' or urge.emotion == '戒备') and tasks:
        oldest = min(tasks, key=lambda t: (t.tick, t.goal))
        return question(oldest.goal, f'复核未决 #{oldest.tick}')
    if commitment and urge.goal == 'explore' and commitment in urge.alternatives:
        return question(commitment, '检查仍有前提的意图')
    if urge.goal == 'explore' and not commitment and not refusal:
        probe, refutes = _opportunity(b, m, v, active, objections, urge.flinch, history)
        if probe:
            why = f'若得到 {refutes} 则推翻最后的猜想' if refutes else '区分不同预测'
            return question('probe', f'检验 #{probe.opened} {probe.action.verb}@{probe.action.target}：{why}',
                            probe=probe, refutes=refutes)
    return question(urge.goal, '保留眼前提议', current[1])


def retain(tasks: tuple[Work, ...], considered: str, unfinished: Work | None) -> tuple[Work, ...]:
    """Only replace the question actually reviewed; never age out a suspended search."""
    if unfinished and unfinished.goal != considered:
        raise ValueError('wrong continuation')
    paused = tuple(t for t in tasks if t.goal != considered)
    return paused + ((unfinished,) if unfinished else ())
