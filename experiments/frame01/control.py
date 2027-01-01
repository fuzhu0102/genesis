"""One person's control arbitration. No clock, world, network, body writes or rewards."""
from dataclasses import dataclass
from frame import Choice
from agenda import Question


@dataclass(frozen=True)
class Ballot:
    owner: str
    tick: int
    goal: str
    impulse: Choice
    plan: tuple[Choice, ...]
    veto: tuple[str, ...]
    pending: bool
    considered: str = ''
    opposition: tuple[str, ...] = ()
    review: Question | None = None
    rejected: tuple[Choice, ...] = ()


@dataclass(frozen=True)
class Authority:
    owner: str
    tick: int
    source: str
    grant: tuple[Choice, ...] | None
    stop: bool
    reason: str


def resolve(owner, tick, veto, commitment, remaining, vote):
    if (vote.owner, vote.tick) != (owner, tick) or (vote.pending and vote.plan):
        raise ValueError('foreign, stale or unfinished proposal')
    focus = vote.review.goal if vote.review else vote.goal
    outdated = bool(vote.considered and vote.considered != focus)
    forbidden = set(veto).union(vote.veto, () if outdated else vote.opposition)
    objections = vote.review.objections if vote.review else ()
    if not outdated:
        objections += vote.rejected
    denied = {(c.verb, c.target, c.peer) for c in objections}

    def barred(c):
        return c.verb in forbidden or (c.verb, c.target, c.peer) in denied

    if barred(Choice('wait')):
        raise ValueError('cannot remove abstention')
    # Grant a prefix only. Consent to a future exchange is not consent now.
    prefix = []
    exchanges = ('give', 'take', 'offer')
    for action in (() if outdated else vote.plan):
        if barred(action) or (prefix and action.verb in exchanges):
            break
        if action.verb in exchanges:
            selected = vote.review.exchange if vote.review else vote.impulse
            if focus != 'social' or not selected:
                break
            if ((vote.review or selected.verb in exchanges) and
                    (action.verb, action.target, action.peer) != (selected.verb, selected.target, selected.peer)):
                break
        prefix.append(action)
        if action.verb in exchanges:
            break
    if prefix and tuple(prefix) != remaining:
        return Authority(owner, tick, 'thought', tuple(prefix), False, 'current reconsideration')
    if (remaining and commitment == focus and not barred(remaining[0])
            and remaining[0].verb not in exchanges):
        return Authority(owner, tick, 'skill', None, False, 'continue unchanged intention')
    if prefix:
        return Authority(owner, tick, 'thought', tuple(prefix), False, 'explicit reauthorization')
    if not barred(vote.impulse):
        reason = 'superseded earlier goal' if outdated else 'available now'
        return Authority(owner, tick, 'impulse', (vote.impulse,), False, reason)
    return Authority(owner, tick, 'decline', (), True, 'withdraw and inhibit')
