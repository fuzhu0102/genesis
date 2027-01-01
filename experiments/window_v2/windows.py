"""独立于冻结版的两窗投影。调用方同时提供 experiments/b01 的导入路径。"""
from fractions import Fraction
import p4_schema as s
import p4_d_choice as choice
import p4_d_view as view
import p4_r_view as learn


def _receipt(v, k, t):
    # Validate the whole receipt even when a hard veto is present.
    value, status = view._read(v, k, t)
    separate, covered = t[5:]
    veto = 'isolation' if not separate else 'coverage' if not covered else None
    return (None if veto else value), (veto or status), veto


def _again(v, k, x):
    src, draws, base, env, t, split = s.arr(x, 6)
    target = choice.content(v, k-1, src, True)[-1]
    s.need(target)
    z, b = map(s.draw, s.arr(draws, 2))
    view._account(base, k)
    env_stop = view._env(env, k+1)
    value, status, veto = _receipt(v, k, t)
    if value is None:
        s.need(split is None)
    else:
        view._account(split, k)
        view._subset(base, [split])
    stop = env_stop or veto
    plan = view._choose(base if value is None else split, z, b, 1)
    action = 0 if stop else plan[0]
    return [action, stop or plan[1], [1, 4], [1, 2] if action else [1, 4], status, plan, target]


def _candidates(mode, errors, flags, relation):
    scores = [None if r is None else s.fraction(r, top=2) for r in s.arr(errors, 3)]
    for i, flag in enumerate(s.arr(flags, 3)):
        s.need(not s.flag(flag) or scores[i] is not None)
    s.enum(relation, 'same inverse different unknown')
    if relation in ('same', 'inverse'):
        s.need(scores[1] == scores[2] and flags[1] == flags[2])
    sides = [i for i in (1, 2) if flags[0] and flags[i] and scores[i] < scores[0]]
    if mode == 'group' and len(sides) == 2 and relation not in ('same', 'inverse'):
        return [] if scores[1] == scores[2] else [min(sides, key=scores.__getitem__)]
    return sides


def record(raw):
    q = s.card(raw)
    s.enum(q['op'], 'score')
    mode = s.enum(q['v'], 'menu group')
    # P4's counts, eligibility and losses, not its single winning column.
    result = learn.project(dict(q, v='base'))
    errors, flags = result[3:5]
    pairs = [(r[4], r[5]) for r in q['x'][1] if len(r) == 9]
    if len(pairs) < s.PUBLISH or any(None in pair for pair in pairs):
        relation = 'unknown'
    elif all(a == b for a, b in pairs):
        relation = 'same'
    elif all(a != b for a, b in pairs):
        relation = 'inverse'
    else:
        relation = 'different'
    return s.result(q, [errors, flags, relation, _candidates(mode, errors, flags, relation)])


def _complete(base, split):
    return all(a[j] + b[j] == row[j] for row, a, b in zip(base, *split) for j in range(4))


def _compare(mode, k, x):
    src, draws, base, env, pub = s.arr(x, 5)
    errors, flags, relation, details = s.arr(pub, 4)
    sides = _candidates(mode, errors, flags, relation)
    s.arr(details, 2)
    prefix = [src, draws, base, env]
    direct = view._compare('total', k, prefix + [None])
    audit, options = [], []
    for side, info in enumerate(details, 1):
        if side not in sides:
            s.need(info is None)
            continue
        # One physical operation at a time, never add counts or read chances.
        mask = [True, side == 1, side == 2]
        row = view._compare('base', k, prefix + [[errors, mask, info]])
        if not _complete(base, info[8]):
            audit.append([side, 'coverage', None])
            continue
        audit.append([side, row[1], row[3]])
        if row[0] == 4 + side:
            options.append((Fraction(*row[3]), -side, row))
    if len(sides) == 2 and relation in ('same', 'inverse'):
        left, right = (info[8] for info in details)
        s.need(left == (right if relation == 'same' else right[::-1]))
    best = max(options)[2] if options else direct
    return [*best[:5], audit, best[9], best[10]]


def decide(raw):
    q = s.card(raw)
    op = s.enum(q['op'], 'read again compare')
    k, f = divmod(q['at'], 4)
    if op == 'compare':
        s.need(s.PUBLISH <= k <= 27 and f == 3)
        return s.result(q, _compare(s.enum(q['v'], 'menu group'), k, q['x']))
    v = s.enum(q['v'], 'base left')
    s.need(s.PUBLISH < k <= 27)
    if op == 'read':
        s.need(f == 1)
        value, status, _ = _receipt(v, k, q['x'])
        result = [value, status, [1, 4]]
    else:
        s.need(f == 3)
        result = _again(v, k, q['x'])
    return s.result(q, result)
