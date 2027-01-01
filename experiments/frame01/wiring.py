# Static review only. No CLI, environment override or external decision provider.
from dataclasses import replace
from association import retrieve
from agenda import Resistance, consider, retain
from boundary import Journal, Stop, TRIAL_PATH, roster, summary
from continuity import Record, Thread, prior_for
from control import Ballot, resolve
from effects import settle
from experience import anticipate, incline, remember
from frame import Scene, Person, Trace, sense
from motor import confirm, dispatch
from planning import deliberate


def trial(initial: Scene, limit: int, stop: Stop) -> dict[str, int]:
    raise PermissionError('Frame 01 locked')
    if type(limit) is not int or not 1 <= limit <= 32:
        raise ValueError('invalid budget')
    current = initial
    with Journal(TRIAL_PATH, initial) as book:
        for _ in range(limit):
            if not stop.checkpoint(current.tick):
                break
            owners = {p.body.key: p for p in current.people}
            orders, prepared = {}, {}
            for key in roster(current):
                p = owners[key]
                old = prior_for(p, current.tick)
                view = sense(current, key)
                urge = incline(old.archive, p.body, p.mind, view)
                commitment = old.record.considered if old.skill.remaining else ''
                review = consider(p.body, p.mind, view, urge, old.tasks, commitment, old.resistance, old.archive)
                considered = review.goal
                work = next((t for t in old.tasks if t.goal == considered), None)
                cues = retrieve(considered, urge.lessons[::-1])
                idea = deliberate(p.body, p.mind, view, considered, work, cues, review.exchange)
                tasks = retain(old.tasks, considered, idea.work)
                vote = Ballot(key, current.tick, urge.goal, urge.proposal, idea.plan,
                              urge.veto, idea.work is not None, considered, idea.veto, review, idea.rejected)
                permit = resolve(key, current.tick, p.mind.veto, commitment, old.skill.remaining, vote)
                motion = dispatch(p.body, p.mind, view, old.skill, permit.grant, permit.stop)
                path = old.skill.remaining if permit.grant is None else permit.grant
                resistance = (Resistance(key, current.tick, path[0], motion.reason)
                              if path and motion.reason != 'approved' else None)
                expected = anticipate(old.archive, view, motion.order)
                record = Record(view, urge, considered, cues, idea, permit, motion, expected, review)
                prepared[key] = old, record, tasks, resistance
                orders[key] = motion.order
            changes = settle(current, orders)
            people = []
            for p in current.people:
                key = p.body.key
                if not p.body.health:
                    people.append(p)
                    continue
                old, record, tasks, resistance = prepared[key]
                effect = changes.effects[key]
                aim = record.impulse.goal if record.permission.source == 'impulse' else record.considered
                archive = remember(old.archive, p.body, record.view, orders[key], effect, record.expected,
                                   aim if record.motion.reason == 'approved' else '',
                                   resistance.attempted if resistance else None,
                                   resistance.reason if resistance else '')
                skill = (confirm(record.motion.skill, effect) if record.motion.skill.pending is not None
                         else record.motion.skill)
                trace = Trace(current.tick, effect.body.at, orders[key].verb, effect.outcome,
                              orders[key].peer, record.expected)
                memory = replace(p.mind, past=(*p.mind.past[-3:], trace), inbox=effect.heard)
                thread = Thread(archive, skill, record, tasks, resistance)
                people.append(Person(effect.body, memory, thread))
            following = Scene(current.tick + 1, changes.rows, tuple(people))
            book.append(current, following, orders, changes.effects)
            current = following
    return summary(current)
