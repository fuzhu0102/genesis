"""Five-layer orthogonal handoff boundary, non-leaking W->M receipt projection, and Type-I verifier.

Redesigned from first principles after PR #58 architectural review:
1. Separates five distinct layers that must NEVER be conflated:
   - MatterSubject (what is being considered — completely independent of current visibility/bag)
   - MatterStance (versioned personal stance — NEVER gated by current executable legal_acts;
     an entity can refuse, defer, reconsider, or adopt intent even when the peer left vision
     or the entity currently lacks inventory)
   - Act & ExecutionPermit (specific action with resource & quantity on social transfers so
     refusing wood to P1 and agreeing to give fruit to P1 NEVER collide; ongoing_program and
     habit_prepared require auditable prior provenance records, never self-assertion)
   - BodyGate & MotorTrace (missing body verification MUST be 'unknown_unchecked' with
     dispatched_act=None — NEVER defaulted to 'passed')
   - PersonalReceipt (non-leaking W -> B/S -> M projection hiding contention winners and peer
     private motives while delivering objective deltas & arrivals to silent/distant entities)
2. Binds stances and fresh permits to the exact `view_hash` of the observation that produced
   them, preventing cross-scene substitution (e.g. submitting a decision from a scene WITH an
   incoming message onto a scene WITHOUT that message).
3. Enforces bilateral independent fresh permits on exact `(peer, resource, qty)` for transfers.

Zero cognitive controller, zero closed-loop runner, zero retired Frame 01 imports.
"""
from collections import Counter
import contextvars
from dataclasses import asdict, dataclass
import hashlib
import json
import weakref

Point = tuple[int, int]
Cell = tuple[Point, str, str | None]

_SEAL = object()
_MINT_CTX: contextvars.ContextVar[object] = contextvars.ContextVar('_MINT_CTX', default=None)
_MINTED_ENVELOPE_IDS: set[int] = set()
_MINTED_COMMIT_IDS: set[int] = set()


def _register_minted(obj: object, registry: set[int]) -> None:
    oid = id(obj)
    registry.add(oid)
    weakref.finalize(obj, registry.discard, oid)


MATTER_SUBJECT_KINDS = frozenset({'transfer', 'action', 'question', 'commitment'})
MATTER_STANCES = frozenset({'adopt_intent', 'refuse', 'defer', 'reopen', 'withdraw', 'undecided'})
PERMIT_ORIGINS = frozenset({'fresh_adopt', 'ongoing_program', 'habit_prepared', 'none'})
BODY_GATES = frozenset({
    'passed',
    'fatigue_blocked',
    'obstacle_blocked',
    'no_permit',
    'revoked',
    'conditioned_pause',
    'unknown_unchecked',
})
DELIB_STATUSES = frozenset({
    'idle',
    'in_progress',
    'paused_budget_exhausted',
    'completed',
    'yielded',
})
FAULT_KINDS = frozenset({
    'timeout',
    'substrate_error',
    'malformed_output',
    'missing_substrate',
    'storage_error',
})
SPATIAL_VERBS = frozenset({'move', 'pick', 'drink', 'cut', 'build'})
SOCIAL_VERBS = frozenset({'offer', 'give', 'take'})
ALL_VERBS = SPATIAL_VERBS | SOCIAL_VERBS | frozenset({'wait', 'rest', 'eat'})
TRANSFERABLE_RESOURCES = ('fruit', 'wood')
VERB_OUTCOMES: dict[str | None, frozenset[str]] = {
    None: frozenset({'still', 'unverified_gate'}),
    'wait': frozenset({'waited'}),
    'rest': frozenset({'rested'}),
    'eat': frozenset({'ate', 'blocked'}),
    'move': frozenset({'moved', 'blocked'}),
    'pick': frozenset({'picked', 'blocked'}),
    'drink': frozenset({'drank', 'blocked'}),
    'cut': frozenset({'cut', 'blocked'}),
    'build': frozenset({'built', 'blocked'}),
    'offer': frozenset({'offered', 'blocked'}),
    'give': frozenset({'gave', 'blocked'}),
    'take': frozenset({'received', 'blocked'}),
}
VALID_OUTCOMES = frozenset().union(*VERB_OUTCOMES.values())
TERRAIN = frozenset('.#~*+T=!')
GENESIS_HASH = '0' * 64


class HandoffError(ValueError):
    """Raised on orthogonal handoff, non-interference, revision, provenance, or authority violations."""


class BoundaryHalt(RuntimeError):
    """Raised when any HostFault halts the entire frame at a consistent pre-commit boundary."""
    def __init__(self, faults: tuple['HostFault', ...]):
        self.faults = faults
        super().__init__(f'boundary halt: {[(f.owner, f.kind) for f in faults]}')


def natural(n) -> bool:
    return type(n) is int and n >= 0


def point(p) -> bool:
    return type(p) is tuple and len(p) == 2 and all(natural(n) for n in p)


def label(s) -> bool:
    return type(s) is str and bool(s.strip())


def labels(items) -> bool:
    return type(items) is tuple and all(label(s) for s in items)


def is_sha256_hex(s) -> bool:
    return type(s) is str and len(s) == 64 and all(c in '0123456789abcdef' for c in s)


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)


def vision_radius(tick: int) -> int:
    return 2 if tick % 12 < 8 else 1


def _dist(a: Point, b: Point) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_social_or_peer_act(act: 'Act') -> bool:
    return act.verb in SOCIAL_VERBS or act.peer != ''


def footprint(tick: int, at: Point, limit: Point):
    x, y = at
    r = vision_radius(tick)
    if not point(limit) or not (x <= limit[0] <= x + r and y <= limit[1] <= y + r):
        raise HandoffError('invalid visible extent')
    for j in range(max(0, y - r), limit[1] + 1):
        dx = r - abs(j - y)
        for i in range(max(0, x - dx), min(x + dx, limit[0]) + 1):
            yield i, j


@dataclass(frozen=True)
class Delivery:
    """Postmarked message with unique msg_id for idempotent delivery."""
    msg_id: str
    speaker: str
    recipient: str
    words: str
    sent: int
    arrived: int
    phase: str

    def __post_init__(self):
        if (not labels((self.msg_id, self.speaker, self.recipient, self.words))
                or self.speaker == self.recipient
                or not natural(self.sent) or not natural(self.arrived)
                or self.sent > self.arrived
                or self.phase not in ('before', 'after')
                or (self.phase == 'before' and self.sent == self.arrived)):
            raise HandoffError('invalid delivery')


def check_arrivals(arrivals, owner: str, tick: int, phase: str) -> tuple[tuple[str, str], ...]:
    if type(arrivals) is not tuple:
        raise HandoffError('arrivals must be tuple')
    seen: set[str] = set()
    out = []
    for d in arrivals:
        if type(d) is not Delivery or (d.recipient, d.arrived, d.phase) != (owner, tick, phase):
            raise HandoffError('misdirected or mistimed delivery')
        if d.msg_id in seen:
            raise HandoffError('duplicate delivery msg_id')
        seen.add(d.msg_id)
        out.append((d.speaker, d.words))
    return tuple(out)


