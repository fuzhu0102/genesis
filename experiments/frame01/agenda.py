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
class Question:
    goal: str
    objections: tuple[str, ...]
    reason: str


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
        if peer and peer != urge.proposal.peer:
            continue
        *relief, health = delta
        gain = sum(min(now, delta) for now, delta in zip((b.hunger, b.thirst, b.tired), relief))
        cases.setdefault(goal, []).append((source, gain + 8 * health))
    # Unknown means unpriced. Reopen an alternative after resistance, or when
    # there is personal evidence for both sides. No reason -> remedy mapping.
    if cases and (refusal or urge.goal in cases):
        values = {g: Fraction(sum(x for _, x in rows), len(rows)) for g, rows in cases.items()}
        alternative = max(values, key=values.get)
        if values[alternative] > values.get(urge.goal, 0):
            return Question(alternative, (), note + f'重估 {cases}；改想 {alternative}')
    if (urge.goal == 'explore' or urge.emotion == '戒备') and tasks:
        oldest = min(tasks, key=lambda t: (t.tick, t.goal))
        return Question(oldest.goal, (), note + f'复核未决 #{oldest.tick}')
    if commitment and urge.goal == 'explore' and commitment in urge.alternatives:
        return Question(commitment, (), note + '检查仍有前提的意图')
    return Question(urge.goal, (), note + '保留眼前提议')


def retain(tasks: tuple[Work, ...], considered: str, unfinished: Work | None) -> tuple[Work, ...]:
    """Only replace the question actually reviewed; never age out a suspended search."""
    if unfinished and unfinished.goal != considered:
        raise ValueError('wrong continuation')
    paused = tuple(t for t in tasks if t.goal != considered)
    return paused + ((unfinished,) if unfinished else ())
