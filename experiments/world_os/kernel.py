"""Thin deterministic WorldKernel, non-prescriptive WorldLedger, and BoundaryStop (#50).

Stage 1 kernel only:
- No cognitive controller, no closed-loop clock driver, no rollback/resurrect API.
- Treats per-entity private_blob as strictly opaque bytes committed atomically with WorldState.
- Verifies ONLY 6 Type-I objective invariants (physics, non-interference, anti-truncation,
  capability/mutual-consent lineage, full-roster & inactive immutability, fault-as-halt).
"""
import base64
from collections import Counter
from dataclasses import asdict, dataclass, replace
import json
from pathlib import Path
import sqlite3
from threading import Condition, Event

from protocol import (
    ALL_VERBS,
    BoundaryHalt,
    Body,
    DecisionCap,
    Delivery,
    GENESIS_HASH,
    HostFault,
    Observation,
    Point,
    ProtocolError,
    Receipt,
    TurnCommit,
    TurnInput,
    _SEAL,
    _mint_cap,
    _mint_envelope,
    canonical_json,
    footprint,
    is_sha256_hex,
    labels,
    legal_actions,
    natural,
    view_digest,
    vision_radius,
    Act,
)

TERRAIN = frozenset('.#~*+T=!')
SUCCESS_MAP = {
    'move': 'moved', 'pick': 'picked', 'drink': 'drank', 'eat': 'ate',
    'rest': 'rested', 'wait': 'still', 'build': 'built', 'cut': 'cut',
    'offer': 'offered', 'give': 'gave', 'take': 'received',
}
TILE_EFFECT = {'picked': ('*', '+'), 'built': ('~', '='), 'cut': ('T', '.'), 'drank': ('~', '~')}
GOODS_EFFECT = {'picked': ('fruit', 1), 'received': ('fruit', 1), 'gave': ('fruit', -1),
                'ate': ('fruit', -1), 'built': ('wood', -1), 'cut': ('wood', 1)}


def _dist(a: Point, b: Point) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


@dataclass(frozen=True)
class WorldState:
    """Whole-world atomic snapshot including opaque per-entity private checkpoints."""
    tick: int
    rows: tuple[str, ...]
    bodies: tuple[Body, ...]
    inbox: tuple[Delivery, ...] = ()
    delivered_ids: tuple[str, ...] = ()
    state_hashes: tuple[tuple[str, str], ...] = ()
    private_blobs: tuple[tuple[str, bytes], ...] = ()

    def __post_init__(self):
        if (not natural(self.tick) or not self.rows or not labels(self.rows)
                or any(len(r) != len(self.rows[0]) for r in self.rows)
                or (set(''.join(self.rows)) - TERRAIN)
                or type(self.bodies) is not tuple or any(type(b) is not Body for b in self.bodies)
                or type(self.inbox) is not tuple or any(type(d) is not Delivery for d in self.inbox)
                or not labels(self.delivered_ids) or len(set(self.delivered_ids)) != len(self.delivered_ids)):
            raise ProtocolError('invalid world state')
        owners = [b.owner for b in self.bodies]
        places = [b.at for b in self.bodies]
        if len(set(owners)) != len(owners) or len(set(places)) != len(places):
            raise ProtocolError('duplicate entity or colliding position')
        for b in self.bodies:
            x, y = b.at
            if not (0 <= x < len(self.rows[0]) and 0 <= y < len(self.rows)) or self.rows[y][x] in '#~T':
                raise ProtocolError('body outside valid terrain')
        seen_in = set()
        delivered = set(self.delivered_ids)
        for d in self.inbox:
            if d.msg_id in seen_in or d.msg_id in delivered:
                raise ProtocolError('duplicate or replayed inbox msg_id')
            seen_in.add(d.msg_id)
        expected_owners = tuple(sorted(owners))
        if not self.state_hashes:
            object.__setattr__(self, 'state_hashes', tuple((k, GENESIS_HASH) for k in expected_owners))
        if not self.private_blobs:
            object.__setattr__(self, 'private_blobs', tuple((k, b'') for k in expected_owners))
        if (type(self.state_hashes) is not tuple or len(self.state_hashes) != len(expected_owners)
                or tuple(k for k, _ in self.state_hashes) != expected_owners
                or any(not is_sha256_hex(h) for _, h in self.state_hashes)):
            raise ProtocolError('invalid state_hashes table')
        if (type(self.private_blobs) is not tuple or len(self.private_blobs) != len(expected_owners)
                or tuple(k for k, _ in self.private_blobs) != expected_owners
                or any(type(blob) is not bytes for _, blob in self.private_blobs)):
            raise ProtocolError('invalid private_blobs table')

    def body_map(self) -> dict[str, Body]:
        return {b.owner: b for b in self.bodies}

    def hash_map(self) -> dict[str, str]:
        return dict(self.state_hashes)

    def blob_map(self) -> dict[str, bytes]:
        return dict(self.private_blobs)


