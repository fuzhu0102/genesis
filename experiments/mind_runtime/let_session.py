"""Logical Execution Time (LET) cross-tick deliberation session (Henzinger et al. 2003).

Redesigned from first principles after PR #58 architectural review:
- Strictly separates engineering compute-budget exhaustion (`paused_budget_exhausted`) from
  genuine cognitive completion (`completed`) and voluntary yielding (`yielded`). Exhausting
  `budget_steps` without explicit `completed=True` NEVER records `completed`!
- A `paused_budget_exhausted` session preserves exact incomplete progress and can resume via
  `extend_budget(session, additional_steps)` when new logical quanta are allocated.
- Incoming world updates (deliveries, visible changes, receipt deltas) are attached strictly
  as informational premise updates — NEVER canceling the session or deciding for the entity.
"""
from dataclasses import dataclass, replace
import json

try:
    from .handoff import (
        Cell,
        DeliberationStatus,
        Delivery,
        HandoffError,
        HostFault,
        Observation,
        PersonalReceipt,
        canonical_json,
        is_sha256_hex,
        label,
        natural,
        point,
        view_digest,
    )
except ImportError:
    from handoff import (
        Cell,
        DeliberationStatus,
        Delivery,
        HandoffError,
        HostFault,
        Observation,
        PersonalReceipt,
        canonical_json,
        is_sha256_hex,
        label,
        natural,
        point,
        view_digest,
    )

SESSION_STATES = frozenset({'in_progress', 'paused_budget_exhausted', 'completed', 'yielded'})
PREMISE_UPDATE_KINDS = frozenset({
    'delivery',
    'body_change',
    'visible_change',
    'receipt_delivery',
    'receipt_delta',
})


def _reject_json_constant(token: str):
    raise HandoffError(f'non-finite JSON constant rejected: {token}')


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    out: dict[str, object] = {}
    for k, v in pairs:
        if k in out:
            raise HandoffError(f'duplicate JSON key: {k}')
        out[k] = v
    return out


def _valid_readings(readings) -> bool:
    return type(readings) is tuple and len(readings) == 4 and all(natural(x) for x in readings)


def _valid_cells(cells) -> bool:
    if type(cells) is not tuple:
        return False
    for cell in cells:
        if type(cell) is not tuple or len(cell) != 3:
            return False
        at, tile, key = cell
        if (not point(at) or type(tile) is not str or len(tile) != 1
                or (key is not None and type(key) is not str)):
            return False
    return True


@dataclass(frozen=True)
class PremiseUpdate:
    """Factual world change arriving mid-thought; informational only, never an order."""
    tick: int
    kind: str
    summary: str
    ref_id: str = ''

    def __post_init__(self):
        if (not natural(self.tick) or self.kind not in PREMISE_UPDATE_KINDS
                or not label(self.summary) or type(self.ref_id) is not str
                or (self.ref_id != '' and not label(self.ref_id))):
            raise HandoffError('invalid premise update')


@dataclass(frozen=True)
class ThoughtSession:
    """Serializable cross-tick explicit thinking state owned strictly by one entity."""
    owner: str
    session_id: str
    matter_id: str
    started_tick: int
    premise_tick: int
    premise_view_hash: str
    logical_step: int
    budget_steps: int
    status: str = 'in_progress'
    last_tick: int | None = None
    notes: tuple[str, ...] = ()
    incoming_updates: tuple[PremiseUpdate, ...] = ()

    def __post_init__(self):
        if self.last_tick is None:
            object.__setattr__(self, 'last_tick', self.premise_tick)
        if (not label(self.owner) or not label(self.session_id) or not label(self.matter_id)
                or not natural(self.started_tick) or not natural(self.premise_tick)
                or not natural(self.last_tick)
                or not (self.started_tick <= self.premise_tick <= self.last_tick)
                or not is_sha256_hex(self.premise_view_hash)
                or not natural(self.logical_step) or not natural(self.budget_steps)
                or self.budget_steps < 1 or self.logical_step > self.budget_steps
                or self.status not in SESSION_STATES
                or (self.status == 'in_progress' and self.logical_step == self.budget_steps)
                or (self.status == 'paused_budget_exhausted' and self.logical_step != self.budget_steps)
                or (self.status == 'completed' and self.logical_step == 0)
                or type(self.notes) is not tuple or any(type(n) is not str for n in self.notes)
                or type(self.incoming_updates) is not tuple
                or any(type(u) is not PremiseUpdate for u in self.incoming_updates)):
            raise HandoffError('invalid thought session')
        prev_u_tick = self.started_tick
        for u in self.incoming_updates:
            if u.tick < prev_u_tick or u.tick > self.last_tick:
                raise HandoffError('out-of-range or non-monotonic premise update tick')
            prev_u_tick = u.tick


