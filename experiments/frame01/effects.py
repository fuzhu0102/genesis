"""One simultaneous adjudication of supplied orders. No clock driver or cognition."""
from dataclasses import dataclass, replace
from frame import Body, Choice, Scene, distance


@dataclass(frozen=True)
class Effect:
    body: Body
    outcome: str
    tick: int
    order: Choice
    heard: tuple[str, ...] = ()


@dataclass(frozen=True)
class Changes:
    rows: tuple[str, ...]
    effects: dict[str, Effect]


VERBS = {'wait', 'rest', 'eat', 'drink', 'cut', 'build', 'move', 'pick', 'offer', 'give', 'take'}


def settle(scene: Scene, orders: dict[str, Choice]) -> Changes:
    bodies = {p.body.key: p.body for p in scene.people if p.body.health}
    if bodies.keys() != orders.keys() or any(c.verb not in VERBS for c in orders.values()):
        raise ValueError('one known order per living body required')
    grid = [list(row) for row in scene.rows]
    occupied = {p.body.at for p in scene.people}
    heard = {k: [] for k in bodies}
    results = {}
    keys = sorted(bodies)
    pivot = scene.tick % max(len(keys), 1)
    # Start occupancy never opens mid-batch. A changed tile cannot be used again.
    claimed = set()
    for key in keys[pivot:] + keys[:pivot]:
        b, c = bodies[key], orders[key]
        verb, target = c.verb, c.target
        at, bag = b.at, list(b.bag)
        outcome = 'blocked'
        if verb == 'wait':
            outcome = 'still'
        elif verb == 'rest':
            outcome = 'rested'
        elif verb == 'eat' and 'fruit' in bag:
            bag.remove('fruit')
            outcome = 'ate'
        elif verb in ('offer', 'give', 'take'):
            other = bodies.get(c.peer)
            if other and 0 < distance(at, other.at) <= (2 if scene.tick % 12 < 8 else 1):
                partner = orders[c.peer]
                if verb == 'offer' and 'fruit' in bag:
                    heard[c.peer].append(key)
                    outcome = 'offered'
                elif partner.peer == key:
                    if verb == 'give' and partner.verb == 'take' and 'fruit' in bag:
                        bag.remove('fruit')
                        outcome = 'gave'
                    if verb == 'take' and partner.verb == 'give' and 'fruit' in other.bag:
                        bag.append('fruit')
                        outcome = 'received'
        elif target is not None and target not in claimed and distance(at, target) <= 1:
            x, y = target
            if 0 <= x < len(grid[0]) and 0 <= y < len(grid):
                tile = scene.rows[y][x]
                if verb == 'move' and tile not in '#~T' and target not in occupied:
                    at, outcome = target, 'moved'
                elif verb == 'pick' and tile == '*':
                    grid[y][x] = '+'
                    bag.append('fruit')
                    outcome = 'picked'
                elif verb == 'drink' and tile == '~':
                    outcome = 'drank'
                elif verb == 'cut' and tile == 'T':
                    grid[y][x] = '.'
                    bag.append('wood')
                    outcome = 'cut'
                elif verb == 'build' and tile == '~' and 'wood' in bag:
                    grid[y][x] = '='
                    bag.remove('wood')
                    outcome = 'built'
                if outcome != 'blocked':
                    claimed.add(target)
        hunger = max(0, b.hunger + int(scene.tick % 4 == 3) - 7 * (outcome == 'ate'))
        thirst = max(0, b.thirst + int(scene.tick % 3 == 2) - 8 * (outcome == 'drank'))
        effort = int(verb not in ('wait', 'rest', 'offer'))
        tired = max(0, b.tired + effort - 4 * (outcome == 'rested'))
        damage = int(max(hunger, thirst) >= 12) + int(grid[at[1]][at[0]] == '!')
        after = replace(b, at=at, bag=tuple(bag), hunger=hunger, tired=tired,
                        thirst=thirst, health=max(0, b.health - damage))
        results[key] = Effect(after, outcome, scene.tick, c)
    # Only previously growing plants mature, including those outside every view.
    if scene.tick % 4 == 3:
        for y, row in enumerate(scene.rows):
            for x, tile in enumerate(row):
                if tile == '+':
                    grid[y][x] = '*'
    return Changes(tuple(''.join(row) for row in grid),
                   {k: replace(r, heard=tuple(sorted(heard[k]))) for k, r in results.items()})
