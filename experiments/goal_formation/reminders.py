"""Read-only association evidence on a single anonymous paper snapshot.

Observed adjacencies, current contents and personal revisions are supplied
separately. No search term, ranking, overwriting of episodes or scheduling.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Edit:
    date: int
    note: str
    link: tuple[str, str] | None  # author's replacement or withdrawal


@dataclass(frozen=True)
class Reminder:
    cue: str
    content: str
    sources: frozenset[str]
    positions: tuple[tuple[int, int], ...]  # episode date, left position
    expected: Fraction | None  # marginal baseline, not a recall probability
    references: frozenset[tuple[str, int]]  # note, revision date

    @property
    def episode_dates(self) -> frozenset[int]:
        """Distinct episodes, still not necessarily independent origins."""
        return frozenset(date for date, _ in self.positions)


def _symbol(s):
    return type(s) is str and bool(s)


def reminders(*, episodes: dict[int, tuple[str | None, ...]],
              surroundings: tuple[str | None, ...], ongoing: tuple[str | None, ...],
              edits: tuple[Edit, ...], cut: int) -> frozenset[Reminder]:
    """All current visible and ongoing symbols, with distinct evidence sources."""
    if (type(cut) is not int or cut < 0 or type(episodes) is not dict or type(edits) is not tuple
            or any(type(t) is not int or not 0 <= t < cut for t in episodes)
            or any(type(seq) is not tuple or any(s is not None and not _symbol(s) for s in seq)
                   for seq in (*episodes.values(), surroundings, ongoing))):
        raise ValueError('invalid or unavailable snapshot')
    latest = {}
    for edit in edits:
        if (type(edit) is not Edit or type(edit.date) is not int or not 0 <= edit.date < cut
                or not _symbol(edit.note) or edit.link is not None and (
                    type(edit.link) is not tuple or len(edit.link) != 2
                    or not all(map(_symbol, edit.link)))):
            raise ValueError('invalid or unavailable revision')
        prior = latest.get(edit.note)
        if prior is not None and prior.date >= edit.date:
            raise ValueError('ambiguous personal revision order')
        latest[edit.note] = edit

    sources = defaultdict(set)
    for name, seq in (('surroundings', surroundings), ('ongoing', ongoing)):
        for s in seq:
            if s is not None:
                sources[s].add(name)
    positions, references = defaultdict(list), defaultdict(set)
    left, right = Counter(), Counter()
    for date, seq in episodes.items():
        for index, (x, y) in enumerate(zip(seq, seq[1:])):
            if x is None or y is None:
                continue
            left[x] += 1
            right[y] += 1
            if x in sources:
                positions[x, y].append((date, index))
    for edit in latest.values():
        if edit.link is not None and edit.link[0] in sources:
            references[edit.link].add((edit.note, edit.date))
    n = left.total()
    result = set()
    for x, y in positions.keys() | references.keys():
        expected = Fraction(left[x] * right[y], n) if n else None
        result.add(Reminder(x, y, frozenset(sources[x]), tuple(sorted(positions[x, y])),
                            expected, frozenset(references[x, y])))
    return frozenset(result)