@dataclass(frozen=True)
class QuantumResult:
    """Deterministic output of one logical deliberation quantum."""
    note: str
    completed: bool = False
    yielded: bool = False

    def __post_init__(self):
        if (type(self.note) is not str or type(self.completed) is not bool
                or type(self.yielded) is not bool or (self.completed and self.yielded)):
            raise HandoffError('invalid quantum result')


def to_deliberation_status(session: ThoughtSession) -> DeliberationStatus:
    """Pure lossless bridge from ThoughtSession to handoff.DeliberationStatus."""
    if type(session) is not ThoughtSession:
        raise HandoffError('expected ThoughtSession')
    return DeliberationStatus(
        status=session.status,
        session_id=session.session_id,
        logical_step=session.logical_step,
        premise_tick=session.premise_tick,
    )


def start_session(owner: str, session_id: str, matter_id: str,
                  obs: Observation, budget_steps: int) -> ThoughtSession:
    if type(obs) is not Observation or obs.body.owner != owner:
        raise HandoffError('unbound observation for session start')
    return ThoughtSession(
        owner=owner, session_id=session_id, matter_id=matter_id,
        started_tick=obs.tick, premise_tick=obs.tick,
        premise_view_hash=view_digest(obs),
        logical_step=0, budget_steps=budget_steps,
        status='in_progress', last_tick=obs.tick,
    )


def extend_budget(session: ThoughtSession, additional_steps: int) -> ThoughtSession:
    """Allocate additional logical quanta to an incomplete or paused session."""
    if type(session) is not ThoughtSession or type(additional_steps) is not int or additional_steps < 1:
        raise HandoffError('invalid budget extension')
    if session.status not in ('in_progress', 'paused_budget_exhausted'):
        raise HandoffError('cannot extend budget of completed or yielded session')
    return replace(
        session,
        budget_steps=session.budget_steps + additional_steps,
        status='in_progress',
    )


def record_mid_thought_updates(
    session: ThoughtSession,
    obs: Observation,
    prior_body_readings: tuple[int, int, int, int] | None = None,
    prior_cells: tuple[Cell, ...] | None = None,
    receipt: PersonalReceipt | None = None,
) -> ThoughtSession:
    """Attach new world arrivals, physiological changes, visible changes, or receipt facts.

    Applies to both 'in_progress' and 'paused_budget_exhausted' incomplete sessions without
    ever auto-completing, auto-canceling, or deciding for the entity.
    """
    if type(session) is not ThoughtSession or type(obs) is not Observation:
        raise HandoffError('invalid update inputs')
    if session.owner != obs.body.owner or obs.tick < session.last_tick:
        raise HandoffError('foreign or backward observation')
    if prior_body_readings is not None and not _valid_readings(prior_body_readings):
        raise HandoffError('invalid prior_body_readings')
    if prior_cells is not None and not _valid_cells(prior_cells):
        raise HandoffError('invalid prior_cells')
    if receipt is not None:
        if type(receipt) is not PersonalReceipt or receipt.owner != session.owner:
            raise HandoffError('invalid or foreign personal receipt')
        if receipt.tick < session.started_tick or receipt.tick > obs.tick:
            raise HandoffError('receipt tick outside session window')
    if session.status not in ('in_progress', 'paused_budget_exhausted'):
        return session

    seen_refs = {(u.tick, u.kind, u.ref_id, u.summary) for u in session.incoming_updates}
    added = list(session.incoming_updates)
    last_recorded = added[-1].tick if added else session.started_tick

    def _append(tick: int, kind: str, summary: str, ref_id: str = '') -> None:
        nonlocal last_recorded
        key = (tick, kind, ref_id, summary)
        if key in seen_refs:
            return
        if tick < last_recorded:
            raise HandoffError('out-of-order premise update')
        added.append(PremiseUpdate(tick, kind, summary, ref_id))
        seen_refs.add(key)
        last_recorded = tick

    if receipt is not None:
        for d in receipt.arrivals:
            _append(receipt.tick, 'receipt_delivery', f'{d.speaker}:{d.words}', d.msg_id)
        if any(x != 0 for x in receipt.delta) or receipt.stock or receipt.shift != (0, 0):
            summary = f'outcome={receipt.outcome};delta={receipt.delta};stock={receipt.stock};shift={receipt.shift}'
            _append(receipt.tick, 'receipt_delta', summary)

    for d in obs.arrivals:
        if type(d) is Delivery:
            _append(obs.tick, 'delivery', f'{d.speaker}:{d.words}', d.msg_id)

    if prior_body_readings is not None and obs.body.readings != prior_body_readings:
        _append(obs.tick, 'body_change', f'readings:{prior_body_readings}->{obs.body.readings}')

    if prior_cells is not None:
        old_map = {at: (tile, key) for at, tile, key in prior_cells}
        for at, tile, key in obs.cells:
            if at in old_map and old_map[at] != (tile, key):
                _append(obs.tick, 'visible_change', f'cell{at}:{old_map[at]}->{(tile, key)}')

    return replace(session, last_tick=obs.tick, incoming_updates=tuple(added))


