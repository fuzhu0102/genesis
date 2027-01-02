"""Domain-agnostic endogenous salience, conjunctive episodic recall, habit readiness, and forgetting.

Implements a non-normative multi-pathway cognitive substrate for C4 / M:
1. Marginal single-cue salience (`SalienceStore`): intentionally a LOSSY single-cue marginal layer
   that learns per-cue, per-channel interoceptive relief/shock and epistemic surprise traces
   (never collapsed into a developer reward scalar; Anderson et al. 2011; Berridge 2007;
   Gottlieb & Oudeyer 2018), with non-destructive inhibitory extinction (Bouton 2004), bounded
   latent inhibition (Lubow & Moore 1959), and deterministic dyadic fixed-point quantization
   (`QUANTUM_DENOMINATOR = 2**32`) via exact integer round-half-even (D06). Because it tracks
   single-cue marginals without pre-building O(2^k) combinatorial tables, it cannot by itself
   separate XOR / higher-order conjunctive cue interactions.
2. On-demand read-only conjunctive co-occurrence recall (`query_conjunctive_cooccurrence`):
   scans only still-retained episodes in `EpisodicArchive` in worst-case O(E^2 * |C|) time
   (at most E distinct observed intersection keys, never enumerating O(2^k) cue subsets) against
   currently perceived cues to recover exact multi-cue co-occurrences and observed factual outcomes
   without pre-allocating exponential tables and without inferring preference from neutral labels.
   When episodes are declaratively forgotten, conjunctive recall returns empty (never fabricated),
   while single-cue marginal traces may still persist (Squire 2004).
3. Comparative non-social habit readiness (`HabitStore` & `prepare_habit` -> `HabitReadinessReport`):
   strictly restricted to non-social physical steps (D11/D12; rejects all `SOCIAL_VERBS`, peer,
   resource, and qty transfer fields). Returns ALL context-matched non-social habit candidates
   with strength, repetitions, overrides, and deterministic `habit_ref` provenance for downstream
   comparison — NEVER selecting a winning command, NEVER masking lower-strength or non-habitual
   legal acts, and enforcing `is_permit == False`, `is_explicit_intention == False`,
   `purpose_matter_id is None`.
4. Prospective commitments (`ProspectiveStore`): explicit unresolved personal reminders retrieved
   by perceived cues or logical tick (Einstein & McDaniel 2005), resolved ONLY by personal
   completion belief or explicit personal withdrawal (never fixed-date silent deletion).

Zero author-prescribed behavior controller, zero domain nouns, zero scalar reward formula,
zero permit minting, zero option pruning, zero closed-loop runner, zero retired Frame 01 imports.
"""
from collections import Counter
from dataclasses import dataclass, replace
from fractions import Fraction
import hashlib
import json

try:
    from .handoff import (
        Act,
        HandoffError,
        SOCIAL_VERBS,
        canonical_json,
        label,
        labels,
        natural,
    )
except ImportError:
    from handoff import (
        Act,
        HandoffError,
        SOCIAL_VERBS,
        canonical_json,
        label,
        labels,
        natural,
    )

QUANTUM_DENOMINATOR = 1 << 32  # 4_294_967_296 deterministic dyadic fixed-point rational grid

LEARNED_PROVENANCES = frozenset({
    'interoceptive_relief_cue',
    'interoceptive_shock_cue',
    'epistemic_surprise_cue',
})
ALL_PROVENANCES = LEARNED_PROVENANCES | frozenset({'prospective_commitment'})
CHANNEL_VALENCES = frozenset({'relief', 'shock'})
COMMITMENT_STATUSES = frozenset({'open', 'completed_belief', 'withdrawn'})
COMMITMENT_HISTORY_EVENTS = frozenset({'opened', 'completed_belief', 'withdrawn', 'reopened'})
TRIGGER_REASONS = frozenset({'cue_match', 'tick_due'})
CUE_RECALL_STATUSES = frozenset({
    'recalled',
    'unrecalled_nondeclarative_trace',
    'archive_not_queried',
})
COMMITMENT_RECALL_STATUSES = frozenset({
    'recalled',
    'unrecalled_no_retained_episodes',
    'archive_not_queried',
})
CONJUNCTIVE_RECALL_STATUSES = frozenset({
    'recalled',
    'insufficient_cues',
    'no_retained_conjunction',
    'unrecalled_after_forgetting',
    'archive_not_queried',
})
RECALL_STATUSES = CUE_RECALL_STATUSES | COMMITMENT_RECALL_STATUSES

_ACT_KEYS = frozenset({'verb', 'target', 'peer', 'resource', 'qty'})
_SALIENCE_STORE_KEYS = frozenset({
    'owner', 'acquisition_rate', 'extinction_rate', 'capture_threshold',
    'cue_exposures', 'traces',
})
_SALIENCE_TRACE_KEYS = frozenset({
    'cue', 'provenance', 'channel', 'excitatory', 'inhibitory',
    'paired_count', 'neutral_count',
})
_HABIT_STORE_KEYS = frozenset({
    'owner', 'practice_rate', 'override_decay', 'preparation_threshold',
    'min_repetitions', 'social_verbs', 'entries',
})
_HABIT_ENTRY_KEYS = frozenset({
    'context_key', 'act', 'repetitions', 'overrides', 'strength',
})
_PROSPECTIVE_STORE_KEYS = frozenset({'owner', 'commitments'})
_COMMITMENT_KEYS = frozenset({
    'matter_id', 'summary', 'created_tick', 'trigger_cues', 'trigger_after_tick',
    'status', 'resolution_tick', 'resolution_basis_ref', 'reopen_count', 'status_history',
})
_ARCHIVE_KEYS = frozenset({'owner', 'forgotten_count', 'episodes'})
_EPISODE_KEYS = frozenset({
    'episode_id', 'owner', 'tick', 'context_key', 'cues', 'act',
    'channel_shifts', 'epistemic_surprise', 'outcome_tags', 'matter_id', 'note',
})
_CHANNEL_SHIFT_KEYS = frozenset({'channel', 'valence', 'magnitude'})


def quantize_unit(frac: Fraction) -> Fraction:
    """Deterministic exact-integer round-half-even quantization onto [0, 1] with denom <= 2**32.

    Prevents exponential Fraction denominator growth across unbounded updates while preserving
    exact platform-independent D06 determinism with zero floating-point arithmetic.
    """
    if type(frac) is not Fraction:
        raise HandoffError('expected Fraction for quantization')
    if frac <= 0:
        return Fraction(0)
    if frac >= 1:
        return Fraction(1)
    scaled_num = frac.numerator * QUANTUM_DENOMINATOR
    denom = frac.denominator
    quotient, remainder = divmod(scaled_num, denom)
    twice_rem = remainder * 2
    if twice_rem > denom or (twice_rem == denom and (quotient & 1)):
        quotient += 1
    if quotient >= QUANTUM_DENOMINATOR:
        return Fraction(1)
    return Fraction(quotient, QUANTUM_DENOMINATOR)


def _exact_fraction(value, *, allow_zero: bool = False, max_one: bool = False) -> Fraction:
    if type(value) is int:
        frac = Fraction(value)
    elif type(value) is Fraction:
        frac = value
    else:
        raise HandoffError('expected exact Fraction or int')
    if allow_zero:
        if frac < 0:
            raise HandoffError('exact fraction must be nonnegative')
    else:
        if frac <= 0:
            raise HandoffError('exact fraction must be strictly positive')
    if max_one and frac > 1:
        raise HandoffError('exact fraction must not exceed 1')
    return frac


def _bounded_signal(magnitude: Fraction) -> Fraction:
    """Dimensionless strictly-increasing map (0, +inf) -> (0, 1) preventing raw-unit bias."""
    return magnitude / (magnitude + 1)


def _unique_labels(items) -> tuple[str, ...]:
    if not labels(items) or len(set(items)) != len(items):
        raise HandoffError('expected tuple of unique non-empty labels')
    return items


def _check_non_social_act(act: Act, extra_social_verbs: frozenset[str] = frozenset()) -> None:
    if type(act) is not Act:
        raise HandoffError('expected Act')
    forbidden = SOCIAL_VERBS | extra_social_verbs
    if act.verb in forbidden or act.peer != '' or act.resource != '' or act.qty != 0:
        raise HandoffError(f'motor habit cannot cover social or transfer act: {act.verb!r}')


def _validate_legal_acts(legal_acts) -> None:
    if (type(legal_acts) is not frozenset
            or any(a is not None and type(a) is not Act for a in legal_acts)):
        raise HandoffError('invalid legal_acts')
    if legal_acts and None not in legal_acts:
        raise HandoffError('non-empty legal_acts must include None (anti-truncation)')


