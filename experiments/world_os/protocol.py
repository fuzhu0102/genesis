"""Thin, hard EntityProtocol for the World-as-OS Stage 1 architecture (#50).

Zero cognitive controller, zero LLM/network calls, zero Frame 01 imports.
Separates:
- Objective local observation & idempotent msg_id deliveries.
- Unpruned physical legal_actions(obs) always containing None (abstention).
- Unforgeable single-use DecisionCap bound to an OptionEnvelope and state_hash chain.
- Strict type separation between TurnCommit (sovereign choice + opaque private_blob)
  and HostFault (host/substrate error -> whole-world consistent boundary halt).
"""
from dataclasses import asdict, dataclass
import hashlib
import json

Point = tuple[int, int]
Cell = tuple[Point, str, str | None]  # '': observed empty, None: unidentified occupant

_SEAL = object()
STANCES = frozenset({'adopt', 'retain', 'defer', 'refuse', 'abstain', 'suspend'})
FAULT_KINDS = frozenset({'timeout', 'substrate_error', 'malformed_output',
                         'missing_substrate', 'storage_error'})
SPATIAL_VERBS = frozenset({'move', 'pick', 'drink', 'cut', 'build'})
SOCIAL_VERBS = frozenset({'offer', 'give', 'take'})
ALL_VERBS = SPATIAL_VERBS | SOCIAL_VERBS | frozenset({'wait', 'rest', 'eat'})
GENESIS_HASH = '0' * 64


class ProtocolError(ValueError):
    """Raised on structural, capability, non-interference, or delivery violations."""


class BoundaryHalt(RuntimeError):
    """Raised when one or more HostFaults halt the frame before commit (D12)."""
    def __init__(self, faults: tuple['HostFault', ...]):
        self.faults = faults
        super().__init__(f'boundary halt: {[(f.owner, f.kind) for f in faults]}')


def natural(n) -> bool:
    return type(n) is int and n >= 0


def point(p) -> bool:
    return type(p) is tuple and len(p) == 2 and all(natural(n) for n in p)


def label(s) -> bool:
    return type(s) is str and bool(s)


def labels(items) -> bool:
    return type(items) is tuple and all(label(s) for s in items)


def is_sha256_hex(s) -> bool:
    return type(s) is str and len(s) == 64 and all(c in '0123456789abcdef' for c in s)


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)


def vision_radius(tick: int) -> int:
    return 2 if tick % 12 < 8 else 1


def footprint(tick: int, at: Point, limit: Point):
    """Row-major local Manhattan cells bounded only by visible maxima."""
    x, y = at
    r = vision_radius(tick)
    if not point(limit) or not (x <= limit[0] <= x + r and y <= limit[1] <= y + r):
        raise ProtocolError('invalid visible extent')
    for j in range(max(0, y - r), limit[1] + 1):
        dx = r - abs(j - y)
        for i in range(max(0, x - dx), min(x + dx, limit[0]) + 1):
            yield i, j


@dataclass(frozen=True)
class Delivery:
    """Idempotent postmarked message with unique msg_id (W4/W5/R4)."""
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
            raise ProtocolError('invalid delivery')


def check_arrivals(arrivals, owner: str, tick: int, phase: str) -> tuple[tuple[str, str], ...]:
    if type(arrivals) is not tuple:
        raise ProtocolError('arrivals must be a tuple')
    seen_ids: set[str] = set()
    out = []
    for d in arrivals:
        if type(d) is not Delivery or (d.recipient, d.arrived, d.phase) != (owner, tick, phase):
            raise ProtocolError('misdirected or mistimed delivery')
        if d.msg_id in seen_ids:
            raise ProtocolError('duplicate delivery msg_id')
        seen_ids.add(d.msg_id)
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
            raise ProtocolError('invalid body reading')

    @property
    def readings(self) -> tuple[int, int, int, int]:
        return self.hunger, self.thirst, self.tired, self.health


@dataclass(frozen=True)
class Act:
    verb: str
    target: Point | None = None
    peer: str = ''

    def __post_init__(self):
        if (not label(self.verb) or type(self.peer) is not str
                or (self.target is not None and not point(self.target))):
            raise ProtocolError('invalid action description')


@dataclass(frozen=True)
class Observation:
    """Strictly local read-only sensory view for one entity at one tick."""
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
            raise ProtocolError('invalid observation')
        check_arrivals(self.arrivals, b.owner, self.tick, 'before')
        seen, names = [], set()
        for cell in self.cells:
            if type(cell) is not tuple or len(cell) != 3:
                raise ProtocolError('invalid cell')
            at, tile, key = cell
            if (not point(at) or not label(tile) or len(tile) != 1
                    or (key is not None and type(key) is not str)
                    or (key and key in names)
                    or ((at == b.at) != (key == b.owner))):
                raise ProtocolError('unbound or duplicate visible contact')
            seen.append(at)
            if key:
                names.add(key)
        if seen != list(footprint(self.tick, b.at, self.limit)):
            raise ProtocolError('incomplete or unordered observation')


