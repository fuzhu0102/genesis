"""One immutable cognitive boundary per person. No step or recovery API."""
from dataclasses import dataclass
from control import Program
from experience import Archive, Impulse
from frame import Choice, Person, View, grid_point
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
    permission: Program
    motion: Motion
    expected: str
    review: Question
    prepared: Program


@dataclass(frozen=True)
class Thread:
    archive: Archive
    skill: Skill
    record: Record | None = None
    tasks: tuple[Work, ...] = ()
    resistance: Resistance | None = None


def _check_addresses(path):
    from invariants import check
    check(type(path) is tuple and all(type(c) is Choice and (c.target is None or grid_point(c.target))
                                     for c in path))


def _check_saved(work, key, tick):
    """Each copy must be readable independently: True and 1 compare equal in Python."""
    from invariants import check
    from planning import LIMIT, DEPTH
    check(type(work) is Work and work.owner == key and type(work.tick) is int and 0 <= work.tick < tick)
    check(grid_point(work.origin) and all(grid_point(p) for p, _ in work.tiles)
          and all(grid_point(p) for p in work.occupied + work.recent))
    check(type(work.frontier) is tuple and 0 < len(work.frontier) <= LIMIT * 10
          and type(work.expanded) is tuple and len(work.expanded) <= LIMIT)
    for path in work.frontier + work.expanded:
        _check_addresses(path)
        check(len(path) <= DEPTH)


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
    if (not r or r.view.tick != tick - 1 or r.thought.topic != r.considered or not t.archive.episodes
            or t.archive.episodes[-1].tick != tick - 1
            or any((x.owner, x.tick) != (key, tick - 1)
                   for x in (r.impulse, r.thought, r.prepared, r.permission, r.motion))
            or (r.thought.pending and (r.thought.pending.owner, r.thought.pending.tick,
                                       r.thought.pending.goal) != (key, tick - 1, r.considered))):
        raise ValueError('foreign or stale cognitive record')
    # Episodes supply the next question's target. Traces supply recent cells
    # for the next search. Check retained copies as well as this tick's entry.
    if (any(not grid_point(e.at) for e in t.archive.episodes)
            or any(not grid_point(trace.at) for trace in p.mind.past)):
        raise ValueError('invalid personal history location')
    # Equality alone accepts 1 in place of True. A dated observation would
    # then cease to qualify as evidence on the next review. () means unknown.
    for e in t.archive.episodes:
        if type(e.tick) is not int:
            raise ValueError('invalid personal history date')
        if (type(e.context) is not tuple or e.context and
                (len(e.context) != 4 or any(type(flag) is not bool for flag in e.context))):
            raise ValueError('invalid personal history context')
    for work in t.tasks:
        _check_saved(work, key, tick)
    if r.thought.pending:
        _check_saved(r.thought.pending, key, tick)
    return t


def _check_motion_evidence(b, view, permit, brake, reason):
    """Check facts supporting a reported reason, without issuing or dispatching an order."""
    from frame import distance
    from invariants import SUCCESS, check
    if not permit.grant:
        check(reason == ('stopped' if permit.stop else 'idle'))
        return
    c = permit.grant[0]
    target = c.target
    terrain = {'pick': '*', 'drink': '~', 'cut': 'T', 'build': '~'}
    spatial = c.verb in terrain or c.verb == 'move'
    check(c.verb in SUCCESS and spatial == (target is not None))
    tiles = dict(view.tiles)
    if spatial:
        check(target in tiles and distance(b.at, target) <= 1)
    tile = tiles.get(target)
    # Ordered physical constraints: an already exhausted body cannot consume a flinch.
    evidence = (
        ('fatigue protection', b.tired >= 10 and c.verb not in ('rest', 'wait', 'offer')),
        ('no fruit', c.verb in ('offer', 'give', 'eat') and 'fruit' not in b.bag),
        ('unsafe or occupied destination', c.verb == 'move' and
         (target == b.at or target in view.occupied or tile not in ('.', '*', '+', '='))),
        ('changed terrain', c.verb in terrain and tile != terrain[c.verb]),
        ('cannot build', c.verb == 'build' and ('wood' not in b.bag or target in view.occupied)),
        ('conditioned pause', brake and c.verb == 'move' and target == brake.at),
    )
    check(reason == next((name for name, present in evidence if present), 'approved'))


def _check_inquiry(b, old, urge, review):
    """Audit the reported contrast, not a second choice of what to do."""
    from invariants import check
    target = old.resistance.attempted if old.resistance else urge.proposal
    action = Choice(target.verb, target.target, target.peer)
    records = [s for s in old.archive.attempts if (s.attempted.verb, s.attempted.target, s.attempted.peer)
               == (action.verb, action.target, action.peer)]
    stopped = [s.readings for s in records if s.barrier]
    passed = [s.readings for s in records if not s.barrier]
    inquiry = review.inquiry
    if not stopped:
        check(inquiry is None and not review.objections)
        return
    check(inquiry and inquiry.attempted == action and inquiry.evidence == tuple(s.tick for s in records))
    # Every stopped reading must lie strictly on the same side of every
    # dispatched reading. Two tied explanations must both remain visible.
    axes = []
    matches = []
    for i, name in enumerate(('hunger', 'thirst', 'tired', 'health')):
        signs = {(s[i] > p[i]) - (s[i] < p[i]) for s in stopped for p in passed}
        if signs in ({1}, {-1}):
            axes.append(name)
            matches.append(any(s[i] == getattr(b, name) for s in stopped))
    check(inquiry.axes == tuple(axes))
    check(review.objections == ((action,) if matches and all(matches) else ()))