def living_roster(world: WorldState) -> tuple[str, ...]:
    return tuple(sorted(b.owner for b in world.bodies if b.health > 0))


def encode_world(world: WorldState) -> str:
    """Canonical whole-world serialization preserving opaque private_blobs and exact types."""
    if type(world) is not WorldState:
        raise ProtocolError('expected WorldState')
    payload = {
        'tick': world.tick,
        'rows': list(world.rows),
        'bodies': [asdict(b) for b in world.bodies],
        'inbox': [asdict(d) for d in world.inbox],
        'delivered_ids': list(world.delivered_ids),
        'state_hashes': [[k, h] for k, h in world.state_hashes],
        'private_blobs': [[k, base64.b64encode(blob).decode('ascii')] for k, blob in world.private_blobs],
    }
    return canonical_json(payload)


def decode_world(raw: str) -> WorldState:
    """Strict whole-world decoder for offline serialization/pause invariance checks."""
    data = json.loads(raw)
    bodies = tuple(
        Body(b['owner'], tuple(b['at']), b['hunger'], b['thirst'], b['tired'], b['health'], tuple(b['bag']))
        for b in data['bodies']
    )
    inbox = tuple(Delivery(**d) for d in data['inbox'])
    state_hashes = tuple((k, h) for k, h in data['state_hashes'])
    private_blobs = tuple((k, base64.b64decode(v.encode('ascii'))) for k, v in data['private_blobs'])
    return WorldState(data['tick'], tuple(data['rows']), bodies, inbox,
                      tuple(data['delivered_ids']), state_hashes, private_blobs)


def project_obs(world: WorldState, owner: str) -> Observation:
    """Pure local projection. Never reads private_blobs, state_hashes, or unseen regions."""
    if type(world) is not WorldState:
        raise ProtocolError('expected WorldState')
    by_owner = world.body_map()
    if owner not in by_owner:
        raise ProtocolError('unknown entity')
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


def mint_turn(world: WorldState, owner: str) -> TurnInput:
    """Issue a read-only TurnInput with unpruned OptionEnvelope and linear DecisionCap."""
    obs = project_obs(world, owner)
    if not obs.body.health:
        raise ProtocolError('inactive entity cannot receive a DecisionCap')
    env = _mint_envelope(obs)
    cap = _mint_cap(env, world.hash_map()[owner])
    return TurnInput(obs, env, cap)


