"""Exact ambiguity of counts in a static eight-observation paper problem."""
from collections import Counter
from itertools import product
from math import comb, prod


DAYS = frozenset('12345678')


def _days(labels):
    if type(labels) is not str or len(set(labels)) != len(labels) or not set(labels) <= DAYS:
        raise ValueError('expected distinct days from 1 through 8')
    return frozenset(labels)


def _layout(blocks, question):
    asked = _days(question)
    recorded = set()
    info = []
    for block in blocks:
        days = _days(block)
        if not days or recorded & days:
            raise ValueError('blocks must be nonempty and disjoint')
        recorded.update(days)
        info.append((len(days), len(days & asked)))
    if prod(n + 1 for n, _ in info) > 64:
        raise ValueError('more than six bits of retained information')
    return info, len(asked - recorded)


def _interval(info, unobserved, counts):
    low, high = 0, unobserved
    for (size, asked), count in zip(info, counts, strict=True):
        if type(count) is not int or not 0 <= count <= size:
            raise ValueError('impossible count')
        low += max(0, count - (size - asked))
        high += min(count, asked)
    return low, high


def bounds(blocks: tuple[str, ...], counts: tuple[int, ...], question: str) -> tuple[int, int]:
    """All possible sums on the specified days, inclusive. Counts are given on paper."""
    info, unobserved = _layout(blocks, question)
    return _interval(info, unobserved, counts)


def widths(blocks: tuple[str, ...], question: str) -> Counter[int]:
    """Number of eight-bit tables with each interval width. No sampling or updating."""
    info, unobserved = _layout(blocks, question)
    free = len(DAYS) - sum(n for n, _ in info)
    totals = Counter()
    for counts in product(*(range(n + 1) for n, _ in info)):
        low, high = _interval(info, unobserved, counts)
        weight = 2 ** free
        for (size, _), k in zip(info, counts, strict=True):
            weight *= comb(size, k)
        totals[high - low] += weight
    return totals