@dataclass(frozen=True)
class Body:
    owner: str
    at: Point
    hunger: int
    thirst: int
    tired: int
    health: int
    bag: tuple[str, ...] = ()

    def __post_init__(self):
        if not (label(self.owner) and point(self.at) and labels(self.bag)
                and all(natural(x) for x in self.readings)):
            raise HandoffError('invalid body')

    @property
    def readings(self) -> tuple[int, int, int, int]:
        return self.hunger, self.thirst, self.tired, self.health


@dataclass(frozen=True)
class Act:
    """Specific physical or social executable action.

    Social verbs ('offer', 'give', 'take') MUST specify peer, resource, and qty >= 1 so
    distinct proposals (e.g. lending wood vs sharing fruit to the same peer) never collide.
    """
    verb: str
    target: Point | None = None
    peer: str = ''
    resource: str = ''
    qty: int = 0

    def __post_init__(self):
        if (not label(self.verb) or type(self.peer) is not str
                or (self.peer != '' and not label(self.peer))
                or type(self.resource) is not str
                or (self.resource != '' and not label(self.resource))
                or not natural(self.qty)
                or (self.target is not None and not point(self.target))):
            raise HandoffError('invalid act')
        if self.verb in SOCIAL_VERBS:
            if not label(self.peer) or not label(self.resource) or self.qty < 1:
                raise HandoffError('social act requires peer, resource, and positive qty')
        else:
            if self.resource != '' or self.qty != 0:
                raise HandoffError('non-social act cannot carry transfer resource or qty')


@dataclass(frozen=True)
class MatterSubject:
    """Layer 1: What is being considered — completely independent of current body capabilities."""
    kind: str
    summary: str
    verb: str = ''
    peer: str = ''
    resource: str = ''
    qty: int = 0
    target: Point | None = None

    def __post_init__(self):
        if (self.kind not in MATTER_SUBJECT_KINDS or not label(self.summary)
                or type(self.verb) is not str or (self.verb != '' and not label(self.verb))
                or type(self.peer) is not str or (self.peer != '' and not label(self.peer))
                or type(self.resource) is not str or (self.resource != '' and not label(self.resource))
                or not natural(self.qty)
                or (self.target is not None and not point(self.target))):
            raise HandoffError('invalid matter subject')
        if self.kind == 'transfer':
            if not label(self.peer) or not label(self.resource) or self.qty < 1:
                raise HandoffError('transfer matter subject requires peer, resource, and positive qty')


def subject_key(subject: MatterSubject) -> tuple:
    """Canonical structured identity of a MatterSubject (ignoring prose summary when structured)."""
    if subject.kind == 'transfer':
        return ('transfer', subject.verb, subject.peer, subject.resource, subject.qty)
    if subject.kind == 'action' and (
        subject.verb or subject.target is not None or subject.peer or subject.resource or subject.qty
    ):
        return ('action', subject.verb, subject.target, subject.peer, subject.resource, subject.qty)
    return (subject.kind, subject.summary)


def subject_authorizes_social_act(subject: MatterSubject | None, act: Act) -> bool:
    """Strict non-wildcard authorization check for social/peer fresh_adopt actions."""
    if subject is None or not is_social_or_peer_act(act):
        return False
    if subject.kind not in ('transfer', 'action'):
        return False
    if act.verb in SOCIAL_VERBS:
        return (
            subject.verb == act.verb
            and subject.peer == act.peer
            and subject.resource == act.resource
            and subject.qty == act.qty
        )
    return subject.verb == act.verb and subject.peer == act.peer


def subject_matches_act(subject: MatterSubject | None, act: Act) -> bool:
    """Pure semantic match between a considered MatterSubject and a specific executable Act."""
    if subject is None:
        return False
    if subject.kind == 'transfer':
        if act.verb not in SOCIAL_VERBS:
            return False
        if subject.verb and subject.verb != act.verb:
            return False
        return (subject.peer == act.peer
                and subject.resource == act.resource
                and subject.qty == act.qty)
    if subject.kind == 'action':
        if is_social_or_peer_act(act):
            if subject.verb and subject.verb != act.verb:
                return False
            if act.verb in SOCIAL_VERBS:
                return (
                    bool(subject.peer) and subject.peer == act.peer
                    and bool(subject.resource) and subject.resource == act.resource
                    and subject.qty == act.qty
                )
            return bool(subject.peer) and subject.peer == act.peer and (not subject.verb or subject.verb == act.verb)
        if subject.verb and subject.verb != act.verb:
            return False
        if subject.target is not None and subject.target != act.target:
            return False
        if subject.peer and subject.peer != act.peer:
            return False
        if subject.resource and subject.resource != act.resource:
            return False
        if subject.qty and subject.qty != act.qty:
            return False
        return bool(subject.verb or subject.target is not None or subject.peer)
    return False


@dataclass(frozen=True)
class MatterStance:
    """Layer 2: Per-matter versioned personal stance — NEVER restricted by current legal_acts.

    An individual can form or revise a stance ('refuse', 'defer', 'undecided', 'adopt_intent',
    'reopen', 'withdraw') even when the peer has left vision or the bag lacks inventory.
    `source_view_hash` binds the stance to the exact observation digest that produced it.
    """
    matter_id: str
    revision: int
    prev_revision: int
    stance: str
    subject: MatterSubject | None = None
    basis_refs: tuple[str, ...] = ()
    source_view_hash: str = ''

    def __post_init__(self):
        if (not label(self.matter_id) or not natural(self.revision) or not natural(self.prev_revision)
                or self.revision != self.prev_revision + 1
                or self.stance not in MATTER_STANCES
                or (self.subject is not None and type(self.subject) is not MatterSubject)
                or not labels(self.basis_refs)
                or (self.source_view_hash != '' and not is_sha256_hex(self.source_view_hash))):
            raise HandoffError('invalid matter stance')
        if self.stance == 'refuse' and self.subject is None:
            raise HandoffError('refuse stance must name MatterSubject')


@dataclass(frozen=True)
class PriorPermitRecord:
    """Auditable prior non-social permit authorizing ongoing_program continuation."""
    permit_id: str
    owner: str
    act: Act
    issued_tick: int
    scope: str = 'non_social'

    def __post_init__(self):
        if (not label(self.permit_id) or not label(self.owner)
                or type(self.act) is not Act or is_social_or_peer_act(self.act)
                or not natural(self.issued_tick) or self.scope != 'non_social'):
            raise HandoffError('invalid prior permit record')


@dataclass(frozen=True)
class HabitBasisRecord:
    """Auditable non-social habit provenance record (read-only cue; never a standalone permit)."""
    habit_ref: str
    owner: str
    act: Act
    context_key: str

    def __post_init__(self):
        if (not label(self.habit_ref) or not label(self.owner)
                or type(self.act) is not Act or is_social_or_peer_act(self.act)
                or not label(self.context_key)):
            raise HandoffError('invalid habit basis record')