def advance_quantum(session: ThoughtSession, tick: int,
                    step_output: QuantumResult | HostFault) -> ThoughtSession | HostFault:
    """Advance an in-progress ThoughtSession by exactly one deterministic logical quantum.

    CRITICAL: Exhausting `budget_steps` without `step_output.completed=True` records
    `'paused_budget_exhausted'` (incomplete!), NEVER `'completed'`.
    """
    if type(session) is not ThoughtSession or not natural(tick) or tick < session.last_tick:
        raise HandoffError('invalid or backward quantum advance inputs')
    if type(step_output) is HostFault:
        if (step_output.owner, step_output.tick) != (session.owner, tick):
            raise HandoffError('foreign or mistimed fault')
        return step_output
    if type(step_output) is not QuantumResult:
        raise HandoffError('expected QuantumResult or HostFault')
    if session.status != 'in_progress':
        raise HandoffError('cannot advance non-active session')
    next_step = session.logical_step + 1
    if next_step > session.budget_steps:
        raise HandoffError('exceeded logical budget steps')
    if step_output.yielded:
        next_status = 'yielded'
    elif step_output.completed:
        next_status = 'completed'
    elif next_step == session.budget_steps:
        next_status = 'paused_budget_exhausted'
    else:
        next_status = 'in_progress'
    return replace(
        session,
        logical_step=next_step,
        status=next_status,
        last_tick=tick,
        notes=(*session.notes, step_output.note) if step_output.note else session.notes,
    )


def encode_session(session: ThoughtSession) -> str:
    """Canonical serialization for D06 pause/speed invariance."""
    if type(session) is not ThoughtSession:
        raise HandoffError('expected ThoughtSession')
    return canonical_json({
        'owner': session.owner,
        'session_id': session.session_id,
        'matter_id': session.matter_id,
        'started_tick': session.started_tick,
        'premise_tick': session.premise_tick,
        'premise_view_hash': session.premise_view_hash,
        'logical_step': session.logical_step,
        'budget_steps': session.budget_steps,
        'status': session.status,
        'last_tick': session.last_tick,
        'notes': list(session.notes),
        'incoming_updates': [
            {'tick': u.tick, 'kind': u.kind, 'summary': u.summary, 'ref_id': u.ref_id}
            for u in session.incoming_updates
        ],
    })


_SESSION_KEYS = frozenset({
    'owner', 'session_id', 'matter_id', 'started_tick', 'premise_tick',
    'premise_view_hash', 'logical_step', 'budget_steps', 'status',
    'last_tick', 'notes', 'incoming_updates',
})
_UPDATE_KEYS = frozenset({'tick', 'kind', 'summary', 'ref_id'})


def decode_session(raw: str) -> ThoughtSession:
    if type(raw) is not str:
        raise HandoffError('encoded session must be str')
    try:
        data = json.loads(
            raw,
            parse_constant=_reject_json_constant,
            object_pairs_hook=_reject_duplicate_keys,
        )
    except HandoffError:
        raise
    except (ValueError, TypeError) as exc:
        raise HandoffError(f'malformed session JSON: {exc}') from exc
    if type(data) is not dict or set(data) != _SESSION_KEYS:
        raise HandoffError('invalid session schema keys')
    raw_notes = data['notes']
    raw_updates = data['incoming_updates']
    if type(raw_notes) is not list or type(raw_updates) is not list:
        raise HandoffError('notes and incoming_updates must be JSON arrays')
    updates: list[PremiseUpdate] = []
    for item in raw_updates:
        if type(item) is not dict or set(item) != _UPDATE_KEYS:
            raise HandoffError('invalid premise update schema')
        updates.append(PremiseUpdate(
            tick=item['tick'],
            kind=item['kind'],
            summary=item['summary'],
            ref_id=item['ref_id'],
        ))
    return ThoughtSession(
        owner=data['owner'],
        session_id=data['session_id'],
        matter_id=data['matter_id'],
        started_tick=data['started_tick'],
        premise_tick=data['premise_tick'],
        premise_view_hash=data['premise_view_hash'],
        logical_step=data['logical_step'],
        budget_steps=data['budget_steps'],
        status=data['status'],
        last_tick=data['last_tick'],
        notes=tuple(raw_notes),
        incoming_updates=tuple(updates),
    )
