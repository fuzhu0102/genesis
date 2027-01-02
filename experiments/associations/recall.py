"""Read-only, two-episode retrieval over the supplied personal observations.

Only the Frame 02 value types are needed. No call to a producer, no action
query, no ranking, no write-back. Each reference is local to this snapshot.
"""
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction

from perception import View
from personal import Memory


@dataclass(frozen=True, order=True)
class Cue:
    channel: str
    value: str
    speaker: str = ''


@dataclass(frozen=True)
class Reference:
    tick: int
    slots: tuple[int, ...]  # zero-based in cells, bag or arrivals for this cue


@dataclass(frozen=True)
class Link:
    via: Cue
    together: tuple[Reference, ...]
    other_records: tuple[Reference, ...]  # query not recorded, possibly unidentified
    record_contrast: Fraction
    # For named contacts only, keeping the two recorded query groups fixed.
    visible_range: tuple[Fraction, Fraction] | None


@dataclass(frozen=True)
class Recall:
    owner: str
    tick: int
    query: Cue | None
    direct: tuple[Reference, ...]
    links: tuple[Link, ...]
    unidentified: tuple[Reference, ...]  # cells with no name, never a shared person


def _slots(view: View):
    positions = defaultdict(list)
    for i, (_, tile, name) in enumerate(view.cells):
        positions[Cue('tile', tile)].append(i)
        if name and name != view.body.owner:
            positions[Cue('person', name)].append(i)
    for i, item in enumerate(view.body.bag):
        positions[Cue('item', item)].append(i)
    for i, msg in enumerate(view.arrivals):
        positions[Cue('quote', msg.words, msg.speaker)].append(i)
    return positions


def recall(memory: Memory, now: View, query: Cue | None) -> Recall:
    """Return references for one supplied current cue. None issues no query."""
    if (type(memory) is not Memory or type(now) is not View
            or memory.owner != now.body.owner
            or memory.events and memory.events[-1].before.tick >= now.tick):
        raise ValueError('foreign or non-past recall material')
    if query is None:
        return Recall(memory.owner, now.tick, None, (), (), ())
    if type(query) is not Cue or query not in _slots(now):
        raise ValueError('query must be present in the supplied observation')

    direct, unidentified = [], []
    together, other = defaultdict(list), defaultdict(list)
    for event in memory.events:
        view = event.before
        slots = _slots(view)
        unnamed = tuple(i for i, (_, _, name) in enumerate(view.cells) if name is None)
        if unnamed:
            unidentified.append(Reference(view.tick, unnamed))
        if query in slots:
            direct.append(Reference(view.tick, tuple(slots.pop(query))))
            group = together
        else:
            group = other
        for key, indices in slots.items():
            group[key].append(Reference(view.tick, tuple(indices)))

    # Factor the date pairs. A common background can link everything and
    # distinguish nothing. No sign or magnitude of the contrast hides a link.
    matched = {r.tick for r in direct}
    gaps = {r.tick for r in unidentified}
    hit_gaps, other_gaps = gaps & matched, gaps - matched
    n, m = len(direct), len(memory.events) - len(direct)
    links = []
    for key in sorted(together.keys() & other.keys()):
        left, right = tuple(together[key]), tuple(other[key])
        contrast = Fraction(len(left), n) - Fraction(len(right), m)
        bounds = None
        if key.channel == 'person':
            # At most one extra presence per date, never where already named.
            possible_left = len(hit_gaps) - sum(r.tick in hit_gaps for r in left)
            possible_right = len(other_gaps) - sum(r.tick in other_gaps for r in right)
            bounds = (contrast - Fraction(possible_right, m),
                      contrast + Fraction(possible_left, n))
        links.append(Link(key, left, right, contrast, bounds))
    # Missing names can affect a person query or an association through
    # someone in a matching episode. In other cases expose only gaps at hits.
    names_matter = query.channel == 'person' or any(k.channel == 'person' for k in together)
    return Recall(memory.owner, now.tick, query, tuple(direct), tuple(links),
                  tuple(r for r in unidentified if names_matter or r.tick in matched))