def _check_practice_source(archive, view, routine):
    """A summary may justify a displacement but never an episodic citation."""
    from invariants import check
    moves = [e for e in archive.episodes if e.verb == 'move']
    cue = routine.practice
    check(not routine.evidence and len(moves) < 2 and cue in archive.practice)
    check(2 <= cue.strength <= view.tick)
    check(not any(t.tick >= view.tick - 4 and t.barrier and t.attempted.verb == 'move'
                  for t in archive.attempts))
    x, y = view.at
    matched = []
    for other in archive.practice:
        dx, dy = other.stride
        target = x + dx, y + dy
        if ((target, other.tile) in view.tiles and target not in view.occupied
                and cue.strength <= other.strength <= view.tick
                and all(e.interrupted != other.stride for e in archive.episodes)
                and all(e.stride == other.stride and e.tile == other.tile and e.at == view.at
                        and e.outcome == 'moved' for e in moves)):
            matched.append((other, Choice('move', target)))
    check(matched == [(cue, routine.step)])


def _check_veto(mind, idea):
    """Distinguish a standing veto from a response to two consecutive failures."""
    from invariants import check
    expected = list(dict.fromkeys(mind.veto))
    if len(mind.past) >= 2:
        prev, last = mind.past[-2:]
        verb = last.action
        if ((prev.tick, last.tick) == (idea.tick - 2, idea.tick - 1)
                and prev.at == last.at and prev.action == verb
                and prev.outcome == last.outcome == 'blocked'
                and verb not in ('offer', 'give', 'take', 'wait') and verb not in expected
                and not (verb == 'move' and idea.topic == 'shelter')):
            expected.append(verb)
    check(idea.veto == tuple(expected))
    if idea.work:
        check(idea.work.veto == idea.veto)
        check(all(c.verb not in expected for path in idea.work.frontier + idea.work.expanded for c in path))


def _cue_subjects(b, m, v):
    """Visible subjects of an association, including those later vetoed. No scores."""
    from frame import distance
    if b.tired:
        yield 'rest', b.at, ''
    fruit = 'fruit' in b.bag
    if fruit and b.hunger:
        yield 'eat', b.at, ''
    last = m.past[-1] if m.past else None
    for peer in v.near:
        if not peer or peer == b.key:
            continue
        if fruit:
            offered = last and (last.tick, last.peer, last.action, last.outcome) == (v.tick - 1, peer, 'offer', 'offered')
            yield 'give' if offered else 'offer', b.at, peer
        elif peer in m.inbox:
            yield 'take', b.at, peer
    for point, tile in v.tiles:
        if distance(point, b.at) > 1:
            continue
        if tile == '*' and not fruit:
            yield 'pick', point, ''
        if tile == '~' and b.thirst:
            yield 'drink', point, ''
        if point != b.at and point not in v.occupied and tile in ('.', '*', '+', '='):
            yield 'move', point, ''
            if (b.at, '!') in v.tiles:  # shelter and ordinary movement share a cue
                yield 'move', point, ''


def _revised(e, events):
    value = e.value
    following = (t for t in events if t.tick > e.tick)
    for lag, later in enumerate(following, 1):
        if lag > 3 or later.tick != e.tick + lag:
            break
        value += int(later.relief / (2 ** lag))
    return value


def _check_recall(b, m, v, old, notes, *, required_lessons=None):
    """Check source claims; only a direct water comparison requires complete cues."""
    from collections import Counter
    from fractions import Fraction
    from invariants import check
    check(type(notes) is tuple and all(type(s) is str for s in notes))
    if not notes and required_lessons is None:
        return
    def label(e):
        return f'{e.verb}:{e.outcome}@{e.at[0]},{e.at[1]}'
    events, tiles = old.archive.episodes, dict(v.tiles)
    allowed = Counter()
    eligible = set()
    focus = old.record.thought.pending if old.record else None
    if focus:
        allowed[f'未决#{focus.tick} {focus.goal} 同类线索优先'] += 1
    shock = next((e for e in reversed(events) if e.relief and e.expected and e.outcome != e.expected), None)
    if shock and v.tick - shock.tick < 3:
        change = (3 - (v.tick - shock.tick)) * (1 if shock.relief > 0 else -1)
        allowed[f'余波#{shock.tick} {label(shock)} 预期{shock.expected} 探索{change:+d}'] += 1
    now = (bool(v.near), bool(b.tired), bool(b.hunger), bool(b.thirst))
    seen = set()
    for verb, at, peer in _cue_subjects(b, m, v):
        key = verb, tiles[at], peer
        seen.add(key)
        cue = f'{verb}/{tiles[at]}/{peer or at}'
        exact = [(e, _revised(e, events)) for e in events if (e.verb, e.tile, e.peer) == key]
        pooled = [(x, y) for g in old.archive.gists if (g.verb, g.tile, g.peer) == key
                  for x, y in zip(g.contexts or ((),) * len(g.values), g.values, strict=True)]
        samples = [(e.context, value) for e, value in exact] + pooled
        gaps = {}
        for i, name in enumerate(('近邻', '疲劳', '饥饿', '口渴')):
            sides = [[y for x, y in samples if x and x[i] == flag] for flag in (True, False)]
            if all(sides):
                a, z = (Fraction(sum(xs), len(xs)) for xs in sides)
                if a != z:
                    gaps[i, name] = abs(a - z)
        leaders = [k for k in gaps if gaps[k] == max(gaps.values())]
        axis = None
        if len(leaders) == 1:
            axis, name = leaders[0]
            allowed[f'{cue} {name}={now[axis]}，按个人经历区分，未证实因果'] += 1
        for e, value in exact:
            if axis is not None and (not e.context or e.context[axis] != now[axis]):
                continue
            eligible.add(e.tick)
            basis = '亲历' if e.at == at else '类比'
            allowed[f'{cue} ← {basis}#{e.tick} {label(e)} 预期{e.expected or "未知"} 值{e.value:+d}'] += 1
            if value != e.value:
                allowed[f'后续#{e.tick} 当时{e.value:+d} 现估{value:+d}，未证实因果'] += 1
        values = [y for x, y in pooled if axis is None or x and x[axis] == now[axis]]
        if values:
            allowed[f'{cue} ← 概括 同类{len(values)}次 合计{sum(values):+d}'] += 1
    for e in events:
        if not e.peer and (e.verb, e.tile, '') not in seen and (e.at, e.tile) in v.tiles:
            eligible.add(e.tick)
            allowed[f'旧址#{e.tick} {label(e)} 地形{e.tile}'] += 1
    check(Counter(notes) <= allowed)
    if required_lessons is not None:
        check(required_lessons == tuple(label(e) for e in reversed(events) if e.tick in eligible))