@dataclass(frozen=True)
class Observation:
    tick: int
    body: Body
    cells: tuple[Cell, ...]
    arrivals: tuple[Delivery, ...]
    limit: Point

    @property
    def heard(self) -> tuple[tuple[str, str], ...]:
        return check_arrivals(self.arrivals, self.body.owner, self.tick, 'before')

    def __post_init__(self):
        b = self.body
        if not natural(self.tick) or type(b) is not Body or type(self.cells) is not tuple:
            raise HandoffError('invalid observation')
        check_arrivals(self.arrivals, b.owner, self.tick, 'before')
        seen, names = [], set()
        for cell in self.cells:
            if type(cell) is not tuple or len(cell) != 3:
                raise HandoffError('invalid cell')
            at, tile, key = cell
            if (not point(at) or type(tile) is not str or len(tile) != 1 or tile not in TERRAIN
                    or (key is not None and type(key) is not str)
                    or (key and not label(key))
                    or (key and key in names)
                    or ((at == b.at) != (key == b.owner))):
                raise HandoffError('unbound visible contact')
            seen.append(at)
            if key:
                names.add(key)
        if seen != list(footprint(self.tick, b.at, self.limit)):
            raise HandoffError('incomplete or unordered observation')


def view_digest(obs: Observation) -> str:
    if type(obs) is not Observation:
        raise HandoffError('expected Observation')
    payload = {
        'tick': obs.tick,
        'body': asdict(obs.body),
        'cells': [list(c) for c in obs.cells],
        'arrivals': [asdict(d) for d in obs.arrivals],
        'limit': list(obs.limit),
    }
    return hashlib.sha256(canonical_json(payload).encode('utf-8')).hexdigest()


def legal_actions(obs: Observation) -> frozenset[Act | None]:
    """Complete physically admissible options from local Observation alone (never pruned).

    Enumerates specific `(resource, qty=1)` social transfers for every item in own bag
    (`give`/`offer`) and standard resource families (`take`, without leaking peer's hidden bag).
    """
    if type(obs) is not Observation:
        raise HandoffError('expected Observation')
    b = obs.body
    if not b.health:
        return frozenset()
    opts: set[Act | None] = {None, Act('wait'), Act('rest')}
    if 'fruit' in b.bag:
        opts.add(Act('eat'))
    peers = sorted({key for _, _, key in obs.cells if key and key != b.owner})
    own_items = sorted(set(b.bag))
    for peer in peers:
        for res in TRANSFERABLE_RESOURCES:
            opts.add(Act('take', peer=peer, resource=res, qty=1))
        for item in own_items:
            opts.add(Act('offer', peer=peer, resource=item, qty=1))
            opts.add(Act('give', peer=peer, resource=item, qty=1))
    for at, tile, occupant in obs.cells:
        d = _dist(at, b.at)
        if d > 1:
            continue
        if tile == '*':
            opts.add(Act('pick', at))
        if tile == '~':
            opts.add(Act('drink', at))
            if d == 1 and occupant == '' and 'wood' in b.bag:
                opts.add(Act('build', at))
        if d == 1 and tile == 'T':
            opts.add(Act('cut', at))
        if d == 1 and occupant == '' and tile not in '#~T':
            opts.add(Act('move', at))
    return frozenset(opts)


@dataclass(frozen=True)
class DeliberationStatus:
    """Explicit cross-tick thinking progress, distinguishing budget exhaustion from completion."""
    status: str
    session_id: str = ''
    logical_step: int = 0
    premise_tick: int = 0

    def __post_init__(self):
        if (self.status not in DELIB_STATUSES or type(self.session_id) is not str
                or not natural(self.logical_step) or not natural(self.premise_tick)):
            raise HandoffError('invalid deliberation status')
        if self.status == 'idle':
            if self.session_id or self.logical_step:
                raise HandoffError('idle deliberation cannot carry active session')
        else:
            if not label(self.session_id):
                raise HandoffError('non-idle deliberation requires session_id')


@dataclass(frozen=True)
class MotorTrace:
    """Layer 3 & 4: Execution permit provenance + explicit body-gate verification.

    - `body_gate='unknown_unchecked'` forbids dispatch (`dispatched_act` MUST be None).
    - `origin='habit_prepared'` requires explicit `habit_ref` (auditable provenance).
    - Social or peer-directed actions strictly require `origin='fresh_adopt'`.
    """
    origin: str
    permit_id: str
    revoked_this_tick: bool
    intended_act: Act | None
    body_gate: str
    dispatched_act: Act | None
    habit_ref: str = ''
    source_view_hash: str = ''

    def __post_init__(self):
        if (self.origin not in PERMIT_ORIGINS or type(self.permit_id) is not str
                or type(self.revoked_this_tick) is not bool
                or (self.intended_act is not None and type(self.intended_act) is not Act)
                or self.body_gate not in BODY_GATES
                or (self.dispatched_act is not None and type(self.dispatched_act) is not Act)
                or type(self.habit_ref) is not str
                or (self.habit_ref != '' and not label(self.habit_ref))
                or (self.source_view_hash != '' and not is_sha256_hex(self.source_view_hash))):
            raise HandoffError('invalid motor trace')
        if self.origin == 'none':
            if (self.revoked_this_tick or self.permit_id or self.intended_act is not None
                    or self.dispatched_act is not None or self.habit_ref != ''
                    or self.body_gate != 'no_permit'):
                raise HandoffError('origin=none requires unrevoked empty permit and no_permit gate')
            return
        if not label(self.permit_id) or self.intended_act is None:
            raise HandoffError('active motor origin requires permit_id and intended_act')
        if is_social_or_peer_act(self.intended_act) and self.origin != 'fresh_adopt':
            raise HandoffError('social or peer-directed action requires fresh_adopt origin')
        if self.origin == 'habit_prepared' and not label(self.habit_ref):
            raise HandoffError('habit_prepared origin requires auditable habit_ref')
        if self.origin != 'habit_prepared' and self.habit_ref != '':
            raise HandoffError('habit_ref only valid for habit_prepared origin')
        if self.revoked_this_tick:
            if self.body_gate != 'revoked' or self.dispatched_act is not None:
                raise HandoffError('revoked permit cannot dispatch')
            return
        if self.body_gate in ('revoked', 'no_permit'):
            raise HandoffError('unrevoked active permit cannot carry revoked or no_permit gate')
        if self.body_gate == 'passed':
            if self.dispatched_act != self.intended_act:
                raise HandoffError('passed body gate must dispatch intended_act')
        else:
            if self.dispatched_act is not None:
                raise HandoffError('unpassed or unchecked body gate cannot dispatch an act')