def _validate_recall_fields(
    declarative_recall: str,
    episode_ids: tuple[str, ...],
    ticks: tuple[int, ...] | None,
    allowed_statuses: frozenset[str],
) -> None:
    if declarative_recall not in allowed_statuses or not labels(episode_ids):
        raise HandoffError('invalid declarative recall metadata')
    if len(set(episode_ids)) != len(episode_ids):
        raise HandoffError('duplicate recalled_episode_ids')
    if declarative_recall == 'recalled':
        if not episode_ids:
            raise HandoffError('recalled status requires non-empty recalled_episode_ids')
    else:
        if episode_ids:
            raise HandoffError(f'{declarative_recall} status cannot carry recalled_episode_ids')
    if ticks is not None:
        if (type(ticks) is not tuple or any(not natural(t) for t in ticks)
                or len(ticks) != len(episode_ids)):
            raise HandoffError('invalid recalled_ticks')
        if any(a >= b for a, b in zip(ticks, ticks[1:])):
            raise HandoffError('recalled_ticks must be strictly ascending')


def _act_sort_key(act: Act) -> tuple[str, tuple[int, int] | tuple[()], str, str, int]:
    return (act.verb, act.target if act.target is not None else (), act.peer, act.resource, act.qty)


def _reject_json_constant(token: str):
    raise HandoffError(f'non-standard JSON constant rejected: {token!r}')


def _no_duplicate_object_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    out: dict[str, object] = {}
    for k, v in pairs:
        if k in out:
            raise HandoffError(f'duplicate JSON key: {k!r}')
        out[k] = v
    return out


def _strict_json_loads(raw: str) -> dict:
    if type(raw) is not str:
        raise HandoffError('expected JSON string')
    try:
        data = json.loads(
            raw,
            parse_constant=_reject_json_constant,
            object_pairs_hook=_no_duplicate_object_pairs,
        )
    except HandoffError:
        raise
    except Exception as exc:
        raise HandoffError(f'invalid JSON payload: {exc}') from exc
    if type(data) is not dict:
        raise HandoffError('expected top-level JSON object')
    return data


def _require_keys(obj, expected: frozenset[str], kind: str) -> dict:
    if type(obj) is not dict or set(obj.keys()) != expected:
        raise HandoffError(f'invalid {kind} schema')
    return obj


def _encode_fraction(frac: Fraction) -> list[int]:
    return [frac.numerator, frac.denominator]


def _decode_fraction(raw) -> Fraction:
    if (type(raw) is not list or len(raw) != 2
            or type(raw[0]) is not int or type(raw[1]) is not int or raw[1] <= 0):
        raise HandoffError('invalid encoded fraction')
    return Fraction(raw[0], raw[1])


def _encode_act(act: Act | None) -> dict | None:
    if act is None:
        return None
    return {
        'verb': act.verb,
        'target': list(act.target) if act.target is not None else None,
        'peer': act.peer,
        'resource': act.resource,
        'qty': act.qty,
    }


def _decode_act(raw) -> Act | None:
    if raw is None:
        return None
    obj = _require_keys(raw, _ACT_KEYS, 'act')
    raw_target = obj['target']
    if raw_target is not None and type(raw_target) is not list:
        raise HandoffError('invalid encoded act target')
    target = tuple(raw_target) if raw_target is not None else None
    return Act(
        verb=obj['verb'],
        target=target,
        peer=obj['peer'],
        resource=obj['resource'],
        qty=obj['qty'],
    )


def habit_basis_ref(owner: str, context_key: str, act: Act) -> str:
    """Deterministic auditable provenance ID for one non-social `(owner, context_key, act)` habit."""
    if not label(owner) or not label(context_key):
        raise HandoffError('invalid habit_basis_ref inputs')
    _check_non_social_act(act)
    payload = canonical_json({
        'owner': owner,
        'context_key': context_key,
        'act': _encode_act(act),
    })
    digest = hashlib.sha256(payload.encode('utf-8')).hexdigest()[:16]
    return f'habit:{digest}'


@dataclass(frozen=True)
class ChannelShift:
    """Single-channel embodied relief or shock observation (never collapsed across channels)."""
    channel: str
    valence: str
    magnitude: Fraction

    def __post_init__(self):
        if not label(self.channel) or self.valence not in CHANNEL_VALENCES:
            raise HandoffError('invalid channel shift')
        object.__setattr__(self, 'magnitude', _exact_fraction(self.magnitude, allow_zero=False))


@dataclass(frozen=True)
class PerceivedCue:
    """Currently perceived sensory or contextual feature token at an optional opaque locus."""
    cue: str
    locus: str = ''

    def __post_init__(self):
        if (not label(self.cue) or type(self.locus) is not str
                or (self.locus != '' and not label(self.locus))):
            raise HandoffError('invalid perceived cue')


@dataclass(frozen=True)
class SalienceTrace:
    """Lossy single-cue marginal trace. Intentionally stores NO ticks or episode details."""
    cue: str
    provenance: str
    channel: str
    excitatory: Fraction
    inhibitory: Fraction
    paired_count: int
    neutral_count: int

    def __post_init__(self):
        if (not label(self.cue) or self.provenance not in LEARNED_PROVENANCES
                or not label(self.channel)
                or type(self.excitatory) is not Fraction or not (0 <= self.excitatory <= 1)
                or self.excitatory.denominator > QUANTUM_DENOMINATOR
                or type(self.inhibitory) is not Fraction or not (0 <= self.inhibitory <= 1)
                or self.inhibitory.denominator > QUANTUM_DENOMINATOR
                or not natural(self.paired_count) or not natural(self.neutral_count)
                or self.paired_count + self.neutral_count == 0):
            raise HandoffError('invalid salience trace')

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.cue, self.provenance, self.channel)

    @property
    def effective_salience(self) -> Fraction:
        return self.excitatory * (1 - self.inhibitory)


@dataclass(frozen=True)
class SalienceStore:
    """Per-entity lossy single-cue marginal salience store across independent channels.

    Explicit boundary: tracks single-cue marginals only (avoiding O(2^k) persistent combination
    tables). Higher-order / XOR cue interactions are resolved on demand from still-retained
    episodes via `query_conjunctive_cooccurrence`.
    """
    owner: str
    traces: tuple[SalienceTrace, ...] = ()
    cue_exposures: tuple[tuple[str, int], ...] = ()
    acquisition_rate: Fraction = Fraction(1, 3)
    extinction_rate: Fraction = Fraction(1, 4)
    capture_threshold: Fraction = Fraction(1, 4)

    def __post_init__(self):
        if (not label(self.owner) or type(self.traces) is not tuple
                or any(type(t) is not SalienceTrace for t in self.traces)
                or type(self.cue_exposures) is not tuple):
            raise HandoffError('invalid salience store')
        object.__setattr__(self, 'acquisition_rate',
                           _exact_fraction(self.acquisition_rate, max_one=True))
        object.__setattr__(self, 'extinction_rate',
                           _exact_fraction(self.extinction_rate, max_one=True))
        object.__setattr__(self, 'capture_threshold',
                           _exact_fraction(self.capture_threshold, max_one=True))
        keys = [t.key for t in self.traces]
        if len(set(keys)) != len(keys) or keys != sorted(keys):
            raise HandoffError('salience traces must be unique and canonically ordered')
        exp_keys = []
        for row in self.cue_exposures:
            if (type(row) is not tuple or len(row) != 2
                    or not label(row[0]) or not natural(row[1]) or row[1] == 0):
                raise HandoffError('invalid cue exposure count')
            exp_keys.append(row[0])
        if len(set(exp_keys)) != len(exp_keys) or exp_keys != sorted(exp_keys):
            raise HandoffError('cue exposures must be unique and canonically ordered')
        exp_map = dict(self.cue_exposures)
        for t in self.traces:
            if exp_map.get(t.cue, 0) < t.paired_count + t.neutral_count:
                raise HandoffError(f'salience trace exceeds recorded cue exposures for {t.cue}')

    def trace_map(self) -> dict[tuple[str, str, str], SalienceTrace]:
        return {t.key: t for t in self.traces}

    def exposure_map(self) -> dict[str, int]:
        return dict(self.cue_exposures)

    def traces_for_cue(self, cue: str) -> tuple[SalienceTrace, ...]:
        if not label(cue):
            raise HandoffError('invalid cue')
        return tuple(t for t in self.traces if t.cue == cue)

    def observe_experience(
        self,
        cues: tuple[str, ...],
        *,
        channel_shifts: tuple[ChannelShift, ...] = (),
        epistemic_surprise: Fraction = Fraction(0),
    ) -> 'SalienceStore':
        """Update single-cue marginal traces strictly from this entity's embodied experience.

        - Perceived cues paired with a channel shift reinforce that channel's excitatory trace
          and release prior inhibition on that trace.
        - Previously exposed cues (`prior_n = cue_exposures[cue]`, counting all prior encounters
          of that cue) initialize a newly formed trace with latent inhibition
          `base_inh = prior_n / (prior_n + 2)` attenuated by `(1 - acquisition_rate)` on the
          initial pairing (Lubow & Moore 1959).
        - Perceived cues paired with positive epistemic_surprise reinforce their epistemic trace.
        - Any existing trace for a perceived cue that is NOT reinforced in this experience
          undergoes non-destructive inhibitory extinction (Bouton 2004).
        - Stored excitatory/inhibitory coordinates are quantized via `quantize_unit` to keep
          rational denominators O(1) across arbitrarily long histories.
        - Unperceived cues remain unchanged (persistence across unexposed time).
        """
        if not labels(cues) or type(channel_shifts) is not tuple:
            raise HandoffError('invalid experience inputs')
        if any(type(s) is not ChannelShift for s in channel_shifts):
            raise HandoffError('expected ChannelShift tuple')
        seen_channels: set[str] = set()
        for shift in channel_shifts:
            if shift.channel in seen_channels:
                raise HandoffError(f'duplicate channel shift in one experience: {shift.channel}')
            seen_channels.add(shift.channel)
        surprise = _exact_fraction(epistemic_surprise, allow_zero=True, max_one=True)
        unique_cues = tuple(sorted(set(cues)))
        if not unique_cues:
            return self

        table = self.trace_map()
        exposures = self.exposure_map()
        reinforced: set[tuple[str, str, str]] = set()
        alpha = self.acquisition_rate
        ext = self.extinction_rate

        for cue in unique_cues:
            prior_n = exposures.get(cue, 0)
            base_inh = Fraction(prior_n, prior_n + 2) if prior_n > 0 else Fraction(0)
            for shift in channel_shifts:
                prov = ('interoceptive_relief_cue' if shift.valence == 'relief'
                        else 'interoceptive_shock_cue')
                key = (cue, prov, shift.channel)
                sig = _bounded_signal(shift.magnitude)
                prev = table.get(key)
                if prev is None:
                    exc = quantize_unit(alpha * sig)
                    inh = quantize_unit(base_inh * (1 - alpha))
                    paired, neutral = 1, prior_n
                else:
                    exc = quantize_unit(prev.excitatory + alpha * (sig - prev.excitatory))
                    inh = quantize_unit(prev.inhibitory * (1 - alpha))
                    paired, neutral = prev.paired_count + 1, prev.neutral_count
                table[key] = SalienceTrace(cue, prov, shift.channel, exc, inh, paired, neutral)
                reinforced.add(key)

            if surprise > 0:
                key = (cue, 'epistemic_surprise_cue', 'epistemic')
                prev = table.get(key)
                if prev is None:
                    exc = quantize_unit(alpha * surprise)
                    inh = quantize_unit(base_inh * (1 - alpha))
                    paired, neutral = 1, prior_n
                else:
                    exc = quantize_unit(prev.excitatory + alpha * (surprise - prev.excitatory))
                    inh = quantize_unit(prev.inhibitory * (1 - alpha))
                    paired, neutral = prev.paired_count + 1, prev.neutral_count
                table[key] = SalienceTrace(cue, 'epistemic_surprise_cue', 'epistemic',
                                           exc, inh, paired, neutral)
                reinforced.add(key)

        perceived_set = set(unique_cues)
        for key, prev in list(table.items()):
            if prev.cue in perceived_set and key not in reinforced:
                next_inh = quantize_unit(prev.inhibitory + ext * (1 - prev.inhibitory))
                table[key] = replace(
                    prev,
                    inhibitory=next_inh,
                    neutral_count=prev.neutral_count + 1,
                )

        for cue in unique_cues:
            exposures[cue] = exposures.get(cue, 0) + 1

        ordered_traces = tuple(table[k] for k in sorted(table))
        ordered_exposures = tuple((k, exposures[k]) for k in sorted(exposures))
        return replace(self, traces=ordered_traces, cue_exposures=ordered_exposures)


