"""Capability-isolated decision sovereignty & non-prescriptive ledger prototype.

Enforces D06, D07, D11, D12 structurally without prescribing personal judgment:
1. Unforgeable, single-use, tick-scoped DecisionCap bound to an unpruned OptionEnvelope.
2. Strict type separation between Decision and SystemFault (fault halts the frame cleanly;
   coercing a host/substrate fault into Act('wait') or Decision('abstain') is impossible).
3. Non-prescriptive KernelLedger.verify_frame: checks ONLY Type-I structural invariants
   (physics, epistemic non-interference, option-space non-truncation, capability lineage,
   mutual contemporaneous social consent, full-roster coverage, immutable inactive records).
   Never recomputes what an entity "ought" to choose; adopt/defer/refuse/abstain are all
   equally admissible on the exact same pre-tick state.

No cognitive controller, no scheduler loop, no live entity, no frame01 import.
"""
from collections import Counter
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import sys

_FRAME02 = Path(__file__).resolve().parents[1] / 'frame02'
if str(_FRAME02) not in sys.path:
    sys.path.insert(0, str(_FRAME02))

from perception import Body, Delivery, Point, View, label, labels, natural, point, sense
from personal import Act

_SEAL = object()
STANCES = frozenset({'adopt', 'retain', 'defer', 'refuse', 'abstain', 'suspend'})
FAULT_KINDS = frozenset({'timeout', 'substrate_error', 'malformed_output',
                         'missing_substrate', 'storage_error'})
SPATIAL_VERBS = frozenset({'move', 'pick', 'drink', 'cut', 'build'})
SOCIAL_VERBS = frozenset({'offer', 'give', 'take'})
ALL_VERBS = SPATIAL_VERBS | SOCIAL_VERBS | frozenset({'wait', 'rest', 'eat'})


class SovereigntyError(ValueError):
    """Raised on structural authority, capability, or non-interference violations."""


class BoundaryHalt(RuntimeError):
    """Raised when a host/substrate SystemFault halts a frame before commit."""
    def __init__(self, faults: tuple['SystemFault', ...]):
        self.faults = faults
        super().__init__(f'boundary halt: {[(f.owner, f.kind) for f in faults]}')


def _canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)


def view_digest(view: View) -> str:
    """Deterministic digest of a local View only (never sees out-of-view or private state)."""
    if type(view) is not View:
        raise SovereigntyError('expected View')
    payload = {
        'tick': view.tick,
        'body': asdict(view.body),
        'cells': [list(c) for c in view.cells],
        'arrivals': [asdict(d) for d in view.arrivals],
        'limit': list(view.limit),
    }
    return hashlib.sha256(_canonical_json(payload).encode('utf-8')).hexdigest()


def legal_options(view: View) -> frozenset[Act | None]:
    """Complete physically admissible option set derivable from a local View alone.

    Always preserves None (abstention) and explicit 'wait'/'rest'; never filters options
    by author preferences, habits, or expected rewards.
    """
    if type(view) is not View:
        raise SovereigntyError('expected View')
    b = view.body
    if not b.health:
        return frozenset()
    opts: set[Act | None] = {None, Act('wait'), Act('rest')}
    if 'fruit' in b.bag:
        opts.add(Act('eat'))
    visible_peers = sorted({key for _, _, key in view.cells if key and key != b.owner})
    for peer in visible_peers:
        opts.add(Act('take', peer=peer))
        if 'fruit' in b.bag:
            opts.add(Act('offer', peer=peer))
            opts.add(Act('give', peer=peer))
    for at, tile, occupant in view.cells:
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
    """Kernel-attested, unpruned option set and sensory boundary for one tick."""
    owner: str
    tick: int
    view_hash: str
    legal_acts: frozenset[Act | None]
    _seal: object = None

    def __post_init__(self):
        if (self._seal is not _SEAL or not label(self.owner) or not natural(self.tick)
                or type(self.view_hash) is not str or len(self.view_hash) != 64
                or type(self.legal_acts) is not frozenset or None not in self.legal_acts):
            raise SovereigntyError('forged or truncated option envelope')