def _check_comparison(b, mind, old, record):
    """Audit adjacent alternatives, not a second search or a claim about the outcome."""
    from association import RANKS
    from frame import distance
    from invariants import check
    from planning import Influence
    v, idea, urge = record.view, record.thought, record.impulse
    source = idea.decision.influence if idea.decision else None
    fresh = (idea.topic == 'water' and b.thirst and 'drink' not in idea.veto
             and not any(t.goal == 'water' for t in old.tasks))
    sites = sorted(p for p, tile in v.tiles if tile == '~' and distance(b.at, p) <= 1) if fresh else []
    if len(sites) < 2:
        check(idea.bypassed is None and source is None)
        _check_recall(b, mind, v, old, urge.recall)
        return

    # All direct drinks were siblings. A de-duplicated cue can add at most
    # one step, so even a penalised drink beats a move with work left.
    check(type(urge.lessons) is tuple)
    _check_recall(b, mind, v, old, urge.recall, required_lessons=urge.lessons)
    newest = tuple(dict.fromkeys(urge.lessons))
    # Even with no drink left after filtering, the frozen vocabulary still
    # selects a theme. Reserve the newest failure, then fill in recency order.
    theme = next((s for verb in RANKS['water'] for s in newest if s.startswith(verb + ':')), None)
    failure = next((s for s in newest if ':blocked@' in s), None)
    prefix = tuple(s for s in (theme, failure) if s is not None)
    check(record.cues == tuple(dict.fromkeys(prefix + newest))[:3])
    penalised = {p for p in sites if f'drink:blocked@{p[0]},{p[1]}' in record.cues
                 and f'drink:drank@{p[0]},{p[1]}' not in record.cues}
    check(len(idea.plan) == 1 and idea.plan[0].verb == 'drink' and idea.plan[0].target in sites)
    winner = idea.plan[0].target
    if winner == sites[0]:
        check(winner not in penalised or len(penalised) == len(sites))
        check(idea.bypassed is None and source is None)
        return
    check(grid_point(idea.bypassed) and idea.bypassed == sites[0] and winner not in penalised
          and all(p in penalised for p in sites if p < winner))
    matches = [e for e in old.archive.episodes if e.verb == 'drink' and e.at == sites[0] and e.outcome == 'blocked']
    check(matches and all(e.tile == '~' and not e.peer and e.goal in ('probe', 'water')
                          and type(e.tick) is int and 0 <= e.tick < v.tick for e in matches))
    if len(matches) == 1:
        check(type(source) is Influence and type(source.tick) is int
              and (source.tick, source.purpose) == (matches[0].tick, matches[0].goal))
    else:
        check(source is None)


def _check_inhibition(b, v, archive, reported):
    """A missing signal needs just as much scrutiny as a reported one."""
    from experience import Flinch
    from frame import distance
    from invariants import check
    latest = {e.at: e for e in archive.episodes if e.verb == 'move'}
    used = {a.attempted.target: a.tick for a in archive.attempts if a.barrier == 'conditioned pause'}
    candidates = [e for at, e in latest.items() if e.expected == 'moved' and e.outcome == 'blocked'
                  and e.relief < 0 and e.context and e.context[0] == bool(v.near)
                  and distance(b.at, at) == 1 and (at, e.tile) in v.tiles and at not in v.occupied
                  and used.get(at, -1) <= e.tick]
    source = max(candidates, key=lambda e: e.tick, default=None)
    check(reported == (Flinch(b.key, v.tick, source.at, source.tick) if source else None))