@dataclass(frozen=True)
class HabitEntry:
    """Non-declarative context-action motor strength. Holds NO dates and NO purpose."""
    context_key: str
    act: Act
    repetitions: int
    overrides: int
    strength: Fraction

    def __post_init__(self):
        if (not label(self.context_key) or type(self.act) is not Act
                or not natural(self.repetitions) or not natural(self.overrides)
                or self.repetitions == 0
                or type(self.strength) is not Fraction or not (0 <= self.strength <= 1)
                or self.strength.denominator > QUANTUM_DENOMINATOR):
            raise HandoffError('invalid habit entry')
        _check_non_social_act(self.act)

    @property
    def sort_key(self) -> tuple[str, tuple[str, tuple[int, int] | tuple[()], str, str, int]]:
        return (self.context_key, _act_sort_key(self.act))


@dataclass(frozen=True)
class HabitStore:
    """Per-entity procedural motor habit store strictly limited to non-social physical steps."""
    owner: str
    entries: tuple[HabitEntry, ...] = ()
    practice_rate: Fraction = Fraction(1, 3)
    override_decay: Fraction = Fraction(1, 3)
    preparation_threshold: Fraction = Fraction(1, 2)
    min_repetitions: int = 2
    social_verbs: frozenset[str] = frozenset()

    def __post_init__(self):
        if (not label(self.owner) or type(self.entries) is not tuple
                or any(type(e) is not HabitEntry for e in self.entries)
                or type(self.min_repetitions) is not int or self.min_repetitions < 1
                or type(self.social_verbs) is not frozenset
                or any(not label(v) for v in self.social_verbs)):
            raise HandoffError('invalid habit store')
        object.__setattr__(self, 'practice_rate',
                           _exact_fraction(self.practice_rate, max_one=True))
        object.__setattr__(self, 'override_decay',
                           _exact_fraction(self.override_decay, max_one=True))
        object.__setattr__(self, 'preparation_threshold',
                           _exact_fraction(self.preparation_threshold, max_one=True))
        keys = []
        for entry in self.entries:
            _check_non_social_act(entry.act, self.social_verbs)
            keys.append(entry.sort_key)
        if len(set(keys)) != len(keys) or keys != sorted(keys):
            raise HandoffError('habit entries must be unique and canonically ordered')

    def entry_map(self) -> dict[tuple[str, Act], HabitEntry]:
        return {(e.context_key, e.act): e for e in self.entries}

    def record_execution(self, context_key: str, act: Act) -> 'HabitStore':
        """Record a repeated non-social physical step in context_key."""
        if not label(context_key):
            raise HandoffError('invalid context_key')
        _check_non_social_act(act, self.social_verbs)
        table = self.entry_map()
        prev = table.get((context_key, act))
        if prev is None:
            next_strength = quantize_unit(self.practice_rate)
            next_entry = HabitEntry(context_key, act, 1, 0, next_strength)
        else:
            next_strength = quantize_unit(prev.strength + self.practice_rate * (1 - prev.strength))
            next_entry = HabitEntry(
                context_key, act, prev.repetitions + 1, prev.overrides, next_strength
            )
        table[(context_key, act)] = next_entry
        ordered = tuple(sorted(table.values(), key=lambda e: e.sort_key))
        return replace(self, entries=ordered)

    def record_override(self, context_key: str, act: Act) -> 'HabitStore':
        """Weaken an existing non-social motor habit after explicit personal correction."""
        if not label(context_key):
            raise HandoffError('invalid context_key')
        _check_non_social_act(act, self.social_verbs)
        table = self.entry_map()
        prev = table.get((context_key, act))
        if prev is None:
            return self
        next_strength = quantize_unit(prev.strength * (1 - self.override_decay))
        table[(context_key, act)] = HabitEntry(
            context_key, act, prev.repetitions, prev.overrides + 1, next_strength
        )
        ordered = tuple(sorted(table.values(), key=lambda e: e.sort_key))
        return replace(self, entries=ordered)


@dataclass(frozen=True)
class ProspectiveCommitment:
    """Explicit personal unresolved commitment retrieved by cues or logical tick.

    Never auto-expires by fixed date; resolved ONLY by personal completion belief or
    explicit personal withdrawal. `trigger_cues` are canonically sorted.
    """
    matter_id: str
    summary: str
    created_tick: int
    trigger_cues: tuple[str, ...] = ()
    trigger_after_tick: int | None = None
    status: str = 'open'
    resolution_tick: int | None = None
    resolution_basis_ref: str = ''
    reopen_count: int = 0
    status_history: tuple[tuple[int, str, str], ...] = ()

    def __post_init__(self):
        if (not label(self.matter_id) or not label(self.summary)
                or not natural(self.created_tick)
                or self.status not in COMMITMENT_STATUSES
                or not natural(self.reopen_count)
                or type(self.resolution_basis_ref) is not str
                or type(self.status_history) is not tuple):
            raise HandoffError('invalid prospective commitment')
        _unique_labels(self.trigger_cues)
        object.__setattr__(self, 'trigger_cues', tuple(sorted(self.trigger_cues)))
        if self.trigger_after_tick is not None:
            if not natural(self.trigger_after_tick) or self.trigger_after_tick < self.created_tick:
                raise HandoffError('invalid trigger_after_tick')
        if not self.trigger_cues and self.trigger_after_tick is None:
            raise HandoffError('prospective commitment requires at least one cue or tick trigger')
        if self.status == 'open':
            if self.resolution_tick is not None or self.resolution_basis_ref != '':
                raise HandoffError('open commitment cannot carry resolution metadata')
        else:
            if (self.resolution_tick is None or not natural(self.resolution_tick)
                    or self.resolution_tick < self.created_tick
                    or not label(self.resolution_basis_ref)):
                raise HandoffError('closed commitment requires resolution_tick and basis_ref')
        last_hist_tick = self.created_tick
        for item in self.status_history:
            if (type(item) is not tuple or len(item) != 3
                    or not natural(item[0]) or item[0] < last_hist_tick
                    or item[1] not in COMMITMENT_HISTORY_EVENTS or not label(item[2])):
                raise HandoffError('invalid commitment status_history')
            last_hist_tick = item[0]
        if self.status_history:
            last = self.status_history[-1]
            if self.status == 'open':
                if last[1] not in ('opened', 'reopened'):
                    raise HandoffError('open commitment status_history ends with closed event')
            else:
                if last != (self.resolution_tick, self.status, self.resolution_basis_ref):
                    raise HandoffError('closed commitment status_history disagrees with resolution')


