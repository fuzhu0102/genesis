"""Centered association along a supplied direction, on independent integer pairs.

This is one static read. No fitted state, ranking, mood label or downstream call.
"""
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction

Vector = tuple[int, ...]
Readout = tuple[Fraction, ...]


@dataclass(frozen=True)
class Pair:
    owner: str
    read: int
    setting: str
    key: Vector
    companion: Vector


@dataclass(frozen=True)
class Direction:
    dates: dict[str, tuple[int, ...]]
    local: dict[str, Readout]
    pooled: Readout
    within: Readout
    between: Readout


def _vector(x):
    return type(x) is tuple and bool(x) and all(type(i) is int for i in x)


def direction(rows: dict[int, Pair], query: Vector, *, owner: str, cut: int) -> Direction | None:
    """Project each pair directly. Empty evidence is distinct from zero contrast."""
    if (type(rows) is not dict or not _vector(query) or type(owner) is not str
            or not owner or type(cut) is not int or cut < 0):
        raise ValueError('invalid query or scope')
    if not rows:
        return None
    dates = defaultdict(list)
    projections = {}
    width = None
    for t, pair in rows.items():
        if (type(t) is not int or type(pair) is not Pair or type(pair.read) is not int
                or not 0 <= t <= pair.read < cut or type(pair.owner) is not str or pair.owner != owner
                or type(pair.setting) is not str or not pair.setting or not _vector(pair.key)
                or len(pair.key) != len(query) or not _vector(pair.companion)):
            raise ValueError('unavailable pair or incompatible key')
        if width is None:
            width = len(pair.companion)
        if len(pair.companion) != width:
            raise ValueError('incompatible companions')
        dates[pair.setting].append(t)
        projections[t] = sum(q * k for q, k in zip(query, pair.key))

    def centered(ts):
        n = len(ts)
        total = sum(projections[t] for t in ts)
        # Equivalent to multiplying the centered cross-moment by query.
        return tuple(Fraction(sum((n * projections[t] - total) * rows[t].companion[j]
                                  for t in ts), n * n) for j in range(width))

    pooled = centered(rows)
    local = {g: centered(ts) for g, ts in dates.items()}
    within = tuple(sum(len(dates[g]) * value[j] for g, value in local.items()) / len(rows)
                   for j in range(width))
    between = tuple(full - part for full, part in zip(pooled, within))
    return Direction({g: tuple(sorted(ts)) for g, ts in dates.items()}, local, pooled, within, between)