def _check_free_impulse(b, mind, v, urge):
    """Check sources of a free proposal, not the ranking of the alternatives."""
    from frame import distance
    from invariants import check
    danger = (b.at, '!') in v.tiles
    far = [(at, tile) for at, tile in v.tiles if distance(at, b.at) == 2]
    ordinary = set()
    local = {'rest': 'rest', 'drink': 'water', 'eat': 'food', 'pick': 'food'}
    for verb, at, peer in _cue_subjects(b, mind, v):
        if verb in mind.veto:
            continue
        if verb != 'move':
            target = at if verb in ('drink', 'pick') else None
            ordinary.add((local.get(verb, 'social'), Choice(verb, target, peer)))
            continue
        if danger:
            ordinary.add(('shelter', Choice('move', at)))
        # A step can be labelled for a resource one square beyond it.
        # Equal pressure keeps the first label in the person's view.
        visits = sum(t.at == at for t in mind.past[-4:])
        labels = [(3 - visits, 'explore')]
        for dest, tile in far:
            if distance(at, dest) != 1:
                continue
            if tile == '*' and 'fruit' not in b.bag and 'pick' not in mind.veto:
                labels.append((b.hunger, 'food'))
            if tile == '~' and 'drink' not in mind.veto:
                labels.append((b.thirst, 'water'))
        ordinary.add((max(labels, key=lambda pair: pair[0])[1], Choice('move', at)))
    goals = {goal for goal, _ in ordinary}
    exchanges = {action for _, action in ordinary if action.peer}
    check(len(urge.alternatives) == len(goals) and set(urge.alternatives) == goals)
    check(len(urge.exchanges) == len(exchanges) and set(urge.exchanges) == exchanges)
    # Waiting for a route does not add a directly available alternative.
    ordinary.add(('shelter' if danger else 'explore', Choice('wait')))
    if not danger:
        for _, tile in far:
            if tile == '~' and b.thirst > 1 and 'drink' not in mind.veto:
                ordinary.add(('water', Choice('wait')))
            if (tile == '*' and b.hunger > 1 and 'fruit' not in b.bag
                    and not {'pick', 'eat'}.intersection(mind.veto)):
                ordinary.add(('food', Choice('wait')))
    c = urge.proposal
    check((urge.goal, Choice(c.verb, c.target, c.peer)) in ordinary)


def _check_free_topic(b, v, events, gists, standing, urge, review, can_probe):
    """A better option outranks a probe; without either, keep the proposal."""
    from invariants import check
    totals = {}
    history = [(e.goal, e.verb, e.peer, e.changes) for e in events]
    history.extend((goal, g.verb, g.peer, delta) for g in gists for goal, delta in g.effects)
    for goal, verb, peer, delta in history:
        if not goal or goal not in urge.alternatives or verb in standing or verb == 'wait':
            continue
        exchange = Choice(verb, peer=peer) if peer else None
        if peer and (peer not in v.near or exchange not in urge.exchanges):
            continue
        h, w, t, hp = delta
        amount = min(b.hunger, h) + min(b.thirst, w) + min(b.tired, t) + 8 * hp
        total, count = totals.get((goal, exchange), (0, 0))
        totals[goal, exchange] = total + amount, count + 1
    c = urge.proposal
    current = (urge.goal, Choice(c.verb, peer=c.peer) if c.peer else None)
    base, n = totals.get(current, (0, 0))
    winner = None
    for key, (value, size) in totals.items():
        if n and value * n > base * size:
            winner, base, n = key, value, size
    if winner or not can_probe:
        check((review.goal, review.exchange) == (winner or current))
    else:
        check(review.probe is not None)


def _refuting_receipt(b, v, events, puzzle):
    """Audit an extrapolation against dated uses, without consulting the agenda."""
    from invariants import SUCCESS
    (axis, positive), = puzzle.guesses
    index = ('near', 'tired', 'hunger', 'thirst').index(axis)
    current = (bool(v.near), bool(b.tired), bool(b.hunger), bool(b.thirst))
    action = puzzle.action
    witnessed = False
    for e in events:
        if e.peer or (e.verb, e.at, e.tile) != (action.verb, action.target, puzzle.tile):
            continue
        if e.tick > puzzle.latest or e.context == current:
            return ''
        if e.tick == puzzle.latest:
            if (not e.goal or e.goal == 'probe' or not any(e.changes) or len(e.context) != 4
                    or any(type(x) is not bool for x in e.context)):
                return ''
            witnessed = e.outcome == ('blocked' if e.context[index] != positive else SUCCESS[action.verb])
    if not witnessed:
        return ''
    return SUCCESS[action.verb] if current[index] != positive else 'blocked'


