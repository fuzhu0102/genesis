"""Physical readings only. Coordinates share a grid; identity is local and anonymous."""
from dataclasses import dataclass

Point = tuple[int, int]
Cell = tuple[Point, str, str | None]  # None: unidentified occupant. '': observed empty.


def natural(n):
    return type(n) is int and n >= 0


def point(p):
    return type(p) is tuple and len(p) == 2 and all(natural(n) for n in p)


def label(s):
    return type(s) is str and bool(s)


def labels(items):
    return type(items) is tuple and all(label(s) for s in items)


@dataclass(frozen=True)
class Delivery:
    """A delivered statement with its visible postmark, never a private decision."""
    speaker: str
    recipient: str
    words: str
    sent: int
    arrived: int
    phase: str

    def __post_init__(self):
        if (not labels((self.speaker, self.recipient, self.words)) or self.speaker == self.recipient
                or not natural(self.sent) or not natural(self.arrived) or self.sent > self.arrived
                or not label(self.phase) or self.phase not in ('before', 'after')
                or self.phase == 'before' and self.sent == self.arrived):
            raise ValueError('invalid delivery')


def transcript(arrivals, owner, tick, phase):
    if type(arrivals) is not tuple or any(
            type(d) is not Delivery or (d.recipient, d.arrived, d.phase) != (owner, tick, phase)
            for d in arrivals):
        raise ValueError('misdirected or mistimed delivery')
    return tuple((d.speaker, d.words) for d in arrivals)


@dataclass(frozen=True)
class Body:
    owner: str
    at: Point
    hunger: int
    thirst: int
    tired: int
    health: int
    bag: tuple[str, ...]

    def __post_init__(self):
        if not (label(self.owner) and point(self.at) and labels(self.bag)
                and all(natural(x) for x in self.readings)):
            raise ValueError('invalid personal reading')

    @property
    def readings(self):
        return self.hunger, self.thirst, self.tired, self.health


def _radius(tick):
    return 2 if tick % 12 < 8 else 1  # Same day/night geometry as Frame 01.


def _footprint(tick, at, limit):
    """Row-major cells. Only the visible extremes on the two axes are needed."""
    x, y = at
    r = _radius(tick)
    if not point(limit) or not (x <= limit[0] <= x+r and y <= limit[1] <= y+r):
        raise ValueError('invalid visible extent')
    for j in range(max(0, y-r), limit[1]+1):
        dx = r - abs(j-y)
        for i in range(max(0, x-dx), min(x+dx, limit[0])+1):
            yield i, j


@dataclass(frozen=True)
class View:
    tick: int
    body: Body
    cells: tuple[Cell, ...]
    arrivals: tuple[Delivery, ...]
    limit: Point  # largest visible x and y, not the dimensions of the world

    @property
    def heard(self):
        return transcript(self.arrivals, self.body.owner, self.tick, 'before')

    def __post_init__(self):
        b = self.body
        if not natural(self.tick) or type(b) is not Body or type(self.cells) is not tuple:
            raise ValueError('invalid observation')
        transcript(self.arrivals, b.owner, self.tick, 'before')
        seen, names = [], set()
        for cell in self.cells:
            if type(cell) is not tuple or len(cell) != 3:
                raise ValueError('invalid cell')
            at, tile, key = cell
            if (not point(at) or not label(tile) or len(tile) != 1
                    or key is not None and type(key) is not str
                    or key and key in names or (at == b.at) != (key == b.owner)):
                raise ValueError('unbound or duplicate visible contact')
            seen.append(at)
            if key:
                names.add(key)
        if seen != list(_footprint(self.tick, b.at, self.limit)):
            raise ValueError('incomplete or unordered observation')


def sense(tick: int, body: Body, rows: tuple[str, ...],
          others: tuple[tuple[Point, str | None], ...], arrivals: tuple[Delivery, ...]) -> View:
    """Read a shared instant, not a history. Others expose no private state."""
    if (not natural(tick) or type(body) is not Body or not rows or not labels(rows)
            or any(len(row) != len(rows[0]) for row in rows)):
        raise ValueError('invalid time or grid')
    occupied = {body.at: body.owner}
    named = {body.owner}
    for pos, name in others:
        if (not point(pos) or pos in occupied or pos[0] >= len(rows[0]) or pos[1] >= len(rows)
                or name is not None and (not label(name) or name in named)):
            raise ValueError('invalid contact layer')
        occupied[pos] = name
        if name:
            named.add(name)
    r = _radius(tick)
    limit = min(body.at[0]+r, len(rows[0])-1), min(body.at[1]+r, len(rows)-1)
    cells = tuple(((x, y), rows[y][x], occupied.get((x, y), ''))
                  for x, y in _footprint(tick, body.at, limit))
    return View(tick, body, cells, arrivals, limit)
