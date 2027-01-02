"""Counterexamples to pooling complete histories, on finite anonymous paper tables."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations, product


@dataclass(frozen=True)
class Gap:
    source: str  # The same missing observation may be referenced more than once.


@dataclass(frozen=True)
class History:
    words: tuple[str, ...]
    dates: frozenset[int]


@dataclass(frozen=True)
class Claim:
    """Hypothesis to test: these histories share a frequency table at these offsets."""
    histories: frozenset[History]
    offsets: frozenset[int]  # One-based relative to the end of the history.


@dataclass(frozen=True)
class Conditional:
    assuming: Claim
    requires: frozenset[tuple[Gap, str]]


@dataclass(frozen=True)
class Question:
    rivals: frozenset[Claim]
    gaps: frozenset[Gap]


@dataclass(frozen=True)
class Report:
    """Refuted minimal claims, conditional equalities and rival-specific questions.

    Silence does not mean that the readings are interchangeable or unconstrained.
    """
    distinctions: frozenset[Claim]
    conditions: frozenset[Conditional]
    questions: frozenset[Question]
    skipped_lengths: frozenset[int]


def _subsets(values, minimum):
    for size in range(minimum, len(values) + 1):
        for subset in combinations(values, size):
            yield frozenset(subset)


def _fits(rows, histories, columns, names):
    gaps = tuple({rows[t][i] for h in histories for t in h.dates for i in columns
                  if isinstance(rows[t][i], Gap)})
    for filling in product(names, repeat=len(gaps)):
        values = dict(zip(gaps, filling, strict=True))
        tables = set()
        for history in histories:
            counts = Counter(tuple(values.get(rows[t][i], rows[t][i]) for i in columns)
                             for t in history.dates)
            tables.add(frozenset((key, Fraction(n, len(history.dates)))
                                 for key, n in counts.items()))
            if len(tables) > 1:
                break
        else:
            yield values


def _questions(pairs):
    """Smallest sets of missing readings with disjoint answers under two comparisons."""
    for a, b in combinations(pairs, 2):
        if not a.histories & b.histories:
            continue
        shared = pairs[a][0].keys() & pairs[b][0].keys()
        minimal = set()
        for gaps in _subsets(shared, 1):
            if any(old <= gaps for old in minimal):
                continue
            left = {tuple(v[g] for g in gaps) for v in pairs[a]}
            right = {tuple(v[g] for g in gaps) for v in pairs[b]}
            if left.isdisjoint(right):
                minimal.add(gaps)
                yield Question(frozenset((a, b)), gaps)


def compare(rows: dict[int, tuple[str | Gap, ...]], *, cut: int) -> Report:
    """Scan every internal cut. Never select a partition, impute a fact or ask an actor."""
    if type(rows) is not dict or not rows or type(cut) is not int:
        raise ValueError('expected one nonempty table and its cutoff')
    for date, row in rows.items():
        if type(date) is not int or not 0 <= date < cut or type(row) is not tuple or not row:
            raise ValueError('expected earlier, nonempty dated segments')
        for item in row:
            label = item.source if type(item) is Gap else item
            if type(label) is not str or not label:
                raise ValueError('unknown observation or missing source')
    lengths = {len(row) for row in rows.values()}
    if len(lengths) != 1:
        raise ValueError('segments must share an observation horizon')

    length, = lengths
    distinctions, conditions, questions, skipped = set(), set(), set(), set()
    for size in range(1, length):
        if any(isinstance(row[size - 1], Gap) for row in rows.values()):
            # All longer prefixes also include this gap. Do not silently drop a visit.
            skipped.update(range(size, length))
            break
        groups = defaultdict(set)
        for date, row in rows.items():
            groups[row[:size]].add(date)
        current = defaultdict(list)
        for prefix, dates in groups.items():
            current[prefix[-1]].append(History(prefix, frozenset(dates)))

        for peers in current.values():
            if len(peers) < 2:
                continue
            minimal = set()
            for offsets in _subsets(range(1, length - size + 1), 1):
                columns = [size + offset - 1 for offset in sorted(offsets)]
                # All rivals use one alphabet. Collapse any other symbols to one fresh name.
                names = {rows[t][i] for h in peers for t in h.dates for i in columns
                         if isinstance(rows[t][i], str)} | {None}
                pairs = {}
                for histories in _subsets(peers, 2):
                    if any(c.histories <= histories and c.offsets <= offsets for c in minimal):
                        continue
                    claim = Claim(histories, offsets)
                    forced = None
                    keep = len(histories) == 2 and len(peers) >= 3
                    for values in _fits(rows, histories, columns, names):
                        required = {(k, v) for k, v in values.items() if v is not None}
                        forced = required if forced is None else forced & required
                        if keep and values:
                            pairs.setdefault(claim, []).append(values)
                        elif not forced:
                            break
                    if forced is None:
                        minimal.add(claim)
                    elif forced:
                        conditions.add(Conditional(claim, frozenset(forced)))
                questions.update(_questions(pairs))
            distinctions.update(minimal)
    return Report(frozenset(distinctions), frozenset(conditions), frozenset(questions),
                  frozenset(skipped))