@dataclass(frozen=True)
class ProspectiveStore:
    """Per-entity explicit prospective memory store."""
    owner: str
    commitments: tuple[ProspectiveCommitment, ...] = ()

    def __post_init__(self):
        if (not label(self.owner) or type(self.commitments) is not tuple
                or any(type(c) is not ProspectiveCommitment for c in self.commitments)):
            raise HandoffError('invalid prospective store')
        ids = [c.matter_id for c in self.commitments]
        if len(set(ids)) != len(ids) or ids != sorted(ids):
            raise HandoffError('commitments must have unique canonically ordered matter_ids')

    def commitment_map(self) -> dict[str, ProspectiveCommitment]:
        return {c.matter_id: c for c in self.commitments}

    def add_commitment(self, commitment: ProspectiveCommitment) -> 'ProspectiveStore':
        if type(commitment) is not ProspectiveCommitment:
            raise HandoffError('expected ProspectiveCommitment')
        table = self.commitment_map()
        if commitment.matter_id in table:
            raise HandoffError(f'duplicate commitment matter_id: {commitment.matter_id}')
        if commitment.status_history:
            initial_history = commitment.status_history
        elif commitment.status == 'open':
            initial_history = ((commitment.created_tick, 'opened', 'personal_commitment'),)
        else:
            initial_history = (
                (commitment.created_tick, 'opened', 'personal_commitment'),
                (commitment.resolution_tick, commitment.status, commitment.resolution_basis_ref),
            )
        table[commitment.matter_id] = replace(commitment, status_history=initial_history)
        return replace(self, commitments=tuple(table[k] for k in sorted(table)))

    def record_completion_belief(self, matter_id: str, tick: int,
                                 basis_ref: str) -> 'ProspectiveStore':
        """Resolve an open commitment via personal completion belief (e.g. arrived report)."""
        return self._close_commitment(matter_id, tick, basis_ref, 'completed_belief')

    def withdraw_commitment(self, matter_id: str, tick: int,
                            basis_ref: str) -> 'ProspectiveStore':
        """Resolve an open commitment via explicit personal withdrawal."""
        return self._close_commitment(matter_id, tick, basis_ref, 'withdrawn')

    def _close_commitment(self, matter_id: str, tick: int, basis_ref: str,
                          next_status: str) -> 'ProspectiveStore':
        if not label(matter_id) or not natural(tick) or not label(basis_ref):
            raise HandoffError('invalid commitment resolution inputs')
        table = self.commitment_map()
        prev = table.get(matter_id)
        if prev is None or prev.status != 'open':
            raise HandoffError(f'no open commitment for matter_id: {matter_id}')
        base_history = (
            prev.status_history
            if prev.status_history
            else ((prev.created_tick, 'opened', 'personal_commitment'),)
        )
        min_tick = max(prev.created_tick, base_history[-1][0])
        if tick < min_tick:
            raise HandoffError('resolution tick precedes prior commitment transition')
        table[matter_id] = replace(
            prev,
            status=next_status,
            resolution_tick=tick,
            resolution_basis_ref=basis_ref,
            status_history=(*base_history, (tick, next_status, basis_ref)),
        )
        return replace(self, commitments=tuple(table[k] for k in sorted(table)))

    def reopen_commitment(
        self,
        matter_id: str,
        tick: int,
        basis_ref: str,
        *,
        trigger_cues: tuple[str, ...] | None = None,
        trigger_after_tick: int | None = None,
        keep_existing_tick_trigger: bool = True,
    ) -> 'ProspectiveStore':
        """Explicitly reopen a previously resolved commitment on new personal basis."""
        if not label(matter_id) or not natural(tick) or not label(basis_ref):
            raise HandoffError('invalid commitment reopen inputs')
        table = self.commitment_map()
        prev = table.get(matter_id)
        if prev is None or prev.status == 'open':
            raise HandoffError(f'no closed commitment to reopen for matter_id: {matter_id}')
        base_history = (
            prev.status_history
            if prev.status_history
            else (
                (prev.created_tick, 'opened', 'personal_commitment'),
                (prev.resolution_tick, prev.status, prev.resolution_basis_ref),
            )
        )
        min_tick = max(
            prev.created_tick,
            prev.resolution_tick if prev.resolution_tick is not None else 0,
            base_history[-1][0],
        )
        if tick < min_tick:
            raise HandoffError('reopen tick precedes prior commitment transition')
        next_cues = prev.trigger_cues if trigger_cues is None else trigger_cues
        next_tick = (prev.trigger_after_tick
                     if keep_existing_tick_trigger and trigger_after_tick is None
                     else trigger_after_tick)
        table[matter_id] = replace(
            prev,
            trigger_cues=next_cues,
            trigger_after_tick=next_tick,
            status='open',
            resolution_tick=None,
            resolution_basis_ref='',
            reopen_count=prev.reopen_count + 1,
            status_history=(*base_history, (tick, 'reopened', basis_ref)),
        )
        return replace(self, commitments=tuple(table[k] for k in sorted(table)))


@dataclass(frozen=True)
class Episode:
    """Declarative episodic record with explicit tick, cues, factual outcomes, and optional note.

    `outcome_tags` holds uninterpreted personal reading tags (never mapped to good/bad preference).
    """
    episode_id: str
    owner: str
    tick: int
    context_key: str
    cues: tuple[str, ...]
    act: Act | None = None
    channel_shifts: tuple[ChannelShift, ...] = ()
    epistemic_surprise: Fraction = Fraction(0)
    outcome_tags: tuple[str, ...] = ()
    matter_id: str = ''
    note: str = ''

    def __post_init__(self):
        if (not label(self.episode_id) or not label(self.owner) or not natural(self.tick)
                or not label(self.context_key)
                or (self.act is not None and type(self.act) is not Act)
                or type(self.channel_shifts) is not tuple
                or any(type(s) is not ChannelShift for s in self.channel_shifts)
                or type(self.matter_id) is not str
                or (self.matter_id != '' and not label(self.matter_id))
                or type(self.note) is not str):
            raise HandoffError('invalid episode')
        _unique_labels(self.cues)
        _unique_labels(self.outcome_tags)
        object.__setattr__(self, 'outcome_tags', tuple(sorted(self.outcome_tags)))
        seen_channels: set[str] = set()
        for shift in self.channel_shifts:
            if shift.channel in seen_channels:
                raise HandoffError(f'duplicate channel shift in episode: {shift.channel}')
            seen_channels.add(shift.channel)
        object.__setattr__(self, 'epistemic_surprise',
                           _exact_fraction(self.epistemic_surprise, allow_zero=True, max_one=True))

    def factual_outcome_labels(self) -> tuple[str, ...]:
        """Value-neutral factual outcome labels observed in this episode (no preference inference)."""
        items: list[str] = [f'tag:{t}' for t in self.outcome_tags]
        for s in sorted(self.channel_shifts, key=lambda x: (x.channel, x.valence)):
            items.append(f'channel:{s.channel}:{s.valence}')
        if self.epistemic_surprise > 0:
            items.append('epistemic:surprise')
        if not items:
            items.append('neutral')
        return tuple(sorted(set(items)))


@dataclass(frozen=True)
class EpisodicArchive:
    """Declarative episodic memory store, orthogonal to non-declarative salience/habits."""
    owner: str
    episodes: tuple[Episode, ...] = ()
    forgotten_count: int = 0

    def __post_init__(self):
        if (not label(self.owner) or type(self.episodes) is not tuple
                or not natural(self.forgotten_count)):
            raise HandoffError('invalid episodic archive')
        last_tick = -1
        seen_ids: set[str] = set()
        for ep in self.episodes:
            if (type(ep) is not Episode or ep.owner != self.owner
                    or ep.tick <= last_tick or ep.episode_id in seen_ids):
                raise HandoffError('foreign, duplicate, or unordered episode')
            last_tick = ep.tick
            seen_ids.add(ep.episode_id)

    def record_episode(self, episode: Episode) -> 'EpisodicArchive':
        if type(episode) is not Episode or episode.owner != self.owner:
            raise HandoffError('unbound episode')
        return EpisodicArchive(self.owner, (*self.episodes, episode), self.forgotten_count)

    def recall_by_cue(self, cue: str) -> tuple[Episode, ...]:
        if not label(cue):
            raise HandoffError('invalid cue')
        return tuple(ep for ep in self.episodes if cue in ep.cues)

    def recall_supporting_salience(self, cue: str, provenance: str,
                                   channel: str) -> tuple[Episode, ...]:
        """Recall only retained episodes that actually paired `cue` with `(provenance, channel)`.

        Prevents false attribution to later neutral encounters when earlier paired episodes
        have been declaratively forgotten.
        """
        if not label(cue) or provenance not in LEARNED_PROVENANCES or not label(channel):
            raise HandoffError('invalid salience recall query')
        matched: list[Episode] = []
        for ep in self.episodes:
            if cue not in ep.cues:
                continue
            if provenance == 'epistemic_surprise_cue':
                if ep.epistemic_surprise > 0:
                    matched.append(ep)
            else:
                want_valence = 'relief' if provenance == 'interoceptive_relief_cue' else 'shock'
                if any(s.channel == channel and s.valence == want_valence
                       for s in ep.channel_shifts):
                    matched.append(ep)
        return tuple(matched)

    def recall_by_context_act(self, context_key: str, act: Act) -> tuple[Episode, ...]:
        if not label(context_key) or type(act) is not Act:
            raise HandoffError('invalid context_act recall query')
        return tuple(ep for ep in self.episodes
                     if ep.context_key == context_key and ep.act == act)

    def recall_by_matter(self, matter_id: str) -> tuple[Episode, ...]:
        if not label(matter_id):
            raise HandoffError('invalid matter_id')
        return tuple(ep for ep in self.episodes if ep.matter_id == matter_id)


