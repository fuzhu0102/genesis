"""One immutable cognitive boundary per person. No step or recovery API."""
from dataclasses import dataclass
from control import Authority
from experience import Archive, Impulse
from frame import Person, View
from motor import Motion, Skill
from planning import Thought, Work
from agenda import Question, Resistance


@dataclass(frozen=True)
class Record:
    view: View
    impulse: Impulse
    considered: str
    cues: tuple[str, ...]
    thought: Thought
    permission: Authority
    motion: Motion
    expected: str
    review: Question


@dataclass(frozen=True)
class Thread:
    archive: Archive
    skill: Skill
    record: Record | None = None
    tasks: tuple[Work, ...] = ()
    resistance: Resistance | None = None


def prior_for(p: Person, tick: int) -> Thread:
    key = p.body.key
    if p.thread is None:
        if tick:
            raise ValueError('missing personal history')
        return Thread(Archive(key), Skill(key))
    t = p.thread
    if (t.archive.owner != key or t.skill.owner != key or t.skill.last_tick != tick - 1
            or t.skill.pending is not None or t.skill.pending_tick is not None or t.skill.cancelled):
        raise ValueError('foreign or incomplete personal state')
    if not tick:
        if t != Thread(Archive(key), Skill(key)):
            raise ValueError('nonempty origin')
        return t
    r = t.record
    if (not r or r.view.tick != tick - 1 or not t.archive.episodes
            or t.archive.episodes[-1].tick != tick - 1
            or any((x.owner, x.tick) != (key, tick - 1)
                   for x in (r.impulse, r.thought, r.permission, r.motion))
            or (r.thought.work and (r.thought.work.owner, r.thought.work.tick,
                                    r.thought.work.goal) != (key, tick - 1, r.considered))):
        raise ValueError('foreign or stale cognitive record')
    return t


