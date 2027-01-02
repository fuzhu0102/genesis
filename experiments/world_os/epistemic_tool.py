"""Optional, lightweight, read-only personal experience lookup helper (#50).

Demonstrates statistics in its proper humble role under World-as-OS:
- Pure read-only factual lookup over one entity's EpisodicLog (~80 lines).
- Reports exact direct-match counts, verb-analogy counts, novel cues today,
  and historically outcome-associated cues currently outside vision radius.
- Never scores, ranks, prunes options, or mints Permits. Never imported by kernel.py.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass

from protocol import Act, Observation, ProtocolError, Receipt


@dataclass(frozen=True)
class Episode:
    before: Observation
    actual: Act | None
    receipt: Receipt

    def __post_init__(self):
        if (type(self.before) is not Observation or type(self.receipt) is not Receipt
                or (self.actual is not None and type(self.actual) is not Act)
                or self.before.body.owner != self.receipt.owner
                or self.before.tick != self.receipt.tick
                or self.actual != self.receipt.actual):
            raise ProtocolError('unbound episode')


@dataclass(frozen=True)
class ExperienceSummary:
    owner: str
    tick: int
    act: Act | None
    direct_counts: tuple[tuple[str, int], ...]
    analogy_counts: tuple[tuple[str, int], ...]
    novel_cues: tuple[str, ...]
    hidden_discriminating_cues: tuple[str, ...]


def _cue_map(obs: Observation, act: Act | None) -> dict[str, object]:
    b = obs.body
    cues: dict[str, object] = {
        'hunger': b.hunger, 'thirst': b.thirst, 'tired': b.tired, 'health': b.health,
        'place': b.at, 'bag': tuple(sorted(b.bag)), 'heard': obs.heard,
    }
    if act is not None:
        cues['peer'] = act.peer
        cues['offset'] = (None if act.target is None else
                          (act.target[0] - b.at[0], act.target[1] - b.at[1]))
    for (x, y), tile, key in obs.cells:
        off = f'{x - b.at[0]},{y - b.at[1]}'
        cues['tile:' + off] = tile
        cues['contact:' + off] = key
    return cues


def summarize_experience(episodes: tuple[Episode, ...],
                         now: Observation,
                         act: Act | None) -> ExperienceSummary:
    """Return a factual, non-normative summary of relevant past episodes."""
    if (type(episodes) is not tuple or any(type(e) is not Episode for e in episodes)
            or type(now) is not Observation
            or (act is not None and type(act) is not Act)):
        raise ProtocolError('invalid lookup query')
    owner = now.body.owner
    last = -1
    for e in episodes:
        if e.before.body.owner != owner or e.before.tick <= last or e.before.tick >= now.tick:
            raise ProtocolError('foreign, future, or unordered episodes')
        last = e.before.tick

    verb = act.verb if act is not None else None
    relevant = [e for e in episodes if (e.actual.verb if e.actual is not None else None) == verb]
    direct = Counter(e.receipt.outcome for e in relevant if e.actual == act)
    analogy = Counter(e.receipt.outcome for e in relevant if e.actual != act)
    if not relevant:
        return ExperienceSummary(owner, now.tick, act, (), (), (), ())

    past_cues = [_cue_map(e.before, e.actual) for e in relevant]
    now_cues = _cue_map(now, act)
    novel: list[str] = []
    hidden_disc: list[str] = []

    for key in sorted(set().union(*past_cues)):
        seen_vals = {row[key] for row in past_cues if key in row}
        if key in now_cues:
            if now_cues[key] not in seen_vals:
                novel.append(key)
        else:
            # Check if this currently unseen cue separated outcomes in past observations.
            by_val: dict[object, set[str]] = defaultdict(set)
            for row, ep in zip(past_cues, relevant, strict=True):
                if key in row:
                    by_val[row[key]].add(ep.receipt.outcome)
            if len(by_val) >= 2 and len({frozenset(v) for v in by_val.values()}) > 1:
                hidden_disc.append(key)

    return ExperienceSummary(
        owner=owner,
        tick=now.tick,
        act=act,
        direct_counts=tuple(sorted(direct.items())),
        analogy_counts=tuple(sorted(analogy.items())),
        novel_cues=tuple(novel),
        hidden_discriminating_cues=tuple(hidden_disc),
    )
