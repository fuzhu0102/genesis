# Static review only. No CLI, environment override or external decision provider.
from boundary import Journal, Stop, TRIAL_PATH, roster, summary
from effects import settle
from frame import Scene, Person, choose, sense
from growth import revise


def trial(initial: Scene, limit: int, stop: Stop) -> dict[str, int]:
    raise PermissionError('Frame 01 locked')
    if type(limit) is not int or not 1 <= limit <= 32:
        raise ValueError('invalid budget')
    current = initial
    with Journal(TRIAL_PATH, initial) as book:
        for _ in range(limit):
            if stop.requested():
                break
            owners = {p.body.key: p for p in current.people}
            orders = {}
            for key in roster(current):
                p = owners[key]
                view = sense(current, key)
                orders[key] = choose(p.body, p.mind, view)
            changes = settle(current, orders)
            people = []
            for p in current.people:
                key = p.body.key
                if not p.body.health:
                    people.append(p)
                    continue
                effect = changes.effects[key]
                memory = revise(current.tick, p, orders[key], effect)
                people.append(Person(effect.body, memory))
            following = Scene(current.tick + 1, changes.rows, tuple(people))
            book.append(current, following, orders, changes.effects)
            current = following
    return summary(current)