def _check_puzzles(b, v, prior, events, review, idea, urge, busy, standing=(), gists=()):
    """Account for each surviving or refuted prediction, without asking the planner again."""
    from agenda import Puzzle
    from frame import distance
    from invariants import SUCCESS, check
    names = ('near', 'tired', 'hunger', 'thirst')
    kinds = {'move': ('.', '*', '+', '='), 'drink': ('~',), 'build': ('~',), 'cut': ('T',), 'pick': ('*',)}
    def valid(q):
        return q.owner == b.key and q.latest < v.tick - 1 and q.tile in kinds.get(q.action.verb, ())
    check(all(valid(q) for q in prior) and len({q.opened for q in prior}) == len(prior))
    pending = {(q.action.verb, q.action.target, q.tile): q for q in prior}
    check(len(pending) == len(prior))
    closed = ()
    e = events[-1] if events else None
    if e and e.tick == v.tick - 1 and e.verb in kinds and e.context and not e.peer:
        key = e.verb, e.at, e.tile
        original = pending.get(key)
        if original or (e.expected and e.expected != e.outcome):
            # Each matching observation implies one sign per feature. A sign
            # survives iff the union of all requirements is a singleton.
            rows = [x for x in events if (x.verb, x.at, x.tile) == key and not x.peer and x.context
                    and (not original or x.tick > original.latest)]
            check(e.tile in kinds[e.verb] and all(len(x.context) == len(names) and
                  x.outcome in ('blocked', SUCCESS[e.verb]) for x in rows))
            previous = dict(original.guesses) if original else {}
            kept = []
            for index, name in enumerate(names):
                if original and name not in previous:
                    continue
                signs = {x.context[index] != (x.outcome == 'blocked') for x in rows}
                if original:
                    signs.add(previous[name])
                if len(signs) == 1:
                    kept.append((name, signs.pop()))
            if kept:
                pending[key] = Puzzle(b.key, original.opened if original else e.tick, e.tick,
                                      Choice(e.verb, e.at), e.tile, tuple(kept))
            elif original:
                closed = (pending.pop(key),)
    check(review.puzzles == tuple(pending.values()) and review.released == closed)
    q = review.probe
    check((review.goal == 'probe') == (q is not None))
    if not q or len(q.guesses) != 1:
        check(review.refutes == '')
    if busy:
        check(q is None)
        return
    observed = dict(zip(names, (bool(v.near), bool(b.tired), bool(b.hunger), bool(b.thirst))))
    def opportunity(p):
        c = p.action
        if (p.latest >= v.tick - 1 or c.verb in standing or c in review.objections
                or distance(b.at, c.target) > 1 or (c.target, p.tile) not in v.tiles
                or (c.verb in ('move', 'build') and c.target in v.occupied)
                or (c.verb == 'move' and (c.target == b.at or urge.flinch and urge.flinch.at == c.target))
                or (c.verb == 'pick' and 'fruit' in b.bag) or (c.verb == 'cut' and 'wood' in b.bag)
                or (c.verb == 'build' and 'wood' not in b.bag)):
            return None
        n = len(p.guesses)
        agree = sum(observed[name] == sign for name, sign in p.guesses)
        if 0 < agree < n:
            return min(agree, n - agree), n, ''
        if n == 1 and (receipt := _refuting_receipt(b, v, events, p)):
            return 0, 1, receipt
        return None
    candidates = {}
    if urge.goal == 'explore':
        candidates = {p: item for p in review.puzzles if (item := opportunity(p)) is not None}
    # An old puzzle still requires a supported topic, even if all guesses
    # agree, the site is out of reach, or the last guess was just refuted.
    if prior or candidates:
        _check_free_topic(b, v, events, gists, standing, urge, review, bool(candidates))
    if q is None:
        return
    check(q in candidates and not review.exchange)
    check(not idea.work and not idea.held and not idea.rejected and idea.topic == review.goal)
    score, size, contrary = candidates[q]
    check(review.refutes == contrary)
    for p, (other, total, _) in candidates.items():
        check((other * size, -p.opened) <= (score * total, -q.opened))
    c = q.action
    check(idea.plan == (() if c.verb in idea.veto else (Choice(c.verb, c.target, reason=SUCCESS[c.verb]),)))


def _check_exchange(b, v, review, idea):
    """Check the candidate even when a previous commitment keeps the grant."""
    from invariants import SUCCESS, check
    c = review.exchange
    check(c and c.verb in ('offer', 'give', 'take') and c == Choice(c.verb, peer=c.peer))
    check(c.peer in v.near and c.peer != b.key and c.verb not in idea.veto)
    check(('fruit' in b.bag) == (c.verb != 'take') and not idea.work)
    if idea.rejected:
        check(idea.rejected == (c,) and not idea.plan)
        return
    first = Choice(c.verb, peer=c.peer, reason=SUCCESS[c.verb])
    # Only an offer may describe a hypothetical later handover. It grants
    # no permission and a veto on giving now does not prohibit imagining it.
    check(idea.plan == (first,) or c.verb == 'offer' and
          idea.plan == (first, Choice('give', peer=c.peer, reason='gave')))


def _check_path(b, v, review, idea, visited, route, *, complete):
    """Check only the supplied path under its stated success assumptions.

    No expansion, ranking, motor check or settlement. The old grant may no
    longer be feasible; it is not a newly discovered solution.
    """
    from frame import distance
    from invariants import SUCCESS, check
    from planning import DEPTH
    goal = review.goal
    check(len(route) <= DEPTH)
    tiles, at = dict(v.tiles), b.at
    fruit, wood = 'fruit' in b.bag, 'wood' in b.bag
    trail = set()
    done = False
    if goal == 'probe':
        q = review.probe
        check(q and len(route) == 1 and (q.action.target, q.tile) in v.tiles
              and q.action == Choice(route[0].verb, route[0].target))
    else:
        check(not review.probe and goal in ('shelter', 'explore', 'food', 'water', 'rest'))
        if goal == 'shelter':
            check(tiles.get(at) == '!')
    for index, c in enumerate(route):
        verb, point = c.verb, c.target
        check(verb in SUCCESS and verb not in idea.veto and c == Choice(verb, point, reason=SUCCESS[verb]))
        if verb in ('eat', 'rest'):
            check(point is None and ((verb == 'eat' and goal == 'food' and fruit) or
                                     (verb == 'rest' and goal == 'rest')))
            done = True
        else:
            check(grid_point(point) and point in tiles and distance(at, point) <= 1)
            tile = tiles[point]
            done = goal == 'probe'
            if verb == 'move':
                check(point != at and point not in trail and point not in v.occupied and tile in ('.', '*', '=', '+'))
                trail.add(at)
                at = point
                done = done or goal == 'shelter' or (goal == 'explore' and at != b.at and at not in visited)
            elif verb == 'pick':
                check(goal in ('food', 'probe') and tile == '*' and not fruit)
                fruit = True
            elif verb == 'drink':
                check(goal in ('water', 'probe') and tile == '~')
                done = True
            else:
                check((verb == 'cut' and tile == 'T' and not wood) or
                      (verb == 'build' and tile == '~' and wood and point not in v.occupied))
                wood = verb == 'cut'
                tiles[point] = '.'
                trail.clear()
        check(not done or index == len(route) - 1)
    # A queued path may already be a solution. It has not yet won the comparison.
    check(complete is None or done == complete)