def forget_episodes(
    archive: EpisodicArchive,
    *,
    before_tick: int | None = None,
    episode_ids: frozenset[str] = frozenset(),
) -> EpisodicArchive:
    """Declaratively forget matching episodes without altering non-declarative stores.

    Removed ticks, cues, outcome_tags, and notes are genuinely absent from the returned archive
    so downstream surfacing and conjunctive recall can never fabricate forgotten dates or joint
    associations (Squire 2004).
    """
    if type(archive) is not EpisodicArchive:
        raise HandoffError('expected EpisodicArchive')
    if before_tick is not None and not natural(before_tick):
        raise HandoffError('invalid before_tick')
    if type(episode_ids) is not frozenset or any(not label(eid) for eid in episode_ids):
        raise HandoffError('invalid episode_ids')
    if before_tick is None and not episode_ids:
        raise HandoffError('forget_episodes requires before_tick or episode_ids')

    kept = []
    removed = 0
    for ep in archive.episodes:
        drop = ((before_tick is not None and ep.tick < before_tick)
                or ep.episode_id in episode_ids)
        if drop:
            removed += 1
        else:
            kept.append(ep)
    return EpisodicArchive(archive.owner, tuple(kept), archive.forgotten_count + removed)


@dataclass(frozen=True)
class ConjunctiveRecall:
    """On-demand read-only multi-cue co-occurrence recall from still-retained episodes.

    Preserves exact matched cue sets, value-neutral observed outcome counts, and episode
    provenance without pre-allocating O(2^k) persistent combination tables and without
    inferring preference or good/bad valence from outcome labels.
    """
    matched_cues: tuple[str, ...]
    observed_outcomes: tuple[tuple[str, int], ...]
    recalled_episode_ids: tuple[str, ...]
    recalled_ticks: tuple[int, ...]
    declarative_recall: str = 'recalled'

    def __post_init__(self):
        _unique_labels(self.matched_cues)
        if len(self.matched_cues) < 2 or self.matched_cues != tuple(sorted(self.matched_cues)):
            raise HandoffError('conjunctive matched_cues must contain >= 2 sorted unique labels')
        if type(self.observed_outcomes) is not tuple or not self.observed_outcomes:
            raise HandoffError('observed_outcomes must be non-empty tuple')
        out_keys = []
        for row in self.observed_outcomes:
            if (type(row) is not tuple or len(row) != 2
                    or not label(row[0]) or not natural(row[1]) or row[1] == 0):
                raise HandoffError('invalid observed_outcomes entry')
            out_keys.append(row[0])
        if len(set(out_keys)) != len(out_keys) or out_keys != sorted(out_keys):
            raise HandoffError('observed_outcomes must be unique and canonically ordered')
        _validate_recall_fields(
            self.declarative_recall,
            self.recalled_episode_ids,
            self.recalled_ticks,
            frozenset({'recalled'}),
        )


def query_conjunctive_cooccurrence(
    perceived_cues: tuple[PerceivedCue, ...],
    episodic_archive: EpisodicArchive,
    tick: int,
    *,
    min_cue_arity: int = 2,
) -> tuple[ConjunctiveRecall, ...]:
    """On-demand read-only scan of retained episodes for multi-cue co-occurrences.

    Scans retained episodes directly (at most O(E) distinct observed intersections — never
    enumerating 2^k subsets of `perceived_cues`). For each observed intersection S with
    |S| >= min_cue_arity, collects ALL retained episodes containing every cue in S, reporting
    factual observed outcome counts and exact episode IDs/ticks. Rejects future episodes.
    """
    if (type(perceived_cues) is not tuple
            or any(type(p) is not PerceivedCue for p in perceived_cues)
            or type(episodic_archive) is not EpisodicArchive
            or not natural(tick)
            or type(min_cue_arity) is not int or min_cue_arity < 2):
        raise HandoffError('invalid conjunctive co-occurrence query inputs')
    if episodic_archive.episodes and episodic_archive.episodes[-1].tick > tick:
        raise HandoffError('episodic archive contains future episode beyond query tick')

    seen_pairs: set[tuple[str, str]] = set()
    for p in perceived_cues:
        pair = (p.cue, p.locus)
        if pair in seen_pairs:
            raise HandoffError(f'duplicate perceived cue at same locus: {pair}')
        seen_pairs.add(pair)

    current_cues = {p.cue for p in perceived_cues}
    if len(current_cues) < min_cue_arity or not episodic_archive.episodes:
        return ()

    # Discover only cue intersections that actually occurred in retained episodes (<= E keys).
    observed_sets: set[tuple[str, ...]] = set()
    ep_cue_sets: list[tuple[Episode, frozenset[str]]] = []
    for ep in episodic_archive.episodes:
        ep_set = frozenset(ep.cues)
        ep_cue_sets.append((ep, ep_set))
        shared = current_cues & ep_set
        if len(shared) >= min_cue_arity:
            observed_sets.add(tuple(sorted(shared)))

    if not observed_sets:
        return ()

    recalls: list[ConjunctiveRecall] = []
    for matched in sorted(observed_sets, key=lambda s: (-len(s), s)):
        req = frozenset(matched)
        matching_eps = [ep for ep, ep_set in ep_cue_sets if req <= ep_set]
        outcome_counts: Counter[str] = Counter()
        for ep in matching_eps:
            for lbl in ep.factual_outcome_labels():
                outcome_counts[lbl] += 1
        recalls.append(ConjunctiveRecall(
            matched_cues=matched,
            observed_outcomes=tuple(sorted(outcome_counts.items())),
            recalled_episode_ids=tuple(ep.episode_id for ep in matching_eps),
            recalled_ticks=tuple(ep.tick for ep in matching_eps),
        ))
    return tuple(recalls)


@dataclass(frozen=True)
class ChannelSignal:
    """Single provenance-tagged attentional salience signal for one perceived cue."""
    provenance: str
    channel: str
    strength: Fraction
    excitatory: Fraction
    inhibitory: Fraction
    encounters: int
    channel_currently_active: bool = False

    def __post_init__(self):
        if (self.provenance not in LEARNED_PROVENANCES or not label(self.channel)
                or type(self.strength) is not Fraction or not (0 <= self.strength <= 1)
                or type(self.excitatory) is not Fraction or not (0 <= self.excitatory <= 1)
                or self.excitatory.denominator > QUANTUM_DENOMINATOR
                or type(self.inhibitory) is not Fraction or not (0 <= self.inhibitory <= 1)
                or self.inhibitory.denominator > QUANTUM_DENOMINATOR
                or self.strength != self.excitatory * (1 - self.inhibitory)
                or not natural(self.encounters) or self.encounters == 0
                or type(self.channel_currently_active) is not bool):
            raise HandoffError('invalid channel signal')


@dataclass(frozen=True)
class CueCapture:
    """Non-normative single-cue marginal attentional capture notice for one perceived cue."""
    cue: str
    locus: str
    signals: tuple[ChannelSignal, ...]
    peak_strength: Fraction
    recalled_episode_ids: tuple[str, ...]
    recalled_ticks: tuple[int, ...]
    declarative_recall: str

    def __post_init__(self):
        if (not label(self.cue) or type(self.locus) is not str
                or (self.locus != '' and not label(self.locus))
                or type(self.signals) is not tuple or not self.signals
                or any(type(s) is not ChannelSignal for s in self.signals)
                or type(self.peak_strength) is not Fraction
                or self.peak_strength != max(s.strength for s in self.signals)):
            raise HandoffError('invalid cue capture')
        _validate_recall_fields(
            self.declarative_recall,
            self.recalled_episode_ids,
            self.recalled_ticks,
            CUE_RECALL_STATUSES,
        )


