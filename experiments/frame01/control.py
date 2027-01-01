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
    if vote.review:
        forbidden.update(vote.review.objections)
    if 'wait' in forbidden:
        raise ValueError('cannot remove abstention')
    # Grant a prefix only. Consent to a future exchange is not consent now.
    prefix = []
    exchanges = ('give', 'take', 'offer')
    for action in (() if outdated else vote.plan):
        if action.verb in forbidden or (prefix and action.verb in exchanges):
            break
        if (action.verb in exchanges and (vote.review or vote.impulse.verb in exchanges)
                and (action.verb, action.peer) != (vote.impulse.verb, vote.impulse.peer)):
            # A plan for a different person or act cannot inherit this willingness.
            break
        prefix.append(action)
        if action.verb in exchanges:
            break
    if prefix and tuple(prefix) != remaining:
        return Authority(owner, tick, 'thought', tuple(prefix), False, 'current reconsideration')
    if (remaining and commitment == focus and remaining[0].verb not in forbidden
            and remaining[0].verb not in exchanges):
        return Authority(owner, tick, 'skill', None, False, 'continue unchanged intention')
    if prefix:
        return Authority(owner, tick, 'thought', tuple(prefix), False, 'explicit reauthorization')
    if vote.impulse.verb not in forbidden:
        reason = 'superseded earlier goal' if outdated else 'available now'
        return Authority(owner, tick, 'impulse', (vote.impulse,), False, reason)
    return Authority(owner, tick, 'decline', (), True, 'withdraw and inhibit')