def _check_slice(b, tick, past, tasks, idea):
    """Check necessary expansion evidence without predicting queue order."""
    from frame import distance
    from invariants import check
    from planning import LIMIT, SLICE
    old = next((t for t in tasks if t.goal == idea.topic), None)
    known, expanded = set(), set()
    if old:
        check(old.owner == b.key and 0 <= old.tick < tick)
        last = past[-1] if past else None
        moved = old.origin != b.at
        if not moved or (last and old.tick == last.tick == tick - 1 and last.at == b.at
                         and last.action == 'move' and last.outcome == 'moved' and distance(old.origin, b.at) == 1):
            for saved in old.expanded + old.frontier:
                if moved and (len(saved) < 2 or saved[0] != Choice('move', b.at, reason='moved')):
                    continue
                path = saved[1:] if moved else saved
                known.add(path)
                if saved in old.expanded:
                    expanded.add(path)

    work = idea.work
    paths = work.expanded + work.frontier if work else (idea.plan,)
    # New siblings share one expansion. A saved path earns credit only for
    # itself, not for every alternative of the same length or first action.
    required = set(work.expanded) - expanded if work else set()
    for path in paths:
        while path and path not in known:
            path = path[:-1]
            required.add(path)
    check(len(required) <= SLICE)
    if work:
        # Only an unfinished search records a full new slice at the end.
        # A held solution has no such suffix, and a spent tree is not saved.
        check(SLICE <= len(work.expanded) < LIMIT and work.frontier)
        fresh = work.expanded[-SLICE:]
        check(required.issubset(fresh) and len(set(paths)) == len(paths))
        for i, path in enumerate(fresh):
            check(not path or path in known or path[:-1] in fresh[:i])


