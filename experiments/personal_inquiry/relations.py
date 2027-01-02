"""Compare raw and renaming-invariant continuations of one anonymous sequence table."""
from collections import defaultdict
from dataclasses import dataclass


Fragment = tuple[str | None, ...]
Shape = tuple[int, ...]


@dataclass(frozen=True)
class Occurrence:
    date: int
    start: int
    words: tuple[str, ...]
    # () is a segment boundary. (None,) is an unreadable following observation.
    following: Fragment


@dataclass(frozen=True)
class Continuation:
    # First-occurrence index within the local names. A new name gets the next index.
    role: int | None
    sources: frozenset[Occurrence]
    # A binding on the present suffix, if one follows by substitution.
    bound: str | None


@dataclass(frozen=True)
class Contrast:
    shape: Shape
    # None if no suffix matches. Otherwise map each role to its present name.
    names: tuple[str, ...] | None
    continuations: frozenset[Continuation]


def _fragment(seq):
    return type(seq) is tuple and all(s is None or type(s) is str and s for s in seq)


def _shapes(seq, start, width):
    """All readable windows starting here. Never join across missing observations."""
    roles = {}
    shape = []
    for end in range(start, min(start + width, len(seq))):
        word = seq[end]
        if word is None:
            break
        shape.append(roles.setdefault(word, len(roles)))
        yield end + 1, tuple(shape), roles


def contrasts(past: dict[int, Fragment], present: Fragment, *, cut: int,
              width: int) -> frozenset[Contrast]:
    """Report every shape, including unsupported present suffixes. No ranking."""
    if (type(cut) is not int or cut < 0 or type(width) is not int or width < 1
            or type(past) is not dict or not _fragment(present)
            or any(type(t) is not int or not 0 <= t < cut or not _fragment(seq)
                   for t, seq in past.items())):
        raise ValueError('expected earlier dated fragments and a positive width')

    groups = defaultdict(lambda: defaultdict(set))
    for date, seq in past.items():
        for start in range(len(seq)):
            for stop, shape, roles in _shapes(seq, start, width):
                following = seq[stop:stop + 1]
                role = None
                if following and following[0] is not None:
                    role = roles.get(following[0], len(roles))
                groups[shape][role].add(Occurrence(date, start, seq[start:stop], following))

    bindings = {}
    for start in range(max(0, len(present) - width), len(present)):
        for stop, shape, roles in _shapes(present, start, width):
            if stop == len(present):
                bindings[shape] = tuple(roles)

    result = set()
    for shape in groups.keys() | bindings.keys():
        names = bindings.get(shape)
        alternatives = set()
        for role, instances in groups.get(shape, {}).items():
            bound = None
            if names is not None and role is not None and role < len(names):
                bound = names[role]
            alternatives.add(Continuation(role, frozenset(instances), bound))
        result.add(Contrast(shape, names, frozenset(alternatives)))
    return frozenset(result)
