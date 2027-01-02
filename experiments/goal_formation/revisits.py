"""Change in mentions at comparable opportunities. Static evidence only."""
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Occasion:
    seen: tuple[str, ...]  # exact external material available before this occasion
    # (symbol, recorded source), () silent, None unavailable. Origins are
    # independent paper evidence, never inferred by comparing the words.
    mentions: tuple[tuple[str, str], ...] | None


@dataclass(frozen=True)
class Window:
    dates: tuple[int, ...]
    mentions: tuple[int, ...]
    unknown: tuple[int, ...]
    prompted: tuple[int, ...]
    echoed: tuple[int, ...]
    reminded: tuple[int, ...]

    @property
    def bounds(self) -> tuple[Fraction, Fraction] | None:
        n = len(self.dates)
        if not n:
            return None
        k = len(self.mentions)
        return Fraction(k, n), Fraction(k + len(self.unknown), n)


@dataclass(frozen=True)
class Contrast:
    symbol: str
    seen: tuple[str, ...]
    earlier: Window
    later: Window

    @property
    def difference(self) -> tuple[Fraction, Fraction] | None:
        first, second = self.earlier.bounds, self.later.bounds
        if first is None or second is None:
            return None
        return second[0] - first[1], second[1] - first[0]


def _tokens(seq):
    return type(seq) is tuple and all(type(s) is str and s for s in seq)


def _mentions(items):
    return items is None or type(items) is tuple and all(
        _tokens(pair) and len(pair) == 2
        and pair[1] in ('own', 'prompted', 'echo', 'reminder', 'unclear')
        for pair in items)


def revisits(rows: dict[int, Occasion], *, split: int) -> frozenset[Contrast]:
    """Fixed period boundary, one person, no supplied topic or interest label."""
    if (type(split) is not int or split < 0 or type(rows) is not dict or any(
            type(t) is not int or t < 0 or type(row) is not Occasion or not _tokens(row.seen)
            or not _mentions(row.mentions) for t, row in rows.items())):
        raise ValueError('invalid opportunity table')
    contexts = {}
    symbols = set()
    for t in sorted(rows):
        row = rows[t]
        contexts.setdefault(row.seen, ([], []))[int(t >= split)].append(t)
        if row.mentions is not None:
            symbols.update(s for s, _ in row.mentions)

    def window(symbol, dates):
        own, unknown, prompted, echoed, reminded = [], [], [], [], []
        for date in dates:
            mentions = rows[date].mentions
            if mentions is None:
                unknown.append(date)
                continue
            origins = {source for s, source in mentions if s == symbol}
            if 'own' in origins:
                own.append(date)
            elif 'unclear' in origins:
                unknown.append(date)
            if 'prompted' in origins:
                prompted.append(date)
            if 'echo' in origins:
                echoed.append(date)
            if 'reminder' in origins:
                reminded.append(date)
        return Window(tuple(dates), tuple(own), tuple(unknown), tuple(prompted), tuple(echoed),
                      tuple(reminded))

    return frozenset(Contrast(s, seen, window(s, before), window(s, after))
                     for seen, (before, after) in contexts.items() for s in symbols)