@dataclass(frozen=True)
class Permit:
    """Single-tick, owner-bound execution authority minted exclusively by DecisionCap."""
    owner: str
    tick: int
    act: Act
    stance: str
    _seal: object = None

    def __post_init__(self):
        if (self._seal is not _SEAL or not label(self.owner) or not natural(self.tick)
                or type(self.act) is not Act or self.stance not in ('adopt', 'retain')):
            raise SovereigntyError('forged or invalid permit')


@dataclass(frozen=True)
class Decision:
    """A sovereign personal decision, structurally distinct from SystemFault."""
    owner: str
    tick: int
    stance: str
    envelope: OptionEnvelope
    permit: Permit | None = None
    held_plan: tuple[Act, ...] = ()
    refused: Act | None = None
    note: str = ''
    _seal: object = None

    def __post_init__(self):
        if (self._seal is not _SEAL or not label(self.owner) or not natural(self.tick)
                or self.stance not in STANCES or type(self.envelope) is not OptionEnvelope
                or (self.envelope.owner, self.envelope.tick) != (self.owner, self.tick)
                or type(self.note) is not str or type(self.held_plan) is not tuple
                or any(type(a) is not Act for a in self.held_plan)):
            raise SovereigntyError('forged or unbound decision')
        if self.stance in ('adopt', 'retain'):
            if (type(self.permit) is not Permit
                    or (self.permit.owner, self.permit.tick, self.permit.stance)
                    != (self.owner, self.tick, self.stance)
                    or self.permit.act not in self.envelope.legal_acts):
                raise SovereigntyError('adopt/retain requires matching legal permit')
        else:
            if self.permit is not None:
                raise SovereigntyError('non-executing stance cannot carry a permit')
        if self.stance == 'refuse':
            if type(self.refused) is not Act or self.refused not in self.envelope.legal_acts:
                raise SovereigntyError('refusal must name a legal option')
        elif self.refused is not None:
            raise SovereigntyError('unexpected refused action')


@dataclass(frozen=True)
class SystemFault:
    """Host, substrate, timeout, or format failure. Never coercible into Decision or Act."""
    owner: str
    tick: int
    kind: str
    detail: str = ''

    def __post_init__(self):
        if (not label(self.owner) or not natural(self.tick)
                or self.kind not in FAULT_KINDS or type(self.detail) is not str):
            raise SovereigntyError('invalid system fault descriptor')


class DecisionCap:
    """Linear, single-use capability granting one entity one decision at one tick."""
    def __init__(self, envelope: OptionEnvelope, _seal: object = None):
        if _seal is not _SEAL or type(envelope) is not OptionEnvelope:
            raise SovereigntyError('DecisionCap can only be minted by KernelBoundary')
        self._envelope = envelope
        self._spent = False

    @property
    def envelope(self) -> OptionEnvelope:
        return self._envelope

    @property
    def spent(self) -> bool:
        return self._spent

    def decide(self, stance: str, act: Act | None = None, *,
               held_plan: tuple[Act, ...] = (), refused: Act | None = None,
               note: str = '') -> Decision:
        if self._spent:
            raise SovereigntyError('DecisionCap already spent')
        if stance not in STANCES:
            raise SovereigntyError('unknown decision stance')
        if isinstance(act, SystemFault) or isinstance(refused, SystemFault):
            raise SovereigntyError('SystemFault cannot be coerced into a Decision')
        env = self._envelope
        permit = None
        if stance in ('adopt', 'retain'):
            if type(act) is not Act or act not in env.legal_acts:
                raise SovereigntyError('cannot permit absent or illegal act')
            if stance == 'retain' and act.verb in SOCIAL_VERBS:
                raise SovereigntyError('social exchange requires fresh adopt, never retain')
            permit = Permit(env.owner, env.tick, act, stance, _seal=_SEAL)
        elif act is not None:
            raise SovereigntyError('non-executing stance must not supply an act')
        decision = Decision(env.owner, env.tick, stance, env, permit,
                            held_plan, refused, note, _seal=_SEAL)
        self._spent = True
        return decision