@dataclass(frozen=True)
class CommitmentTrigger:
    """Prospective memory retrieval surfaced to explicit awareness (never a command)."""
    matter_id: str
    summary: str
    provenance: str
    trigger_reasons: tuple[str, ...]
    matched_cues: tuple[str, ...]
    matched_loci: tuple[str, ...]
    created_tick: int
    recalled_episode_ids: tuple[str, ...]
    recalled_ticks: tuple[int, ...]
    declarative_recall: str

    def __post_init__(self):
        if (not label(self.matter_id) or not label(self.summary)
                or self.provenance != 'prospective_commitment'
                or not labels(self.trigger_reasons) or not self.trigger_reasons
                or len(set(self.trigger_reasons)) != len(self.trigger_reasons)
                or any(r not in TRIGGER_REASONS for r in self.trigger_reasons)
                or not labels(self.matched_cues)
                or self.matched_cues != tuple(sorted(set(self.matched_cues)))
                or type(self.matched_loci) is not tuple
                or any(not label(loc) for loc in self.matched_loci)
                or self.matched_loci != tuple(sorted(set(self.matched_loci)))
                or not natural(self.created_tick)):
            raise HandoffError('invalid commitment trigger')
        _validate_recall_fields(
            self.declarative_recall,
            self.recalled_episode_ids,
            self.recalled_ticks,
            COMMITMENT_RECALL_STATUSES,
        )


@dataclass(frozen=True)
class AttentionReport:
    """Non-normative attentional, conjunctive episodic, and prospective surfacing report.

    Outputs single-cue marginal captures (`captured_cues` / `.captures`) side-by-side with
    on-demand multi-cue `conjunctive_recalls` from `EpisodicArchive`. Preserves `legal_acts`
    verbatim without pruning, canonically orders `all_perceived_cues`, and NEVER mints a permit.
    """
    owner: str
    tick: int
    captured_cues: tuple[CueCapture, ...]
    triggered_commitments: tuple[CommitmentTrigger, ...]
    all_perceived_cues: tuple[PerceivedCue, ...]
    legal_acts: frozenset[Act | None]
    conjunctive_recalls: tuple[ConjunctiveRecall, ...] = ()
    conjunctive_recall_status: str = 'archive_not_queried'
    is_permit: bool = False

    @property
    def captures(self) -> tuple[CueCapture, ...]:
        """Alias for single-cue marginal captures surfaced alongside `conjunctive_recalls`."""
        return self.captured_cues

    def __post_init__(self):
        if (not label(self.owner) or not natural(self.tick)
                or type(self.captured_cues) is not tuple
                or any(type(c) is not CueCapture for c in self.captured_cues)
                or type(self.triggered_commitments) is not tuple
                or any(type(t) is not CommitmentTrigger for t in self.triggered_commitments)
                or type(self.all_perceived_cues) is not tuple
                or any(type(p) is not PerceivedCue for p in self.all_perceived_cues)
                or type(self.conjunctive_recalls) is not tuple
                or any(type(r) is not ConjunctiveRecall for r in self.conjunctive_recalls)
                or self.conjunctive_recall_status not in CONJUNCTIVE_RECALL_STATUSES
                or self.is_permit is not False):
            raise HandoffError('invalid attention report')
        _validate_legal_acts(self.legal_acts)
        pairs = [(p.cue, p.locus) for p in self.all_perceived_cues]
        if len(set(pairs)) != len(pairs) or pairs != sorted(pairs):
            raise HandoffError('all_perceived_cues must be unique and canonically ordered')
        if self.conjunctive_recall_status == 'recalled':
            if not self.conjunctive_recalls:
                raise HandoffError('recalled conjunctive status requires non-empty conjunctive_recalls')
        else:
            if self.conjunctive_recalls:
                raise HandoffError('non-recalled conjunctive status cannot carry conjunctive_recalls')
        conj_keys = [(-len(r.matched_cues), r.matched_cues) for r in self.conjunctive_recalls]
        if len(set(conj_keys)) != len(conj_keys) or conj_keys != sorted(conj_keys):
            raise HandoffError('conjunctive_recalls must be unique and canonically ordered')


@dataclass(frozen=True)
class HabitCandidate:
    """One read-only non-social habit cue for comparative inspection (NEVER a permit).

    Carries deterministic `habit_ref` provenance, strength, practice/override counts, and
    hard non-authority invariants (`is_permit=False`, `is_explicit_intention=False`,
    `purpose_matter_id=None`).
    """
    habit_ref: str
    owner: str
    context_key: str
    act: Act
    strength: Fraction
    repetitions: int
    overrides: int
    meets_readiness_cue: bool
    suppressed_this_tick: bool
    legal_this_tick: bool
    origin: str = 'habit_prepared'
    is_permit: bool = False
    is_explicit_intention: bool = False
    purpose_matter_id: None = None
    recalled_episode_ids: tuple[str, ...] = ()
    declarative_recall: str = 'archive_not_queried'

    def __post_init__(self):
        if (not label(self.habit_ref) or not label(self.owner) or not label(self.context_key)
                or type(self.act) is not Act
                or type(self.strength) is not Fraction or not (0 <= self.strength <= 1)
                or self.strength.denominator > QUANTUM_DENOMINATOR
                or not natural(self.repetitions) or self.repetitions == 0
                or not natural(self.overrides)
                or type(self.meets_readiness_cue) is not bool
                or type(self.suppressed_this_tick) is not bool
                or type(self.legal_this_tick) is not bool
                or self.origin != 'habit_prepared'
                or self.is_permit is not False
                or self.is_explicit_intention is not False
                or self.purpose_matter_id is not None):
            raise HandoffError('invalid habit candidate')
        _check_non_social_act(self.act)
        if self.habit_ref != habit_basis_ref(self.owner, self.context_key, self.act):
            raise HandoffError('habit_ref disagrees with (owner, context_key, act)')
        _validate_recall_fields(
            self.declarative_recall,
            self.recalled_episode_ids,
            None,
            CUE_RECALL_STATUSES,
        )


@dataclass(frozen=True)
class HabitReadinessReport:
    """Comparative read-only habit readiness cues for one context (NEVER an execution permit).

    Lists ALL context-matched non-social habits (`candidates`) regardless of threshold so
    thresholding never silently hides weaker habits, while preserving `legal_acts` verbatim so
    non-habitual legal actions are never masked. `ready_candidates` marks the subset that are
    legal, unsuppressed this tick, and above the advisory readiness cue parameters.
    """
    owner: str
    context_key: str
    candidates: tuple[HabitCandidate, ...]
    ready_candidates: tuple[HabitCandidate, ...]
    has_top_strength_tie: bool
    legal_acts: frozenset[Act | None]
    is_permit: bool = False

    def __post_init__(self):
        if (not label(self.owner) or not label(self.context_key)
                or type(self.candidates) is not tuple
                or any(type(c) is not HabitCandidate for c in self.candidates)
                or type(self.ready_candidates) is not tuple
                or any(type(c) is not HabitCandidate for c in self.ready_candidates)
                or type(self.has_top_strength_tie) is not bool
                or self.is_permit is not False):
            raise HandoffError('invalid habit readiness report')
        _validate_legal_acts(self.legal_acts)
        seen_acts: set[Act] = set()
        sort_keys = []
        for c in self.candidates:
            if c.owner != self.owner or c.context_key != self.context_key:
                raise HandoffError('unbound habit candidate in readiness report')
            if c.act in seen_acts:
                raise HandoffError('duplicate act in habit readiness candidates')
            if c.legal_this_tick != (c.act in self.legal_acts):
                raise HandoffError('habit candidate legal_this_tick disagrees with legal_acts')
            seen_acts.add(c.act)
            sort_keys.append((-c.strength, _act_sort_key(c.act)))
        if sort_keys != sorted(sort_keys):
            raise HandoffError('habit candidates must be canonically ordered by (-strength, act)')
        expected_ready = tuple(
            c for c in self.candidates
            if c.legal_this_tick and not c.suppressed_this_tick and c.meets_readiness_cue
        )
        if self.ready_candidates != expected_ready:
            raise HandoffError('ready_candidates disagrees with candidate readiness flags')
        expected_tie = (
            len(self.ready_candidates) >= 2
            and self.ready_candidates[0].strength == self.ready_candidates[1].strength
        )
        if self.has_top_strength_tie != expected_tie:
            raise HandoffError('has_top_strength_tie disagrees with ready_candidates')


