"""A person's episodic store. No world lookup, valuation, or behavioral default."""
from collections import Counter
from dataclasses import dataclass
from perception import Body, Delivery, Point, View, label, labels, natural, point, transcript


@dataclass(frozen=True)
class Act:
    verb: str
    target: Point | None = None
    peer: str = ''

    def __post_init__(self):
        if not label(self.verb) or type(self.peer) is not str or self.target is not None and not point(self.target):
            raise ValueError('invalid action description')


@dataclass(frozen=True)
class Receipt:
    tick: int
    actual: Act | None  # None is no issued act, not an instruction to wait.
    after: Body
    outcome: str
    arrivals: tuple[Delivery, ...]


@dataclass(frozen=True, order=True)
class Change:
    outcome: str
    delta: tuple[int, int, int, int]  # hunger, thirst, tiredness, health: after minus before
    stock: tuple[tuple[str, int], ...] = ()
    shift: Point = (0, 0)  # signed displacement, not a cell address
    heard: tuple[tuple[str, str], ...] = ()

    def __post_init__(self):
        if (not label(self.outcome) or type(self.heard) is not tuple or type(self.stock) is not tuple
                or any(not labels(pair) or len(pair) != 2 for pair in self.heard)
                or any(type(v) is not tuple or len(v) != n or any(type(x) is not int for x in v)
                       for v, n in ((self.delta, 4), (self.shift, 2)))):
            raise ValueError('invalid change')
        previous = ''
        for row in self.stock:
            if (type(row) is not tuple or len(row) != 2 or not label(row[0]) or row[0] <= previous
                    or type(row[1]) is not int or not row[1]):
                raise ValueError('invalid inventory difference')
            previous = row[0]


@dataclass(frozen=True)
class Event:
    before: View
    actual: Act | None
    change: Change
    arrivals: tuple[Delivery, ...] = ()

    def __post_init__(self):
        if (type(self.before) is not View or type(self.change) is not Change
                or self.actual is not None and type(self.actual) is not Act
                or self.change.heard != transcript(self.arrivals, self.before.body.owner,
                                                   self.before.tick, 'after')):
            raise ValueError('invalid event')
        # A remembered fact must admit a nonnegative reading. A prediction need not.
        b, c = self.before.body, self.change
        stock = Counter(b.bag)
        if (any(x + d < 0 for x, d in zip(b.readings, c.delta, strict=True))
                or any(x + d < 0 for x, d in zip(b.at, c.shift, strict=True))
                or any(stock[item] + d < 0 for item, d in c.stock)):
            raise ValueError('impossible personal reading')


@dataclass(frozen=True)
class Memory:
    owner: str
    events: tuple[Event, ...] = ()

    def __post_init__(self):
        if not label(self.owner) or type(self.events) is not tuple:
            raise ValueError('invalid personal store')
        last = -1
        for event in self.events:
            if (type(event) is not Event or event.before.body.owner != self.owner
                    or event.before.tick <= last):
                raise ValueError('foreign or unordered event')
            last = event.before.tick


def remember(prior: Memory, before: View, receipt: Receipt) -> Memory:
    """Store the actual local transition. Intent, blocked attempts and forecasts are not receipts."""
    if type(prior) is not Memory or type(before) is not View or type(receipt) is not Receipt:
        raise ValueError('invalid record source')
    a, b = before.body, receipt.after
    if (type(b) is not Body or not natural(receipt.tick) or before.tick != receipt.tick
            or not prior.owner == a.owner == b.owner):
        raise ValueError('unbound receipt')
    items = Counter(b.bag)
    items.subtract(a.bag)
    heard = transcript(receipt.arrivals, a.owner, receipt.tick, 'after')
    change = Change(receipt.outcome, tuple(y - x for x, y in zip(a.readings, b.readings, strict=True)),
                    tuple(sorted((item, n) for item, n in items.items() if n)),
                    (b.at[0] - a.at[0], b.at[1] - a.at[1]), heard)
    return Memory(prior.owner, (*prior.events, Event(before, receipt.actual, change, receipt.arrivals)))
