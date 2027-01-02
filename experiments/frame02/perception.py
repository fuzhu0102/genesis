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


def _visible(tick, origin, target):
    radius = 2 if tick % 12 < 8 else 1  # Same day/night geometry as Frame 01.
    return abs(origin[0] - target[0]) + abs(origin[1] - target[1]) <= radius


@dataclass(frozen=True)
class View:
    tick: int
    body: Body
    cells: tuple[Cell, ...]
    heard: tuple[str, ...]

    def __post_init__(self):
        b = self.body
        if (not natural(self.tick) or type(b) is not Body or type(self.cells) is not tuple
                or not labels(self.heard) or b.owner in self.heard):
            raise ValueError('invalid observation')
        seen, names = set(), set()
        for cell in self.cells:
            if type(cell) is not tuple or len(cell) != 3:
                raise ValueError('invalid cell')
            at, tile, key = cell
            if (not point(at) or at in seen or not _visible(self.tick, b.at, at)
                    or not label(tile) or key is not None and type(key) is not str
                    or key and key in names or (at == b.at) != (key == b.owner)):
                raise ValueError('unbound or duplicate visible contact')
            seen.add(at)
            if key:
                names.add(key)
        if b.at not in seen:
            raise ValueError('missing own cell')


def sense(tick: int, body: Body, rows: tuple[str, ...],
          others: tuple[tuple[Point, str | None], ...], heard: tuple[str, ...]) -> View:
    """Read a shared instant, not a history. Others expose no private state."""
    if not natural(tick) or not rows or not labels(rows) or any(len(row) != len(rows[0]) for row in rows):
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
    cells = tuple(((x, y), tile, occupied.get((x, y), ''))
                  for y, row in enumerate(rows) for x, tile in enumerate(row)
                  if _visible(tick, body.at, (x, y)))
    return View(tick, body, cells, heard)