@dataclass(frozen=True)
class WorldFrame:
    """Minimal whole-world snapshot for independent non-prescriptive verification."""
    tick: int
    rows: tuple[str, ...]
    bodies: tuple[Body, ...]
    deliveries: tuple[Delivery, ...] = ()

    def __post_init__(self):
        if (not natural(self.tick) or not self.rows or not labels(self.rows)
                or any(len(r) != len(self.rows[0]) for r in self.rows)
                or type(self.bodies) is not tuple or any(type(b) is not Body for b in self.bodies)
                or type(self.deliveries) is not tuple
                or any(type(d) is not Delivery for d in self.deliveries)):
            raise SovereigntyError('invalid world frame')
        owners = [b.owner for b in self.bodies]
        places = [b.at for b in self.bodies]
        if len(set(owners)) != len(owners) or len(set(places)) != len(places):
            raise SovereigntyError('duplicate entity or colliding position')
        for b in self.bodies:
            x, y = b.at
            if not (0 <= x < len(self.rows[0]) and 0 <= y < len(self.rows)) or self.rows[y][x] in '#~T':
                raise SovereigntyError('body outside valid terrain')


@dataclass(frozen=True)
class SettlementOutcome:
    """Per-entity physical result submitted alongside a candidate next WorldFrame."""
    owner: str
    tick: int
    actual: Act | None
    outcome: str
    after: Body

    def __post_init__(self):
        if (not label(self.owner) or not natural(self.tick)
                or (self.actual is not None and type(self.actual) is not Act)
                or not label(self.outcome) or type(self.after) is not Body
                or self.after.owner != self.owner):
            raise SovereigntyError('invalid settlement outcome')


class KernelBoundary:
    """Mints sensory envelopes and linear decision caps without reading private minds."""
    @staticmethod
    def project_view(frame: WorldFrame, owner: str) -> View:
        if type(frame) is not WorldFrame:
            raise SovereigntyError('expected WorldFrame')
        by_owner = {b.owner: b for b in frame.bodies}
        if owner not in by_owner:
            raise SovereigntyError('unknown entity')
        body = by_owner[owner]
        others = tuple((b.at, b.owner if b.health else None) for b in frame.bodies if b.owner != owner)
        arrivals = tuple(d for d in frame.deliveries
                         if d.recipient == owner and d.arrived == frame.tick and d.phase == 'before')
        return sense(frame.tick, body, frame.rows, others, arrivals)

    @classmethod
    def mint_cap(cls, frame: WorldFrame, owner: str) -> DecisionCap:
        view = cls.project_view(frame, owner)
        if not view.body.health:
            raise SovereigntyError('inactive entity cannot receive a DecisionCap')
        env = OptionEnvelope(owner, frame.tick, view_digest(view), legal_options(view), _seal=_SEAL)
        return DecisionCap(env, _seal=_SEAL)


def _exact_body_fingerprint(body: Body) -> str:
    """Distinguish Python type aliases such as 0 vs False or 0 vs 0.0."""
    return _canonical_json({
        'owner': body.owner,
        'at': [body.at[0], body.at[1]],
        'readings': [[type(x).__name__, x] for x in body.readings],
        'bag': list(body.bag),
    })


