"""Immutable shared facts, a private sensory boundary and one local decision."""
from dataclasses import dataclass

Point = tuple[int, int]
Tile = tuple[Point, str]


def grid_point(p):
    """A saved cell must still be a grid address when read back, not a numeric alias."""
    return type(p) is tuple and len(p) == 2 and all(type(n) is int and n >= 0 for n in p)


@dataclass(frozen=True)
class Body:
    key: str
    at: Point
    hunger: int
    tired: int
    bag: tuple[str, ...] = ()
    thirst: int = 0
    health: int = 6


@dataclass(frozen=True)
class Trace:
    tick: int
    at: Point
    action: str
    outcome: str
    peer: str = ''
    expected: str = ''


@dataclass(frozen=True)
class Mind:
    focus: str = ''
    veto: tuple[str, ...] = ()
    past: tuple[Trace, ...] = ()
    curiosity: int = 0
    places: tuple[tuple[Point, int], ...] = ()
    affinity: tuple[tuple[str, int], ...] = ()
    inbox: tuple[str, ...] = ()
    interest: int = 0

    def __post_init__(self):
        if 'wait' in self.veto:
            raise ValueError('abstention must remain available')


@dataclass(frozen=True)
class Person:
    body: Body
    mind: Mind
    thread: 'Thread | None' = None


@dataclass(frozen=True)
class Scene:
    tick: int
    rows: tuple[str, ...]
    people: tuple[Person, ...]

    def __post_init__(self):
        bodies = [p.body for p in self.people]
        if not self.rows or not self.rows[0] or any(len(r) != len(self.rows[0]) for r in self.rows):
            raise ValueError('invalid grid')
        if self.tick < 0 or set(''.join(self.rows)) - set('.#~*+T=!'):
            raise ValueError('invalid time or terrain')
        if len({b.key for b in bodies}) != len(bodies) or len({b.at for b in bodies}) != len(bodies):
            raise ValueError('duplicate body or cell')
        for b in bodies:
            x, y = b.at
            if not (0 <= y < len(self.rows) and 0 <= x < len(self.rows[0])) or self.rows[y][x] in '#~T':
                raise ValueError('invalid location')
            if not b.key or min(b.hunger, b.tired, b.thirst, b.health) < 0:
                raise ValueError('invalid body')


@dataclass(frozen=True)
class View:
    tick: int
    at: Point
    tiles: tuple[Tile, ...]
    near: tuple[str, ...]
    occupied: tuple[Point, ...] = ()


def sample():
    return Scene(0, ('##...~..#', '.....~...', '...*.....', '.#...~~..', '.....~...'), (
        Person(Body('A', (2, 2), 8, 2), Mind('果子')),
        Person(Body('B', (4, 2), 3, 7, ('wood',)), Mind('休息')),
        Person(Body('C', (8, 4), 1, 1), Mind()),
    ))


def distance(a, b):
    return abs(a[0]-b[0]) + abs(a[1]-b[1])


def sense(scene: Scene, key: str) -> View:
    here = next(p.body.at for p in scene.people if p.body.key == key)
    radius = 2 if scene.tick % 12 < 8 else 1
    tiles = tuple(((x, y), t) for y, row in enumerate(scene.rows) for x, t in enumerate(row)
                  if distance(here, (x, y)) <= radius)
    others = sorted((p.body.key, p.body.at) for p in scene.people
                    if p.body.key != key and p.body.health and distance(here, p.body.at) <= radius)
    occupied = tuple(sorted(p.body.at for p in scene.people if p.body.key != key
                            and distance(here, p.body.at) <= radius))
    return View(scene.tick, here, tiles, tuple(k for k, _ in others), occupied)


@dataclass(frozen=True)
class Choice:
    verb: str
    target: Point | None = None
    peer: str = ''
    reason: str = ''
    score: int = 0


def choose(body: Body, mind: Mind, view: View) -> Choice:
    """Frame 01 test double only. Not a cognitive controller (D09)."""
    if body.at != view.at or not body.health:
        raise ValueError('no usable view')
    options = [Choice('wait', reason='stay', score=1)]

    def propose(score, verb, reason, target=None, peer=''):
        if verb not in mind.veto:
            options.append(Choice(verb, target, peer, reason, score))

    food = body.hunger + (3 if mind.focus == '果子' else 0)
    propose(body.tired + (10 if mind.focus == '休息' else 0), 'rest', 'fatigue')
    if 'fruit' in body.bag and body.hunger:
        propose(food + 3, 'eat', 'hunger')
    last = mind.past[-1] if mind.past else None
    for peer in view.near:
        regard = dict(mind.affinity).get(peer, 0)
        if peer in mind.inbox and 'fruit' not in body.bag:
            propose(body.hunger + regard, 'take', 'invitation', peer=peer)
        if 'fruit' in body.bag:
            offered = (last and last.tick == view.tick - 1 and last.action == 'offer'
                       and last.outcome == 'offered' and last.peer == peer)
            propose(mind.interest + regard + int(bool(offered)), 'give' if offered else 'offer',
                    'share', peer=peer)
    places = dict(mind.places)
    for point, tile in sorted(view.tiles):
        d = distance(point, body.at)
        if d > 1:
            continue
        if tile == '*' and 'fruit' not in body.bag:
            propose(food + places.get(point, 0), 'pick', 'food', point)
        if tile == '~':
            propose(body.thirst + 1, 'drink', 'thirst', point)
        if not d or point in view.occupied:
            continue
        if tile == 'T' and 'wood' not in body.bag:
            propose(mind.curiosity + 1, 'cut', 'material', point)
        if tile == '~' and 'wood' in body.bag:
            propose(mind.curiosity + 2, 'build', 'crossing', point)
        if tile in '#~T':
            continue
        # Expected benefit of getting closer, not a commitment to the next step.
        seek = max((food if kind == '*' else body.thirst for dest, kind in view.tiles
                    if ((kind == '*' and 'fruit' not in body.bag and 'pick' not in mind.veto)
                        or (kind == '~' and 'drink' not in mind.veto))
                    and distance(dest, body.at) == 2
                    and distance(dest, point) == 1), default=0)
        cost = 12 if tile == '!' else 0
        recent = sum(t.at == point for t in mind.past)
        propose(max(mind.curiosity, seek - 1) + places.get(point, 0) - cost - recent,
                'move', 'approach' if seek > mind.curiosity else 'explore', point)
    return max(options, key=lambda c: c.score)
