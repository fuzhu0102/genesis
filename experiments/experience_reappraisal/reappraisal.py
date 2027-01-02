"""One read of personal, dated paper records. No value, choice or write-back."""
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations

Bundle = tuple[str, ...]
Cell = tuple[str, Bundle]  # condition and full outcome
Bounds = tuple[Fraction, Fraction]


@dataclass(frozen=True)
class Visit:
    way: str
    outcome: Bundle


@dataclass(frozen=True)
class Encounter:
    condition: str
    outcome: Bundle
    trace: Bundle | None  # unobserved, not a silent or adverse response


@dataclass(frozen=True)
class Entry:
    owner: str
    read: int
    source: str
    content: Visit | Encounter


@dataclass(frozen=True)
class Reading:
    # Signed weights on the SAME cells, including those with no encounters.
    coefficients: dict[Cell, Fraction]
    recorded: dict[Bundle, Fraction]
    bounds: dict[Bundle, Bounds]
    unseen: Bounds  # for any one trace not in the recorded alphabet
    unshared_extra: Fraction  # extend BOTH ends if never-encountered cells depend on the way


@dataclass(frozen=True)
class Comparison:
    owner: str
    split: int
    cut: int
    visits: dict[str, dict[Bundle, tuple[int, ...]]]
    encounters: dict[Cell, dict[Bundle | None, tuple[int, ...]]]
    indirect: tuple[int, ...]
    profiles: dict[tuple[str, str], Reading]
    differences: dict[tuple[str, str, str, str], Reading]


def _date(n):
    return type(n) is int and n >= 0


def _label(s):
    return type(s) is str and bool(s)


def _bundle(xs):
    return type(xs) is tuple and bool(xs) and all(_label(x) for x in xs)


def reappraise(rows: dict[int, Entry], *, owner: str, split: int, cut: int) -> Comparison:
    """All observed ways and conditions, without a target trace or utility.

    The paper hypothesis borrows one trace distribution per condition and
    outcome, shared across ways. Bounds are coordinate-wise, not a joint box.
    """
    if (type(rows) is not dict or not _label(owner) or not _date(split)
            or not _date(cut) or split >= cut or not all(_date(t) for t in rows)):
        raise ValueError('invalid personal table or time window')
    visits, encounters, indirect = {}, {}, []
    conditions, traces = set(), set()
    widths = set()
    for t in sorted(rows):
        e = rows[t]
        if (type(e) is not Entry or not _label(e.owner) or e.owner != owner
                or not _date(e.read) or not t <= e.read < cut or not _label(e.source)
                or e.source not in ('direct', 'report', 'imagined', 'reminder', 'unclear')):
            raise ValueError('unavailable or unattributed entry')
        item = e.content
        if t < split:
            if type(item) is not Visit or not _label(item.way):
                raise ValueError('expected old visit')
        elif (type(item) is not Encounter or not _label(item.condition)
              or item.trace is not None and not _bundle(item.trace)):
            raise ValueError('expected separate encounter')
        if not _bundle(item.outcome):
            raise ValueError('incomplete outcome')
        if e.source != 'direct':
            indirect.append(t)
            continue
        widths.add(len(item.outcome))
        if type(item) is Visit:
            visits.setdefault(item.way, {}).setdefault(item.outcome, []).append(t)
        else:
            cell = item.condition, item.outcome
            encounters.setdefault(cell, {}).setdefault(item.trace, []).append(t)
            conditions.add(item.condition)
            if item.trace is not None:
                traces.add(item.trace)
    if len(widths) > 1 or len({len(x) for x in traces}) > 1:
        raise ValueError('inconsistent bundle widths')

    def dates(groups):
        return {key: {x: tuple(ts) for x, ts in group.items()} for key, group in groups.items()}

    totals = {way: sum(map(len, group.values())) for way, group in visits.items()}
    sizes = {cell: sum(map(len, group.values())) for cell, group in encounters.items()}

    def measure(terms):
        # Collapse equal cells BEFORE bounding unknown traces. A missing
        # encounter cannot take two different values just because two ways
        # refer to it. Never subtract separately bounded profile endpoints.
        weights = defaultdict(Fraction)
        unshared = Fraction()
        for way, condition, sign in terms:
            for outcome, ts in visits[way].items():
                cell = condition, outcome
                w = Fraction(sign * len(ts), totals[way])
                weights[cell] += w
                if cell not in encounters:
                    unshared += abs(w)
        # For an entirely absent cell, splitting by way restores the smaller
        # of its positive and negative totals to each end of the interval.
        shared = sum(abs(w) for cell, w in weights.items() if cell not in encounters)
        coefficients = {cell: w for cell, w in weights.items() if w}
        mass = defaultdict(Fraction)
        lo = hi = Fraction()
        for cell, w in coefficients.items():
            missing = w
            for trace, ts in encounters.get(cell, {}).items():
                if trace is not None:
                    amount = w * Fraction(len(ts), sizes[cell])
                    mass[trace] += amount
                    missing -= amount
            if missing < 0:
                lo += missing
            else:
                hi += missing
        limits = {x: (mass[x] + lo, mass[x] + hi) for x in sorted(traces)}
        return Reading(coefficients, dict(mass), limits, (lo, hi), (unshared - shared) / 2)

    # Label order fixes the sign convention only. No alternatives are ranked.
    ways, contexts = sorted(visits), sorted(conditions)
    profiles = {(a, c): measure(((a, c, 1),)) for a in ways for c in contexts}
    differences = {
        (a, b, c, d): measure(((a, d, 1), (b, d, -1), (a, c, -1), (b, c, 1)))
        for a, b in combinations(ways, 2) for c, d in combinations(contexts, 2)
    }
    return Comparison(owner, split, cut, dates(visits), dates(encounters), tuple(indirect),
                      profiles, differences)