@dataclass(frozen=True)
class Receipt:
    """Objective per-entity outcome of one tick. actual=None is distinct from Act('wait')."""
    tick: int
    owner: str
    actual: Act | None
    outcome: str
    after: Body
    arrivals: tuple[Delivery, ...] = ()

    def __post_init__(self):
        if (not natural(self.tick) or not label(self.owner)
                or (self.actual is not None and type(self.actual) is not Act)
                or not label(self.outcome) or type(self.after) is not Body
                or self.after.owner != self.owner):
            raise ProtocolError('invalid receipt')
        check_arrivals(self.arrivals, self.owner, self.tick, 'after')


@dataclass(frozen=True)
class Program:
    """Optional uncancelled non-social multi-step physical buffer."""
    owner: str
    steps: tuple[Act, ...] = ()

    def __post_init__(self):
        if (not label(self.owner) or type(self.steps) is not tuple
                or any(type(a) is not Act or a.verb in SOCIAL_VERBS for a in self.steps)):
            raise ProtocolError('invalid physical program')


def view_digest(obs: Observation) -> str:
    """Deterministic SHA-256 over strictly local sensory inputs."""
    if type(obs) is not Observation:
        raise ProtocolError('expected Observation')
    payload = {
        'tick': obs.tick,
        'body': asdict(obs.body),
        'cells': [list(c) for c in obs.cells],
        'arrivals': [asdict(d) for d in obs.arrivals],
        'limit': list(obs.limit),
    }
    return hashlib.sha256(canonical_json(payload).encode('utf-8')).hexdigest()


def next_state_hash(prev_hash: str, view_hash: str, private_blob: bytes) -> str:
    """Monotonic per-entity private-state commitment (anti-tampering evidence, not E3 proof)."""
    if not is_sha256_hex(prev_hash) or not is_sha256_hex(view_hash) or type(private_blob) is not bytes:
        raise ProtocolError('invalid state hash inputs')
    h = hashlib.sha256()
    h.update(prev_hash.encode('ascii'))
    h.update(b'|')
    h.update(view_hash.encode('ascii'))
    h.update(b'|')
    h.update(hashlib.sha256(private_blob).digest())
    return h.hexdigest()


def legal_actions(obs: Observation) -> frozenset[Act | None]:
    """Complete physically admissible action set derivable from local Observation alone."""
    if type(obs) is not Observation:
        raise ProtocolError('expected Observation')
    b = obs.body
    if not b.health:
        return frozenset()
    opts: set[Act | None] = {None, Act('wait'), Act('rest')}
    if 'fruit' in b.bag:
        opts.add(Act('eat'))
    visible_peers = sorted({key for _, _, key in obs.cells if key and key != b.owner})
    for peer in visible_peers:
        opts.add(Act('take', peer=peer))
        if 'fruit' in b.bag:
            opts.add(Act('offer', peer=peer))
            opts.add(Act('give', peer=peer))
    for at, tile, occupant in obs.cells:
        dist = abs(at[0] - b.at[0]) + abs(at[1] - b.at[1])
        if dist > 1:
            continue
        if tile == '*':
            opts.add(Act('pick', at))
        if tile == '~':
            opts.add(Act('drink', at))
            if dist == 1 and occupant == '' and 'wood' in b.bag:
                opts.add(Act('build', at))
        if dist == 1 and tile == 'T':
            opts.add(Act('cut', at))
        if dist == 1 and occupant == '' and tile not in '#~T':
            opts.add(Act('move', at))
    return frozenset(opts)


@dataclass(frozen=True)
class OptionEnvelope:
    """Kernel-sealed, unpruned option set and local sensory hash."""
    owner: str
    tick: int
    view_hash: str
    legal_acts: frozenset[Act | None]
    _seal: object = None

    def __post_init__(self):
        if (self._seal is not _SEAL or not label(self.owner) or not natural(self.tick)
                or not is_sha256_hex(self.view_hash)
                or type(self.legal_acts) is not frozenset or None not in self.legal_acts):
            raise ProtocolError('forged or truncated option envelope')


@dataclass(frozen=True)
class Permit:
    """Single-tick, owner-bound execution authority minted only by DecisionCap."""
    owner: str
    tick: int
    act: Act
    stance: str
    _seal: object = None

    def __post_init__(self):
        if (self._seal is not _SEAL or not label(self.owner) or not natural(self.tick)
                or type(self.act) is not Act or self.stance not in ('adopt', 'retain')):
            raise ProtocolError('forged or invalid permit')