@dataclass(frozen=True)
class OptionEnvelope:
    """Kernel-minted unpruned option envelope; cannot be forged or replaced externally."""
    owner: str
    tick: int
    view_hash: str
    legal_acts: frozenset[Act | None]

    def __post_init__(self):
        if (_MINT_CTX.get() is not _SEAL or not label(self.owner) or not natural(self.tick)
                or not is_sha256_hex(self.view_hash)
                or type(self.legal_acts) is not frozenset or None not in self.legal_acts
                or any(a is not None and type(a) is not Act for a in self.legal_acts)):
            raise HandoffError('forged or truncated option envelope')
        _register_minted(self, _MINTED_ENVELOPE_IDS)


def is_minted_envelope(env: OptionEnvelope) -> bool:
    return type(env) is OptionEnvelope and id(env) in _MINTED_ENVELOPE_IDS


@dataclass(frozen=True)
class HostFault:
    """Host, model, timeout, or format failure. Strictly disjoint from OrthogonalCommit."""
    owner: str
    tick: int
    kind: str
    detail: str = ''

    def __post_init__(self):
        if (not label(self.owner) or not natural(self.tick)
                or self.kind not in FAULT_KINDS or type(self.detail) is not str):
            raise HandoffError('invalid host fault')


def next_state_hash(prev_hash: str, view_hash: str, private_blob: bytes) -> str:
    if not is_sha256_hex(prev_hash) or not is_sha256_hex(view_hash) or type(private_blob) is not bytes:
        raise HandoffError('invalid hash chain inputs')
    h = hashlib.sha256()
    h.update(prev_hash.encode('ascii'))
    h.update(b'|')
    h.update(view_hash.encode('ascii'))
    h.update(b'|')
    h.update(hashlib.sha256(private_blob).digest())
    return h.hexdigest()


@dataclass(frozen=True)
class OrthogonalCommit:
    """Per-tick entity submission separating stances (unconstrained by body) from motor permits."""
    owner: str
    tick: int
    envelope: OptionEnvelope
    matter_stances: tuple[MatterStance, ...]
    deliberation: DeliberationStatus
    motor: MotorTrace
    prev_state_hash: str
    state_hash: str
    private_blob: bytes

    def __post_init__(self):
        if (_MINT_CTX.get() is not _SEAL or not label(self.owner) or not natural(self.tick)
                or not is_minted_envelope(self.envelope)
                or (self.envelope.owner, self.envelope.tick) != (self.owner, self.tick)
                or type(self.matter_stances) is not tuple
                or any(type(m) is not MatterStance for m in self.matter_stances)
                or type(self.deliberation) is not DeliberationStatus
                or self.deliberation.premise_tick > self.tick
                or type(self.motor) is not MotorTrace
                or type(self.private_blob) is not bytes
                or self.state_hash != next_state_hash(self.prev_state_hash,
                                                      self.envelope.view_hash,
                                                      self.private_blob)):
            raise HandoffError('forged or inconsistent orthogonal commit')

        seen_matters: set[str] = set()
        adopted_subjects: list[MatterSubject] = []
        refused_subjects: list[MatterSubject] = []
        deferred_or_withdrawn_subjects: list[MatterSubject] = []
        for m in self.matter_stances:
            if m.matter_id in seen_matters:
                raise HandoffError(f'conflicting same-tick revisions for matter {m.matter_id}')
            seen_matters.add(m.matter_id)
            if m.source_view_hash != self.envelope.view_hash:
                raise HandoffError('matter stance view_hash does not match committed observation')
            if m.subject is not None:
                if m.stance == 'adopt_intent':
                    adopted_subjects.append(m.subject)
                elif m.stance == 'refuse':
                    refused_subjects.append(m.subject)
                elif m.stance in ('defer', 'withdraw', 'undecided'):
                    deferred_or_withdrawn_subjects.append(m.subject)
        refused_keys = {subject_key(s) for s in refused_subjects}
        for s_ad in adopted_subjects:
            if subject_key(s_ad) in refused_keys:
                raise HandoffError('cross-matter adopt_intent and refuse contradiction on identical subject')

        if self.motor.source_view_hash != '' and self.motor.source_view_hash != self.envelope.view_hash:
            raise HandoffError('motor trace view_hash disagrees with observation')
        if self.motor.revoked_this_tick and self.motor.source_view_hash != self.envelope.view_hash:
            raise HandoffError('revoked motor trace requires matching source_view_hash')
        if self.motor.dispatched_act is not None and self.motor.dispatched_act not in self.envelope.legal_acts:
            raise HandoffError('dispatched act outside legal_acts')
        if self.motor.origin == 'fresh_adopt':
            act = self.motor.intended_act
            if self.motor.source_view_hash != self.envelope.view_hash:
                raise HandoffError('fresh_adopt motor trace view_hash disagrees with observation')
            if act not in self.envelope.legal_acts:
                raise HandoffError('fresh_adopt intended act outside legal_acts')
            if any(subject_matches_act(s, act) for s in refused_subjects + deferred_or_withdrawn_subjects):
                raise HandoffError('fresh_adopt contradicts same-tick refuse/defer/withdraw/undecided on same subject')
            if is_social_or_peer_act(act):
                if not any(subject_authorizes_social_act(s, act) for s in adopted_subjects):
                    raise HandoffError('social or peer fresh_adopt requires exact adopt_intent MatterStance')
        elif self.motor.origin == 'habit_prepared':
            if self.motor.source_view_hash != self.envelope.view_hash:
                raise HandoffError('habit_prepared motor trace requires matching source_view_hash')
            if not self.motor.revoked_this_tick:
                if any(subject_matches_act(s, self.motor.intended_act) for s in refused_subjects):
                    raise HandoffError('cannot refuse active ongoing/habit act without revoking permit')
        elif self.motor.origin == 'ongoing_program' and not self.motor.revoked_this_tick:
            if any(subject_matches_act(s, self.motor.intended_act) for s in refused_subjects):
                raise HandoffError('cannot refuse active ongoing/habit act without revoking permit')
        _register_minted(self, _MINTED_COMMIT_IDS)