def settle(world: WorldState,
           submissions: dict[str, TurnCommit | HostFault]) -> tuple[WorldState, dict[str, Receipt]]:
    """Pure deterministic simultaneous adjudication over submitted commits."""
    if type(world) is not WorldState or type(submissions) is not dict:
        raise ProtocolError('invalid settlement inputs')
    active = living_roster(world)
    if set(submissions) != set(active):
        raise ProtocolError('incomplete or foreign submission roster')

    faults = []
    for key in active:
        sub = submissions[key]
        if type(sub) is HostFault:
            if (sub.owner, sub.tick) != (key, world.tick):
                raise ProtocolError('foreign or mistimed fault')
            faults.append(sub)
    if faults:
        raise BoundaryHalt(tuple(faults))

    bodies = world.body_map()
    prev_hashes = world.hash_map()
    for key in active:
        sub = submissions[key]
        if type(sub) is not TurnCommit or sub._seal is not _SEAL:
            raise ProtocolError('unsealed or invalid turn commit')
        if (sub.owner, sub.tick, sub.prev_state_hash) != (key, world.tick, prev_hashes[key]):
            raise ProtocolError('foreign, mistimed, or stale commit')
        obs = project_obs(world, key)
        if sub.envelope.view_hash != view_digest(obs) or sub.envelope.legal_acts != legal_actions(obs):
            raise ProtocolError('sensory mismatch or truncated options')

    grid = [list(r) for r in world.rows]
    occupied = {b.at for b in world.bodies}
    acts = {k: (submissions[k].permit.act if submissions[k].permit is not None else None) for k in active}
    pivot = world.tick % max(len(active), 1)
    order = active[pivot:] + active[:pivot]
    claimed: set[Point] = set()
    new_deliveries: list[Delivery] = []
    after_bodies: dict[str, Body] = {}
    outcomes: dict[str, str] = {}

    for key in order:
        b = bodies[key]
        act = acts[key]
        at, bag = b.at, list(b.bag)
        outcome = 'still'
        if act is not None:
            verb = act.verb
            outcome = 'blocked'
            if verb == 'wait':
                outcome = 'still'
            elif verb == 'rest':
                outcome = 'rested'
            elif verb == 'eat' and 'fruit' in bag:
                bag.remove('fruit')
                outcome = 'ate'
            elif verb in ('offer', 'give', 'take'):
                other = bodies.get(act.peer)
                if other and other.health > 0 and 0 < _dist(at, other.at) <= vision_radius(world.tick):
                    partner = acts.get(act.peer)
                    if verb == 'offer' and 'fruit' in bag:
                        new_deliveries.append(Delivery(
                            msg_id=f't{world.tick}:{key}->{act.peer}:offer',
                            speaker=key, recipient=act.peer, words='offer:fruit',
                            sent=world.tick, arrived=world.tick + 1, phase='before',
                        ))
                        outcome = 'offered'
                    elif partner is not None and partner.peer == key:
                        if verb == 'give' and partner.verb == 'take' and 'fruit' in bag:
                            bag.remove('fruit')
                            outcome = 'gave'
                        elif verb == 'take' and partner.verb == 'give' and 'fruit' in other.bag:
                            bag.append('fruit')
                            outcome = 'received'
            elif act.target is not None and act.target not in claimed and _dist(at, act.target) <= 1:
                x, y = act.target
                if 0 <= x < len(grid[0]) and 0 <= y < len(grid):
                    tile = world.rows[y][x]
                    if verb == 'move' and tile not in '#~T' and act.target not in occupied:
                        at, outcome = act.target, 'moved'
                    elif verb == 'pick' and tile == '*':
                        grid[y][x] = '+'
                        bag.append('fruit')
                        outcome = 'picked'
                    elif verb == 'drink' and tile == '~':
                        outcome = 'drank'
                    elif verb == 'cut' and tile == 'T':
                        grid[y][x] = '.'
                        bag.append('wood')
                        outcome = 'cut'
                    elif verb == 'build' and tile == '~' and 'wood' in bag:
                        grid[y][x] = '='
                        bag.remove('wood')
                        outcome = 'built'
                    if outcome != 'blocked':
                        claimed.add(act.target)

        hunger = max(0, b.hunger + int(world.tick % 4 == 3) - 7 * (outcome == 'ate'))
        thirst = max(0, b.thirst + int(world.tick % 3 == 2) - 8 * (outcome == 'drank'))
        effort = int(act is not None and act.verb not in ('wait', 'rest', 'offer'))
        tired = max(0, b.tired + effort - 4 * (outcome == 'rested'))
        damage = int(max(hunger, thirst) >= 12) + int(grid[at[1]][at[0]] == '!')
        after_bodies[key] = replace(b, at=at, bag=tuple(bag), hunger=hunger, thirst=thirst,
                                    tired=tired, health=max(0, b.health - damage))
        outcomes[key] = outcome

    # Distant and local plant regeneration happens regardless of any observer's gaze.
    if world.tick % 4 == 3:
        for y, row in enumerate(world.rows):
            for x, tile in enumerate(row):
                if tile == '+':
                    grid[y][x] = '*'

    consumed_ids = tuple(sorted(
        d.msg_id for d in world.inbox
        if d.arrived == world.tick and d.phase == 'before' and d.recipient in active
    ))
    consumed_set = set(consumed_ids)
    next_inbox = tuple(sorted(
        (*(d for d in world.inbox if d.msg_id not in consumed_set), *new_deliveries),
        key=lambda d: (d.arrived, d.msg_id),
    ))
    next_delivered = tuple(sorted((*world.delivered_ids, *consumed_ids)))
    next_bodies = tuple(after_bodies[b.owner] if b.owner in after_bodies else b for b in world.bodies)
    next_hashes = tuple(
        (k, submissions[k].state_hash if k in submissions else h)
        for k, h in world.state_hashes
    )
    next_blobs = tuple(
        (k, submissions[k].private_blob if k in submissions else blob)
        for k, blob in world.private_blobs
    )
    next_world = WorldState(world.tick + 1, tuple(''.join(r) for r in grid), next_bodies,
                            next_inbox, next_delivered, next_hashes, next_blobs)
    receipts = {
        k: Receipt(world.tick, k, acts[k], outcomes[k], after_bodies[k])
        for k in active
    }
    return next_world, receipts


