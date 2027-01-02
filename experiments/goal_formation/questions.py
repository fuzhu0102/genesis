"""Find competing empirical descriptions and where they disagree.

Tiny anonymous categorical tables only. Neither the target nor the factors
are specified in advance. Dates identify observations, never predictors.
"""
from dataclasses import dataclass
from itertools import combinations, product


@dataclass(frozen=True)
class Group:
    conditions: frozenset[tuple[str, str]]
    readings: tuple[tuple[int, str], ...]


@dataclass(frozen=True)
class Partial:
    field: str
    known: tuple[tuple[int, str], ...]
    missing: tuple[int, ...]


@dataclass(frozen=True)
class Question:
    target: str
    observations: tuple[tuple[int, str], ...]
    unknown: tuple[int, ...]
    incomplete_factors: frozenset[Partial]
    # Each partition is a minimal set of jointly sufficient observed fields.
    partitions: frozenset[frozenset[Group]]
    disagreements: frozenset[frozenset[Group]]
    # Conflicts even with all complete factors present.
    unresolved: frozenset[Group]


def _groups(rows, observations, keys):
    grouped = {}
    for date, value in observations:
        conditions = frozenset((k, rows[date][k]) for k in keys)
        grouped.setdefault(conditions, []).append((date, value))
    return frozenset(Group(k, tuple(v)) for k, v in grouped.items())


def _mixed(group):
    return len({v for _, v in group.readings}) > 1


def questions(rows: dict[int, dict[str, str | None]]) -> frozenset[Question]:
    """One person's handwritten observations. Missing cells are unavailable."""
    if type(rows) is not dict or any(
            type(t) is not int or t < 0 or type(row) is not dict or
            any(type(k) is not str or not k or v is not None and type(v) is not str
                for k, v in row.items()) for t, row in rows.items()):
        raise ValueError('expected dated categorical observations')
    fields = {k for row in rows.values() for k in row}
    result = set()
    for target in fields:
        observations = tuple((t, rows[t][target]) for t in sorted(rows)
                             if rows[t].get(target) is not None)
        if len({v for _, v in observations}) < 2:
            continue
        unknown = tuple(t for t in sorted(rows) if rows[t].get(target) is None)
        factors = fields - {target}
        missing = frozenset(k for k in factors
                            if any(rows[t].get(k) is None for t, _ in observations))
        partial = frozenset(Partial(k,
                                    tuple((t, rows[t][k]) for t, _ in observations
                                          if rows[t].get(k) is not None),
                                    tuple(t for t, _ in observations if rows[t].get(k) is None))
                            for k in missing)
        complete = factors - missing
        conflicts = frozenset(g for g in _groups(rows, observations, complete) if _mixed(g))
        minimal = {}
        if not conflicts:
            for size in range(1, len(complete) + 1):
                for keys in combinations(complete, size):
                    subset = frozenset(keys)
                    if any(prev < subset for prev in minimal):
                        continue
                    partition = _groups(rows, observations, subset)
                    if not any(_mixed(group) for group in partition):
                        minimal[subset] = partition

        # Join only compatible conditions. Each side is constant within its group.
        disagreements = set()
        for left, right in combinations(minimal.values(), 2):
            for a, b in product(left, right):
                if a.readings[0][1] == b.readings[0][1]:
                    continue
                conditions = a.conditions | b.conditions
                if len(conditions) == len(dict(conditions)):
                    disagreements.add(frozenset((a, b)))
        result.add(Question(target, observations, unknown, partial, frozenset(minimal.values()),
                            frozenset(disagreements), conflicts))
    return frozenset(result)