def surface_attention(
    owner: str,
    tick: int,
    perceived_cues: tuple[PerceivedCue, ...],
    legal_acts: frozenset[Act | None],
    salience_store: SalienceStore,
    prospective_store: ProspectiveStore,
    *,
    episodic_archive: EpisodicArchive | None = None,
    active_channels: frozenset[str] = frozenset(),
    min_conjunctive_arity: int = 2,
) -> AttentionReport:
    """Non-normatively surface single-cue marginal captures, on-demand conjunctive recalls,
    and triggered prospective commitments.

    Never prunes `legal_acts`, never mints permits, never leaks future commitments/episodes,
    and never fabricates forgotten dates or forgotten joint associations.
    """
    if (not label(owner) or not natural(tick)
            or type(perceived_cues) is not tuple
            or any(type(p) is not PerceivedCue for p in perceived_cues)
            or type(salience_store) is not SalienceStore
            or type(prospective_store) is not ProspectiveStore
            or (episodic_archive is not None and type(episodic_archive) is not EpisodicArchive)
            or type(active_channels) is not frozenset
            or any(not label(ch) for ch in active_channels)
            or type(min_conjunctive_arity) is not int or min_conjunctive_arity < 2):
        raise HandoffError('invalid surface_attention inputs')
    _validate_legal_acts(legal_acts)
    if (salience_store.owner != owner or prospective_store.owner != owner
            or (episodic_archive is not None and episodic_archive.owner != owner)):
        raise HandoffError('cross-owner state mixing forbidden')
    if (episodic_archive is not None and episodic_archive.episodes
            and episodic_archive.episodes[-1].tick > tick):
        raise HandoffError('episodic archive contains future episode beyond query tick')
    for comm in prospective_store.commitments:
        if comm.created_tick > tick:
            raise HandoffError(f'prospective commitment created in future: {comm.matter_id}')
        if comm.resolution_tick is not None and comm.resolution_tick > tick:
            raise HandoffError(f'prospective commitment resolved in future: {comm.matter_id}')
        if comm.status_history and comm.status_history[-1][0] > tick:
            raise HandoffError(f'prospective commitment has future transition: {comm.matter_id}')

    seen_pairs: set[tuple[str, str]] = set()
    for p in perceived_cues:
        pair = (p.cue, p.locus)
        if pair in seen_pairs:
            raise HandoffError(f'duplicate perceived cue at same locus: {pair}')
        seen_pairs.add(pair)
    canonical_perceived = tuple(sorted(perceived_cues, key=lambda p: (p.cue, p.locus)))

    captures: list[CueCapture] = []
    threshold = salience_store.capture_threshold
    for p in canonical_perceived:
        matching_traces = salience_store.traces_for_cue(p.cue)
        active_signals: list[ChannelSignal] = []
        for t in matching_traces:
            eff = t.effective_salience
            if eff >= threshold:
                active_signals.append(ChannelSignal(
                    provenance=t.provenance,
                    channel=t.channel,
                    strength=eff,
                    excitatory=t.excitatory,
                    inhibitory=t.inhibitory,
                    encounters=t.paired_count + t.neutral_count,
                    channel_currently_active=(t.channel in active_channels),
                ))
        if not active_signals:
            continue
        ordered_signals = tuple(sorted(
            active_signals,
            key=lambda s: (-s.strength, s.provenance, s.channel),
        ))
        if episodic_archive is None:
            rec_ids: tuple[str, ...] = ()
            rec_ticks: tuple[int, ...] = ()
            rec_status = 'archive_not_queried'
        else:
            seen_eps: dict[int, Episode] = {}
            for sig in ordered_signals:
                for ep in episodic_archive.recall_supporting_salience(
                        p.cue, sig.provenance, sig.channel):
                    seen_eps[ep.tick] = ep
            ordered_eps = tuple(seen_eps[t] for t in sorted(seen_eps))
            rec_ids = tuple(ep.episode_id for ep in ordered_eps)
            rec_ticks = tuple(ep.tick for ep in ordered_eps)
            rec_status = 'recalled' if ordered_eps else 'unrecalled_nondeclarative_trace'
        captures.append(CueCapture(
            cue=p.cue,
            locus=p.locus,
            signals=ordered_signals,
            peak_strength=ordered_signals[0].strength,
            recalled_episode_ids=rec_ids,
            recalled_ticks=rec_ticks,
            declarative_recall=rec_status,
        ))
    ordered_captures = tuple(sorted(
        captures,
        key=lambda c: (-c.peak_strength, c.cue, c.locus),
    ))

    if episodic_archive is None:
        conj_recalls: tuple[ConjunctiveRecall, ...] = ()
        conj_status = 'archive_not_queried'
    elif len({p.cue for p in canonical_perceived}) < min_conjunctive_arity:
        conj_recalls = ()
        conj_status = 'insufficient_cues'
    else:
        conj_recalls = query_conjunctive_cooccurrence(
            canonical_perceived, episodic_archive, tick, min_cue_arity=min_conjunctive_arity
        )
        if conj_recalls:
            conj_status = 'recalled'
        elif episodic_archive.forgotten_count > 0:
            conj_status = 'unrecalled_after_forgetting'
        else:
            conj_status = 'no_retained_conjunction'

    cue_to_loci: dict[str, list[str]] = {}
    for p in canonical_perceived:
        cue_to_loci.setdefault(p.cue, []).append(p.locus)

    triggers: list[CommitmentTrigger] = []
    for comm in prospective_store.commitments:
        if comm.status != 'open':
            continue
        matched_cues = tuple(c for c in comm.trigger_cues if c in cue_to_loci)
        reasons: list[str] = []
        if matched_cues:
            reasons.append('cue_match')
        if comm.trigger_after_tick is not None and tick >= comm.trigger_after_tick:
            reasons.append('tick_due')
        if not reasons:
            continue
        matched_loci = tuple(sorted({
            loc for c in matched_cues for loc in cue_to_loci[c] if loc != ''
        }))
        if episodic_archive is None:
            rec_ids = ()
            rec_ticks = ()
            rec_status = 'archive_not_queried'
        else:
            eps = episodic_archive.recall_by_matter(comm.matter_id)
            rec_ids = tuple(ep.episode_id for ep in eps)
            rec_ticks = tuple(ep.tick for ep in eps)
            rec_status = 'recalled' if eps else 'unrecalled_no_retained_episodes'
        triggers.append(CommitmentTrigger(
            matter_id=comm.matter_id,
            summary=comm.summary,
            provenance='prospective_commitment',
            trigger_reasons=tuple(reasons),
            matched_cues=matched_cues,
            matched_loci=matched_loci,
            created_tick=comm.created_tick,
            recalled_episode_ids=rec_ids,
            recalled_ticks=rec_ticks,
            declarative_recall=rec_status,
        ))
    ordered_triggers = tuple(sorted(triggers, key=lambda t: (t.created_tick, t.matter_id)))

    return AttentionReport(
        owner=owner,
        tick=tick,
        captured_cues=ordered_captures,
        triggered_commitments=ordered_triggers,
        all_perceived_cues=canonical_perceived,
        legal_acts=legal_acts,
        conjunctive_recalls=conj_recalls,
        conjunctive_recall_status=conj_status,
        is_permit=False,
    )


def prepare_habit(
    store: HabitStore,
    context_key: str,
    legal_acts: frozenset[Act | None],
    *,
    tick: int | None = None,
    suppressed_acts: frozenset[Act] = frozenset(),
    explicit_override_all: bool = False,
    episodic_archive: EpisodicArchive | None = None,
) -> HabitReadinessReport:
    """Return a read-only comparative `HabitReadinessReport` for all context-matched habits.

    Does NOT pick a single winning instruction, does NOT grant an execution permit
    (`is_permit == False`), and does NOT hide lower-strength habits or non-habitual legal acts.
    When `tick` is provided alongside `episodic_archive`, rejects future episodes (`ep.tick > tick`).
    """
    if (type(store) is not HabitStore or not label(context_key)
            or (tick is not None and not natural(tick))
            or type(suppressed_acts) is not frozenset
            or any(type(a) is not Act for a in suppressed_acts)
            or type(explicit_override_all) is not bool
            or (episodic_archive is not None and type(episodic_archive) is not EpisodicArchive)):
        raise HandoffError('invalid prepare_habit inputs')
    _validate_legal_acts(legal_acts)
    if episodic_archive is not None and episodic_archive.owner != store.owner:
        raise HandoffError('cross-owner episodic archive forbidden')
    if (tick is not None and episodic_archive is not None
            and episodic_archive.episodes and episodic_archive.episodes[-1].tick > tick):
        raise HandoffError('episodic archive contains future episode beyond query tick')

    forbidden = SOCIAL_VERBS | store.social_verbs
    matched: list[HabitEntry] = []
    for entry in store.entries:
        if entry.context_key != context_key:
            continue
        if (entry.act.verb in forbidden or entry.act.peer != ''
                or entry.act.resource != '' or entry.act.qty != 0):
            continue
        matched.append(entry)
    matched.sort(key=lambda e: (-e.strength, _act_sort_key(e.act)))

    candidates: list[HabitCandidate] = []
    for entry in matched:
        is_legal = entry.act in legal_acts
        is_suppressed = explicit_override_all or (entry.act in suppressed_acts)
        meets_cue = (
            entry.repetitions >= store.min_repetitions
            and entry.strength >= store.preparation_threshold
        )
        if episodic_archive is None:
            rec_ids: tuple[str, ...] = ()
            rec_status = 'archive_not_queried'
        else:
            eps = episodic_archive.recall_by_context_act(context_key, entry.act)
            rec_ids = tuple(ep.episode_id for ep in eps)
            rec_status = 'recalled' if eps else 'unrecalled_nondeclarative_trace'
        candidates.append(HabitCandidate(
            habit_ref=habit_basis_ref(store.owner, context_key, entry.act),
            owner=store.owner,
            context_key=context_key,
            act=entry.act,
            strength=entry.strength,
            repetitions=entry.repetitions,
            overrides=entry.overrides,
            meets_readiness_cue=meets_cue,
            suppressed_this_tick=is_suppressed,
            legal_this_tick=is_legal,
            recalled_episode_ids=rec_ids,
            declarative_recall=rec_status,
        ))

    ordered_candidates = tuple(candidates)
    ready = tuple(
        c for c in ordered_candidates
        if c.legal_this_tick and not c.suppressed_this_tick and c.meets_readiness_cue
    )
    has_tie = len(ready) >= 2 and ready[0].strength == ready[1].strength

    return HabitReadinessReport(
        owner=store.owner,
        context_key=context_key,
        candidates=ordered_candidates,
        ready_candidates=ready,
        has_top_strength_tie=has_tie,
        legal_acts=legal_acts,
        is_permit=False,
    )


