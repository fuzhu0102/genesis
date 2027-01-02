"""D12 旧运动对照：含替身产生的停步信号，不接入正式路径。

保护许可仅为停止已获准动作并输出 wait；不自动选择休息、移动或交换。
疲劳 >=10 拦截耗力动作是未经验证的工程假设；阻止进入 ! 也不能保证安全，
包括已站在危险格时。offer/give/take 必须作为本拍唯一新授权，take 还需 inbox。
wait 因空闲、停止、保护或等待回执而产生时不绑定技能回执；显式授权的 wait
则绑定。待决未收到时只输出不绑定的 wait，stop 撤销后续但保留在途回执。
调用方必须原子保存最新版 Skill，避免并发/旧快照重放；这里无法鉴别伪造的
Effect，也不证明身体数据或对方同意，结果仍须由环境独立裁定。
"""
from dataclasses import dataclass, replace
from effects import Effect
from frame import Choice, Body, Mind, View


@dataclass(frozen=True)
class Skill:
    owner: str
    remaining: tuple[Choice, ...] = ()
    pending: Choice | None = None
    pending_tick: int | None = None
    last_tick: int = -1
    cancelled: bool = False


@dataclass(frozen=True)
class Motion:
    owner: str
    tick: int
    order: Choice
    skill: Skill
    reason: str


def _check(b: Body, m: Mind, v: View, c: Choice,
           grant: tuple[Choice, ...] | None) -> str:
    spatial = ('move', 'pick', 'drink', 'cut', 'build')
    social = ('offer', 'give', 'take')
    if c.verb not in (*spatial, *social, 'wait', 'rest', 'eat'):
        return 'unknown action'
    if c.verb in m.veto or not b.health:
        return 'veto or inactive body'
    if b.tired >= 10 and c.verb not in ('wait', 'rest', 'offer'):
        return 'fatigue protection'
    if c.verb in social:
        if c.target is not None or not c.peer or c.peer == b.key or c.peer not in v.near:
            return 'peer unavailable'
        if grant is None or len(grant) != 1:
            return 'exchange needs current approval'
        if c.verb in ('give', 'offer') and 'fruit' not in b.bag:
            return 'no fruit'
        if c.verb == 'take' and c.peer not in m.inbox:
            return 'no recent offer'
        return ''
    if c.peer:
        return 'unexpected peer'
    if c.verb not in spatial:
        if c.target is not None:
            return 'unexpected target'
        return 'no fruit' if c.verb == 'eat' and 'fruit' not in b.bag else ''
    p = c.target
    if (type(p) is not tuple or len(p) != 2 or any(type(x) is not int for x in p)
            or abs(p[0] - b.at[0]) + abs(p[1] - b.at[1]) > 1):
        return 'target out of reach'
    tiles = [kind for point, kind in v.tiles if point == p]
    if len(tiles) != 1:
        return 'target not visible'
    tile = tiles[0]
    if c.verb == 'move':
        if p == b.at or p in v.occupied or tile not in ('.', '*', '+', '='):
            return 'unsafe or occupied destination'
    elif tile != {'pick': '*', 'drink': '~', 'cut': 'T', 'build': '~'}[c.verb]:
        return 'changed terrain'
    elif c.verb == 'build' and ('wood' not in b.bag or p in v.occupied):
        return 'cannot build'
    return ''


def dispatch(b: Body, m: Mind, v: View, prior: Skill,
             grant: tuple[Choice, ...] | None, stop: bool, flinch=None) -> Motion:
    if prior.owner != b.key or b.at != v.at or v.tick <= prior.last_tick:
        raise ValueError('owner, view or tick mismatch')
    if flinch and ((flinch.owner, flinch.tick) != (b.key, v.tick) or not 0 <= flinch.evidence < v.tick):
        raise ValueError('foreign or stale inhibition')
    if stop:
        if prior.pending is not None:
            state = replace(prior, remaining=(prior.pending,), last_tick=v.tick, cancelled=True)
            return Motion(b.key, v.tick, Choice('wait'), state, 'stopped; await receipt')
        return Motion(b.key, v.tick, Choice('wait'), Skill(b.key, last_tick=v.tick), 'stopped')
    if prior.pending is not None:
        return Motion(b.key, v.tick, Choice('wait'), replace(prior, last_tick=v.tick), 'await receipt')
    remaining = prior.remaining if grant is None else grant
    if not remaining:
        return Motion(b.key, v.tick, Choice('wait'), Skill(b.key, last_tick=v.tick), 'idle')
    order = remaining[0]
    reason = _check(b, m, v, order, grant)
    if not reason and flinch and order.verb == 'move' and order.target == flinch.at:
        reason = 'conditioned pause'
    if reason:
        return Motion(b.key, v.tick, Choice('wait'), Skill(b.key, last_tick=v.tick), reason)
    return Motion(b.key, v.tick, order,
                  Skill(b.key, remaining, order, v.tick, v.tick), 'approved')


def confirm(skill: Skill, e: Effect) -> Skill:
    if (skill.pending is None or not skill.remaining or
            skill.pending != skill.remaining[0] or skill.pending_tick is None or skill.pending_tick > skill.last_tick or
            e.body.key != skill.owner or e.tick != skill.pending_tick or e.order != skill.pending):
        raise ValueError('unbound receipt')
    success = {'wait': 'still', 'rest': 'rested', 'eat': 'ate', 'drink': 'drank',
               'cut': 'cut', 'build': 'built', 'move': 'moved', 'pick': 'picked',
               'offer': 'offered', 'give': 'gave', 'take': 'received'}
    if (e.order.verb not in success or
            (e.outcome != success[e.order.verb] and
             not (e.outcome == 'blocked' and e.order.verb not in ('wait', 'rest')))):
        raise ValueError('invalid outcome')
    return replace(skill, remaining=skill.remaining[1:] if e.outcome != 'blocked' and not skill.cancelled else (),
                   pending=None, pending_tick=None, cancelled=False)
