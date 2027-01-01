"""Personal attention: compare remembered changes, not the world's damage schedule."""
from dataclasses import dataclass
from fractions import Fraction
from frame import Body, Choice, Mind, View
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


@dataclass(frozen=True)
class Question:
    goal: str
    objections: tuple[Choice, ...]
    reason: str
    exchange: Choice | None = None
    inquiry: Inquiry | None = None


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
             commitment: str, refusal: Resistance | None, archive: Archive | None = None) -> Question:
    if (urge.owner, urge.tick) != (b.key, v.tick) or b.at != v.at:
        raise ValueError('foreign attention')
    if refusal and (refusal.owner, refusal.tick) != (b.key, v.tick - 1):
        raise ValueError('unbound resistance')
    if (any(t.owner != b.key or not 0 <= t.tick < v.tick for t in tasks)
            or len({t.goal for t in tasks}) != len(tasks)):
        raise ValueError('foreign or duplicate question')
    if archive and (archive.owner != b.key or any(not 0 <= t.tick < v.tick for t in archive.episodes)):
        raise ValueError('unbound evidence')
    note = f'{refusal.attempted.verb}: {refusal.reason}；' if refusal else ''
    samples = archive.attempts if archive else ()
    if any(not previous < s.tick < v.tick for previous, s in zip((-1, *(x.tick for x in samples)), samples)):
        raise ValueError('unordered motor feedback')
    target = refusal.attempted if refusal else urge.proposal
    inquiry, objections = _inquire(b, target, samples)
    if inquiry:
        note += f'尝试差异 {inquiry.axes or "未分清"}，未证实因果；'
    exchanges = {(c.verb, c.peer): c for c in urge.exchanges if c.peer in v.near and c.verb not in urge.veto}
    current = (urge.goal, exchanges.get((urge.proposal.verb, urge.proposal.peer)))

    def question(goal, why, exchange=None):
        return Question(goal, objections, note + why, exchange, inquiry)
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
    return question(urge.goal, '保留眼前提议', current[1])


def retain(tasks: tuple[Work, ...], considered: str, unfinished: Work | None) -> tuple[Work, ...]:
    """Only replace the question actually reviewed; never age out a suspended search."""
    if unfinished and unfinished.goal != considered:
        raise ValueError('wrong continuation')
    paused = tuple(t for t in tasks if t.goal != considered)
    return paused + ((unfinished,) if unfinished else ())