def check_record(scene, p, following, effect):
    """Check custody and observable deltas. Never run a second decision or settlement."""
    from dataclasses import replace
    from frame import Trace, distance
    from invariants import SUCCESS, check
    from experience import Attempt, Episode, Gist
    tick, b, a, order = scene.tick, p.body, effect.body, effect.order
    old = prior_for(p, tick)
    new = prior_for(following, tick + 1)
    r = new.record
    v, urge, idea, permit, act = r.view, r.impulse, r.thought, r.permission, r.motion
    radius = 2 if tick % 12 < 8 else 1
    neighbors = [q.body for q in scene.people if q.body.key != b.key and distance(q.body.at, b.at) <= radius]
    check(v.at == b.at and v.near == tuple(sorted(x.key for x in neighbors if x.health)))
    check(v.occupied == tuple(sorted(x.at for x in neighbors)))
    check(v.tiles == tuple(((x, y), tile) for y, row in enumerate(scene.rows)
                           for x, tile in enumerate(row) if distance(b.at, (x, y)) <= radius))
    check(not (idea.work and idea.plan) and set(r.cues) <= set(urge.lessons))
    if idea.work:
        check(idea.work.origin == b.at and idea.work.tiles == tuple(sorted(v.tiles))
              and idea.work.occupied == v.occupied and idea.work.bag == b.bag and idea.work.frontier)
    current = r.considered == r.review.goal
    check(current)
    suspended = tuple(t for t in old.tasks if t.goal != r.considered)
    check(new.tasks == suspended + ((idea.work,) if idea.work else ()))
    selected = r.review.exchange
    if selected:
        check(r.considered == 'social' and selected in urge.exchanges and selected.peer in v.near)
    check(all(c == selected for c in idea.rejected))
    banned = set(p.mind.veto).union(urge.veto, idea.veto)
    denied = {(c.verb, c.target, c.peer) for c in r.review.objections + idea.rejected}
    inquiry = r.review.inquiry
    if inquiry:
        key = inquiry.attempted
        records = [s for s in old.archive.attempts if (s.attempted.verb, s.attempted.target, s.attempted.peer)
                   == (key.verb, key.target, key.peer)]
        check(any(s.barrier for s in records) and inquiry.evidence == tuple(s.tick for s in records))
    if r.review.objections:
        check(inquiry and inquiry.axes and r.review.objections == (inquiry.attempted,))
    check(permit.stop == (permit.source == 'decline'))
    if permit.source == 'skill':
        check(permit.grant is None and old.record and old.record.considered == r.considered)
        path = old.skill.remaining
        check(path and path[0].verb not in ('take', 'give', 'offer'))
    elif permit.source == 'thought':
        path = permit.grant
        check(current and path and path == idea.plan[:len(path)])
        check(not any(c.verb in ('take', 'give', 'offer') for c in path[1:]))
        if path[0].peer:
            check(len(path) == 1 and selected and (path[0].verb, path[0].peer) == (selected.verb, selected.peer))
    elif permit.source == 'impulse':
        path = permit.grant
        check(path == (urge.proposal,))
    else:
        check(permit.source == 'decline' and permit.grant == ())
        path = ()
    check(act.order == order and order.verb not in banned)
    if path:
        check(path[0].verb not in banned and (path[0].verb, path[0].target, path[0].peer) not in denied)
    if act.reason == 'approved':
        check(path and path[0] == order and act.skill == Skill(b.key, path, order, tick, tick))
        suffix = () if effect.outcome == 'blocked' else path[1:]
    else:
        check(order.verb == 'wait' and act.skill == Skill(b.key, last_tick=tick))
        suffix = ()
    check(new.skill == Skill(b.key, suffix, last_tick=tick))
    check(new.resistance == (Resistance(b.key, tick, path[0], act.reason)
                             if path and act.reason != 'approved' else None))
    attempts = old.archive.attempts
    if new.resistance or order.verb != 'wait':
        readings = (b.hunger, b.thirst, b.tired, b.health)
        attempts = (*attempts[-7:], Attempt(tick, path[0], readings, act.reason if new.resistance else ''))
    check(new.archive.attempts == attempts)
    trace = Trace(tick, a.at, order.verb, effect.outcome, order.peer, r.expected)
    check(following.mind == replace(p.mind, past=(*p.mind.past[-3:], trace), inbox=effect.heard))
    check(r.expected in (SUCCESS[order.verb], 'blocked'))
    target = order.target or b.at
    gain = sum(getattr(b, x) - getattr(a, x) for x in ('hunger', 'thirst', 'tired'))
    gain += 8 * (a.health - b.health)
    gain += min(a.hunger, 7 * a.bag.count('fruit')) - min(a.hunger, 7 * b.bag.count('fruit'))
    context = (bool(v.near), bool(b.tired), bool(b.hunger), bool(b.thirst))
    delta = (b.hunger - a.hunger, b.thirst - a.thirst, b.tired - a.tired, a.health - b.health)
    aim = urge.goal if permit.source == 'impulse' else r.considered
    event = Episode(tick, order.verb, target, dict(v.tiles)[target], effect.outcome, gain, r.expected, order.peer,
                    context, aim if act.reason == 'approved' else '', delta)
    check(new.archive.episodes == (*old.archive.episodes[-3:], event))
    pool = {(g.verb, g.tile, g.peer): g for g in old.archive.gists}
    for expired in old.archive.episodes[:-3]:
        key = expired.verb, expired.tile, expired.peer
        value = expired.value
        for lag, later in enumerate(old.archive.episodes[1:], 1):
            if later.tick != expired.tick + lag:
                break
            value += int(later.relief / (2 ** lag))
        prior = pool.pop(key, Gist(*key, ()))
        contexts = (*(prior.contexts or ((),) * len(prior.values))[-3:], expired.context)
        effects = (*prior.effects[-3:], (expired.goal, expired.changes))
        pool[key] = Gist(*key, (*prior.values[-3:], value), contexts if any(contexts) else (),
                         effects if any(g for g, _ in effects) else ())
    check(new.archive.gists == tuple(pool.values())[-16:])