def _body_type_fingerprint(b: Body) -> str:
    return canonical_json({
        'owner': b.owner,
        'at': [b.at[0], b.at[1]],
        'readings': [[type(x).__name__, x] for x in b.readings],
        'bag': list(b.bag),
    })


def verify_transition(before: WorldState,
                      after: WorldState,
                      submissions: dict[str, TurnCommit | HostFault],
                      receipts: dict[str, Receipt]) -> None:
    """Non-prescriptive Type-I whole-frame verification.

    Never reads private_blob contents and never prescribes which stance/act an entity ought
    to pick. Enforces only the 6 objective invariants of #50.
    """
    if (type(before) is not WorldState or type(after) is not WorldState
            or type(submissions) is not dict or type(receipts) is not dict):
        raise ProtocolError('invalid verification inputs')
    if after.tick != before.tick + 1:
        raise ProtocolError('non-monotonic tick')
    if (len(before.rows), len(before.rows[0])) != (len(after.rows), len(after.rows[0])):
        raise ProtocolError('changed grid dimensions')

    b_before, b_after = before.body_map(), after.body_map()
    if b_before.keys() != b_after.keys():
        raise ProtocolError('changed population roster')

    active = living_roster(before)
    active_set = set(active)
    inactive = set(b_before) - active_set

    # Invariant 1: Inactive entities are untouched in body, exact types, hash, and opaque blob.
    h_before, h_after = before.hash_map(), after.hash_map()
    blob_before, blob_after = before.blob_map(), after.blob_map()
    for key in inactive:
        if key in submissions or key in receipts:
            raise ProtocolError('inactive entity cannot submit or receive receipt')
        if (_body_type_fingerprint(b_before[key]) != _body_type_fingerprint(b_after[key])
                or h_before[key] != h_after[key] or blob_before[key] != blob_after[key]):
            raise ProtocolError('inactive entity record mutated')

    # Invariant 2: Full living roster coverage & Fault-as-Halt (D12).
    if set(submissions) != active_set:
        raise ProtocolError('incomplete or foreign submission roster')
    faults = []
    for key in active:
        sub = submissions[key]
        if type(sub) is HostFault:
            if (sub.owner, sub.tick) != (key, before.tick):
                raise ProtocolError('foreign or mistimed fault')
            faults.append(sub)
    if faults:
        raise BoundaryHalt(tuple(faults))
    if set(receipts) != active_set:
        raise ProtocolError('incomplete or foreign receipt roster')

    # Invariant 3: Non-interference, anti-truncation, capability lineage & state_hash chain.
    priority = {k: (i - before.tick) % len(active) for i, k in enumerate(active)}
    occupied = {b.at for b in before.bodies}
    claimed: dict[Point, int] = {}
    displaced: list[tuple[Point, int]] = []
    tile_changes: dict[Point, str] = {}
    expected_new_offers: set[Delivery] = set()

    for key in active:
        dec = submissions[key]
        rec = receipts[key]
        if type(dec) is not TurnCommit or dec._seal is not _SEAL:
            raise ProtocolError('unsealed or invalid turn commit')
        if (dec.owner, dec.tick, dec.prev_state_hash) != (key, before.tick, h_before[key]):
            raise ProtocolError('foreign, mistimed, or broken hash chain')
        if h_after[key] != dec.state_hash or blob_after[key] != dec.private_blob:
            raise ProtocolError('post-frame private checkpoint disagrees with commit')
        obs = project_obs(before, key)
        if dec.envelope.view_hash != view_digest(obs):
            raise ProtocolError('sensory boundary mismatch (possible leakage)')
        if dec.envelope.legal_acts != legal_actions(obs):
            raise ProtocolError('option space truncated or tampered')

        if type(rec) is not Receipt or (rec.owner, rec.tick) != (key, before.tick):
            raise ProtocolError('unbound receipt')
        if rec.after != b_after[key]:
            raise ProtocolError('post-frame body disagrees with receipt')

        permitted_act = dec.permit.act if dec.permit is not None else None
        if rec.actual != permitted_act:
            raise ProtocolError('executed action disagrees with permit')

        # Invariant 4 & 5: Physical conservation, mutual social consent & contention witness.
        b_pre, b_post, out = b_before[key], b_after[key], rec.outcome
        act = rec.actual
        if act is None:
            if out != 'still' or b_post.at != b_pre.at or Counter(b_post.bag) != Counter(b_pre.bag):
                raise ProtocolError('passive step altered position or inventory')
        else:
            if act.verb not in ALL_VERBS:
                raise ProtocolError('unknown verb')
            if out != SUCCESS_MAP[act.verb] and not (out == 'blocked' and act.verb not in ('wait', 'rest')):
                raise ProtocolError('illegal outcome for verb')
            if act.verb in ('give', 'take'):
                peer = act.peer
                p_dec = submissions.get(peer)
                p_act = p_dec.permit.act if isinstance(p_dec, TurnCommit) and p_dec.permit else None
                giver = b_pre if act.verb == 'give' else b_before.get(peer)
                in_range = (peer in active_set and peer != key
                            and _dist(b_pre.at, b_before[peer].at) <= vision_radius(before.tick))
                matched = (in_range and p_act is not None and p_act.peer == key
                           and {act.verb, p_act.verb} == {'give', 'take'}
                           and giver is not None and 'fruit' in giver.bag)
                if (out != 'blocked') != matched:
                    raise ProtocolError('unilateral or mismatched social transfer')
            elif act.verb == 'offer':
                in_range = (act.peer in active_set and act.peer != key
                            and _dist(b_pre.at, b_before[act.peer].at) <= vision_radius(before.tick))
                if (out == 'offered') != (in_range and 'fruit' in b_pre.bag):
                    raise ProtocolError('invalid offer outcome')
                if out == 'offered':
                    expected_new_offers.add(Delivery(
                        msg_id=f't{before.tick}:{key}->{act.peer}:offer',
                        speaker=key, recipient=act.peer, words='offer:fruit',
                        sent=before.tick, arrived=before.tick + 1, phase='before',
                    ))
            elif act.verb == 'eat':
                if (out == 'ate') != ('fruit' in b_pre.bag):
                    raise ProtocolError('invalid eat outcome')
            elif act.target is not None:
                x, y = act.target
                in_bounds = (0 <= y < len(before.rows) and 0 <= x < len(before.rows[0])
                             and _dist(act.target, b_pre.at) <= 1)
                if not in_bounds:
                    raise ProtocolError('unreachable spatial target')
                tile = before.rows[y][x]
                if act.verb == 'move':
                    eligible = tile not in '#~T' and act.target not in occupied
                else:
                    eligible = (tile == TILE_EFFECT[SUCCESS_MAP[act.verb]][0]
                                and (act.verb != 'build' or 'wood' in b_pre.bag))
                if out != 'blocked':
                    if not eligible or act.target in claimed:
                        raise ProtocolError('invalid or duplicate spatial claim')
                    claimed[act.target] = priority[key]
                    if out in TILE_EFFECT:
                        tile_changes[act.target] = TILE_EFFECT[out][1]
                elif eligible:
                    displaced.append((act.target, priority[key]))

            expected_bag = Counter(b_pre.bag)
            if out in GOODS_EFFECT:
                item, delta = GOODS_EFFECT[out]
                expected_bag[item] += delta
            if Counter(b_post.bag) != +expected_bag:
                raise ProtocolError('inventory conservation violated')
            if b_post.at != (act.target if out == 'moved' else b_pre.at):
                raise ProtocolError('position transition mismatch')

        exp_hunger = max(0, b_pre.hunger + int(before.tick % 4 == 3) - 7 * (out == 'ate'))
        exp_thirst = max(0, b_pre.thirst + int(before.tick % 3 == 2) - 8 * (out == 'drank'))
        effort = int(act is not None and act.verb not in ('wait', 'rest', 'offer'))
        exp_tired = max(0, b_pre.tired + effort - 4 * (out == 'rested'))
        exp_dmg = int(max(exp_hunger, exp_thirst) >= 12) + int(before.rows[b_post.at[1]][b_post.at[0]] == '!')
        exp_health = max(0, b_pre.health - exp_dmg)
        if b_post.readings != (exp_hunger, exp_thirst, exp_tired, exp_health):
            raise ProtocolError('physiological transition mismatch')

    for target, rank in displaced:
        if target not in claimed or claimed[target] >= rank:
            raise ProtocolError('unjustified spatial blockage')

    for y, row in enumerate(before.rows):
        for x, tile in enumerate(row):
            default = '*' if tile == '+' and before.tick % 4 == 3 else tile
            if after.rows[y][x] != tile_changes.get((x, y), default):
                raise ProtocolError('terrain transition mismatch')

    consumed_ids = {
        d.msg_id for d in before.inbox
        if d.arrived == before.tick and d.phase == 'before' and d.recipient in active_set
    }
    expected_inbox = tuple(sorted(
        (*(d for d in before.inbox if d.msg_id not in consumed_ids), *expected_new_offers),
        key=lambda d: (d.arrived, d.msg_id),
    ))
    expected_delivered = tuple(sorted((*before.delivered_ids, *consumed_ids)))
    if after.inbox != expected_inbox or after.delivered_ids != expected_delivered:
        raise ProtocolError('delivery inbox or dedup ledger mismatch')


