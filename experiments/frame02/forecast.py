"""Conditional evidence for each supplied possibility. No preferences or commands.

Recompute from this person's records; there is no fitted or shared state. Integrate
categorical counts over distinct partitions instead of choosing a best feature.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from personal import Act, Change, Memory
from perception import View


@dataclass(frozen=True)
class Contrast:
    cues: tuple[tuple[str, ...], ...]  # alternative descriptions of this partition
    matches: tuple[int, ...]           # prior dates in the query's group
    share: Fraction                    # support for the partition, never for the act


@dataclass(frozen=True)
class Forecast:
    owner: str
    tick: int
    act: Act | None
    evidence: tuple[int, ...]
    direct: tuple[int, ...]     # exact action and arguments, not necessarily the same situation
    analogies: tuple[int, ...]  # same verb, different arguments
    outcomes: tuple[tuple[Change, Fraction], ...]
    unresolved: Fraction
    contrasts: tuple[Contrast, ...]


def _fields(v: View, act: Act | None):
    b = v.body
    fields = dict(zip(('hunger', 'thirst', 'tired', 'health'), b.readings, strict=True))
    fields.update(place=b.at, inventory=tuple(sorted(b.bag)), heard=v.heard)
    if act is not None:
        fields['peer'] = act.peer
        fields['offset'] = (None if act.target is None else
                            (act.target[0] - b.at[0], act.target[1] - b.at[1]))
    for (x, y), tile, key in v.cells:
        offset = f'{x-b.at[0]},{y-b.at[1]}'
        fields['tile:' + offset] = tile
        fields['contact:' + offset] = key
        fields['occupied:' + offset] = key != ''
    return fields


def _partition(values):
    # Renaming a feature's categories must not alter the estimate.
    codes = {}
    return tuple(codes.setdefault(v, len(codes)) for v in values)


def _alternatives(rows):
    """Consider no split, single cues and pairs. Never fill unseen cells as empty."""
    partitions = {(0,) * len(rows): [()]}
    single = {}
    for key in sorted(rows[-1]):
        # A missing past observation is its own group, never a visible unknown person.
        encoded = _partition((key in row, row.get(key)) for row in rows)
        if len(set(encoded)) > 1 and any(key in row for row in rows[:-1]):
            partitions.setdefault(encoded, []).append((key,))
            if len(set(encoded[:-1])) > 1:
                single[key] = encoded
    for a, b in combinations(single, 2):
        split = _partition(zip(single[a], single[b], strict=True))
        if split != single[a] and split != single[b]:
            partitions.setdefault(split, []).append((a, b))
    return partitions


def _estimate(events, now, act):
    relevant = [e for e in events if (e.actual.verb if e.actual else None) == (act.verb if act else None)]
    dates = tuple(e.before.tick for e in relevant)
    direct = tuple(e.before.tick for e in relevant if e.actual == act)
    analogies = tuple(e.before.tick for e in relevant if e.actual != act)
    key = now.body.owner, now.tick, act, dates, direct, analogies
    if not relevant:
        return Forecast(*key, (), Fraction(1), ())
    rows = [_fields(e.before, e.actual) for e in relevant] + [_fields(now, act)]
    labels = sorted({e.change for e in relevant})
    size = len(labels) + 1  # Keep one explicit unassigned category.
    estimates, total, detail = Counter(), Fraction(0), []
    alternatives = _alternatives(rows)
    # Identical historical groupings carry one likelihood, even if different
    # cues now place the query in different groups. Share it over the extensions.
    extensions = Counter(split[:-1] for split in alternatives)
    for split, cues in alternatives.items():
        counts = defaultdict(Counter)
        likelihood = Fraction(1, extensions[split[:-1]])
        matches = []
        for group, event in zip(split[:-1], relevant, strict=True):
            if group == split[-1]:
                matches.append(event.before.tick)
            bucket = counts[group]
            likelihood *= Fraction(1 + bucket[event.change], size + bucket.total())
            bucket[event.change] += 1
        total += likelihood
        detail.append((tuple(cues), tuple(matches), likelihood))
        if matches:
            here = counts[split[-1]]
            for outcome in labels:
                estimates[outcome] += likelihood * Fraction(1 + here[outcome], size + len(matches))
    distribution = tuple((c, estimates[c] / total) for c in labels)
    unresolved = 1 - sum(p for _, p in distribution)
    contrasts = tuple(Contrast(cues, matched, mass / total) for cues, matched, mass in detail)
    return Forecast(*key, distribution, unresolved, contrasts)


def forecast(memory: Memory, now: View, possibilities: tuple[Act | None, ...]) -> tuple[Forecast, ...]:
    """Estimate, without ranking, every supplied option including unfamiliar ones."""
    if (type(memory) is not Memory or type(now) is not View or memory.owner != now.body.owner
            or memory.events and memory.events[-1].before.tick >= now.tick
            or type(possibilities) is not tuple or any(a is not None and type(a) is not Act for a in possibilities)):
        raise ValueError('unbound forecast query')
    return tuple(_estimate(memory.events, now, a) for a in possibilities)