class DecisionCap:
    """Linear single-use capability binding unpruned OptionEnvelope, revisions, and prior provenance."""
    def __init__(
        self,
        envelope: OptionEnvelope,
        prev_state_hash: str,
        known_revisions: dict[str, int],
        active_permits: dict[str, PriorPermitRecord] | None = None,
        habit_refs: dict[str, HabitBasisRecord] | None = None,
        _seal: object = None,
    ):
        if (_seal is not _SEAL or not is_minted_envelope(envelope)
                or not is_sha256_hex(prev_state_hash) or type(known_revisions) is not dict):
            raise HandoffError('DecisionCap can only be minted by kernel')
        self._envelope = envelope
        self._prev_state_hash = prev_state_hash
        self._revs = dict(known_revisions)
        self._active_permits = dict(active_permits or {})
        self._habit_refs = dict(habit_refs or {})
        self._spent = False

    @property
    def envelope(self) -> OptionEnvelope:
        return self._envelope

    @property
    def spent(self) -> bool:
        return self._spent

    def commit(
        self,
        *,
        matter_stances: tuple[MatterStance, ...] = (),
        deliberation: DeliberationStatus = DeliberationStatus('idle'),
        motor: MotorTrace = MotorTrace('none', '', False, None, 'no_permit', None),
        private_blob: bytes = b'',
    ) -> OrthogonalCommit:
        if self._spent:
            raise HandoffError('DecisionCap already spent')
        if type(matter_stances) is not tuple:
            raise HandoffError('matter_stances must be tuple')
        if any(isinstance(x, HostFault) for x in (*matter_stances, deliberation, motor)):
            raise HandoffError('HostFault cannot be coerced into OrthogonalCommit')
        for m in matter_stances:
            if type(m) is not MatterStance:
                raise HandoffError('expected MatterStance')
            expected_prev = self._revs.get(m.matter_id, 0)
            if m.prev_revision != expected_prev:
                raise HandoffError(f'stale or out-of-order matter revision for {m.matter_id}')
        if type(motor) is not MotorTrace:
            raise HandoffError('expected MotorTrace')
        if motor.origin == 'ongoing_program':
            prior = self._active_permits.get(motor.permit_id)
            if prior is None or prior.act != motor.intended_act:
                raise HandoffError('ongoing_program lacks matching auditable PriorPermitRecord')
        elif motor.origin == 'habit_prepared':
            hrec = self._habit_refs.get(motor.habit_ref)
            if hrec is None or hrec.act != motor.intended_act:
                raise HandoffError('habit_prepared lacks matching auditable HabitBasisRecord')

        env = self._envelope
        s_hash = next_state_hash(self._prev_state_hash, env.view_hash, private_blob)
        tok = _MINT_CTX.set(_SEAL)
        try:
            out = OrthogonalCommit(
                env.owner, env.tick, env, matter_stances, deliberation, motor,
                self._prev_state_hash, s_hash, private_blob,
            )
        finally:
            _MINT_CTX.reset(tok)
        self._spent = True
        return out


@dataclass(frozen=True)
class WorldSnapshot:
    tick: int
    rows: tuple[str, ...]
    bodies: tuple[Body, ...]
    inbox: tuple[Delivery, ...] = ()
    delivered_ids: tuple[str, ...] = ()
    state_hashes: tuple[tuple[str, str], ...] = ()
    private_blobs: tuple[tuple[str, bytes], ...] = ()
    matter_revisions: tuple[tuple[str, tuple[tuple[str, int], ...]], ...] = ()
    active_permits: tuple[PriorPermitRecord, ...] = ()
    habit_refs: tuple[HabitBasisRecord, ...] = ()

    def __post_init__(self):
        if (not natural(self.tick) or not self.rows or not labels(self.rows)
                or any(len(r) != len(self.rows[0]) for r in self.rows)
                or (set(''.join(self.rows)) - TERRAIN)
                or type(self.bodies) is not tuple or any(type(b) is not Body for b in self.bodies)
                or type(self.inbox) is not tuple or any(type(d) is not Delivery for d in self.inbox)
                or not labels(self.delivered_ids)
                or len(set(self.delivered_ids)) != len(self.delivered_ids)
                or type(self.active_permits) is not tuple
                or any(type(p) is not PriorPermitRecord for p in self.active_permits)
                or type(self.habit_refs) is not tuple
                or any(type(h) is not HabitBasisRecord for h in self.habit_refs)):
            raise HandoffError('invalid world snapshot')
        width, height = len(self.rows[0]), len(self.rows)
        owners = [b.owner for b in self.bodies]
        places = [b.at for b in self.bodies]
        if len(set(owners)) != len(owners) or len(set(places)) != len(places):
            raise HandoffError('duplicate entity or colliding position')
        for b in self.bodies:
            x, y = b.at
            if not (0 <= x < width and 0 <= y < height) or self.rows[y][x] in '#~T':
                raise HandoffError('body out of bounds or on impassable tile')
        owners_set = set(owners)
        delivered_set = set(self.delivered_ids)
        seen_inbox_ids: set[str] = set()
        for d in self.inbox:
            if (d.msg_id in seen_inbox_ids or d.msg_id in delivered_set
                    or d.phase != 'before' or d.arrived < self.tick
                    or d.speaker not in owners_set or d.recipient not in owners_set):
                raise HandoffError('invalid, replayed, or foreign inbox delivery')
            seen_inbox_ids.add(d.msg_id)
        seen_permits: set[tuple[str, str]] = set()
        for p in self.active_permits:
            key = (p.owner, p.permit_id)
            if p.owner not in owners_set or p.issued_tick > self.tick or key in seen_permits:
                raise HandoffError('invalid, future, or duplicate active_permit')
            seen_permits.add(key)
        seen_habits: set[tuple[str, str]] = set()
        for h in self.habit_refs:
            key = (h.owner, h.habit_ref)
            if h.owner not in owners_set or key in seen_habits:
                raise HandoffError('invalid or duplicate habit_ref')
            seen_habits.add(key)

        expected = tuple(sorted(owners))
        if not self.state_hashes:
            object.__setattr__(self, 'state_hashes', tuple((k, GENESIS_HASH) for k in expected))
        else:
            if (type(self.state_hashes) is not tuple
                    or any(type(p) is not tuple or len(p) != 2 or not label(p[0]) or not is_sha256_hex(p[1])
                           for p in self.state_hashes)
                    or tuple(k for k, _ in self.state_hashes) != expected):
                raise HandoffError('invalid state_hashes')
        if not self.private_blobs:
            object.__setattr__(self, 'private_blobs', tuple((k, b'') for k in expected))
        else:
            if (type(self.private_blobs) is not tuple
                    or any(type(p) is not tuple or len(p) != 2 or not label(p[0]) or type(p[1]) is not bytes
                           for p in self.private_blobs)
                    or tuple(k for k, _ in self.private_blobs) != expected):
                raise HandoffError('invalid private_blobs')
        if not self.matter_revisions:
            object.__setattr__(self, 'matter_revisions', tuple((k, ()) for k in expected))
        else:
            if (type(self.matter_revisions) is not tuple
                    or any(type(p) is not tuple or len(p) != 2 or not label(p[0]) or type(p[1]) is not tuple
                           for p in self.matter_revisions)
                    or tuple(k for k, _ in self.matter_revisions) != expected):
                raise HandoffError('invalid matter_revisions')
            for _, rev_pairs in self.matter_revisions:
                seen_m: list[str] = []
                for item in rev_pairs:
                    if type(item) is not tuple or len(item) != 2 or not label(item[0]) or not natural(item[1]):
                        raise HandoffError('invalid matter revision entry')
                    seen_m.append(item[0])
                if len(set(seen_m)) != len(seen_m) or seen_m != sorted(seen_m):
                    raise HandoffError('duplicate or unsorted matter_revisions')

    def body_map(self) -> dict[str, Body]:
        return {b.owner: b for b in self.bodies}

    def hash_map(self) -> dict[str, str]:
        return dict(self.state_hashes)

    def blob_map(self) -> dict[str, bytes]:
        return dict(self.private_blobs)

    def rev_map(self) -> dict[str, dict[str, int]]:
        return {k: dict(v) for k, v in self.matter_revisions}

    def permits_for(self, owner: str) -> dict[str, PriorPermitRecord]:
        return {p.permit_id: p for p in self.active_permits if p.owner == owner}

    def habits_for(self, owner: str) -> dict[str, HabitBasisRecord]:
        return {h.habit_ref: h for h in self.habit_refs if h.owner == owner}


