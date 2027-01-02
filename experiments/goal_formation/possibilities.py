"""Globally or locally unseen pairs with a length-three witness in one record.

No query, action alternatives, preference, ranking or side effects. Dates
refer only to the supplied snapshot. A missing pair is an open question.
"""
from dataclasses import dataclass
from itertools import combinations

from personal import Memory
from perception import natural


Value = int | tuple[tuple[str, int], ...] | tuple[int, int]
FIELDS = ('stock', 'hunger', 'thirst', 'tired', 'health', 'shift')


@dataclass(frozen=True)
class Witness:
    # Dates of (a,v), (u,v), (u,b), respectively. No temporal order implied.
    first: tuple[int, ...]
    middle: tuple[int, ...]
    last: tuple[int, ...]


@dataclass(frozen=True)
class Gap:
    owner: str
    left: tuple[str, Value]   # (field i, a)
    right: tuple[str, Value]  # (field j, b)
    via: tuple[Value, Value]  # (u, v)
    dates: Witness
    elsewhere: tuple[int, ...]  # empty iff missing across the supplied snapshot
    local: frozenset[Witness]  # shared prior readings and actual act, still missing
    aligned: frozenset[Witness]  # also matching on remaining measured effects


def _shared(groups, edges, allowed):
    first, middle, last = (groups[e] for e in edges)
    return frozenset(Witness(*(tuple(groups[e][key]) for e in edges))
                     for key in first.keys() & middle.keys() & last.keys() if allowed(key))


def gaps(memory: Memory, *, owner: str, before_tick: int) -> frozenset[Gap]:
    """All open rectangles. Reject a wrong owner or an unclosed time cut."""
    if (type(memory) is not Memory or type(owner) is not str or owner != memory.owner
            or not natural(before_tick)
            or memory.events and memory.events[-1].before.tick >= before_tick):
        raise ValueError('expected one personal history strictly before the cut')

    result = set()
    for i, j in combinations(range(len(FIELDS)), 2):
        dates, contexts, effects = {}, {}, {}
        lefts, rights = {}, {}
        for event in memory.events:
            view, change = event.before, event.change
            values = (change.stock, *change.delta, change.shift)
            x, y = edge = values[i], values[j]
            lefts.setdefault(y, set()).add(x)
            rights.setdefault(x, set()).add(y)
            dates.setdefault(edge, []).append(view.tick)
            others = tuple(t for k, t in enumerate(values) if k != i and k != j)
            context = (view.body, view.cells, view.limit, view.heard, event.actual)
            contexts.setdefault(edge, {}).setdefault(context, []).append(view.tick)
            # Post observations cannot define what was known before an act.
            detail = (context, others, change.outcome, change.heard)
            effects.setdefault(edge, {}).setdefault(detail, []).append(view.tick)

        for u, v in dates:
            for a in lefts[v] - {u}:
                for b in rights[u] - {v}:
                    edges = ((a, v), (u, v), (u, b))
                    seen = contexts.get((a, b), {})
                    local = _shared(contexts, edges, lambda c: c not in seen)
                    if seen and not local:
                        continue
                    aligned = _shared(effects, edges, lambda detail: detail[0] not in seen)
                    result.add(Gap(owner, (FIELDS[i], a), (FIELDS[j], b), (u, v),
                                   Witness(*(tuple(dates[e]) for e in edges)),
                                   tuple(dates.get((a, b), ())), local, aligned))
    return frozenset(result)
