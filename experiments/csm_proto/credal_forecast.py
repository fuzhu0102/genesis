"""Credal, missingness-aware, complexity-regularized conditional forecaster.

Non-normative advisory component only:
- Exact rational arithmetic (fractions.Fraction), Python standard library only.
- Never ranks actions, prunes legal options, defines rewards, or mints permits.
- Recomputed statelessly from a single entity's personal Memory and current View.

Upgrades over Frame 02 forecast.py:
1. Hierarchical arity multiplicity prior (Scott & Berger 2010) + Krichevsky-Trofimov
   marginal likelihood with partition-complexity penalty K^{-(G-1)}, preventing
   singleton monotonic counters and O(D^2) 2-cue pairs from swamping real evidence.
2. Missingness-aware partial-observability credal envelopes (Rubin 1976; Walley 1996
   Imprecise Dirichlet Model) + explicit UnobservedCue epistemic attribution, so
   losing sight of a discriminating cue widens bounds instead of inflating certainty.
3. Optional explicit outcome projection (e.g. action-coupled joint outcomes) without
   breaking within-action correlation across outcome, delta, stock, and shift.
4. Exact-rational single-changepoint run-length mixture (Adams & MacKay 2007) to
   detect regime shifts when peers or environments change over time.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import sys
from typing import Callable

_FRAME02 = Path(__file__).resolve().parents[1] / 'frame02'
if str(_FRAME02) not in sys.path:
    sys.path.insert(0, str(_FRAME02))

from perception import View
from personal import Act, Change, Memory


@dataclass(frozen=True)
class CredalBound:
    """Walley IDM lower and upper probability for a single outcome category."""
    outcome: object
    lower: Fraction
    upper: Fraction

    @property
    def width(self) -> Fraction:
        return self.upper - self.lower


@dataclass(frozen=True)
class UnobservedCue:
    """A historically seen cue that is absent from the current View.

    `share` is posterior model weight placed on partitions requiring this cue.
    `epistemic_swing` is the maximum shift in lower probability across historically
    observed buckets of this cue (purely factual; never commands sensing).
    """
    cues: tuple[tuple[str, ...], ...]
    share: Fraction
    epistemic_swing: Fraction


@dataclass(frozen=True)
class CredalContrast:
    cues: tuple[tuple[str, ...], ...]
    matches: tuple[int, ...]
    observed: bool
    share: Fraction


@dataclass(frozen=True)
class CredalForecast:
    owner: str
    tick: int
    act: Act | None
    evidence: tuple[int, ...]
    direct: tuple[int, ...]
    analogies: tuple[int, ...]
    bounds: tuple[CredalBound, ...]
    unresolved: Fraction
    unobserved_cues: tuple[UnobservedCue, ...]
    changepoint_share: Fraction
    contrasts: tuple[CredalContrast, ...]


def action_coupled_projection(change: Change) -> tuple:
    """Preserve full joint (outcome, delta, stock, shift) while separating ambient speech."""
    if type(change) is not Change:
        raise ValueError('expected Change')
    return (change.outcome, change.delta, change.stock, change.shift)


def _fields(v: View, act: Act | None) -> dict[str, object]:
    b = v.body
    fields: dict[str, object] = dict(zip(('hunger', 'thirst', 'tired', 'health'), b.readings, strict=True))
    fields.update(place=b.at, inventory=tuple(sorted(b.bag)), heard=v.heard)
    if act is not None:
        fields['peer'] = act.peer
        fields['offset'] = (None if act.target is None else
                            (act.target[0] - b.at[0], act.target[1] - b.at[1]))
    for (x, y), tile, key in v.cells:
        offset = f'{x - b.at[0]},{y - b.at[1]}'
        fields['tile:' + offset] = tile
        fields['contact:' + offset] = key
        fields['occupied:' + offset] = key != ''
    return fields


def _kt_likelihood(groups: tuple[int, ...], labels_seq: list, k_cats: int) -> Fraction:
    """Exact Krichevsky-Trofimov (Dirichlet alpha=1/2) sequential marginal likelihood."""
    counts: dict[int, Counter] = defaultdict(Counter)
    lik = Fraction(1)
    for g, y in zip(groups, labels_seq, strict=True):
        bucket = counts[g]
        lik *= Fraction(2 * bucket[y] + 1, 2 * bucket.total() + k_cats)
        bucket[y] += 1
    return lik


def _changepoint_eval(groups: tuple[int, ...], labels_seq: list, k_cats: int,
                      enable_changepoint: bool):
    """Exact-rational mixture of stationary vs single-changepoint regimes (min segment 2)."""
    n = len(labels_seq)
    stat_lik = _kt_likelihood(groups, labels_seq, k_cats)
    if not enable_changepoint or n < 4:
        return stat_lik, ((Fraction(1), groups, labels_seq),), Fraction(0)
    cuts = range(2, n - 1)
    p_stat = Fraction(2, 3)
    p_each = Fraction(1, 3 * len(cuts))
    stat_mass = p_stat * stat_lik
    total = stat_mass
    cp_terms = []
    for c in cuts:
        # Penalize introducing a second independent regime by 1 / k_cats.
        lik_c = (_kt_likelihood(groups[:c], labels_seq[:c], k_cats)
                 * _kt_likelihood(groups[c:], labels_seq[c:], k_cats)
                 * Fraction(1, k_cats))
        mass_c = p_each * lik_c
        cp_terms.append((mass_c, groups[c:], labels_seq[c:]))
        total += mass_c
    regimes = ((stat_mass / total, groups, labels_seq),
               *((m / total, g, y) for m, g, y in cp_terms))
    return total, regimes, 1 - (stat_mass / total)


def _build_partitions(past_rows: list[dict[str, object]], now_row: dict[str, object]):
    """Enumerate 0-, 1-, and 2-cue partitions, retaining historically seen cues absent today."""
    n = len(past_rows)
    all_keys = sorted(set().union(*past_rows) | set(now_row))
    # Key: (hist_split, query_mode) -> [min_arity, list_of_cue_tuples]
    # query_mode is ('obs', group_id_or_None) or ('unseen', compat_seen_group_ids)
    part_map: dict[tuple, list] = {}

    def register(hist_split, qmode, arity, cue_tuple):
        rec = part_map.get((hist_split, qmode))
        if rec is None:
            part_map[(hist_split, qmode)] = [arity, [cue_tuple]]
        else:
            if arity < rec[0]:
                rec[0] = arity
            rec[1].append(cue_tuple)

    register((0,) * n, ('obs', 0), 0, ())
    single: dict[str, tuple[tuple[int, ...], tuple]] = {}

    for key in all_keys:
        if not any(key in row for row in past_rows):
            continue
        past_vals = [(key in row, row.get(key)) for row in past_rows]
        codes: dict[tuple[bool, object], int] = {}
        hist_split = tuple(codes.setdefault(v, len(codes)) for v in past_vals)
        if key in now_row:
            qgroup = codes.get((True, now_row[key]), None)
            qmode = ('obs', qgroup)
            if len(codes) > 1 or qgroup is None:
                register(hist_split, qmode, 1, (key,))
        else:
            seen_groups = tuple(sorted({codes[v] for v in past_vals if v[0]}))
            qmode = ('unseen', seen_groups)
            register(hist_split, qmode, 1, (key,))
        if len(codes) > 1:
            single[key] = (hist_split, qmode)

    for a, b in combinations(sorted(single), 2):
        ha, qa = single[a]
        hb, qb = single[b]
        pair_codes: dict[tuple[int, int], int] = {}
        hist_split = tuple(pair_codes.setdefault(pair, len(pair_codes))
                           for pair in zip(ha, hb, strict=True))
        if hist_split == ha or hist_split == hb:
            continue
        if qa[0] == 'obs' and qb[0] == 'obs':
            qg = (pair_codes.get((qa[1], qb[1]), None)
                  if qa[1] is not None and qb[1] is not None else None)
            qmode = ('obs', qg)
        else:
            ga_set = {qa[1]} if qa[0] == 'obs' else set(qa[1])
            gb_set = {qb[1]} if qb[0] == 'obs' else set(qb[1])
            compat = tuple(sorted({gid for (ca, cb), gid in pair_codes.items()
                                   if ca in ga_set and cb in gb_set}))
            qmode = ('unseen', compat)
        register(hist_split, qmode, 2, (a, b))

    return part_map


def _estimate(events, now: View, act: Act | None, s_idm: Fraction,
              project: Callable[[Change], object] | None,
              enable_changepoint: bool) -> CredalForecast:
    relevant = [e for e in events if (e.actual.verb if e.actual else None) == (act.verb if act else None)]
    dates = tuple(e.before.tick for e in relevant)
    direct = tuple(e.before.tick for e in relevant if e.actual == act)
    analogies = tuple(e.before.tick for e in relevant if e.actual != act)
    if not relevant:
        return CredalForecast(now.body.owner, now.tick, act, dates, direct, analogies,
                              (), Fraction(1), (), Fraction(0), ())

    labels_seq = [project(e.change) if project is not None else e.change for e in relevant]
    labels = sorted(set(labels_seq))
    k_cats = len(labels) + 1
    past_rows = [_fields(e.before, e.actual) for e in relevant]
    now_row = _fields(now, act)
    part_map = _build_partitions(past_rows, now_row)

    # Hierarchical arity prior (Scott & Berger 2010): equal prior across present arity levels,
    # shared evenly across distinct historical partitions within each level, then shared across
    # query extensions of identical historical partitions.
    hist_arity: dict[tuple[int, ...], int] = {}
    hist_exts: Counter = Counter()
    for (hist_split, _), (arity, _) in part_map.items():
        hist_exts[hist_split] += 1
        if hist_split not in hist_arity or arity < hist_arity[hist_split]:
            hist_arity[hist_split] = arity
    arity_counts = Counter(hist_arity.values())
    n_arities = len(arity_counts)

    hist_eval = {}
    for hist_split, arity in hist_arity.items():
        n_groups = len(set(hist_split))
        arity_prior = Fraction(1, n_arities * arity_counts[arity])
        complexity_pen = Fraction(1, k_cats ** (n_groups - 1))
        lik, regimes, cp_share = _changepoint_eval(hist_split, labels_seq, k_cats, enable_changepoint)
        hist_eval[hist_split] = (arity_prior * complexity_pen * lik, regimes, cp_share)

    lower: Counter = Counter()
    upper: Counter = Counter()
    total_mass = Fraction(0)
    cp_weighted = Fraction(0)
    raw_contrasts = []
    raw_unobserved = []

    for (hist_split, qmode), (_, cues) in part_map.items():
        h_mass, regimes, cp_share = hist_eval[hist_split]
        mass = h_mass / hist_exts[hist_split]
        total_mass += mass
        cp_weighted += mass * cp_share

        p_lo: Counter = Counter()
        p_hi: Counter = Counter()
        matched_dates = ()
        if qmode[0] == 'obs':
            qg = qmode[1]
            if qg is not None:
                matched_dates = tuple(e.before.tick for g, e in zip(hist_split, relevant, strict=True)
                                      if g == qg)
            for r_weight, r_groups, r_labels in regimes:
                buckets: dict[int, Counter] = defaultdict(Counter)
                for g, y in zip(r_groups, r_labels, strict=True):
                    buckets[g][y] += 1
                if qg is not None and qg in buckets:
                    bucket = buckets[qg]
                    n_obs = bucket.total()
                    for y in labels:
                        p_lo[y] += r_weight * Fraction(bucket[y], n_obs + s_idm)
                        p_hi[y] += r_weight * Fraction(bucket[y] + s_idm, n_obs + s_idm)
                else:
                    # Novel value today -> vacuous [0, 1] credal interval.
                    for y in labels:
                        p_hi[y] += r_weight
            raw_contrasts.append((tuple(cues), matched_dates, True, mass))
        else:
            # Unobserved cue(s) today -> vacuous [0, 1] envelope (unseen cell could hold any
            # historical or novel value), plus factual epistemic swing over seen historical groups.
            compat = qmode[1]
            full_buckets: dict[int, Counter] = defaultdict(Counter)
            for g, y in zip(hist_split, labels_seq, strict=True):
                full_buckets[g][y] += 1
            swing = Fraction(0)
            if len(compat) >= 2:
                for y in labels:
                    pts = [Fraction(full_buckets[g][y], full_buckets[g].total() + s_idm)
                           for g in compat if g in full_buckets]
                    if len(pts) >= 2:
                        delta = max(pts) - min(pts)
                        if delta > swing:
                            swing = delta
            for y in labels:
                p_hi[y] = Fraction(1)
            raw_contrasts.append((tuple(cues), (), False, mass))
            raw_unobserved.append((tuple(cues), mass, swing))

        for y in labels:
            lower[y] += mass * p_lo[y]
            upper[y] += mass * p_hi[y]

    bounds = tuple(CredalBound(y, lower[y] / total_mass, upper[y] / total_mass) for y in labels)
    unresolved = 1 - sum((b.lower for b in bounds), Fraction(0))
    contrasts = tuple(CredalContrast(cues, matched, obs, m / total_mass)
                      for cues, matched, obs, m in raw_contrasts)
    unobserved = tuple(UnobservedCue(cues, m / total_mass, swing)
                       for cues, m, swing in sorted(raw_unobserved, key=lambda x: (-x[2], -x[1], x[0])))
    return CredalForecast(now.body.owner, now.tick, act, dates, direct, analogies,
                          bounds, unresolved, unobserved, cp_weighted / total_mass, contrasts)


def credal_forecast(memory: Memory, now: View, possibilities: tuple[Act | None, ...], *,
                    s_idm: int | Fraction = 1,
                    project: Callable[[Change], object] | None = None,
                    enable_changepoint: bool = True) -> tuple[CredalForecast, ...]:
    """Compute non-normative credal bounds for every supplied possibility in order."""
    if (type(memory) is not Memory or type(now) is not View or memory.owner != now.body.owner
            or memory.events and memory.events[-1].before.tick >= now.tick
            or type(possibilities) is not tuple
            or any(a is not None and type(a) is not Act for a in possibilities)):
        raise ValueError('unbound forecast query')
    if type(s_idm) is bool or not isinstance(s_idm, (int, Fraction)) or s_idm <= 0:
        raise ValueError('invalid IDM concentration')
    if type(enable_changepoint) is not bool:
        raise ValueError('invalid changepoint flag')
    s = Fraction(s_idm)
    return tuple(_estimate(memory.events, now, a, s, project, enable_changepoint)
                 for a in possibilities)