def project_obs(world: WorldSnapshot, owner: str) -> Observation:
    if type(world) is not WorldSnapshot:
        raise HandoffError('expected WorldSnapshot')
    by_owner = world.body_map()
    if owner not in by_owner:
        raise HandoffError('unknown entity')
    body = by_owner[owner]
    occupied = {body.at: body.owner}
    for b in world.bodies:
        if b.owner != owner:
            occupied[b.at] = b.owner if b.health > 0 else None
    r = vision_radius(world.tick)
    limit = min(body.at[0] + r, len(world.rows[0]) - 1), min(body.at[1] + r, len(world.rows) - 1)
    cells = tuple(((x, y), world.rows[y][x], occupied.get((x, y), ''))
                  for x, y in footprint(world.tick, body.at, limit))
    arrivals = tuple(d for d in world.inbox
                     if d.recipient == owner and d.arrived == world.tick and d.phase == 'before')
    return Observation(world.tick, body, cells, arrivals, limit)


def mint_cap(world: WorldSnapshot, owner: str) -> DecisionCap:
    obs = project_obs(world, owner)
    if not obs.body.health:
        raise HandoffError('inactive entity cannot receive cap')
    tok = _MINT_CTX.set(_SEAL)
    try:
        env = OptionEnvelope(owner, world.tick, view_digest(obs), legal_actions(obs))
    finally:
        _MINT_CTX.reset(tok)
    return DecisionCap(
        env,
        world.hash_map()[owner],
        world.rev_map()[owner],
        active_permits=world.permits_for(owner),
        habit_refs=world.habits_for(owner),
        _seal=_SEAL,
    )


def _valid_verb_outcome(dispatched: Act | None, outcome: str) -> bool:
    verb = None if dispatched is None else dispatched.verb
    allowed = VERB_OUTCOMES.get(verb)
    return allowed is not None and outcome in allowed


@dataclass(frozen=True)
class WorldOutcomeEntry:
    """Objective world-side settlement fact for one entity (may contain global cause info)."""
    owner: str
    dispatched: Act | None
    outcome: str
    after: Body
    contention_winner: str = ''
    peer_private_reason: str = ''

    def __post_init__(self):
        if (not label(self.owner)
                or (self.dispatched is not None and type(self.dispatched) is not Act)
                or type(self.outcome) is not str or not _valid_verb_outcome(self.dispatched, self.outcome)
                or type(self.after) is not Body or self.after.owner != self.owner
                or type(self.contention_winner) is not str
                or type(self.peer_private_reason) is not str):
            raise HandoffError('invalid world outcome entry')


@dataclass(frozen=True)
class WorldSettlement:
    """Objective world-side result of tick t (W layer)."""
    tick: int
    next_rows: tuple[str, ...]
    entries: tuple[WorldOutcomeEntry, ...]
    after_deliveries: tuple[Delivery, ...] = ()

    def __post_init__(self):
        if (not natural(self.tick) or not self.next_rows or not labels(self.next_rows)
                or any(len(r) != len(self.next_rows[0]) for r in self.next_rows)
                or (set(''.join(self.next_rows)) - TERRAIN)
                or type(self.entries) is not tuple
                or any(type(e) is not WorldOutcomeEntry for e in self.entries)
                or type(self.after_deliveries) is not tuple
                or any(type(d) is not Delivery for d in self.after_deliveries)):
            raise HandoffError('invalid world settlement')
        owners = [e.owner for e in self.entries]
        if len(set(owners)) != len(owners):
            raise HandoffError('duplicate owner in world settlement')
        seen_ids: set[str] = set()
        for d in self.after_deliveries:
            if d.arrived != self.tick or d.phase != 'after' or d.msg_id in seen_ids:
                raise HandoffError('invalid or duplicate after delivery in settlement')
            seen_ids.add(d.msg_id)

    def entry_map(self) -> dict[str, WorldOutcomeEntry]:
        return {e.owner: e for e in self.entries}


@dataclass(frozen=True)
class PersonalReceipt:
    """Layer 5: Strictly local W -> B/S -> M projection (zero private/global leakage)."""
    tick: int
    owner: str
    dispatched: Act | None
    body_gate: str
    outcome: str
    delta: tuple[int, int, int, int]
    stock: tuple[tuple[str, int], ...]
    shift: tuple[int, int]
    after: Body
    arrivals: tuple[Delivery, ...] = ()

    def __post_init__(self):
        if (not natural(self.tick) or not label(self.owner)
                or (self.dispatched is not None and type(self.dispatched) is not Act)
                or self.body_gate not in BODY_GATES
                or type(self.outcome) is not str or not _valid_verb_outcome(self.dispatched, self.outcome)
                or (self.body_gate == 'unknown_unchecked' and (self.dispatched is not None or self.outcome != 'unverified_gate'))
                or (self.body_gate != 'unknown_unchecked' and self.outcome == 'unverified_gate')
                or type(self.delta) is not tuple or len(self.delta) != 4
                or any(type(x) is not int for x in self.delta)
                or type(self.shift) is not tuple or len(self.shift) != 2
                or any(type(x) is not int for x in self.shift)
                or type(self.stock) is not tuple
                or type(self.after) is not Body or self.after.owner != self.owner):
            raise HandoffError('invalid personal receipt')
        stock_keys: list[str] = []
        for entry in self.stock:
            if (type(entry) is not tuple or len(entry) != 2
                    or not label(entry[0]) or type(entry[1]) is not int or entry[1] == 0):
                raise HandoffError('invalid receipt stock entry')
            stock_keys.append(entry[0])
        if len(set(stock_keys)) != len(stock_keys) or stock_keys != sorted(stock_keys):
            raise HandoffError('unsorted or duplicate receipt stock')
        check_arrivals(self.arrivals, self.owner, self.tick, 'after')