def encode_salience_store(store: SalienceStore) -> str:
    if type(store) is not SalienceStore:
        raise HandoffError('expected SalienceStore')
    return canonical_json({
        'owner': store.owner,
        'acquisition_rate': _encode_fraction(store.acquisition_rate),
        'extinction_rate': _encode_fraction(store.extinction_rate),
        'capture_threshold': _encode_fraction(store.capture_threshold),
        'cue_exposures': [[cue, count] for cue, count in store.cue_exposures],
        'traces': [
            {
                'cue': t.cue,
                'provenance': t.provenance,
                'channel': t.channel,
                'excitatory': _encode_fraction(t.excitatory),
                'inhibitory': _encode_fraction(t.inhibitory),
                'paired_count': t.paired_count,
                'neutral_count': t.neutral_count,
            }
            for t in store.traces
        ],
    })


def decode_salience_store(raw: str) -> SalienceStore:
    data = _require_keys(_strict_json_loads(raw), _SALIENCE_STORE_KEYS, 'salience store')
    if type(data['traces']) is not list or type(data['cue_exposures']) is not list:
        raise HandoffError('invalid encoded salience store')
    traces = []
    for t in data['traces']:
        obj = _require_keys(t, _SALIENCE_TRACE_KEYS, 'salience trace')
        traces.append(SalienceTrace(
            cue=obj['cue'],
            provenance=obj['provenance'],
            channel=obj['channel'],
            excitatory=_decode_fraction(obj['excitatory']),
            inhibitory=_decode_fraction(obj['inhibitory']),
            paired_count=obj['paired_count'],
            neutral_count=obj['neutral_count'],
        ))
    cue_exposures = []
    for row in data['cue_exposures']:
        if type(row) is not list or len(row) != 2:
            raise HandoffError('invalid encoded cue exposure')
        cue_exposures.append((row[0], row[1]))
    return SalienceStore(
        owner=data['owner'],
        traces=tuple(traces),
        cue_exposures=tuple(cue_exposures),
        acquisition_rate=_decode_fraction(data['acquisition_rate']),
        extinction_rate=_decode_fraction(data['extinction_rate']),
        capture_threshold=_decode_fraction(data['capture_threshold']),
    )


def encode_habit_store(store: HabitStore) -> str:
    if type(store) is not HabitStore:
        raise HandoffError('expected HabitStore')
    return canonical_json({
        'owner': store.owner,
        'practice_rate': _encode_fraction(store.practice_rate),
        'override_decay': _encode_fraction(store.override_decay),
        'preparation_threshold': _encode_fraction(store.preparation_threshold),
        'min_repetitions': store.min_repetitions,
        'social_verbs': sorted(store.social_verbs),
        'entries': [
            {
                'context_key': e.context_key,
                'act': _encode_act(e.act),
                'repetitions': e.repetitions,
                'overrides': e.overrides,
                'strength': _encode_fraction(e.strength),
            }
            for e in store.entries
        ],
    })


def decode_habit_store(raw: str) -> HabitStore:
    data = _require_keys(_strict_json_loads(raw), _HABIT_STORE_KEYS, 'habit store')
    if type(data['social_verbs']) is not list or type(data['entries']) is not list:
        raise HandoffError('invalid encoded habit store')
    if any(not label(v) for v in data['social_verbs']):
        raise HandoffError('invalid encoded social_verbs')
    if len(set(data['social_verbs'])) != len(data['social_verbs']):
        raise HandoffError('duplicate encoded social_verbs')
    entries = []
    for e in data['entries']:
        obj = _require_keys(e, _HABIT_ENTRY_KEYS, 'habit entry')
        entries.append(HabitEntry(
            context_key=obj['context_key'],
            act=_decode_act(obj['act']),
            repetitions=obj['repetitions'],
            overrides=obj['overrides'],
            strength=_decode_fraction(obj['strength']),
        ))
    return HabitStore(
        owner=data['owner'],
        entries=tuple(entries),
        practice_rate=_decode_fraction(data['practice_rate']),
        override_decay=_decode_fraction(data['override_decay']),
        preparation_threshold=_decode_fraction(data['preparation_threshold']),
        min_repetitions=data['min_repetitions'],
        social_verbs=frozenset(data['social_verbs']),
    )


def encode_prospective_store(store: ProspectiveStore) -> str:
    if type(store) is not ProspectiveStore:
        raise HandoffError('expected ProspectiveStore')
    return canonical_json({
        'owner': store.owner,
        'commitments': [
            {
                'matter_id': c.matter_id,
                'summary': c.summary,
                'created_tick': c.created_tick,
                'trigger_cues': list(c.trigger_cues),
                'trigger_after_tick': c.trigger_after_tick,
                'status': c.status,
                'resolution_tick': c.resolution_tick,
                'resolution_basis_ref': c.resolution_basis_ref,
                'reopen_count': c.reopen_count,
                'status_history': [list(h) for h in c.status_history],
            }
            for c in store.commitments
        ],
    })


def decode_prospective_store(raw: str) -> ProspectiveStore:
    data = _require_keys(_strict_json_loads(raw), _PROSPECTIVE_STORE_KEYS, 'prospective store')
    if type(data['commitments']) is not list:
        raise HandoffError('invalid encoded prospective store')
    commitments = []
    for c in data['commitments']:
        obj = _require_keys(c, _COMMITMENT_KEYS, 'prospective commitment')
        if type(obj['trigger_cues']) is not list or type(obj['status_history']) is not list:
            raise HandoffError('invalid encoded commitment lists')
        history = []
        for h in obj['status_history']:
            if type(h) is not list or len(h) != 3:
                raise HandoffError('invalid encoded commitment status_history entry')
            history.append((h[0], h[1], h[2]))
        commitments.append(ProspectiveCommitment(
            matter_id=obj['matter_id'],
            summary=obj['summary'],
            created_tick=obj['created_tick'],
            trigger_cues=tuple(obj['trigger_cues']),
            trigger_after_tick=obj['trigger_after_tick'],
            status=obj['status'],
            resolution_tick=obj['resolution_tick'],
            resolution_basis_ref=obj['resolution_basis_ref'],
            reopen_count=obj['reopen_count'],
            status_history=tuple(history),
        ))
    return ProspectiveStore(owner=data['owner'], commitments=tuple(commitments))


def encode_episodic_archive(archive: EpisodicArchive) -> str:
    if type(archive) is not EpisodicArchive:
        raise HandoffError('expected EpisodicArchive')
    return canonical_json({
        'owner': archive.owner,
        'forgotten_count': archive.forgotten_count,
        'episodes': [
            {
                'episode_id': ep.episode_id,
                'owner': ep.owner,
                'tick': ep.tick,
                'context_key': ep.context_key,
                'cues': list(ep.cues),
                'act': _encode_act(ep.act),
                'channel_shifts': [
                    {
                        'channel': s.channel,
                        'valence': s.valence,
                        'magnitude': _encode_fraction(s.magnitude),
                    }
                    for s in ep.channel_shifts
                ],
                'epistemic_surprise': _encode_fraction(ep.epistemic_surprise),
                'outcome_tags': list(ep.outcome_tags),
                'matter_id': ep.matter_id,
                'note': ep.note,
            }
            for ep in archive.episodes
        ],
    })


def decode_episodic_archive(raw: str) -> EpisodicArchive:
    data = _require_keys(_strict_json_loads(raw), _ARCHIVE_KEYS, 'episodic archive')
    if type(data['episodes']) is not list:
        raise HandoffError('invalid encoded episodic archive')
    episodes = []
    for ep in data['episodes']:
        obj = _require_keys(ep, _EPISODE_KEYS, 'episode')
        if (type(obj['cues']) is not list or type(obj['channel_shifts']) is not list
                or type(obj['outcome_tags']) is not list):
            raise HandoffError('invalid encoded episode lists')
        shifts = []
        for s in obj['channel_shifts']:
            sobj = _require_keys(s, _CHANNEL_SHIFT_KEYS, 'channel shift')
            shifts.append(ChannelShift(
                sobj['channel'], sobj['valence'], _decode_fraction(sobj['magnitude'])
            ))
        episodes.append(Episode(
            episode_id=obj['episode_id'],
            owner=obj['owner'],
            tick=obj['tick'],
            context_key=obj['context_key'],
            cues=tuple(obj['cues']),
            act=_decode_act(obj['act']),
            channel_shifts=tuple(shifts),
            epistemic_surprise=_decode_fraction(obj['epistemic_surprise']),
            outcome_tags=tuple(obj['outcome_tags']),
            matter_id=obj['matter_id'],
            note=obj['note'],
        ))
    return EpisodicArchive(
        owner=data['owner'],
        episodes=tuple(episodes),
        forgotten_count=data['forgotten_count'],
    )