class BoundaryStop:
    """Out-of-band pause & latched stop gate at whole-frame boundaries."""
    def __init__(self):
        self._stop = Event()
        self._gate = Condition()
        self._paused = False
        self._arrived: int | None = None

    def pause(self):
        with self._gate:
            self._paused = True

    def release(self):
        with self._gate:
            self._paused = False
            self._gate.notify_all()

    def paused_at(self, timeout: float = 0) -> int | None:
        with self._gate:
            self._gate.wait_for(
                lambda: self._arrived is not None or not self._paused or self.requested(),
                timeout,
            )
            return self._arrived if self._paused and not self.requested() else None

    def checkpoint(self, tick: int = 0) -> bool:
        with self._gate:
            if self._paused and not self.requested():
                self._arrived = tick
                self._gate.notify_all()
                try:
                    self._gate.wait_for(lambda: not self._paused or self.requested())
                finally:
                    self._arrived = None
            return not self.requested()

    def request(self):
        with self._gate:
            self._stop.set()
            self._gate.notify_all()

    def requested(self) -> bool:
        return self._stop.is_set()


class WorldLedger:
    """Exclusive append-only SQLite ledger. No rollback, overwrite, or resurrection API."""
    rules = 'world-os-stage1'

    def __init__(self, path: Path, initial: WorldState):
        if type(initial) is not WorldState or initial.tick != 0:
            raise ProtocolError('expected tick-0 origin WorldState')
        path.touch(exist_ok=False)
        self._db = sqlite3.connect(path, isolation_level=None)
        try:
            self._db.execute('PRAGMA synchronous=FULL')
            with self._db:
                self._db.execute('BEGIN IMMEDIATE')
                self._db.execute(
                    'CREATE TABLE history('
                    'tick INTEGER PRIMARY KEY, '
                    'snapshot TEXT NOT NULL, '
                    'receipts TEXT NOT NULL)'
                )
                self._db.execute(
                    'INSERT INTO history VALUES(0, ?, ?)',
                    (encode_world(initial), canonical_json({'rules': self.rules})),
                )
        except BaseException:
            self._db.close()
            raise

    def append(self, before: WorldState, after: WorldState,
               submissions: dict[str, TurnCommit | HostFault],
               receipts: dict[str, Receipt]) -> None:
        verify_transition(before, after, submissions, receipts)
        rec_json = canonical_json({
            k: {
                'stance': submissions[k].stance,
                'actual': asdict(r.actual) if r.actual is not None else None,
                'outcome': r.outcome,
                'state_hash': submissions[k].state_hash,
            }
            for k, r in sorted(receipts.items())
        })
        before_json = encode_world(before)
        after_json = encode_world(after)
        with self._db:
            self._db.execute('BEGIN IMMEDIATE')
            head = self._db.execute(
                'SELECT tick, snapshot FROM history ORDER BY tick DESC LIMIT 1'
            ).fetchone()
            if head != (before.tick, before_json):
                raise ProtocolError('stale or mismatched parent snapshot')
            self._db.execute(
                'INSERT INTO history VALUES(?, ?, ?)',
                (after.tick, after_json, rec_json),
            )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self._db.close()