class KernelLedger:
    """Non-prescriptive whole-frame validator (Type-I structural invariants only)."""
    @staticmethod
    def verify_frame(before: WorldFrame,
                     after: WorldFrame,
                     submissions: dict[str, Decision | SystemFault],
                     outcomes: dict[str, SettlementOutcome]) -> None:
        if (type(before) is not WorldFrame or type(after) is not WorldFrame
                or type(submissions) is not dict or type(outcomes) is not dict):
            raise SovereigntyError('invalid verification inputs')
        if after.tick != before.tick + 1:
            raise SovereigntyError('non-monotonic tick transition')
        if (len(before.rows), len(before.rows[0])) != (len(after.rows), len(after.rows[0])):
            raise SovereigntyError('changed grid dimensions')

        before_by = {b.owner: b for b in before.bodies}
        after_by = {b.owner: b for b in after.bodies}
        if before_by.keys() != after_by.keys():
            raise SovereigntyError('changed population roster')

        active = {k for k, b in before_by.items() if b.health > 0}
        inactive = set(before_by) - active

        # 1. Inactive entities must be completely untouched in value and exact type.
        for key in inactive:
            if key in submissions or key in outcomes:
                raise SovereigntyError('inactive entity cannot submit decision or receipt')
            if _exact_body_fingerprint(before_by[key]) != _exact_body_fingerprint(after_by[key]):
                raise SovereigntyError('inactive entity record mutated')

        # 2. Full-roster coverage for all living entities (including silent/unvisited ones).
        if set(submissions) != active:
            raise SovereigntyError('incomplete or foreign decision roster')

        # 3. Fault-as-halt (D12): ANY SystemFault halts the entire frame before commit.
        faults = []
        for key, sub in sorted(submissions.items()):
            if type(sub) is SystemFault:
                if (sub.owner, sub.tick) != (key, before.tick):
                    raise SovereigntyError('foreign or mistimed fault')
                faults.append(sub)
        if faults:
            raise BoundaryHalt(tuple(faults))

        if set(outcomes) != active:
            raise SovereigntyError('incomplete or foreign outcome roster')

        # 4. Per-entity capability, non-interference, and anti-truncation verification.
        #    Notice: we NEVER check whether the entity "should" have adopted, deferred,
        #    refused, or abstained — only that the option space was intact and capability valid!
        permits: dict[str, Permit | None] = {}
        for key in sorted(active):
            dec = submissions[key]
            if type(dec) is not Decision or dec._seal is not _SEAL:
                raise SovereigntyError('unsealed or invalid decision submission')
            if (dec.owner, dec.tick) != (key, before.tick):
                raise SovereigntyError('foreign or mistimed decision')
            expected_view = KernelBoundary.project_view(before, key)
            expected_hash = view_digest(expected_view)
            expected_opts = legal_options(expected_view)
            if dec.envelope.view_hash != expected_hash:
                raise SovereigntyError('sensory boundary mismatch (possible leakage)')
            if dec.envelope.legal_acts != expected_opts:
                raise SovereigntyError('option space truncated or tampered')
            permits[key] = dec.permit

            res = outcomes[key]
            if type(res) is not SettlementOutcome or (res.owner, res.tick) != (key, before.tick):
                raise SovereigntyError('unbound settlement outcome')
            if res.after != after_by[key]:
                raise SovereigntyError('post-frame body disagrees with receipt')
            # Execution may only run a permitted act (or None if non-executing stance / blocked).
            if dec.permit is None:
                if res.actual is not None:
                    raise SovereigntyError('unpermitted action executed')
            else:
                if res.actual is not None and res.actual != dec.permit.act:
                    raise SovereigntyError('executed action differs from permit')

        # 5. Physical conservation & mutual contemporaneous social consent (D07).
        #    Verify no fruit duplication or unilateral transfer.
        claimed_tiles: set[Point] = set()
        occupied_before = {b.at for b in before.bodies}
        for key in sorted(active):
            res = outcomes[key]
            act = res.actual
            b_pre = before_by[key]
            b_post = after_by[key]
            if act is None:
                if res.outcome != 'still' or b_post.at != b_pre.at or Counter(b_post.bag) != Counter(b_pre.bag):
                    raise SovereigntyError('passive step altered position or inventory')
                continue
            if act.verb in ('give', 'take'):
                if res.outcome in ('gave', 'received'):
                    peer = act.peer
                    p_dec = submissions.get(peer)
                    p_res = outcomes.get(peer)
                    reciprocal = 'take' if act.verb == 'give' else 'give'
                    recip_out = 'received' if act.verb == 'give' else 'gave'
                    if (not isinstance(p_dec, Decision) or p_dec.permit is None
                            or p_dec.permit.act.verb != reciprocal or p_dec.permit.act.peer != key
                            or p_res is None or p_res.outcome != recip_out):
                        raise SovereigntyError('unilateral or mismatched social transfer')
                    delta_bag = Counter(b_pre.bag)
                    if res.outcome == 'gave':
                        if delta_bag['fruit'] < 1:
                            raise SovereigntyError('gave item not in inventory')
                        delta_bag['fruit'] -= 1
                    else:
                        delta_bag['fruit'] += 1
                    if Counter(b_post.bag) != +delta_bag:
                        raise SovereigntyError('inventory conservation violated in social transfer')
            elif act.verb in ('move', 'pick', 'cut', 'build', 'drink') and res.outcome != 'blocked':
                if act.target is None or act.target in claimed_tiles:
                    raise SovereigntyError('duplicate or untargeted spatial claim')
                if act.verb == 'move' and act.target in occupied_before:
                    raise SovereigntyError('moved into occupied cell')
                claimed_tiles.add(act.target)