@dataclass(frozen=True)
class TurnCommit:
    """Sovereign entity commit for one tick, carrying opaque private_blob."""
    owner: str
    tick: int
    stance: str
    envelope: OptionEnvelope
    permit: Permit | None
    prev_state_hash: str
    state_hash: str
    private_blob: bytes
    refused: Act | None = None
    _seal: object = None

    def __post_init__(self):
        if (self._seal is not _SEAL or not label(self.owner) or not natural(self.tick)
                or self.stance not in STANCES or type(self.envelope) is not OptionEnvelope
                or (self.envelope.owner, self.envelope.tick) != (self.owner, self.tick)
                or type(self.private_blob) is not bytes
                or not is_sha256_hex(self.prev_state_hash)
                or self.state_hash != next_state_hash(self.prev_state_hash,
                                                      self.envelope.view_hash,
                                                      self.private_blob)):
            raise ProtocolError('forged or inconsistent turn commit')
        if self.stance in ('adopt', 'retain'):
            if (type(self.permit) is not Permit
                    or (self.permit.owner, self.permit.tick, self.permit.stance)
                    != (self.owner, self.tick, self.stance)
                    or self.permit.act not in self.envelope.legal_acts):
                raise ProtocolError('adopt/retain requires matching legal permit')
        elif self.permit is not None:
            raise ProtocolError('non-executing stance cannot carry a permit')
        if self.stance == 'refuse':
            if type(self.refused) is not Act or self.refused not in self.envelope.legal_acts:
                raise ProtocolError('refusal must name a legal option')
        elif self.refused is not None:
            raise ProtocolError('unexpected refused action')


@dataclass(frozen=True)
class HostFault:
    """Substrate, timeout, crash, or format fault. Structurally disjoint from TurnCommit."""
    owner: str
    tick: int
    kind: str
    detail: str = ''

    def __post_init__(self):
        if (not label(self.owner) or not natural(self.tick)
                or self.kind not in FAULT_KINDS or type(self.detail) is not str):
            raise ProtocolError('invalid host fault')


class DecisionCap:
    """Linear, single-use capability granting one entity one commit at one tick."""
    def __init__(self, envelope: OptionEnvelope, prev_state_hash: str, _seal: object = None):
        if (_seal is not _SEAL or type(envelope) is not OptionEnvelope
                or not is_sha256_hex(prev_state_hash)):
            raise ProtocolError('DecisionCap can only be minted by kernel')
        self._envelope = envelope
        self._prev_state_hash = prev_state_hash
        self._spent = False

    @property
    def envelope(self) -> OptionEnvelope:
        return self._envelope

    @property
    def prev_state_hash(self) -> str:
        return self._prev_state_hash

    @property
    def spent(self) -> bool:
        return self._spent

    def commit(self, stance: str, act: Act | None = None, *,
               private_blob: bytes = b'', refused: Act | None = None) -> TurnCommit:
        if self._spent:
            raise ProtocolError('DecisionCap already spent')
        if stance not in STANCES:
            raise ProtocolError('unknown stance')
        if isinstance(act, HostFault) or isinstance(refused, HostFault):
            raise ProtocolError('HostFault cannot be coerced into TurnCommit')
        if type(private_blob) is not bytes:
            raise ProtocolError('private_blob must be bytes')
        env = self._envelope
        permit = None
        if stance in ('adopt', 'retain'):
            if type(act) is not Act or act not in env.legal_acts:
                raise ProtocolError('cannot permit absent or illegal act')
            if stance == 'retain' and act.verb in SOCIAL_VERBS:
                raise ProtocolError('social exchange requires fresh adopt, never retain')
            permit = Permit(env.owner, env.tick, act, stance, _seal=_SEAL)
        elif act is not None:
            raise ProtocolError('non-executing stance must not supply an act')
        s_hash = next_state_hash(self._prev_state_hash, env.view_hash, private_blob)
        result = TurnCommit(env.owner, env.tick, stance, env, permit,
                            self._prev_state_hash, s_hash, private_blob,
                            refused=refused, _seal=_SEAL)
        self._spent = True
        return result


@dataclass(frozen=True)
class TurnInput:
    """Read-only input package handed across the EntityProtocol boundary."""
    obs: Observation
    envelope: OptionEnvelope
    cap: DecisionCap


def _mint_envelope(obs: Observation) -> OptionEnvelope:
    return OptionEnvelope(obs.body.owner, obs.tick, view_digest(obs),
                          legal_actions(obs), _seal=_SEAL)


def _mint_cap(envelope: OptionEnvelope, prev_state_hash: str) -> DecisionCap:
    return DecisionCap(envelope, prev_state_hash, _seal=_SEAL)