def project_receipt(before: WorldSnapshot, settlement: WorldSettlement,
                    motor: MotorTrace, owner: str) -> PersonalReceipt:
    """Pure non-leaking W -> B/S -> M handoff."""
    if (type(before) is not WorldSnapshot or type(settlement) is not WorldSettlement
            or type(motor) is not MotorTrace or settlement.tick != before.tick):
        raise HandoffError('invalid receipt projection inputs')
    b_map = before.body_map()
    e_map = settlement.entry_map()
    if owner not in b_map or owner not in e_map:
        raise HandoffError('unknown entity for receipt projection')
    pre = b_map[owner]
    entry = e_map[owner]
    if entry.dispatched != motor.dispatched_act:
        raise HandoffError('settlement dispatched act disagrees with motor trace')
    post = entry.after
    delta = tuple(y - x for x, y in zip(pre.readings, post.readings, strict=True))
    bag_diff = Counter(post.bag)
    bag_diff.subtract(pre.bag)
    stock = tuple(sorted((item, n) for item, n in bag_diff.items() if n))
    shift = (post.at[0] - pre.at[0], post.at[1] - pre.at[1])
    arrivals = tuple(d for d in settlement.after_deliveries
                     if d.recipient == owner and d.arrived == before.tick and d.phase == 'after')
    return PersonalReceipt(
        tick=before.tick, owner=owner, dispatched=entry.dispatched,
        body_gate=motor.body_gate, outcome=entry.outcome, delta=delta,
        stock=stock, shift=shift, after=post, arrivals=arrivals,
    )


def _check_physio_bounds(pre: Body, post: Body, act: Act | None, outcome: str) -> None:
    dh = post.hunger - pre.hunger
    dt = post.thirst - pre.thirst
    dr = post.tired - pre.tired
    dhp = post.health - pre.health
    verb = None if act is None else act.verb
    if not (-4 <= dh <= 2) or (dh < 0 and not (verb == 'eat' and outcome == 'ate')):
        raise HandoffError('out-of-bounds hunger transition')
    if not (-4 <= dt <= 2) or (dt < 0 and not (verb == 'drink' and outcome == 'drank')):
        raise HandoffError('out-of-bounds thirst transition')
    if not (-3 <= dr <= 2) or (dr < 0 and not (verb == 'rest' and outcome == 'rested')):
        raise HandoffError('out-of-bounds tired transition')
    if not (-1 <= dhp <= 1):
        raise HandoffError('out-of-bounds health transition')
    if dhp > 0 and not (verb in ('rest', 'eat', 'drink') and outcome != 'blocked'):
        raise HandoffError('unauthorized health increase')
    if dhp < 0:
        deprived = (
            pre.hunger >= 8 or pre.thirst >= 8 or pre.tired >= 8
            or post.hunger >= 8 or post.thirst >= 8 or post.tired >= 8
        )
        if not deprived:
            raise HandoffError('unauthorized health loss on non-deprived body')