def _check_decision(b, v, archive, draft, review, idea, visited=()):
    """Check the witnesses of a reported judgement. Never issue an alternative."""
    from invariants import check
    check(idea.topic == review.goal)
    if review.goal == 'social':
        _check_exchange(b, v, review, idea)
    else:
        check(not review.exchange and not idea.rejected)
    d = idea.decision
    if not idea.plan:
        check(d is None and idea.held is None)
        return
    check(d and (d.topic, d.candidate, d.alternative) == (review.goal, idea.plan, draft))
    check(d.refutes == review.refutes and (review.goal == 'probe' or not d.refutes))
    _check_addresses(d.candidate)
    if review.goal != 'social':
        check(not idea.work)
        _check_path(b, v, review, idea, visited, idea.plan, complete=True)
    first = idea.plan[0]
    blocked = {(c.verb, c.target, c.peer) for c in review.objections + idea.rejected}
    key = first.verb, first.target, first.peer
    target = first.target or b.at
    check(target in dict(v.tiles))
    if review.goal == 'probe':
        q = review.probe
        check(q in review.puzzles and q.owner == b.key and q.latest < v.tick - 1 and not draft.aim
              and not idea.held and d.progress is None and key not in blocked)
        ref = next((e for e in archive.episodes if e.tick == q.latest and not e.peer
                    and (e.verb, e.at, e.tile) == (first.verb, target, q.tile)), None)
        check(d.precedent == (ref.tick if ref else None))
        readings = {'near': v.near, 'tired': b.tired, 'hunger': b.hunger, 'thirst': b.thirst}
        misses = sum(bool(readings[name]) != sign for name, sign in q.guesses)
        if len(q.guesses) == 1:
            check(ref and d.refutes and d.refutes == _refuting_receipt(b, v, archive.episodes, q))
            # Reconstruct agreement from the current reading and actual receipt,
            # not from the action label or the forecast made before that receipt.
            weak = (misses == 1) == (ref.outcome == 'blocked')
        else:
            check(not d.refutes and 0 < misses < len(q.guesses))
            weak = ref and ref.outcome == 'blocked' and 2 * misses > len(q.guesses)
        costly = False
        if ref:
            h, w, t, hp = ref.changes
            costly = hp < 0 or (h < 0 and b.hunger > 0) or (w < 0 and b.thirst > 0) or (t < 0 and b.tired > 0)
        check(d.mode == ('pass' if costly and weak else 'adopt'))
        return
    matches = [e for e in archive.episodes if (e.verb, e.at, e.peer) == (first.verb, target, first.peer)
               and e.goal == review.goal and (e.at, e.tile) in v.tiles]
    ref = matches[-1] if matches else None
    check(d.precedent == (ref.tick if ref else None))
    recent = archive.episodes[-1] if archive.episodes else None
    ongoing = draft.grant[0] if draft.source == 'ongoing' and draft.grant else None
    if (ongoing and recent and draft.aim and recent.goal == draft.aim and recent.tick == v.tick - 1
            and recent.outcome not in ('blocked', 'still') and recent.relief > 0
            and ongoing.verb not in idea.veto and (ongoing.verb, ongoing.target, ongoing.peer) not in blocked | {key}):
        check(d.progress == recent.tick)
    else:
        check(d.progress is None)
    check(d.mode in ('oppose', 'keep', 'defer', 'adopt'))
    check((d.mode == 'oppose') == (first.verb in idea.veto or key in blocked))
    if d.mode != 'oppose':
        stronger = ref and ref.outcome != 'blocked' and recent and ref.relief > recent.relief
        check((d.mode == 'keep') == (d.progress is not None and not stronger))
        if d.mode != 'keep':
            unexpected_loss = bool(ref and ref.tick == v.tick - 1 and ref.outcome == 'blocked'
                                   and ref.expected and ref.expected != 'blocked' and ref.relief < 0)
            check((d.mode == 'defer') == unexpected_loss)
    if d.mode in ('keep', 'defer') and review.goal != 'social':
        check(idea.held == Work(b.key, v.tick, review.goal, b.at, (idea.plan,), (),
                                tuple(sorted(v.tiles)), v.occupied, b.bag, idea.veto))
    else:
        check(idea.held is None)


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
    # Numeric aliases compare equal but spell different addresses in recall cues.
    check(grid_point(v.at) and all(grid_point(p) for p in v.occupied) and all(grid_point(p) for p, _ in v.tiles))
    check(v.at == b.at and v.near == tuple(sorted(x.key for x in neighbors if x.health)))
    check(v.occupied == tuple(sorted(x.at for x in neighbors)))
    check(v.tiles == tuple(((x, y), tile) for y, row in enumerate(scene.rows)
                           for x, tile in enumerate(row) if distance(b.at, (x, y)) <= radius))
    check(not (idea.work and idea.plan) and set(r.cues) <= set(urge.lessons))
    # Recall can omit events. It cannot invent a dated memory from an open
    # question, reorder the observed outcomes, or count one episode twice.
    evidence = (f'{e.verb}:{e.outcome}@{e.at[0]},{e.at[1]}' for e in reversed(old.archive.episodes))
    check(all(lesson in evidence for lesson in urge.lessons))
    _check_veto(p.mind, idea)
    _check_comparison(b, p.mind, old, r)
    if idea.work:
        check(idea.work.origin == b.at and idea.work.tiles == tuple(sorted(v.tiles))
              and idea.work.occupied == v.occupied and idea.work.bag == b.bag and idea.work.frontier)
    check(r.considered == r.review.goal)
    suspended = tuple(t for t in old.tasks if t.goal != r.considered)
    check(new.tasks == suspended + ((idea.pending,) if idea.pending else ()))
    selected = r.review.exchange
    if selected:
        check(r.considered == 'social' and selected in urge.exchanges and selected.peer in v.near)
        check(selected.verb in ('offer', 'give', 'take') and selected.target is None)
        # An offer is not consent. The speaker and listener each need their own evidence
        # before considering delivery, even when both present-day orders match.
        last = p.mind.past[-1] if p.mind.past else None
        offered = bool(last and (last.tick, last.action, last.outcome, last.peer) ==
                       (tick - 1, 'offer', 'offered', selected.peer))
        if selected.verb == 'take':
            check(selected.peer in p.mind.inbox and 'fruit' not in b.bag)
        else:
            check('fruit' in b.bag and offered == (selected.verb == 'give'))
        matching = [t.outcome for t in p.mind.past[-4:]
                    if (t.action, t.peer) == (selected.verb, selected.peer)]
        opposed = matching.count('blocked') > matching.count(SUCCESS[selected.verb])
        check(selected.verb not in idea.veto and idea.rejected == ((selected,) if opposed else ()))
        if opposed:
            check(not idea.plan)
    else:
        check(not idea.rejected)
    banned = set(p.mind.veto).union(idea.veto)
    denied = {(c.verb, c.target, c.peer) for c in r.review.objections + idea.rejected}
    _check_inquiry(b, old, urge, r.review)
    draft, routine, path = r.prepared, urge.routine, permit.grant
    brake = urge.flinch
    _check_inhibition(b, v, old.archive, brake)
    prior = old.record.review.puzzles if old.record else ()
    busy = bool(old.tasks or draft.aim or old.resistance)
    if prior and not busy:
        _check_free_impulse(b, p.mind, v, urge)
    _check_puzzles(b, v, prior, old.archive.episodes, r.review, idea, urge, busy, p.mind.veto, old.archive.gists)
    if r.review.probe:
        c = r.review.probe.action
        x, y = c.target
        check(r.cues == tuple(dict.fromkeys(s for s in urge.lessons if s.startswith(c.verb + ':')
                                            and s.endswith(f'@{x},{y}'))))
    if routine:
        check((routine.owner, routine.tick) == (b.key, tick) and 'move' not in p.mind.veto)
    if routine and routine.practice:
        _check_practice_source(old.archive, v, routine)
    elif routine:
        moves = [e for e in old.archive.episodes if e.verb == 'move']
        check(len(moves) >= 2)
        prev, last = moves[-2:]
        d = last.stride
        check(d and d == prev.stride and last.at == b.at and prev.tile == last.tile
              and prev.outcome == last.outcome == 'moved' and routine.evidence == (prev.tick, last.tick))
        dest = (b.at[0] + d[0], b.at[1] + d[1])
        check(routine.step == Choice('move', dest) and distance(dest, b.at) == 1
              and (dest, last.tile) in v.tiles and dest not in v.occupied)
        check(not any(e.tick > prev.tick and e.interrupted == d for e in old.archive.episodes))
        check(not any(t.tick > prev.tick and t.barrier and t.attempted.verb == 'move' for t in old.archive.attempts))
    if old.skill.remaining:
        check(old.record and old.record.permission.grant[1:] == old.skill.remaining)
        check(draft == Program(b.key, tick, 'ongoing', old.skill.remaining, old.record.permission.aim))
    elif routine:
        check(draft == Program(b.key, tick, 'habit', (routine.step,), ''))
    else:
        check(draft == Program(b.key, tick, 'idle', (), ''))
    # A truncated instruction needs a reason at the exact cut, not just a
    # plausible-looking 'decline' or an objection to a different action.
    visited = tuple(t.at for t in p.mind.past[-4:])
    _check_decision(b, v, old.archive, draft, r.review, idea, visited)
    if idea.work:
        check(idea.work.recent == visited and r.considered not in ('probe', 'social'))
        # Local steps can be legal even when the goal cannot be pursued.
        if r.considered == 'food':
            check('eat' not in banned and ('fruit' in b.bag or
                  ('pick' not in banned and any(t == '*' for _, t in v.tiles))))
        elif r.considered == 'water':
            check('drink' not in banned and any(t == '~' for _, t in v.tiles))
        else:
            check(('rest' if r.considered == 'rest' else 'move') not in banned)
        for prefix in idea.work.expanded:
            _check_path(b, v, r.review, idea, visited, prefix, complete=False)
        for prefix in idea.work.frontier:
            _check_path(b, v, r.review, idea, visited, prefix, complete=None)
    if r.considered not in ('probe', 'social') and (idea.plan or idea.work):
        _check_slice(b, tick, p.mind.past, old.tasks, idea)
    mode = idea.decision.mode if idea.decision else None
    override = mode == 'adopt'
    intended = idea.plan if override else draft.grant
    if mode in ('defer', 'pass') and intended:
        first, queued = idea.plan[0], intended[0]
        if (first.verb, first.target, first.peer) == (queued.verb, queued.target, queued.peer):
            check(not path and permit.stop)
            denied.add((first.verb, first.target, first.peer))
    if len(path) < len(intended):
        omitted = intended[len(path)]
        # Permission expires at a social boundary, even without a veto.
        expired = bool(path and (path[0].peer or omitted.peer))
        check(expired or omitted.verb in banned or (omitted.verb, omitted.target, omitted.peer) in denied)
    if permit.source == 'thought':
        check(mode == 'adopt' and path and path == idea.plan[:len(path)] and permit.aim == r.considered)
    elif permit.stop:
        check(not path and not permit.aim and (denied or intended))
    else:
        check(not override and permit.source == draft.source and permit.aim == draft.aim)
        check(path == draft.grant[:len(path)] and (path or not draft.grant and not denied))
    for i, c in enumerate(path):
        check(c.verb not in banned and (c.verb, c.target, c.peer) not in denied)
        if c.peer or c.verb in ('take', 'give', 'offer'):
            check(i == 0 and len(path) == 1 and permit.source == 'thought' and selected
                  and (c.verb, c.target, c.peer) == (selected.verb, selected.target, selected.peer))
    interrupted = None
    if draft.source == 'habit' and (not path or path[0].verb != 'move' or path[0].target != routine.step.target):
        interrupted = routine.step.target
    check(permit.interrupted == interrupted)
    check(act.order == order and order.verb not in banned)
    _check_motion_evidence(b, v, permit, brake, act.reason)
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
    target = order.target or b.at
    # An invented prediction would turn an ordinary loss into a surprise.
    comparable = [e for e in reversed(old.archive.episodes)
                  if (e.verb, e.peer, e.tile) == (order.verb, order.peer, dict(v.tiles)[target])]
    precedent = next((e for e in comparable if e.at == target), comparable[0] if comparable else None)
    check(r.expected == (precedent.outcome if precedent else SUCCESS[order.verb]))
    gain = sum(getattr(b, x) - getattr(a, x) for x in ('hunger', 'thirst', 'tired'))
    gain += 8 * (a.health - b.health)
    gain += min(a.hunger, 7 * a.bag.count('fruit')) - min(a.hunger, 7 * b.bag.count('fruit'))
    context = (bool(v.near), bool(b.tired), bool(b.hunger), bool(b.thirst))
    delta = (b.hunger - a.hunger, b.thirst - a.thirst, b.tired - a.tired, a.health - b.health)
    stride = (a.at[0] - b.at[0], a.at[1] - b.at[1]) if effect.outcome == 'moved' else None
    correction = (interrupted[0] - b.at[0], interrupted[1] - b.at[1]) if interrupted else None
    event = Episode(tick, order.verb, target, dict(v.tiles)[target], effect.outcome, gain, r.expected, order.peer,
                    context, permit.aim if act.reason == 'approved' else '', delta, stride, correction)
    check(new.archive.episodes == (*old.archive.episodes[-3:], event))
    # Verify the whole tendency map, including cues not touched this tick.
    base = {(item.tile, item.stride): item.strength for item in old.archive.practice}
    earned = (event.tile, stride) if stride else None
    lost = (dict(v.tiles)[interrupted], correction) if correction else None
    keys = set(base)
    if earned:
        keys.add(earned)
    expected = {k: min(4, base.get(k, 0) + (k == earned) - (k == lost)) for k in keys}
    check([(p.tile, p.stride, p.strength) for p in new.archive.practice] ==
          [(t, d, n) for (t, d), n in sorted(expected.items()) if n])
    pool = {(g.verb, g.tile, g.peer): g for g in old.archive.gists}
    for expired in old.archive.episodes[:-3]:
        key = expired.verb, expired.tile, expired.peer
        value = _revised(expired, old.archive.episodes)
        prior = pool.pop(key, Gist(*key, ()))
        contexts = (*(prior.contexts or ((),) * len(prior.values))[-3:], expired.context)
        effects = (*prior.effects[-3:], (expired.goal, expired.changes))
        pool[key] = Gist(*key, (*prior.values[-3:], value), contexts if any(contexts) else (),
                         effects if any(g for g, _ in effects) else ())
    check(new.archive.gists == tuple(pool.values())[-16:])
