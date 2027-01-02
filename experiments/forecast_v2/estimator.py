"""Structured, relational, non-stationary conditional outcome estimator (Frame 02 / Plane 3).

Purely epistemic: estimates joint consequence distributions from a single entity's
checked episodic Memory and local View. Never ranks actions, prunes options,
assigns utility/preferences, or issues commands (D12).
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path
import sys

_FRAME02 = str(Path(__file__).resolve().parent.parent / 'frame02')
if _FRAME02 not in sys.path:
    sys.path.insert(0, _FRAME02)

from perception import View
from personal import Act, Change, Event, Memory

COMPONENT_NAMES = ('outcome', 'd_hunger', 'd_thirst', 'd_tired', 'd_health', 'stock', 'shift', 'heard')
MAX_FULL_PRODUCT = 256  # Bound full Cartesian reconstruction; factor distributions stay exact.


@dataclass(frozen=True)
class Contrast:
    cues: tuple[tuple[str, ...], ...]  # alternative cue descriptions yielding this partition
    matches: tuple[int, ...]           # prior dates in the query's group
    share: Fraction                    # posterior support for this partition, never for the act


@dataclass(frozen=True)
class UnobservedCue:
    """Historically observed cue(s) absent from the current local View (pure fact, no order)."""
    cues: tuple[str, ...]
    share: Fraction                    # posterior weight of this cue's historical partition
    swing: Fraction                    # max per-outcome predictive spread across its observed groups


@dataclass(frozen=True)
class FactorForecast:
    components: tuple[str, ...]        # coupled Change components predicted jointly
    outcomes: tuple[tuple[tuple, Fraction], ...]
    unresolved: Fraction               # unassigned mass (Pitman-Yor novelty + changepoint + novel cue)
    contrasts: tuple[Contrast, ...]
    unobserved: tuple[UnobservedCue, ...] = ()


@dataclass(frozen=True)
class StructuredForecast:
    owner: str
    tick: int
    act: Act | None
    evidence: tuple[int, ...]
    direct: tuple[int, ...]
    analogies: tuple[int, ...]
    constants: tuple[tuple[str, object], ...]
    factors: tuple[FactorForecast, ...]
    outcomes: tuple[tuple[Change, Fraction], ...]
    unresolved: Fraction


def _extract_components(c: Change) -> dict[str, object]:
    return {
        'outcome': c.outcome,
        'd_hunger': c.delta[0],
        'd_thirst': c.delta[1],
        'd_tired': c.delta[2],
        'd_health': c.delta[3],
        'stock': c.stock,
        'shift': c.shift,
        'heard': tuple(sorted(c.heard)),
    }


def _reconstruct_change(values: dict[str, object]) -> Change:
    return Change(
        outcome=values['outcome'],
        delta=(values['d_hunger'], values['d_thirst'], values['d_tired'], values['d_health']),
        stock=values['stock'],
        shift=values['shift'],
        heard=values['heard'],
    )


def _partition(values) -> tuple[int, ...]:
    # Invariant to arbitrary relabeling of categorical values.
    codes = {}
    return tuple(codes.setdefault(v, len(codes)) for v in values)


def _online_ml_stationary(seq, split_hist, alpha: Fraction = Fraction(1, 2)) -> Fraction:
    """Zero-look-ahead open-vocabulary prequential marginal likelihood.

    Globally novel labels receive an identical novelty factor across all partitions
    (canceling in Bayes factors), eliminating the symmetric Dirichlet-Multinomial
    overfitting bias toward shattering unique outcomes into singletons.
    """
    group_counts = defaultdict(Counter)
    seen = set()
    ml = Fraction(1)
    for g, y in zip(split_hist, seq, strict=True):
        if y not in seen:
            group_counts[g][y] += 1
            seen.add(y)
            continue
        u = len(seen)
        bucket = group_counts[g]
        ml *= (bucket[y] + alpha) / (bucket.total() + u * alpha)
        bucket[y] += 1
    return ml


def discover_factors(changes: list[Change], alpha: Fraction = Fraction(1, 2)
                     ) -> tuple[dict[str, object], list[tuple[str, ...]]]:
    """Separate invariant vs varying Change components and cluster statistically coupled ones.

    Two varying components are coupled into a single joint factor iff either predicts
    the other strictly better than the pooled baseline after a 2^(G-1) partition-complexity
    penalty. Uncorrelated clocks or unique background speech stay in separate factors
    without shattering coupled action consequences, while genuinely coupled speech or
    damage automatically merges into the same joint factor.
    """
    comps = [_extract_components(c) for c in changes]
    const: dict[str, object] = {}
    varying: list[str] = []
    for name in COMPONENT_NAMES:
        vals = [row[name] for row in comps]
        if len(set(vals)) == 1:
            const[name] = vals[0]
        else:
            varying.append(name)
    if not varying:
        return const, []
    if len(varying) == 1:
        return const, [(varying[0],)]

    parent = {k: k for k in varying}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    pooled = (0,) * len(changes)
    pooled_ml = {k: _online_ml_stationary([r[k] for r in comps], pooled, alpha) for k in varying}
    part_of = {k: _partition([r[k] for r in comps]) for k in varying}

    for a, b in combinations(varying, 2):
        pa, pb = part_of[a], part_of[b]
        ga, gb = len(set(pa)), len(set(pb))
        sa, sb = [r[a] for r in comps], [r[b] for r in comps]
        bf_b_to_a = _online_ml_stationary(sa, pb, alpha) / (pooled_ml[a] * (2 ** (gb - 1)))
        bf_a_to_b = _online_ml_stationary(sb, pa, alpha) / (pooled_ml[b] * (2 ** (ga - 1)))
        if bf_b_to_a > 1 or bf_a_to_b > 1:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

    clusters: dict[str, list[str]] = defaultdict(list)
    for k in varying:
        clusters[find(k)].append(k)
    return const, [tuple(cols) for cols in clusters.values()]


def _fields(v: View, act: Act | None) -> dict[str, object]:
    """Local-only feature projection with action-target and identified-peer relational cues."""
    b = v.body
    fields: dict[str, object] = dict(zip(('hunger', 'thirst', 'tired', 'health'), b.readings, strict=True))
    # Simultaneous 'before' deliveries are order-invariant as a local multiset.
    fields.update(place=b.at, inventory=tuple(sorted(b.bag)), heard=tuple(sorted(v.heard)))
    by_pos = {}
    by_name = {}
    for (x, y), tile, key in v.cells:
        by_pos[(x, y)] = (tile, key)
        if key:
            by_name[key] = ((x, y), tile)
        offset = f'{x - b.at[0]},{y - b.at[1]}'
        fields['tile:' + offset] = tile
        fields['contact:' + offset] = key
        fields['occupied:' + offset] = key != ''
    if act is not None:
        fields['peer'] = act.peer
        fields['offset'] = (None if act.target is None else
                            (act.target[0] - b.at[0], act.target[1] - b.at[1]))
        # Target-relative cues only when the target cell is actually inside local View.
        if act.target is not None and act.target in by_pos:
            tile, key = by_pos[act.target]
            fields['target:tile'] = tile
            fields['target:contact'] = key
            fields['target:occupied'] = key != ''
        if act.peer:
            found = by_name.get(act.peer)
            fields['peer:identified'] = found is not None
            if found is not None:
                (px, py), ptile = found
                fields['peer:tile'] = ptile
                fields['peer:offset'] = (px - b.at[0], py - b.at[1])
                fields['peer:distance'] = abs(px - b.at[0]) + abs(py - b.at[1])
    return fields


def _alternatives(rows: list[dict[str, object]]):
    """Enumerate 0-, 1-, and 2-cue partitions over all historically observed keys.

    Including keys observed in rows[:-1] even when absent from rows[-1] prevents
    nighttime / occluded blindness from silently collapsing a discriminating cue
    back into the pooled baseline (C1a/C1b).
    """
    base = (0,) * len(rows)
    partitions: dict[tuple[int, ...], list[tuple[str, ...]]] = {base: [()]}
    min_order: dict[tuple[int, ...], int] = {base: 0}
    single: dict[str, tuple[int, ...]] = {}
    historical_keys = sorted(set().union(*rows[:-1]))
    for key in historical_keys:
        encoded = _partition((key in row, row.get(key)) for row in rows)
        if len(set(encoded)) > 1:
            if encoded not in partitions:
                partitions[encoded] = []
                min_order[encoded] = 1
            partitions[encoded].append((key,))
            if len(set(encoded[:-1])) > 1:
                single[key] = encoded
    for a, b in combinations(single, 2):
        split = _partition(zip(single[a], single[b], strict=True))
        if split != single[a] and split != single[b]:
            if split not in partitions:
                partitions[split] = []
                min_order[split] = 2
            partitions[split].append((a, b))
    return partitions, min_order


def _py_predict(tail, global_counts: Counter, discount: Fraction = Fraction(1, 2),
                theta: Fraction = Fraction(1)) -> dict[tuple, Fraction]:
    """Hierarchical Pitman-Yor predictive probabilities over observed labels.

    Unassigned probability mass 1 - sum(pred.values()) scales naturally with the
    empirical novelty rate k_run / r, so all-unique histories keep high unresolved mass
    instead of collapsing toward 1 / (N + 1).
    """
    r = len(tail)
    cnt = Counter(tail)
    k_run = len(cnt)
    k_glob = len(global_counts)
    pred: dict[tuple, Fraction] = {}
    for lbl, c in cnt.items():
        pred[lbl] = (c - discount) / (r + theta)
    backoff = (theta + discount * k_run) / (r + theta)
    unseen_lbls = [lbl for lbl in global_counts if lbl not in cnt]
    denom = (theta + discount * k_glob) + sum(global_counts[lbl] - discount for lbl in unseen_lbls)
    for lbl in unseen_lbls:
        pred[lbl] = backoff * (global_counts[lbl] - discount) / denom
    return pred


def _score_and_predict_factor(seq, dates, split, global_counts: Counter,
                              hazard: Fraction, alpha: Fraction = Fraction(1, 2),
                              discount: Fraction = Fraction(1, 2), theta: Fraction = Fraction(1)):
    """Exact online open-vocabulary BOCPD marginal likelihood and predictive distribution."""
    group_hist = defaultdict(list)
    run_mass = defaultdict(lambda: {0: Fraction(1)})
    seen_global = set()
    likelihood = Fraction(1)

    for g, y in zip(split[:-1], seq, strict=True):
        hist = group_hist[g]
        runs = run_mass[g]
        if y not in seen_global:
            # Globally unseen outcome: identical novelty factor across all partitions.
            # Still update run-length posterior smoothly inside group g.
            new_runs = defaultdict(Fraction)
            u_next = len(seen_global) + 1
            for r, m in runs.items():
                if r == 0 and not hist:
                    new_runs[1] += m
                else:
                    p_grow = alpha / (r + u_next * alpha)
                    new_runs[r + 1] += m * (1 - hazard) * p_grow
                    new_runs[1] += m * hazard * Fraction(1, u_next)
            norm = sum(new_runs.values())
            run_mass[g] = {r: m / norm for r, m in new_runs.items()}
            hist.append(y)
            seen_global.add(y)
            continue

        u = len(seen_global)
        step_p = Fraction(0)
        new_runs = defaultdict(Fraction)
        for r, m in runs.items():
            if r == 0:
                p_r = Fraction(1, u)
                new_runs[1] += m * p_r
                step_p += m * p_r
            else:
                c_y = hist[-r:].count(y)
                p_grow = (c_y + alpha) / (r + u * alpha)
                p_cp = Fraction(1, u)
                g_mass = m * (1 - hazard) * p_grow
                cp_mass = m * hazard * p_cp
                new_runs[r + 1] += g_mass
                new_runs[1] += cp_mass
                step_p += g_mass + cp_mass
        likelihood *= step_p
        run_mass[g] = {r: m / step_p for r, m in new_runs.items()}
        hist.append(y)

    qg = split[-1]
    hist = group_hist[qg]
    matches = tuple(t for t, g in zip(dates, split[:-1], strict=True) if g == qg)

    def _group_pred(g_id) -> Counter:
        g_hist = group_hist[g_id]
        g_runs = run_mass[g_id]
        out: Counter = Counter()
        for r, m in g_runs.items():
            tail = g_hist[-r:] if r > 0 else []
            stay = m * (1 - hazard)
            # The changepoint branch (m * hazard) contributes directly to unresolved mass.
            for lbl, p in _py_predict(tail, global_counts, discount=discount, theta=theta).items():
                out[lbl] += stay * p
        return out

    if not hist:
        # Compute purely factual predictive swing across observed historical groups
        # when the query landed in an unmatched/unobserved group.
        obs_groups = tuple(dict.fromkeys(split[:-1]))
        swing = Fraction(0)
        if len(obs_groups) >= 2:
            g_preds = [_group_pred(g) for g in obs_groups]
            for p1, p2 in combinations(g_preds, 2):
                for lbl in global_counts:
                    diff = abs(p1[lbl] - p2[lbl])
                    if diff > swing:
                        swing = diff
        return likelihood, {}, matches, swing

    return likelihood, _group_pred(qg), matches, Fraction(0)


def _estimate_factor(events: list[Event], dates: tuple[int, ...], rows: list[dict[str, object]],
                     alternatives, min_order, comps: list[dict[str, object]],
                     factor_keys: tuple[str, ...], hazard: Fraction) -> FactorForecast:
    seq = [tuple(row[k] for k in factor_keys) for row in comps]
    global_counts = Counter(seq)
    labels = sorted(global_counts)

    # Hierarchical structure prior:
    # - Deduplicate identical historical partitions (extensions)
    # - Penalize historical group fragmentation unconditionally via 2^(-(G-1))
    # - Cap total prior mass per cue-order level (0, 1, 2) at 1 to stop O(F^2) flooding
    #   without unfairly penalizing a real 1-cue split when only a few noise cues exist.
    hist_orders: dict[tuple[int, ...], int] = {}
    for split in alternatives:
        h = split[:-1]
        o = min_order[split]
        if h not in hist_orders or o < hist_orders[h]:
            hist_orders[h] = o
    level_mass: dict[int, Fraction] = defaultdict(Fraction)
    for h, o in hist_orders.items():
        level_mass[o] += Fraction(1, 2 ** (len(set(h)) - 1))
    level_norm = {o: max(Fraction(1), m) for o, m in level_mass.items()}
    extensions = Counter(split[:-1] for split in alternatives)

    total = Fraction(0)
    estimates: Counter = Counter()
    detail = []
    missing_raw = []
    now_keys = rows[-1].keys()
    for split, cues in alternatives.items():
        h = split[:-1]
        o = hist_orders[h]
        g_count = len(set(h))
        prior = Fraction(1, (2 ** (g_count - 1)) * extensions[h]) / level_norm[o]
        ml, pred, matches, swing = _score_and_predict_factor(seq, dates, split, global_counts, hazard=hazard)
        mass = prior * ml
        total += mass
        detail.append((tuple(cues), matches, mass))
        if not matches:
            absent = tuple(c[0] for c in cues if len(c) == 1 and c[0] not in now_keys)
            if absent:
                missing_raw.append((absent, mass, swing))
        for lbl, p in pred.items():
            estimates[lbl] += mass * p

    distribution = tuple((lbl, estimates[lbl] / total) for lbl in labels)
    unresolved = 1 - sum((p for _, p in distribution), Fraction(0))
    contrasts = tuple(Contrast(cues, matched, mass / total) for cues, matched, mass in detail)
    unobserved = tuple(UnobservedCue(absent, mass / total, swing) for absent, mass, swing in missing_raw)
    return FactorForecast(factor_keys, distribution, unresolved, contrasts, unobserved)


def query_components(item: StructuredForecast, components: tuple[str, ...]
                     ) -> tuple[tuple[tuple, Fraction], Fraction]:
    """Query the exact joint distribution over any requested subset of Change components.

    Reads only the relevant constant/coupled factors, so unpredictable exogenous
    factors (e.g. unique bystander utterances) never contaminate action consequences.
    """
    if (type(item) is not StructuredForecast or type(components) is not tuple
            or not components or any(c not in COMPONENT_NAMES for c in components)
            or len(set(components)) != len(components)):
        raise ValueError('invalid component query')
    if not item.evidence:
        return (), Fraction(1)
    const_map = dict(item.constants)
    needed_factors = [f for f in item.factors if any(c in f.components for c in components)]
    if not needed_factors:
        # All requested components are constant across relevant history, but if there is a
        # single invariant factor carrying unresolved mass (e.g. novel argument), inherit it!
        val = tuple(const_map[c] for c in components)
        if len(item.factors) == 1 and set(item.factors[0].components) <= set(COMPONENT_NAMES):
            # Invariant-history sentinel factor carries novel-cue unresolved mass.
            f0 = item.factors[0]
            known_mass = sum((p for _, p in f0.outcomes), Fraction(0))
            return ((val, known_mass),), f0.unresolved
        return ((val, Fraction(1)),), Fraction(0)

    # Marginalize each needed factor onto its intersection with `components`, then take product.
    marginalized = []
    for f in needed_factors:
        idxs = [i for i, name in enumerate(f.components) if name in components]
        sub_names = tuple(f.components[i] for i in idxs)
        agg: Counter = Counter()
        for vals, p in f.outcomes:
            agg[tuple(vals[i] for i in idxs)] += p
        marginalized.append((sub_names, tuple(agg.items())))

    combined: Counter = Counter()
    for combo in product(*(entries for _, entries in marginalized)):
        p = Fraction(1)
        row = dict(const_map)
        for (sub_names, _), (vals, prob) in zip(marginalized, combo, strict=True):
            p *= prob
            for name, v in zip(sub_names, vals, strict=True):
                row[name] = v
        if p:
            combined[tuple(row[c] for c in components)] += p
    dist = tuple(sorted(combined.items()))
    unresolved = 1 - sum((p for _, p in dist), Fraction(0))
    return dist, unresolved


def _reconstruct_full(const: dict[str, object], factors: tuple[FactorForecast, ...]
                      ) -> tuple[tuple[tuple[Change, Fraction], ...], Fraction]:
    total_combos = 1
    for f in factors:
        total_combos *= max(len(f.outcomes), 1)
    if total_combos > MAX_FULL_PRODUCT:
        return (), Fraction(1)
    combined: Counter = Counter()
    for combo in product(*(f.outcomes for f in factors)):
        p = Fraction(1)
        row = dict(const)
        for f, (vals, prob) in zip(factors, combo, strict=True):
            p *= prob
            for name, v in zip(f.components, vals, strict=True):
                row[name] = v
        if p:
            combined[_reconstruct_change(row)] += p
    dist = tuple(sorted(combined.items()))
    unresolved = 1 - sum((p for _, p in dist), Fraction(0))
    return dist, unresolved


def _estimate(events: tuple[Event, ...], now: View, act: Act | None,
              hazard: Fraction) -> StructuredForecast:
    relevant = [e for e in events if (e.actual.verb if e.actual else None) == (act.verb if act else None)]
    dates = tuple(e.before.tick for e in relevant)
    direct = tuple(e.before.tick for e in relevant if e.actual == act)
    analogies = tuple(e.before.tick for e in relevant if e.actual != act)
    if not relevant:
        return StructuredForecast(now.body.owner, now.tick, act, dates, direct, analogies, (), (), (), Fraction(1))

    rows = [_fields(e.before, e.actual) for e in relevant] + [_fields(now, act)]
    alternatives, min_order = _alternatives(rows)
    changes = [e.change for e in relevant]
    comps = [_extract_components(c) for c in changes]
    const, factor_groups = discover_factors(changes)

    if not factor_groups:
        # All relevant past outcomes were identical: keep a single factor on 'outcome'
        # so novel-cue / novel-argument partitions and Pitman-Yor uncertainty remain active.
        f0 = _estimate_factor(relevant, dates, rows, alternatives, min_order, comps, ('outcome',), hazard)
        factors = (f0,)
        c_only = _reconstruct_change(const)
        known_mass = sum((p for _, p in f0.outcomes), Fraction(0))
        outcomes = ((c_only, known_mass),) if known_mass else ()
        unresolved = f0.unresolved
        return StructuredForecast(now.body.owner, now.tick, act, dates, direct, analogies,
                                  tuple(sorted(const.items())), factors, outcomes, unresolved)

    factors = tuple(
        _estimate_factor(relevant, dates, rows, alternatives, min_order, comps, fk, hazard)
        for fk in factor_groups
    )
    outcomes, unresolved = _reconstruct_full(const, factors)
    return StructuredForecast(now.body.owner, now.tick, act, dates, direct, analogies,
                              tuple(sorted(const.items())), factors, outcomes, unresolved)


def forecast(memory: Memory, now: View, possibilities: tuple[Act | None, ...],
             *, hazard: Fraction = Fraction(1, 16)) -> tuple[StructuredForecast, ...]:
    """Estimate structured joint consequences for every supplied option without ranking."""
    if (type(memory) is not Memory or type(now) is not View or memory.owner != now.body.owner
            or memory.events and memory.events[-1].before.tick >= now.tick
            or type(possibilities) is not tuple
            or any(a is not None and type(a) is not Act for a in possibilities)
            or type(hazard) is not Fraction or not (0 <= hazard < 1)):
        raise ValueError('unbound forecast query')
    return tuple(_estimate(memory.events, now, a, hazard) for a in possibilities)