def verify_orthogonal_frame(before: WorldSnapshot, after: WorldSnapshot,
                            submissions: dict[str, OrthogonalCommit | HostFault],
                            receipts: dict[str, PersonalReceipt]) -> None:
    """Non-prescriptive Type-I whole-frame verifier across all 5 orthogonal layers.

    NEVER inspects private_blob contents and NEVER checks whether a MatterStance matches
    any author heuristic.
    """
    if (type(before) is not WorldSnapshot or type(after) is not WorldSnapshot
            or type(submissions) is not dict or type(receipts) is not dict):
        raise HandoffError('invalid frame verifier inputs')
    if after.tick != before.tick + 1:
        raise HandoffError('non-monotonic tick')
    if len(after.rows) != len(before.rows) or len(after.rows[0]) != len(before.rows[0]):
        raise HandoffError('changed map dimensions')
    b_pre, b_post = before.body_map(), after.body_map()
    if b_pre.keys() != b_post.keys():
        raise HandoffError('changed population roster')

    active = tuple(sorted(k for k, b in b_pre.items() if b.health > 0))
    active_set = set(active)
    inactive = set(b_pre) - active_set
    h_pre, h_post = before.hash_map(), after.hash_map()
    blob_pre, blob_post = before.blob_map(), after.blob_map()
    rev_pre, rev_post = before.rev_map(), after.rev_map()

    for key in inactive:
        if key in submissions or key in receipts:
            raise HandoffError('inactive entity cannot submit or receive receipt')
        if (b_pre[key] != b_post[key] or h_pre[key] != h_post[key]
                or type(blob_post[key]) is not bytes or blob_pre[key] != blob_post[key]
                or any(type(v) is not int for v in rev_post[key].values())
                or rev_pre[key] != rev_post[key]
                or before.permits_for(key) != after.permits_for(key)
                or before.habits_for(key) != after.habits_for(key)):
            raise HandoffError('inactive entity mutated')

    if set(submissions) != active_set:
        raise HandoffError('incomplete or foreign submission roster')
    faults = []
    for key in active:
        sub = submissions[key]
        if type(sub) is HostFault:
            if (sub.owner, sub.tick) != (key, before.tick):
                raise HandoffError('foreign or mistimed fault')
            faults.append(sub)
    if faults:
        raise BoundaryHalt(tuple(faults))
    if set(receipts) != active_set:
        raise HandoffError('incomplete or foreign receipt roster')

    claimed: set[Point] = set()
    terrain_mods: dict[Point, str] = {}
    occupied = {b.at for b in before.bodies}
    pre_delivered = set(before.delivered_ids)
    post_delivered = set(after.delivered_ids)
    if not (pre_delivered <= post_delivered):
        raise HandoffError('delivered_ids history erased')

    after_receipt_ids: set[str] = set()
    computed_stocks: dict[str, tuple[tuple[str, int], ...]] = {}

    for key in active:
        c = submissions[key]
        r = receipts[key]
        if type(r) is not PersonalReceipt:
            raise HandoffError('invalid receipt object')
        if type(c) is not OrthogonalCommit or id(c) not in _MINTED_COMMIT_IDS or not is_minted_envelope(c.envelope):
            raise HandoffError('unsealed commit')
        if (c.owner, c.tick, c.prev_state_hash) != (key, before.tick, h_pre[key]):
            raise HandoffError('foreign, mistimed, or broken hash chain')
        if c.deliberation.premise_tick > c.tick:
            raise HandoffError('future deliberation premise_tick')
        if h_post[key] != c.state_hash or blob_post[key] != c.private_blob:
            raise HandoffError('private checkpoint disagrees with commit')
        obs = project_obs(before, key)
        if c.envelope.view_hash != view_digest(obs):
            raise HandoffError('sensory boundary mismatch')
        if c.envelope.legal_acts != legal_actions(obs):
            raise HandoffError('option space truncated or tampered')

        # P0-2: Verify motor provenance against `before` snapshot AND `after.active_permits` continuity.
        pre_permits = before.permits_for(key)
        post_permits = after.permits_for(key)
        pre_habits = before.habits_for(key)
        if c.motor.origin == 'ongoing_program':
            prior = pre_permits.get(c.motor.permit_id)
            if prior is None or prior.act != c.motor.intended_act:
                raise HandoffError('ongoing_program lacks matching before PriorPermitRecord')
            if c.motor.revoked_this_tick and c.motor.permit_id in post_permits:
                raise HandoffError('revoked prior permit still active in after.active_permits')
        elif c.motor.origin == 'habit_prepared':
            hrec = pre_habits.get(c.motor.habit_ref)
            if hrec is None or hrec.act != c.motor.intended_act:
                raise HandoffError('habit_prepared lacks matching before HabitBasisRecord')
        for pid, p_after in post_permits.items():
            if pid in pre_permits:
                if pre_permits[pid] != p_after:
                    raise HandoffError('existing PriorPermitRecord mutated across frame')
            else:
                if not (
                    p_after.issued_tick == before.tick
                    and c.motor.origin == 'fresh_adopt'
                    and not c.motor.revoked_this_tick
                    and c.motor.intended_act is not None
                    and not is_social_or_peer_act(c.motor.intended_act)
                    and p_after.permit_id == c.motor.permit_id
                    and p_after.act == c.motor.intended_act
                ):
                    raise HandoffError('unbacked PriorPermitRecord injected into after.active_permits')

        # P1-2: World frame settlement CANNOT advance time with an unchecked body gate.
        if c.motor.body_gate == 'unknown_unchecked' or r.body_gate == 'unknown_unchecked':
            raise HandoffError('cannot settle world frame with unknown_unchecked body gate')

        exp_revs = dict(rev_pre[key])
        for m in c.matter_stances:
            if m.prev_revision != exp_revs.get(m.matter_id, 0):
                raise HandoffError('stale matter revision')
            exp_revs[m.matter_id] = m.revision
        if rev_post[key] != exp_revs:
            raise HandoffError('post-frame matter revisions mismatch')

        pre_b, post_b = b_pre[key], b_post[key]
        if (r.owner, r.tick) != (key, before.tick) or r.after != post_b:
            raise HandoffError('unbound receipt')
        if r.dispatched != c.motor.dispatched_act or r.body_gate != c.motor.body_gate:
            raise HandoffError('receipt disagrees with motor trace')

        exp_delta = tuple(y - x for x, y in zip(pre_b.readings, post_b.readings, strict=True))
        bag_diff = Counter(post_b.bag)
        bag_diff.subtract(pre_b.bag)
        exp_stock = tuple(sorted((item, n) for item, n in bag_diff.items() if n))
        exp_shift = (post_b.at[0] - pre_b.at[0], post_b.at[1] - pre_b.at[1])
        if r.delta != exp_delta or r.stock != exp_stock or r.shift != exp_shift:
            raise HandoffError('receipt diff disagrees with body transition')
        computed_stocks[key] = exp_stock

        for d in r.arrivals:
            if d.speaker not in b_pre or d.msg_id in pre_delivered or d.msg_id in after_receipt_ids:
                raise HandoffError('foreign or replayed after delivery')
            after_receipt_ids.add(d.msg_id)

        act = r.dispatched
        if not _valid_verb_outcome(act, r.outcome):
            raise HandoffError('invalid verb outcome')
        _check_physio_bounds(pre_b, post_b, act, r.outcome)

        verb = None if act is None else act.verb
        if verb == 'move' and r.outcome == 'moved':
            if act.target is None or post_b.at != act.target:
                raise HandoffError('move outcome disagrees with post position')
            if act.target in claimed or act.target in occupied:
                raise HandoffError('duplicate or occupied move target')
            if exp_stock != ():
                raise HandoffError('move altered inventory')
            claimed.add(act.target)
        else:
            if post_b.at != pre_b.at:
                raise HandoffError('unauthorized position shift')

        if act is None or verb in ('wait', 'rest', 'offer') or r.outcome == 'blocked':
            if exp_stock != ():
                raise HandoffError('non-transfer action altered inventory')
        elif verb == 'eat':
            if exp_stock != (('fruit', -1),):
                raise HandoffError('eat must consume exactly one fruit')
        elif verb == 'drink':
            if act.target is None or act.target in claimed or exp_stock != ():
                raise HandoffError('invalid drink claim or inventory delta')
            claimed.add(act.target)
        elif verb == 'pick':
            if (act.target is None or act.target in claimed
                    or before.rows[act.target[1]][act.target[0]] != '*'
                    or exp_stock != (('fruit', 1),)):
                raise HandoffError('invalid pick transition')
            claimed.add(act.target)
            terrain_mods[act.target] = '+'
        elif verb == 'cut':
            if (act.target is None or act.target in claimed
                    or before.rows[act.target[1]][act.target[0]] != 'T'
                    or exp_stock != (('wood', 1),)):
                raise HandoffError('invalid cut transition')
            claimed.add(act.target)
            terrain_mods[act.target] = '.'
        elif verb == 'build':
            if (act.target is None or act.target in claimed
                    or before.rows[act.target[1]][act.target[0]] != '~'
                    or exp_stock != (('wood', -1),)):
                raise HandoffError('invalid build transition')
            claimed.add(act.target)
            terrain_mods[act.target] = '='

    # Bilateral social transfer conservation & mutual fresh_adopt on EXACT (peer, resource, qty).
    for key in active:
        r = receipts[key]
        act = r.dispatched
        if act is None or act.verb not in ('give', 'take') or r.outcome == 'blocked':
            continue
        peer = act.peer
        p_sub = submissions.get(peer)
        p_rec = receipts.get(peer)
        recip = 'take' if act.verb == 'give' else 'give'
        recip_out = 'received' if act.verb == 'give' else 'gave'
        if (type(p_sub) is not OrthogonalCommit or p_sub.motor.origin != 'fresh_adopt'
                or p_sub.motor.dispatched_act is None
                or p_sub.motor.dispatched_act.verb != recip
                or p_sub.motor.dispatched_act.peer != key
                or p_sub.motor.dispatched_act.resource != act.resource
                or p_sub.motor.dispatched_act.qty != act.qty
                or p_rec is None or p_rec.outcome != recip_out):
            raise HandoffError('unilateral or mismatched bilateral social transfer')
        own_stock = computed_stocks[key]
        peer_stock = computed_stocks[peer]
        expected_delta = -act.qty if act.verb == 'give' else act.qty
        if own_stock != ((act.resource, expected_delta),) or peer_stock != ((act.resource, -expected_delta),):
            raise HandoffError('social transfer inventory conservation violated')

    for y, (pre_row, post_row) in enumerate(zip(before.rows, after.rows, strict=True)):
        for x, (pre_ch, post_ch) in enumerate(zip(pre_row, post_row, strict=True)):
            pt = (x, y)
            if pt in terrain_mods:
                if post_ch != terrain_mods[pt]:
                    raise HandoffError('terrain transition disagrees with settled action')
            elif post_ch != pre_ch:
                if not (before.tick % 4 == 3 and pre_ch == '+' and post_ch == '*'):
                    raise HandoffError('unauthorized terrain mutation')

    due_before_ids = {
        d.msg_id for d in before.inbox
        if d.arrived == before.tick and d.phase == 'before' and d.recipient in active_set
    }
    if not ((due_before_ids | after_receipt_ids) <= post_delivered):
        raise HandoffError('delivered messages missing from after.delivered_ids')
    after_inbox_set = set(after.inbox)
    for d in before.inbox:
        if d.arrived > before.tick and d not in after_inbox_set:
            raise HandoffError('future inbox message silently dropped')
