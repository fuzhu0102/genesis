"""Conservative causal event-horizon, conflict adjudicator, and explicit reconsideration.

Implements Track 3 (W + S + D1) offline verification primitives:
- ``resolve_bridge_slot``: order-invariant simultaneous conflict resolution across BOTH
  bridge-arch conflicts (W1) and contentious Phase-2 resources (boat rental, shared stock,
  shared permit quotas), true causal precedence (W2), independent voyage cancellation &
  third-party rental (W3), non-leaking per-entity outcomes (W4), partial delivery +
  canonical-JSON idempotent op-id + revocation ordering (W5), and unblocked independent
  channel progression under scoped unknowns (W6).
- ``reconsideration_step`` (plus registration & audit helpers): explicit versioned
  reconsideration items covering R1-R8 with fail-closed continuity provenance, strict
  ``_UNSET`` override semantics (explicit ``None`` -> ``continuity_unproven``),
  epistemic provenance & temporal trigger gating, tightened state transitions, and
  separation of ``permit_granted=False`` vs ``execution_eligible``.
- ``safe_skip_until``: conservative earliest-event horizon across ALL causal sources,
  always stopping at overdue sources before any uncertainty fallback, validating all
  numeric/scope/boolean arguments, and falling back to tick-by-tick whenever coverage,
  impact scope, or earliest-tick bounds are unknown. Directly proves
  ``research/b02/sleep.md``'s overnight basin overflow and S3 warming-gear counterexamples.

Pure CPython 3.12+ standard library only. No closed-loop runner, no LLM calls,
no Frame 01 imports, and no hardcoded personal-decision overrides (D12).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from typing import Any, Mapping, Sequence

try:
    from .epistemic_matrix import UNKNOWN, FactStatus
except ImportError:  # pragma: no cover - direct script execution fallback
    from epistemic_matrix import UNKNOWN, FactStatus  # type: ignore[no-redef]


_UNSET = object()

_VALID_CLOCK_KINDS = frozenset({"world_tick", "owner_awake_tick"})
_VALID_TRIGGER_KINDS = frozenset({"time_window", "epistemic_fact"})
_VALID_EPISTEMIC_SOURCES = frozenset({"sensory_read", "receipt_read", "message_read"})


def _is_strict_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _require_int(val: object, name: str, *, min_value: int | None = None) -> int:
    if not _is_strict_int(val):
        raise TypeError(f"{name} must be a non-bool int, got {type(val).__name__}: {val!r}")
    assert isinstance(val, int)
    if min_value is not None and val < min_value:
        raise ValueError(f"{name} must be >= {min_value}, got {val}")
    return val


# ---------------------------------------------------------------------------
# Part 1: Bridge/Boat Conflict Adjudicator & Transfer Commit (W1-W6)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PermitRecord:
    """Scoped, time-bounded execution permit stored in shared world state."""

    permit_id: str
    issuer: str
    grantee: str
    action: str
    target_id: str
    max_qty: int
    remaining_qty: int
    valid_from: int
    valid_until: int
    revoked_at_tick: int | None = None

    def __post_init__(self) -> None:
        _require_int(self.max_qty, "max_qty", min_value=1)
        _require_int(self.remaining_qty, "remaining_qty", min_value=0)
        if self.remaining_qty > self.max_qty:
            raise ValueError(
                f"remaining_qty ({self.remaining_qty}) cannot exceed max_qty ({self.max_qty})."
            )
        _require_int(self.valid_from, "valid_from", min_value=0)
        _require_int(self.valid_until, "valid_until", min_value=0)
        if self.valid_from > self.valid_until:
            raise ValueError(
                f"valid_from ({self.valid_from}) cannot exceed valid_until ({self.valid_until})."
            )
        if self.revoked_at_tick is not None:
            _require_int(self.revoked_at_tick, "revoked_at_tick", min_value=0)

    def is_active_at(self, tick: int) -> tuple[bool, str]:
        _require_int(tick, "tick", min_value=0)
        if self.revoked_at_tick is not None and self.revoked_at_tick <= tick:
            return False, "blocked_permit_revoked"
        if tick < self.valid_from:
            return False, "blocked_permit_not_yet_valid"
        if tick > self.valid_until:
            return False, "blocked_permit_expired"
        return True, "active"


@dataclass(frozen=True)
class OpRecord:
    """Idempotent commit record keyed by ``(actor, op_id)``."""

    actor: str
    op_id: str
    payload_fingerprint: str
    status: str  # "committed" | "pending_unknown" | "blocked_*"
    committed_qty: int = 0
    cost_paid: int = 0
    visible_reason: str = ""

    def __post_init__(self) -> None:
        _require_int(self.committed_qty, "committed_qty", min_value=0)
        _require_int(self.cost_paid, "cost_paid", min_value=0)


@dataclass(frozen=True)
class BoatRecord:
    """Physical boat occupancy and voyage accounting (W3)."""

    boat_id: str
    holder: str | None
    voyage_status: str  # "planned" | "in_arch" | "cancelled_voluntarily" | "rented" | "completed"
    freight_paid_by: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class SlotState:
    """Snapshot of shared world state relevant to bridge/boat/transfer adjudication."""

    tick: int
    slot_id: str
    beam_lowered: bool = False
    occupying_boat: str | None = None
    channels: Mapping[str, str] = ()  # type: ignore[assignment]
    permits: Mapping[str, PermitRecord] = ()  # type: ignore[assignment]
    committed_ops: Mapping[tuple[str, str], OpRecord] = ()  # type: ignore[assignment]
    resources: Mapping[tuple[str, str], int] = ()  # type: ignore[assignment]
    damaged_resources: frozenset[tuple[str, str]] = frozenset()
    boats: Mapping[str, BoatRecord] = ()  # type: ignore[assignment]
    precondition_unknowns: Mapping[str, str] = ()  # type: ignore[assignment]

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)
        if not isinstance(self.beam_lowered, bool):
            raise TypeError("beam_lowered must be a bool.")
        if isinstance(self.channels, tuple):
            object.__setattr__(self, "channels", {})
        if isinstance(self.permits, tuple):
            object.__setattr__(self, "permits", {})
        if isinstance(self.committed_ops, tuple):
            object.__setattr__(self, "committed_ops", {})
        if isinstance(self.resources, tuple):
            object.__setattr__(self, "resources", {})
        if isinstance(self.boats, tuple):
            object.__setattr__(self, "boats", {})
        if isinstance(self.precondition_unknowns, tuple):
            object.__setattr__(self, "precondition_unknowns", {})
        for key, amount in self.resources.items():
            _require_int(amount, f"resources[{key!r}]", min_value=0)


@dataclass(frozen=True)
class SlotRequest:
    """Candidate action submitted for world adjudication at ``state.tick``."""

    actor: str
    op_id: str
    action: str  # lower_beam | enter_arch | transit_channel | transfer_resource | cancel_voyage | rent_boat | revoke_permit
    target_id: str
    permit_id: str | None = None
    qty: int = 1
    counterparty: str | None = None
    cost: int = 0

    def __post_init__(self) -> None:
        _require_int(self.qty, "qty", min_value=1)
        _require_int(self.cost, "cost", min_value=0)

    @property
    def payload_fingerprint(self) -> str:
        """Collision-free canonical JSON array encoding of request payload."""
        return json.dumps(
            [
                self.action,
                self.target_id,
                self.permit_id,
                self.qty,
                self.counterparty,
                self.cost,
            ],
            separators=(",", ":"),
            ensure_ascii=True,
        )

    @property
    def canonical_key(self) -> tuple[str, str, str, str, str, int, str, int]:
        return (
            self.actor,
            self.op_id,
            self.action,
            self.target_id,
            self.permit_id or "",
            self.qty,
            self.counterparty or "",
            self.cost,
        )


@dataclass(frozen=True)
class TieRule:
    """Explicit, order-invariant arbitration rule for simultaneous conflicts (W1 & Phase 2).

    Supported modes:
    - ``"explicit_action_priority"``: ordered tuple of action names in ``priority_order``.
    - ``"explicit_actor_priority"``: ordered tuple of actor IDs in ``priority_order``.
    - ``"round_robin_by_tick"``: rotates ``priority_order`` (actor or action IDs) by ``tick``.
    - ``"deterministic_hash"``: SHA-256 of ``(seed, tick, canonical_key)`` — zero container bias.
    """

    mode: str
    priority_order: tuple[str, ...] = ()
    seed: str = "default-tie-seed"

    def select_winner(self, candidates: Sequence[SlotRequest], tick: int) -> SlotRequest:
        _require_int(tick, "tick", min_value=0)
        if not candidates:
            raise ValueError("Cannot select winner from empty candidate sequence.")
        ordered = sorted(candidates, key=lambda r: r.canonical_key)
        if len(ordered) == 1:
            return ordered[0]

        if self.mode == "explicit_action_priority":
            rank = {name: idx for idx, name in enumerate(self.priority_order)}
            return min(ordered, key=lambda r: (rank.get(r.action, len(rank)), r.canonical_key))

        if self.mode == "explicit_actor_priority":
            rank = {name: idx for idx, name in enumerate(self.priority_order)}
            return min(ordered, key=lambda r: (rank.get(r.actor, len(rank)), r.canonical_key))

        if self.mode == "round_robin_by_tick":
            if not self.priority_order:
                raise ValueError("round_robin_by_tick requires non-empty priority_order.")
            n = len(self.priority_order)
            shift = tick % n
            rotated = self.priority_order[shift:] + self.priority_order[:shift]
            rank = {name: idx for idx, name in enumerate(rotated)}
            return min(
                ordered,
                key=lambda r: (
                    min(rank.get(r.actor, n), rank.get(r.action, n)),
                    r.canonical_key,
                ),
            )

        if self.mode == "deterministic_hash":
            def _digest(req: SlotRequest) -> str:
                payload = f"{self.seed}|{tick}|{req.canonical_key}".encode("utf-8")
                return hashlib.sha256(payload).hexdigest()

            return min(ordered, key=lambda r: (_digest(r), r.canonical_key))

        raise ValueError(f"Unsupported TieRule mode: {self.mode!r}")


@dataclass(frozen=True)
class EntityOutcome:
    """Actor-scoped observable outcome. Never leaks hidden identities of other entities."""

    actor: str
    op_id: str
    action: str
    target_id: str
    status: str
    committed_qty: int = 0
    cost_paid: int = 0
    visible_fact: str = ""
    missing_basis: str | None = None
    recheck_condition: str | None = None


@dataclass(frozen=True)
class AuditEntry:
    """Auditor-only world record (never given to individual entities)."""

    tick: int
    op_id: str
    actor: str
    action: str
    target_id: str
    status: str
    basis: str


@dataclass(frozen=True)
class ResolutionResult:
    """Output of ``resolve_bridge_slot`` separating next world state, scoped outcomes, and audit."""

    next_state: SlotState
    outcomes: Mapping[str, tuple[EntityOutcome, ...]]
    audit_log: tuple[AuditEntry, ...]


def resolve_bridge_slot(
    state: SlotState,
    requests: Sequence[SlotRequest],
    tie_rule: TieRule,
) -> ResolutionResult:
    """Adjudicate simultaneous & sequential world requests without container-order bias.

    Guarantees:
    - Order-invariant: permuting ``requests`` yields identical ``next_state``, ``outcomes``,
      and ``audit_log``.
    - Live precondition recheck on every commit (W2).
    - Simultaneous valid slot contenders pick exactly one winner under ``tie_rule`` (W1).
    - Contentious Phase-2 actions (``rent_boat`` per boat, ``transfer_resource`` sharing
      stock or permit quota, ``transit_channel`` sharing permit quota) also arbitrate via
      ``tie_rule`` instead of lexicographic actor-ID ordering; ``cancel_voyage`` executes
      in its own deterministic sub-phase before ``rent_boat``.
    - Every permit-consuming commit checks ``permit.action == req.action`` and
      ``permit.remaining_qty >= req.qty`` and decrements ``remaining_qty``.
    - Scoped outcomes withhold hidden identities (W4).
    - Idempotent ``(actor, op_id)`` query & conflict detection, partial transfer, and
      revocation precedence (W5).
    - Independent channels progress even when another scope has an unknown precondition (W6).
    """
    channels = dict(state.channels)
    permits = dict(state.permits)
    committed_ops = dict(state.committed_ops)
    resources = dict(state.resources)
    boats = dict(state.boats)
    beam_lowered = state.beam_lowered
    occupying_boat = state.occupying_boat

    outcomes_by_actor: dict[str, list[EntityOutcome]] = {}
    audit_entries: list[AuditEntry] = []

    def _record(
        req: SlotRequest,
        status: str,
        *,
        committed_qty: int = 0,
        cost_paid: int = 0,
        visible_fact: str = "",
        basis: str = "",
        missing_basis: str | None = None,
        recheck_condition: str | None = None,
        store_op: bool = True,
    ) -> None:
        outcome = EntityOutcome(
            actor=req.actor,
            op_id=req.op_id,
            action=req.action,
            target_id=req.target_id,
            status=status,
            committed_qty=committed_qty,
            cost_paid=cost_paid,
            visible_fact=visible_fact,
            missing_basis=missing_basis,
            recheck_condition=recheck_condition,
        )
        outcomes_by_actor.setdefault(req.actor, []).append(outcome)
        audit_entries.append(
            AuditEntry(
                tick=state.tick,
                op_id=req.op_id,
                actor=req.actor,
                action=req.action,
                target_id=req.target_id,
                status=status,
                basis=basis or visible_fact,
            )
        )
        if store_op:
            committed_ops[(req.actor, req.op_id)] = OpRecord(
                actor=req.actor,
                op_id=req.op_id,
                payload_fingerprint=req.payload_fingerprint,
                status=status,
                committed_qty=committed_qty,
                cost_paid=cost_paid,
                visible_reason=visible_fact,
            )

    # Canonical sort eliminates all container-order sensitivity.
    canonical_requests = sorted(requests, key=lambda r: r.canonical_key)

    # Phase 0: Deduplicate / check idempotent op-id queries and conflicts first.
    active_requests: list[SlotRequest] = []
    seen_in_batch: dict[tuple[str, str], SlotRequest] = {}
    for req in canonical_requests:
        key = (req.actor, req.op_id)
        existing = committed_ops.get(key)
        if existing is not None:
            if existing.payload_fingerprint == req.payload_fingerprint:
                _record(
                    req,
                    "idempotent_query",
                    committed_qty=existing.committed_qty,
                    cost_paid=existing.cost_paid,
                    visible_fact=f"original_status={existing.status}",
                    basis=f"idempotent_replay_of:{existing.status}",
                    store_op=False,
                )
            else:
                _record(
                    req,
                    "op_id_conflict",
                    visible_fact="op_id_reused_with_different_payload",
                    basis="op_id_payload_mismatch",
                    store_op=False,
                )
            continue
        if key in seen_in_batch:
            if seen_in_batch[key].payload_fingerprint == req.payload_fingerprint:
                _record(
                    req,
                    "idempotent_query",
                    visible_fact="duplicate_in_same_tick_ignored",
                    basis="same_tick_duplicate_op_id",
                    store_op=False,
                )
            else:
                _record(
                    req,
                    "op_id_conflict",
                    visible_fact="same_tick_op_id_payload_mismatch",
                    basis="same_tick_op_id_conflict",
                    store_op=False,
                )
            continue
        seen_in_batch[key] = req
        active_requests.append(req)

    # Phase 1: Revocations take effect at this tick before new permit-dependent commits.
    remaining: list[SlotRequest] = []
    for req in active_requests:
        if req.action != "revoke_permit":
            remaining.append(req)
            continue
        pid = req.permit_id or req.target_id
        permit = permits.get(pid)
        if permit is None:
            _record(req, "blocked_unknown_permit", visible_fact="permit_not_found")
            continue
        if permit.issuer != req.actor:
            _record(req, "blocked_unauthorized_revoke", visible_fact="only_issuer_may_revoke")
            continue
        if permit.revoked_at_tick is not None:
            _record(
                req,
                "noop_already_revoked",
                visible_fact=f"revoked_at={permit.revoked_at_tick}",
            )
            continue
        permits[pid] = replace(permit, revoked_at_tick=state.tick)
        _record(
            req,
            "committed",
            visible_fact=f"revoked_remaining_qty={permit.remaining_qty}",
            basis=f"revoked_permit:{pid}:remaining={permit.remaining_qty}",
        )

    # Partition remaining requests by deterministic sub-phase so actor names never create order bias.
    cancel_reqs: list[SlotRequest] = []
    rent_reqs: list[SlotRequest] = []
    transit_reqs: list[SlotRequest] = []
    transfer_reqs: list[SlotRequest] = []
    slot_candidates: list[SlotRequest] = []
    unsupported_reqs: list[SlotRequest] = []

    for req in remaining:
        if req.action in {"lower_beam", "enter_arch"} and req.target_id == state.slot_id:
            slot_candidates.append(req)
        elif req.action == "cancel_voyage":
            cancel_reqs.append(req)
        elif req.action == "rent_boat":
            rent_reqs.append(req)
        elif req.action == "transit_channel":
            transit_reqs.append(req)
        elif req.action == "transfer_resource":
            transfer_reqs.append(req)
        else:
            unsupported_reqs.append(req)

    for req in unsupported_reqs:
        _record(req, "blocked_unsupported_action", visible_fact=f"unknown_action={req.action}")

    # Phase 2A: Voluntary voyage cancellations (always precede same-tick rentals, independent of actor names).
    for req in cancel_reqs:
        boat = boats.get(req.target_id)
        if boat is None:
            _record(req, "blocked_unknown_boat", visible_fact="boat_not_found")
            continue
        if boat.holder != req.actor:
            _record(req, "blocked_not_boat_holder", visible_fact="caller_does_not_hold_boat")
            continue
        boats[req.target_id] = replace(
            boat,
            holder=None,
            voyage_status="cancelled_voluntarily",
        )
        _record(
            req,
            "committed",
            cost_paid=req.cost,
            visible_fact="voyage_cancelled_voluntarily",
            basis="voluntary_cancel_prior_to_bridge_knowledge",
        )

    # Phase 2B: Boat rentals grouped per boat_id and arbitrated via tie_rule (no actor-ID bias!).
    rent_by_boat: dict[str, list[SlotRequest]] = {}
    for req in rent_reqs:
        boat = boats.get(req.target_id)
        if boat is None:
            _record(req, "blocked_unknown_boat", visible_fact="boat_not_found")
            continue
        if boat.holder is not None:
            _record(req, "blocked_boat_unavailable", visible_fact="boat_currently_occupied")
            continue
        rent_by_boat.setdefault(req.target_id, []).append(req)

    for boat_id in sorted(rent_by_boat):
        contenders = rent_by_boat[boat_id]
        winner = tie_rule.select_winner(contenders, state.tick)
        boat = boats[boat_id]
        updated_payments = boat.freight_paid_by + ((winner.actor, winner.cost),)
        boats[boat_id] = replace(
            boat,
            holder=winner.actor,
            voyage_status="rented",
            freight_paid_by=updated_payments,
        )
        contender_summary = ",".join(f"{c.actor}:{c.op_id}" for c in contenders)
        _record(
            winner,
            "committed",
            cost_paid=winner.cost,
            visible_fact="boat_rented",
            basis=(
                f"independent_rental_by:{winner.actor}"
                if len(contenders) == 1
                else f"tie_rule={tie_rule.mode};contenders=[{contender_summary}];winner={winner.actor}:{winner.op_id}"
            ),
        )
        for loser in contenders:
            if loser is winner:
                continue
            _record(
                loser,
                "blocked_by_conflict",
                visible_fact="boat_unavailable_simultaneous_conflict",
                basis=(
                    f"tie_rule={tie_rule.mode};contenders=[{contender_summary}];"
                    f"winner={winner.actor}:{winner.op_id}"
                ),
            )

    # Phase 2C: Independent channel transits (enforces permit.action, remaining_qty, decrement, and tie_rule contention).
    eligible_transit_no_permit: list[SlotRequest] = []
    eligible_transit_by_permit: dict[str, list[SlotRequest]] = {}
    for req in transit_reqs:
        if req.target_id in state.precondition_unknowns:
            reason = state.precondition_unknowns[req.target_id]
            _record(
                req,
                "pending_unknown",
                visible_fact="channel_precondition_unknown",
                basis=f"unknown_scope:{req.target_id}:{reason}",
                missing_basis=reason,
                recheck_condition=f"provide_verified_state_for:{req.target_id}",
            )
            continue
        ch_status = channels.get(req.target_id)
        if ch_status != "clear":
            _record(req, "blocked_channel_unavailable", visible_fact=f"channel_state={ch_status}")
            continue
        if req.permit_id is not None:
            permit = permits.get(req.permit_id)
            if (
                permit is None
                or permit.grantee != req.actor
                or permit.action != req.action
                or permit.target_id != req.target_id
            ):
                _record(req, "blocked_invalid_permit", visible_fact="permit_mismatch")
                continue
            ok, why = permit.is_active_at(state.tick)
            if not ok:
                _record(req, why, visible_fact=why)
                continue
            if req.qty > permit.remaining_qty:
                _record(
                    req,
                    "blocked_insufficient_permit_qty",
                    visible_fact=f"requested={req.qty},remaining_permit={permit.remaining_qty}",
                )
                continue
            eligible_transit_by_permit.setdefault(req.permit_id, []).append(req)
        else:
            eligible_transit_no_permit.append(req)

    for req in eligible_transit_no_permit:
        _record(
            req,
            "committed",
            committed_qty=req.qty,
            cost_paid=req.cost,
            visible_fact="channel_transit_completed",
            basis=f"independent_channel_clear:{req.target_id}",
        )

    for pid in sorted(eligible_transit_by_permit):
        pending_pool = list(eligible_transit_by_permit[pid])
        contender_summary = ",".join(f"{c.actor}:{c.op_id}" for c in pending_pool)
        # Iteratively resolve via tie_rule whenever remaining_qty can satisfy any subset.
        for _ in range(len(pending_pool)):
            permit = permits[pid]
            feasible = [r for r in pending_pool if r.qty <= permit.remaining_qty]
            if not feasible:
                break
            winner = tie_rule.select_winner(feasible, state.tick)
            pending_pool.remove(winner)
            permits[pid] = replace(permit, remaining_qty=permit.remaining_qty - winner.qty)
            _record(
                winner,
                "committed",
                committed_qty=winner.qty,
                cost_paid=winner.cost,
                visible_fact="channel_transit_completed",
                basis=(
                    f"independent_channel_clear:{winner.target_id}:permit={pid}"
                    if len(eligible_transit_by_permit[pid]) == 1
                    else f"tie_rule={tie_rule.mode};contenders=[{contender_summary}];winner={winner.actor}:{winner.op_id}"
                ),
            )
        for loser in pending_pool:
            _record(
                loser,
                "blocked_by_conflict",
                visible_fact="permit_quota_exhausted_simultaneous_conflict",
                basis=f"tie_rule={tie_rule.mode};contenders=[{contender_summary}];remaining={permits[pid].remaining_qty}",
            )

    # Phase 2D: Resource transfers (enforces permit.action, stock, permit quota, and tie_rule contention).
    eligible_transfers: list[SlotRequest] = []
    for req in transfer_reqs:
        if req.target_id in state.precondition_unknowns:
            reason = state.precondition_unknowns[req.target_id]
            _record(
                req,
                "pending_unknown",
                visible_fact="transfer_precondition_unknown",
                basis=f"unknown_scope:{req.target_id}:{reason}",
                missing_basis=reason,
                recheck_condition=f"provide_verified_state_for:{req.target_id}",
            )
            continue
        if req.permit_id is None or req.permit_id not in permits:
            _record(req, "blocked_invalid_permit", visible_fact="permit_required")
            continue
        permit = permits[req.permit_id]
        if permit.issuer != req.actor or permit.grantee != req.counterparty:
            _record(req, "blocked_unauthorized_transfer", visible_fact="permit_party_mismatch")
            continue
        if permit.action != req.action or permit.target_id != req.target_id:
            _record(req, "blocked_invalid_permit", visible_fact="permit_action_or_resource_mismatch")
            continue
        ok, why = permit.is_active_at(state.tick)
        if not ok:
            _record(req, why, visible_fact=why)
            continue
        if (req.actor, req.target_id) in state.damaged_resources:
            _record(
                req,
                "blocked_resource_damaged",
                visible_fact="resource_damaged_cannot_deliver",
                basis="physical_damage_blocks_transfer_not_refusal",
            )
            continue
        avail = resources.get((req.actor, req.target_id), 0)
        if req.qty > permit.remaining_qty or req.qty > avail:
            _record(
                req,
                "blocked_insufficient_scope_or_stock",
                visible_fact=f"requested={req.qty},remaining_permit={permit.remaining_qty},stock={avail}",
            )
            continue
        eligible_transfers.append(req)

    # Group eligible transfers into connected contention clusters sharing (actor, target_id) or permit_id
    # so unrelated transfers never interfere or appear in each other's audit contender lists.
    clusters: list[list[SlotRequest]] = []
    for req in eligible_transfers:
        req_keys = {("stock", req.actor, req.target_id), ("permit", req.permit_id or "")}
        matched: list[int] = []
        for idx, cluster in enumerate(clusters):
            c_keys = set()
            for item in cluster:
                c_keys.add(("stock", item.actor, item.target_id))
                c_keys.add(("permit", item.permit_id or ""))
            if req_keys & c_keys:
                matched.append(idx)
        if not matched:
            clusters.append([req])
        else:
            primary = clusters[matched[0]]
            primary.append(req)
            for idx in reversed(matched[1:]):
                primary.extend(clusters.pop(idx))

    incoming_credits: dict[tuple[str, str], int] = {}
    for cluster in clusters:
        pending_transfers = list(cluster)
        transfer_contenders_str = ",".join(f"{c.actor}:{c.op_id}" for c in pending_transfers)
        for _ in range(len(pending_transfers)):
            feasible = [
                r
                for r in pending_transfers
                if r.permit_id is not None
                and r.qty <= permits[r.permit_id].remaining_qty
                and r.qty <= resources.get((r.actor, r.target_id), 0)
            ]
            if not feasible:
                break
            winner = tie_rule.select_winner(feasible, state.tick)
            pending_transfers.remove(winner)
            assert winner.permit_id is not None and winner.counterparty is not None
            permit = permits[winner.permit_id]
            avail = resources.get((winner.actor, winner.target_id), 0)
            resources[(winner.actor, winner.target_id)] = avail - winner.qty
            credit_key = (winner.counterparty, winner.target_id)
            incoming_credits[credit_key] = incoming_credits.get(credit_key, 0) + winner.qty
            permits[winner.permit_id] = replace(
                permit,
                remaining_qty=permit.remaining_qty - winner.qty,
            )
            _record(
                winner,
                "committed",
                committed_qty=winner.qty,
                cost_paid=winner.cost,
                visible_fact=f"transferred_qty={winner.qty}",
                basis=(
                    f"permit={winner.permit_id}:remaining={permit.remaining_qty - winner.qty}"
                    if len(cluster) == 1
                    else f"tie_rule={tie_rule.mode};contenders=[{transfer_contenders_str}];permit={winner.permit_id}:remaining={permit.remaining_qty - winner.qty}"
                ),
            )

        for loser in pending_transfers:
            _record(
                loser,
                "blocked_by_conflict",
                visible_fact="stock_or_permit_exhausted_simultaneous_conflict",
                basis=f"tie_rule={tie_rule.mode};contenders=[{transfer_contenders_str}]",
            )

    for credit_key, credit_qty in incoming_credits.items():
        resources[credit_key] = resources.get(credit_key, 0) + credit_qty

    # Phase 3: Bridge arch conflict set (W1, W2, W4, W6) with permit qty verification & decrement.
    if slot_candidates:
        if state.slot_id in state.precondition_unknowns:
            reason = state.precondition_unknowns[state.slot_id]
            for req in slot_candidates:
                _record(
                    req,
                    "pending_unknown",
                    visible_fact="slot_precondition_unknown",
                    basis=f"unknown_scope:{state.slot_id}:{reason}",
                    missing_basis=reason,
                    recheck_condition=f"provide_verified_state_for:{state.slot_id}",
                )
        else:
            eligible_contenders: list[SlotRequest] = []
            for req in slot_candidates:
                if req.permit_id is None or req.permit_id not in permits:
                    _record(req, "blocked_invalid_permit", visible_fact="permit_missing")
                    continue
                permit = permits[req.permit_id]
                if (
                    permit.grantee != req.actor
                    or permit.action != req.action
                    or permit.target_id != state.slot_id
                ):
                    _record(req, "blocked_invalid_permit", visible_fact="permit_scope_mismatch")
                    continue
                ok, why = permit.is_active_at(state.tick)
                if not ok:
                    _record(req, why, visible_fact=why)
                    continue
                if req.qty > permit.remaining_qty:
                    _record(
                        req,
                        "blocked_insufficient_permit_qty",
                        visible_fact=f"requested={req.qty},remaining_permit={permit.remaining_qty}",
                    )
                    continue

                # Live world state recheck (W2: true precedence never overridden by tie_rule)
                if req.action == "lower_beam":
                    if occupying_boat is not None:
                        _record(
                            req,
                            "blocked_arch_occupied",
                            visible_fact="arch_not_clear",
                            basis=f"true_precedence:arch_occupied_by={occupying_boat}",
                        )
                        continue
                    if beam_lowered:
                        _record(req, "noop_already_lowered", visible_fact="beam_already_lowered")
                        continue
                elif req.action == "enter_arch":
                    if beam_lowered:
                        _record(
                            req,
                            "blocked_beam_lowered",
                            visible_fact="arch_clearance_insufficient",
                            basis="true_precedence:beam_already_lowered",
                        )
                        continue
                    if occupying_boat is not None:
                        _record(
                            req,
                            "blocked_arch_occupied",
                            visible_fact="arch_not_clear",
                            basis=f"true_precedence:arch_occupied_by={occupying_boat}",
                        )
                        continue

                eligible_contenders.append(req)

            if eligible_contenders:
                winner = tie_rule.select_winner(eligible_contenders, state.tick)
                assert winner.permit_id is not None
                winner_permit = permits[winner.permit_id]
                permits[winner.permit_id] = replace(
                    winner_permit,
                    remaining_qty=winner_permit.remaining_qty - winner.qty,
                )
                if winner.action == "lower_beam":
                    beam_lowered = True
                    winner_fact = "beam_lowered"
                else:
                    occupying_boat = winner.actor
                    winner_fact = "entered_arch"

                contender_summary = ",".join(f"{c.actor}:{c.op_id}" for c in eligible_contenders)
                _record(
                    winner,
                    "committed",
                    committed_qty=winner.qty,
                    cost_paid=winner.cost,
                    visible_fact=winner_fact,
                    basis=(
                        f"tie_rule={tie_rule.mode};contenders=[{contender_summary}];"
                        f"winner={winner.actor}:{winner.op_id};permit_remaining={permits[winner.permit_id].remaining_qty}"
                    ),
                )

                for loser in eligible_contenders:
                    if loser is winner:
                        continue
                    # W4: Loser receives only slot unavailability, NEVER opponent identity!
                    _record(
                        loser,
                        "blocked_by_conflict",
                        visible_fact="slot_unavailable_simultaneous_conflict",
                        basis=(
                            f"tie_rule={tie_rule.mode};contenders=[{contender_summary}];"
                            f"winner={winner.actor}:{winner.op_id}"
                        ),
                    )

    next_state = SlotState(
        tick=state.tick,
        slot_id=state.slot_id,
        beam_lowered=beam_lowered,
        occupying_boat=occupying_boat,
        channels=channels,
        permits=permits,
        committed_ops=committed_ops,
        resources=resources,
        damaged_resources=state.damaged_resources,
        boats=boats,
        precondition_unknowns=dict(state.precondition_unknowns),
    )
    frozen_outcomes = {actor: tuple(items) for actor, items in sorted(outcomes_by_actor.items())}
    return ResolutionResult(
        next_state=next_state,
        outcomes=frozen_outcomes,
        audit_log=tuple(audit_entries),
    )


# ---------------------------------------------------------------------------
# Part 2: Explicit Versioned Reconsideration (R1-R8)
# ---------------------------------------------------------------------------


def free_recall_probability(
    rank: int,
    *,
    pool_size: int = 33,
    recallable_slots: int = 32,
    hit_per_draw: float = 1.0 / 64.0,
    draws: int = 1,
) -> float:
    """Reference free-recall formula from docs/continuity/reconsideration.md (R1).

    Fixed rank > ``recallable_slots`` (e.g. rank 33) always has probability 0.0.
    """
    _require_int(rank, "rank", min_value=1)
    _require_int(pool_size, "pool_size", min_value=1)
    _require_int(recallable_slots, "recallable_slots", min_value=0)
    _require_int(draws, "draws", min_value=0)
    if rank > pool_size:
        raise ValueError(f"rank {rank} outside 1..{pool_size}")
    if draws == 0 or rank > recallable_slots:
        return 0.0
    return 1.0 - (1.0 - hit_per_draw) ** draws


@dataclass(frozen=True)
class ReconsiderationItem:
    """Explicit owner-registered reconsideration opportunity (docs/continuity/reconsideration.md).

    ``continuity_proven`` is fail-closed (defaults to ``None`` -> ``continuity_unproven``
    unless explicitly verified as ``True``).
    """

    item_id: str
    owner: str
    matter_id: str
    source_basis: str
    revision: int
    clock_kind: str  # "world_tick" | "owner_awake_tick"
    trigger_kind: str  # "time_window" | "epistemic_fact"
    window_start: int
    window_end: int
    trigger_tick: int | None = None
    trigger_fact_key: str | None = None
    linked_permit_id: str | None = None
    state: str = "registered"
    satisfied_at: int | None = None
    delivery_attempts: tuple[int, ...] = ()
    delivered_at: int | None = None
    noticed_at: int | None = None
    decided_at: int | None = None
    decision_outcome: str | None = None  # "undecided" | "refused" | "re_agreed" | "deferred" | "cancelled_reminder"
    delivered_revisions: frozenset[int] = frozenset()
    history_log: tuple[str, ...] = ()
    continuity_proven: bool | None = None

    def __post_init__(self) -> None:
        _require_int(self.revision, "revision", min_value=1)
        if self.clock_kind not in _VALID_CLOCK_KINDS:
            raise ValueError(
                f"Invalid clock_kind {self.clock_kind!r}; expected one of {sorted(_VALID_CLOCK_KINDS)}."
            )
        if self.trigger_kind not in _VALID_TRIGGER_KINDS:
            raise ValueError(
                f"Invalid trigger_kind {self.trigger_kind!r}; expected one of {sorted(_VALID_TRIGGER_KINDS)}."
            )
        _require_int(self.window_start, "window_start", min_value=0)
        _require_int(self.window_end, "window_end", min_value=0)
        if self.window_start > self.window_end:
            raise ValueError(
                f"window_start ({self.window_start}) cannot exceed window_end ({self.window_end})."
            )
        if self.trigger_tick is not None:
            _require_int(self.trigger_tick, "trigger_tick", min_value=0)
        if self.trigger_kind == "epistemic_fact":
            if not isinstance(self.trigger_fact_key, str) or not self.trigger_fact_key.strip():
                raise ValueError("epistemic_fact trigger requires a non-blank trigger_fact_key.")
        if self.continuity_proven is not None and not isinstance(self.continuity_proven, bool):
            raise TypeError("continuity_proven must be bool or None.")


@dataclass(frozen=True)
class ReconsiderationResult:
    """Result of one reconsideration registration, trigger/delivery, or owner decision step.

    ``permit_granted`` is ALWAYS ``False`` across all paths (R7: reconsideration never
    mints execution permits). ``execution_eligible`` reports whether a separately verified
    fresh permit and undamaged physical resource allow downstream commit.
    """

    item: ReconsiderationItem | None
    status: str
    permit_granted: bool = False
    execution_eligible: bool = False
    existing_permit_revoked: bool = False
    focus_acquired: bool = False
    note: str = ""


def register_reconsideration(
    *,
    item_id: str,
    requester: str,
    owner: str,
    matter_id: str,
    source_basis: str,
    clock_kind: str,
    trigger_kind: str,
    window_start: int,
    window_end: int,
    trigger_tick: int | None = None,
    trigger_fact_key: str | None = None,
    linked_permit_id: str | None = None,
    capacity_available: bool = True,
    continuity_proven: bool | None = None,
) -> ReconsiderationResult:
    """Register a reconsideration item strictly on ``owner``'s explicit choice (R2, R5, R8).

    - Validates clock_kind, trigger_kind, window bounds, and non-bool ints up front.
    - Non-owner request (e.g. A suggesting to B) produces a plain suggestion, NOT an item (R2).
    - Continuity provenance is fail-closed (defaults to ``None`` -> ``continuity_unproven``, R8).
    - Capacity exhaustion records ``rejected_capacity`` distinctly (R5).
    - Never mints a permit (``permit_granted=False``) and never revokes an independent permit.
    """
    if clock_kind not in _VALID_CLOCK_KINDS:
        raise ValueError(f"Invalid clock_kind {clock_kind!r}.")
    if trigger_kind not in _VALID_TRIGGER_KINDS:
        raise ValueError(f"Invalid trigger_kind {trigger_kind!r}.")
    _require_int(window_start, "window_start", min_value=0)
    _require_int(window_end, "window_end", min_value=0)
    if window_start > window_end:
        raise ValueError(f"window_start ({window_start}) cannot exceed window_end ({window_end}).")
    if trigger_tick is not None:
        _require_int(trigger_tick, "trigger_tick", min_value=0)
    if trigger_kind == "epistemic_fact":
        if not isinstance(trigger_fact_key, str) or not trigger_fact_key.strip():
            raise ValueError("epistemic_fact trigger requires a non-blank trigger_fact_key.")
    if not isinstance(capacity_available, bool):
        raise TypeError("capacity_available must be a bool.")
    if continuity_proven is not None and not isinstance(continuity_proven, bool):
        raise TypeError("continuity_proven must be bool or None.")

    if requester != owner:
        return ReconsiderationResult(
            item=None,
            status="plain_suggestion_only",
            permit_granted=False,
            execution_eligible=False,
            existing_permit_revoked=False,
            focus_acquired=False,
            note=f"requester={requester} cannot register reconsideration for owner={owner}",
        )
    if continuity_proven is not True:
        return ReconsiderationResult(
            item=None,
            status="continuity_unproven",
            permit_granted=False,
            execution_eligible=False,
            existing_permit_revoked=False,
            focus_acquired=False,
            note="cannot_register_private_reconsideration_without_continuity_basis",
        )
    if not capacity_available:
        return ReconsiderationResult(
            item=None,
            status="rejected_capacity",
            permit_granted=False,
            execution_eligible=False,
            existing_permit_revoked=False,
            focus_acquired=False,
            note="reconsideration_slot_capacity_exhausted",
        )
    item = ReconsiderationItem(
        item_id=item_id,
        owner=owner,
        matter_id=matter_id,
        source_basis=source_basis,
        revision=1,
        clock_kind=clock_kind,
        trigger_kind=trigger_kind,
        window_start=window_start,
        window_end=window_end,
        trigger_tick=trigger_tick,
        trigger_fact_key=trigger_fact_key,
        linked_permit_id=linked_permit_id,
        state="registered",
        history_log=(f"registered:rev=1:basis={source_basis}",),
        continuity_proven=True,
    )
    return ReconsiderationResult(
        item=item,
        status="registered",
        permit_granted=False,
        execution_eligible=False,
        existing_permit_revoked=False,
        focus_acquired=False,
    )


def reconsideration_step(
    item: ReconsiderationItem,
    *,
    action: str,
    actor: str,
    current_clock: int | None = None,
    clock_readings: Mapping[str, int] | None = None,
    incoming_revision: int | None = None,
    epistemic_fact: FactStatus | None = None,
    safety_priority_active: bool = False,
    new_window: tuple[int, int] | None = None,
    new_trigger_tick: int | None = None,
    continuity_proven: Any = _UNSET,
    cold_pool_rank: int | None = None,
    fresh_permit_active: bool = False,
    resource_damaged: bool = False,
) -> ReconsiderationResult:
    """Advance one explicit step on ``ReconsiderationItem`` (R1-R8).

    - Uses ``_UNSET`` sentinel for ``continuity_proven`` so an explicit ``None`` masks
      continuity and triggers ``continuity_unproven`` instead of inheriting ``True``.
    - Enforces full provenance & temporal validity on ``epistemic_fact`` triggers (R3).
    - Tightens state transitions: forbids re-noticing/re-deciding finalized items,
      forbids ``cancel``/``reschedule``/``deliver`` after ``cancelled`` or ``decided``,
      forbids ``deliver`` after ``missed_window``, and requires ``current_clock >= delivered_at``
      for ``notice``.
    - Keeps ``permit_granted=False`` across ALL paths and exposes ``execution_eligible``.
    """
    _ = cold_pool_rank  # Explicitly unused: registered reminders are invariant to cold-pool rank (R1).

    if not isinstance(safety_priority_active, bool):
        raise TypeError("safety_priority_active must be a bool.")
    if not isinstance(fresh_permit_active, bool):
        raise TypeError("fresh_permit_active must be a bool.")
    if not isinstance(resource_damaged, bool):
        raise TypeError("resource_damaged must be a bool.")
    if incoming_revision is not None:
        _require_int(incoming_revision, "incoming_revision", min_value=1)

    if clock_readings is not None:
        if item.clock_kind not in clock_readings:
            return ReconsiderationResult(
                item=item,
                status="clock_reading_unknown",
                permit_granted=False,
                execution_eligible=False,
                existing_permit_revoked=False,
                focus_acquired=False,
                note=f"missing_clock_reading_for:{item.clock_kind}",
            )
        resolved_clock = _require_int(
            clock_readings[item.clock_kind], f"clock_readings[{item.clock_kind!r}]", min_value=0
        )
    elif current_clock is not None:
        resolved_clock = _require_int(current_clock, "current_clock", min_value=0)
    else:
        return ReconsiderationResult(
            item=item,
            status="clock_reading_unknown",
            permit_granted=False,
            execution_eligible=False,
            existing_permit_revoked=False,
            focus_acquired=False,
            note="neither_current_clock_nor_clock_readings_provided",
        )
    now_clk = resolved_clock

    if continuity_proven is _UNSET:
        effective_continuity = item.continuity_proven
    else:
        if continuity_proven is not None and not isinstance(continuity_proven, bool):
            raise TypeError("continuity_proven must be bool or None.")
        effective_continuity = continuity_proven

    if effective_continuity is not True:
        marked = replace(
            item,
            state="continuity_unproven",
            continuity_proven=effective_continuity,
            history_log=item.history_log + (f"continuity_unproven@{now_clk}:{action}",),
        )
        return ReconsiderationResult(
            item=marked,
            status="continuity_unproven",
            permit_granted=False,
            execution_eligible=False,
            existing_permit_revoked=False,
            focus_acquired=False,
            note="masked_or_missing_continuity_provenance_forbids_proxy_delivery_or_signing",
        )

    if action == "deliver":
        rev = item.revision if incoming_revision is None else incoming_revision
        if item.state == "cancelled":
            preserved = replace(
                item,
                history_log=item.history_log + (f"stale_after_cancel_ignored:rev={rev}@{now_clk}",),
            )
            return ReconsiderationResult(
                item=preserved,
                status="stale_or_cancelled_rejected",
                focus_acquired=False,
                note="cancelled_item_ignores_delayed_delivery_and_keeps_history",
            )
        if item.state == "decided":
            return ReconsiderationResult(
                item=item,
                status="already_decided_rejected",
                focus_acquired=False,
            )
        if item.state == "missed_window":
            return ReconsiderationResult(
                item=item,
                status="already_missed_window_rejected",
                focus_acquired=False,
            )
        if rev != item.revision:
            preserved = replace(
                item,
                history_log=item.history_log
                + (f"stale_revision_ignored:got={rev},cur={item.revision}@{now_clk}",),
            )
            return ReconsiderationResult(
                item=preserved,
                status="stale_revision_rejected",
                focus_acquired=False,
            )
        if rev in item.delivered_revisions:
            deduped = replace(
                item,
                history_log=item.history_log + (f"duplicate_delivery_ignored:rev={rev}@{now_clk}",),
            )
            return ReconsiderationResult(
                item=deduped,
                status="duplicate_ignored",
                focus_acquired=False,
            )
        if now_clk > item.window_end:
            missed = replace(
                item,
                state="missed_window",
                delivery_attempts=item.delivery_attempts + (now_clk,),
                history_log=item.history_log + (f"missed_window:rev={rev}@{now_clk}",),
            )
            return ReconsiderationResult(
                item=missed,
                status="missed_window",
                focus_acquired=False,
                note="clock_passed_window_end_no_auto_backfill",
            )
        if now_clk < item.window_start:
            return ReconsiderationResult(
                item=item,
                status="not_yet_in_window",
                focus_acquired=False,
            )

        # Trigger verification (R3: epistemic_fact requires grounded, non-future owner knowledge!)
        if item.trigger_kind == "time_window":
            t_req = item.window_start if item.trigger_tick is None else item.trigger_tick
            if now_clk < t_req:
                return ReconsiderationResult(
                    item=item,
                    status="trigger_not_satisfied",
                    focus_acquired=False,
                )
        elif item.trigger_kind == "epistemic_fact":
            fact_valid = (
                epistemic_fact is not None
                and epistemic_fact.entity == item.owner
                and epistemic_fact.fact_key == item.trigger_fact_key
                and epistemic_fact.state == "known"
                and epistemic_fact.value is not UNKNOWN
                and bool(epistemic_fact.value)
                and epistemic_fact.known_since is not None
                and _is_strict_int(epistemic_fact.known_since)
                and epistemic_fact.known_since >= 0
                and _is_strict_int(epistemic_fact.tick)
                and epistemic_fact.known_since <= epistemic_fact.tick
                and epistemic_fact.source_event_id is not None
                and isinstance(epistemic_fact.source_event_id, str)
                and bool(epistemic_fact.source_event_id.strip())
                and epistemic_fact.source_kind in _VALID_EPISTEMIC_SOURCES
            )
            if fact_valid and item.clock_kind == "world_tick":
                assert epistemic_fact is not None and epistemic_fact.known_since is not None
                fact_valid = (
                    epistemic_fact.tick <= now_clk and epistemic_fact.known_since <= now_clk
                )
            if not fact_valid:
                return ReconsiderationResult(
                    item=item,
                    status="trigger_unknown_or_unmet",
                    focus_acquired=False,
                    note="owner_lacks_grounded_non_future_knowledge_of_trigger_fact",
                )
        else:
            raise ValueError(f"Unsupported trigger_kind: {item.trigger_kind!r}")

        # Safety / hazard avoidance always preempts ordinary reminder delivery (R5).
        if safety_priority_active:
            deferred = replace(
                item,
                state="deferred_safety",
                satisfied_at=item.satisfied_at if item.satisfied_at is not None else now_clk,
                delivery_attempts=item.delivery_attempts + (now_clk,),
                history_log=item.history_log + (f"deferred_safety:rev={rev}@{now_clk}",),
            )
            return ReconsiderationResult(
                item=deferred,
                status="deferred_safety",
                focus_acquired=False,
                note="safety_avoidance_takes_priority",
            )

        delivered = replace(
            item,
            state="delivered",
            satisfied_at=item.satisfied_at if item.satisfied_at is not None else now_clk,
            delivery_attempts=item.delivery_attempts + (now_clk,),
            delivered_at=now_clk,
            delivered_revisions=item.delivered_revisions | {rev},
            history_log=item.history_log + (f"delivered:rev={rev}@{now_clk}",),
        )
        return ReconsiderationResult(
            item=delivered,
            status="delivered",
            permit_granted=False,
            execution_eligible=False,
            existing_permit_revoked=False,
            focus_acquired=False,
        )

    # All subsequent actions require the owner themselves!
    if actor != item.owner:
        return ReconsiderationResult(
            item=item,
            status="unauthorized_actor",
            permit_granted=False,
            execution_eligible=False,
            existing_permit_revoked=False,
            focus_acquired=False,
            note=f"actor={actor} cannot act on owner={item.owner}'s reconsideration item",
        )

    if action == "notice":
        rev = item.revision if incoming_revision is None else incoming_revision
        if item.state == "cancelled" or rev != item.revision:
            return ReconsiderationResult(
                item=item,
                status="stale_or_cancelled_rejected",
                focus_acquired=False,
            )
        if item.state == "decided":
            return ReconsiderationResult(
                item=item,
                status="already_decided_rejected",
                focus_acquired=False,
            )
        if item.state == "noticed":
            return ReconsiderationResult(
                item=item,
                status="already_noticed",
                focus_acquired=False,
            )
        if item.state == "missed_window":
            return ReconsiderationResult(
                item=item,
                status="already_missed_window_rejected",
                focus_acquired=False,
            )
        if item.state not in {"delivered", "deferred_safety"} or rev not in item.delivered_revisions:
            return ReconsiderationResult(
                item=item,
                status="not_delivered_yet",
                focus_acquired=False,
            )
        if item.delivered_at is None or now_clk < item.delivered_at:
            return ReconsiderationResult(
                item=item,
                status="notice_before_delivery_rejected",
                focus_acquired=False,
            )
        if safety_priority_active:
            return ReconsiderationResult(
                item=replace(
                    item,
                    state="deferred_safety",
                    history_log=item.history_log + (f"notice_deferred_safety@{now_clk}",),
                ),
                status="deferred_safety",
                focus_acquired=False,
            )
        if now_clk > item.window_end:
            return ReconsiderationResult(
                item=replace(
                    item,
                    state="missed_window",
                    history_log=item.history_log + (f"notice_missed_window@{now_clk}",),
                ),
                status="missed_window",
                focus_acquired=False,
            )
        noticed = replace(
            item,
            state="noticed",
            noticed_at=now_clk,
            history_log=item.history_log + (f"noticed:rev={rev}@{now_clk}",),
        )
        return ReconsiderationResult(
            item=noticed,
            status="noticed",
            permit_granted=False,
            execution_eligible=False,
            existing_permit_revoked=False,
            focus_acquired=True,
        )

    if action == "cancel":
        if item.state == "cancelled":
            return ReconsiderationResult(
                item=item,
                status="stale_or_cancelled_rejected",
                focus_acquired=False,
            )
        if item.state == "decided":
            return ReconsiderationResult(
                item=item,
                status="already_decided_rejected",
                focus_acquired=False,
            )
        cancelled = replace(
            item,
            state="cancelled",
            decided_at=now_clk,
            decision_outcome="cancelled_reminder",
            history_log=item.history_log + (f"cancelled_reminder:rev={item.revision}@{now_clk}",),
        )
        return ReconsiderationResult(
            item=cancelled,
            status="cancelled",
            permit_granted=False,
            execution_eligible=False,
            existing_permit_revoked=False,
            focus_acquired=False,
            note="reminder_cancelled_without_revoking_independent_permit_or_erasing_history",
        )

    if action == "reschedule":
        if item.state == "cancelled":
            return ReconsiderationResult(
                item=item,
                status="stale_or_cancelled_rejected",
                focus_acquired=False,
            )
        if item.state == "decided":
            return ReconsiderationResult(
                item=item,
                status="already_decided_rejected",
                focus_acquired=False,
            )
        if new_window is None or len(new_window) != 2:
            raise ValueError("reschedule requires new_window=(start, end).")
        w_start = _require_int(new_window[0], "new_window[0]", min_value=0)
        w_end = _require_int(new_window[1], "new_window[1]", min_value=0)
        if w_start > w_end:
            raise ValueError("reschedule requires new_window start <= end.")
        if new_trigger_tick is not None:
            _require_int(new_trigger_tick, "new_trigger_tick", min_value=0)
        next_rev = item.revision + 1
        rescheduled = replace(
            item,
            revision=next_rev,
            window_start=w_start,
            window_end=w_end,
            trigger_tick=new_trigger_tick if new_trigger_tick is not None else w_start,
            state="registered",
            decision_outcome="deferred",
            history_log=item.history_log
            + (f"rescheduled:rev={next_rev}:window={(w_start, w_end)}@{now_clk}",),
        )
        return ReconsiderationResult(
            item=rescheduled,
            status="rescheduled",
            permit_granted=False,
            execution_eligible=False,
            existing_permit_revoked=False,
            focus_acquired=False,
        )

    if action in {"decide_undecided", "decide_refuse", "decide_re_agree"}:
        if item.state == "cancelled":
            return ReconsiderationResult(
                item=item,
                status="stale_or_cancelled_rejected",
                focus_acquired=False,
            )
        if item.state == "decided":
            return ReconsiderationResult(
                item=item,
                status="already_decided_rejected",
                focus_acquired=False,
            )
        if item.state != "noticed":
            return ReconsiderationResult(
                item=item,
                status="must_notice_before_reconsideration_decision",
                permit_granted=False,
                execution_eligible=False,
                focus_acquired=False,
            )
        if item.noticed_at is not None and now_clk < item.noticed_at:
            return ReconsiderationResult(
                item=item,
                status="decide_before_notice_rejected",
                permit_granted=False,
                execution_eligible=False,
                focus_acquired=False,
                note=f"decision_clock={now_clk}_precedes_noticed_at={item.noticed_at}",
            )

        if action == "decide_undecided":
            updated = replace(
                item,
                state="decided",
                decided_at=now_clk,
                decision_outcome="undecided",
                history_log=item.history_log + (f"decided:undecided@{now_clk}",),
            )
            return ReconsiderationResult(
                item=updated,
                status="kept_undecided",
                permit_granted=False,
                execution_eligible=False,
                existing_permit_revoked=False,
                focus_acquired=True,
            )

        if action == "decide_refuse":
            updated = replace(
                item,
                state="decided",
                decided_at=now_clk,
                decision_outcome="refused",
                history_log=item.history_log + (f"decided:refused@{now_clk}",),
            )
            return ReconsiderationResult(
                item=updated,
                status="refused",
                permit_granted=False,
                execution_eligible=False,
                existing_permit_revoked=False,
                focus_acquired=True,
            )

        # decide_re_agree (R7):
        # Reconsideration NEVER mints a permit (permit_granted=False always).
        # Owner's stance becomes re_agreed, NEVER rewritten as refused even if damaged.
        updated = replace(
            item,
            state="decided",
            decided_at=now_clk,
            decision_outcome="re_agreed",
            history_log=item.history_log + (f"decided:re_agreed@{now_clk}",),
        )
        if not fresh_permit_active:
            return ReconsiderationResult(
                item=updated,
                status="re_agreed_requires_fresh_permit",
                permit_granted=False,
                execution_eligible=False,
                existing_permit_revoked=False,
                focus_acquired=True,
                note="decision_recorded_but_separate_permit_still_required",
            )
        if resource_damaged:
            return ReconsiderationResult(
                item=updated,
                status="blocked_resource_damaged",
                permit_granted=False,
                execution_eligible=False,
                existing_permit_revoked=False,
                focus_acquired=True,
                note="physical_damage_blocked_execution_owner_decision_remains_re_agreed",
            )
        return ReconsiderationResult(
            item=updated,
            status="re_agreed_and_eligible",
            permit_granted=False,
            execution_eligible=True,
            existing_permit_revoked=False,
            focus_acquired=True,
            note="separate_fresh_permit_verified_reconsideration_does_not_mint_permits",
        )

    raise ValueError(f"Unsupported reconsideration action: {action!r}")


def audit_reconsideration_coverage(
    independent_registered_ids: Sequence[str],
    recorded_items: Sequence[ReconsiderationItem],
) -> tuple[str, ...]:
    """Detect registered reconsideration items silently lost by a candidate system (R6)."""
    present = {item.item_id for item in recorded_items}
    return tuple(sorted(set(independent_registered_ids) - present))


# ---------------------------------------------------------------------------
# Part 3: Conservative Causal Event-Horizon (world-cases.md + sleep.md)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CausalSource:
    """One registered causal source capable of affecting world or body state.

    - ``scope_id=None`` or blank whitespace indicates the impact scope itself is unknown
      -> forces global tick-by-tick fallback (cannot localize risk).
    - ``earliest_tick=None`` indicates no safe earliest-effect bound is known -> forces
      tick-by-tick fallback.
    - ``requires_observer=False`` sources (weather, basin overflow, warming-gear drain,
      independent downstream devices) are NEVER ignored even when no entity is watching.
    """

    source_id: str
    category: str  # region_env | object_timer | body_internal | in_flight_message | permit_expiry | pending_revocation | downstream_device | observer_schedule
    scope_id: str | None
    earliest_tick: int | None
    requires_observer: bool = False
    description: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.source_id, str) or not self.source_id.strip():
            raise ValueError("CausalSource.source_id must be a non-blank string.")
        if not isinstance(self.category, str) or not self.category.strip():
            raise ValueError("CausalSource.category must be a non-blank string.")
        if self.scope_id is not None and not isinstance(self.scope_id, str):
            raise TypeError("CausalSource.scope_id must be str or None.")
        if self.earliest_tick is not None:
            _require_int(self.earliest_tick, "earliest_tick", min_value=0)
        if not isinstance(self.requires_observer, bool):
            raise TypeError("CausalSource.requires_observer must be a bool.")


@dataclass(frozen=True)
class SkipVerdict:
    """Conservative lookahead decision returned by ``safe_skip_until``."""

    now_tick: int
    target_tick: int
    can_skip_to_target: bool
    safe_next_tick: int
    mode: str  # "skip_to_target" | "stop_at_horizon" | "fallback_tick_by_tick"
    blocking_sources: tuple[CausalSource, ...]
    unknown_bound_sources: tuple[CausalSource, ...]
    unknown_scope_sources: tuple[CausalSource, ...]
    reason: str
    horizon_checks_cost: int


def safe_skip_until(
    now_tick: int,
    target_tick: int,
    causal_sources: Sequence[CausalSource],
    *,
    coverage_complete: bool = True,
) -> SkipVerdict:
    """Compute the conservative earliest-event horizon before skipping time.

    Priority order (strictly conservative):
    0. Validate all inputs (non-bool ints >= 0, ``coverage_complete`` is ``bool``).
    1. Check for ANY overdue source (``earliest_tick is not None and earliest_tick <= now_tick``)
       BEFORE ``target_tick == now_tick`` and BEFORE any uncertainty fallback, so overdue
       events are NEVER skipped past to ``now_tick + 1``.
    2. Handle zero span (``target_tick == now_tick``) once no overdue source exists.
    3. If ``coverage_complete`` is False -> refuse skip, fall back to ``now_tick + 1``.
    4. If ANY source has ``scope_id is None`` or blank whitespace -> fall back globally to ``now_tick + 1``.
    5. If ANY source has ``earliest_tick is None`` -> fall back to ``now_tick + 1``.
    6. If ANY source has ``now_tick < earliest_tick < target_tick`` -> stop at ``min(earliest_tick)``
       and return every blocking source.
    7. Only when ALL sources are covered, scoped, bounded, and satisfy
       ``earliest_tick >= target_tick`` may simulation skip directly to ``target_tick``.
    """
    _require_int(now_tick, "now_tick", min_value=0)
    _require_int(target_tick, "target_tick", min_value=0)
    if not isinstance(coverage_complete, bool):
        raise TypeError(f"coverage_complete must be a bool, got {type(coverage_complete).__name__}")
    if target_tick < now_tick:
        raise ValueError(f"target_tick ({target_tick}) cannot precede now_tick ({now_tick}).")

    checks_cost = len(causal_sources)
    unknown_scope = tuple(
        sorted(
            (s for s in causal_sources if s.scope_id is None or not s.scope_id.strip()),
            key=lambda s: s.source_id,
        )
    )
    unknown_bound = tuple(
        sorted((s for s in causal_sources if s.earliest_tick is None), key=lambda s: s.source_id)
    )
    overdue = tuple(
        sorted(
            (s for s in causal_sources if s.earliest_tick is not None and s.earliest_tick <= now_tick),
            key=lambda s: (s.earliest_tick if s.earliest_tick is not None else -1, s.source_id),
        )
    )

    # 1. Overdue sources ALWAYS stop at now_tick before any skip or uncertainty fallback!
    if overdue:
        return SkipVerdict(
            now_tick=now_tick,
            target_tick=target_tick,
            can_skip_to_target=False,
            safe_next_tick=now_tick,
            mode="stop_at_horizon",
            blocking_sources=overdue,
            unknown_bound_sources=unknown_bound,
            unknown_scope_sources=unknown_scope,
            reason="overdue_causal_source",
            horizon_checks_cost=checks_cost,
        )

    # 2. Zero span with no overdue sources.
    if target_tick == now_tick:
        return SkipVerdict(
            now_tick=now_tick,
            target_tick=target_tick,
            can_skip_to_target=True,
            safe_next_tick=now_tick,
            mode="skip_to_target",
            blocking_sources=(),
            unknown_bound_sources=unknown_bound,
            unknown_scope_sources=unknown_scope,
            reason="zero_span",
            horizon_checks_cost=checks_cost,
        )

    # 3. Incomplete coverage -> fallback tick-by-tick.
    if not coverage_complete:
        return SkipVerdict(
            now_tick=now_tick,
            target_tick=target_tick,
            can_skip_to_target=False,
            safe_next_tick=now_tick + 1,
            mode="fallback_tick_by_tick",
            blocking_sources=tuple(sorted(causal_sources, key=lambda s: s.source_id)),
            unknown_bound_sources=unknown_bound,
            unknown_scope_sources=unknown_scope,
            reason="incomplete_source_coverage",
            horizon_checks_cost=checks_cost,
        )

    # 4. Unknown or blank impact scope -> cannot localize risk, fallback globally.
    if unknown_scope:
        return SkipVerdict(
            now_tick=now_tick,
            target_tick=target_tick,
            can_skip_to_target=False,
            safe_next_tick=now_tick + 1,
            mode="fallback_tick_by_tick",
            blocking_sources=unknown_scope,
            unknown_bound_sources=unknown_bound,
            unknown_scope_sources=unknown_scope,
            reason="unknown_impact_scope_cannot_localize",
            horizon_checks_cost=checks_cost,
        )

    # 5. Unknown earliest-tick bound -> fallback tick-by-tick.
    if unknown_bound:
        return SkipVerdict(
            now_tick=now_tick,
            target_tick=target_tick,
            can_skip_to_target=False,
            safe_next_tick=now_tick + 1,
            mode="fallback_tick_by_tick",
            blocking_sources=unknown_bound,
            unknown_bound_sources=unknown_bound,
            unknown_scope_sources=(),
            reason="unknown_earliest_tick_bound",
            horizon_checks_cost=checks_cost,
        )

    # 6. Known blocking sources strictly before target_tick.
    blocking = sorted(
        (s for s in causal_sources if s.earliest_tick is not None and s.earliest_tick < target_tick),
        key=lambda s: (s.earliest_tick if s.earliest_tick is not None else -1, s.source_id),
    )
    if blocking:
        min_tick = blocking[0].earliest_tick
        assert min_tick is not None
        return SkipVerdict(
            now_tick=now_tick,
            target_tick=target_tick,
            can_skip_to_target=False,
            safe_next_tick=min_tick,
            mode="stop_at_horizon",
            blocking_sources=tuple(blocking),
            unknown_bound_sources=(),
            unknown_scope_sources=(),
            reason="earlier_causal_horizon",
            horizon_checks_cost=checks_cost,
        )

    # 7. Safe skip directly to target_tick.
    return SkipVerdict(
        now_tick=now_tick,
        target_tick=target_tick,
        can_skip_to_target=True,
        safe_next_tick=target_tick,
        mode="skip_to_target",
        blocking_sources=(),
        unknown_bound_sources=(),
        unknown_scope_sources=(),
        reason="all_sources_covered_and_bounded_at_or_after_target",
        horizon_checks_cost=checks_cost,
    )


# ---------------------------------------------------------------------------
# Part 4: Sleep.md Overnight Basin & S3 Warming-Gear Reference Checks
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OvernightBasinOutcome:
    """Observable results for the ``research/b02/sleep.md`` overnight basin counterexample."""

    mode: str  # "tick_by_tick" | "conservative_horizon" | "naive_dawn_lazy"
    wood_wet_at_inspection: bool | None
    wood_wet_at_dawn: bool
    drain_triggered_at: int | None
    visited_ticks: tuple[int, ...]
    checks_performed: int


def evaluate_overnight_basin(
    *,
    start_tick: int,
    overflow_tick: int,
    inspection_tick: int | None,
    dawn_tick: int,
    drain_device_enabled: bool = False,
    mode: str = "conservative_horizon",
) -> OvernightBasinOutcome:
    """Pure physical-environment evaluator for the ``sleep.md`` basin overflow scenario."""
    _require_int(start_tick, "start_tick", min_value=0)
    _require_int(overflow_tick, "overflow_tick", min_value=0)
    _require_int(dawn_tick, "dawn_tick", min_value=0)
    if inspection_tick is not None:
        _require_int(inspection_tick, "inspection_tick", min_value=0)
    if not (start_tick <= dawn_tick):
        raise ValueError("start_tick must be <= dawn_tick")

    if mode == "naive_dawn_lazy":
        wet_at_dawn = overflow_tick <= dawn_tick
        wet_at_insp = wet_at_dawn if inspection_tick is not None else None
        drain_at = dawn_tick if (drain_device_enabled and wet_at_dawn) else None
        return OvernightBasinOutcome(
            mode=mode,
            wood_wet_at_inspection=wet_at_insp,
            wood_wet_at_dawn=wet_at_dawn,
            drain_triggered_at=drain_at,
            visited_ticks=(dawn_tick,),
            checks_performed=1,
        )

    wood_wet = False
    wet_at_insp: bool | None = None
    drain_triggered_at: int | None = None
    visited: list[int] = []
    checks = 0

    def _apply_tick_events(t: int) -> None:
        nonlocal wood_wet, wet_at_insp, drain_triggered_at
        if t == overflow_tick:
            wood_wet = True
            if drain_device_enabled and drain_triggered_at is None:
                drain_triggered_at = t
        if inspection_tick is not None and t == inspection_tick:
            wet_at_insp = wood_wet

    if mode == "tick_by_tick":
        for t in range(start_tick, dawn_tick + 1):
            visited.append(t)
            checks += 1
            _apply_tick_events(t)
        return OvernightBasinOutcome(
            mode=mode,
            wood_wet_at_inspection=wet_at_insp,
            wood_wet_at_dawn=wood_wet,
            drain_triggered_at=drain_triggered_at,
            visited_ticks=tuple(visited),
            checks_performed=checks,
        )

    if mode == "conservative_horizon":
        cur = start_tick
        overflow_done = False
        inspection_done = inspection_tick is None
        _apply_tick_events(cur)
        visited.append(cur)
        if cur == overflow_tick:
            overflow_done = True
        if inspection_tick is not None and cur == inspection_tick:
            inspection_done = True

        max_iters = (dawn_tick - start_tick) + 4
        for _ in range(max_iters):
            if cur >= dawn_tick:
                break
            sources: list[CausalSource] = []
            if not overflow_done:
                sources.append(
                    CausalSource(
                        source_id="basin_overflow",
                        category="region_env",
                        scope_id="roof_store",
                        earliest_tick=overflow_tick,
                        requires_observer=False,
                        description="Water basin reaches capacity and wets wood",
                    )
                )
            if drain_device_enabled and drain_triggered_at is None:
                sources.append(
                    CausalSource(
                        source_id="independent_drain_trigger",
                        category="downstream_device",
                        scope_id="downstream_channel",
                        earliest_tick=overflow_tick,
                        requires_observer=False,
                        description="Unobserved moisture sensor triggers downstream drain",
                    )
                )
            if not inspection_done and inspection_tick is not None:
                sources.append(
                    CausalSource(
                        source_id="predawn_inspection",
                        category="observer_schedule",
                        scope_id="roof_store",
                        earliest_tick=inspection_tick,
                        requires_observer=True,
                        description="Scheduled pre-dawn wood dryness check",
                    )
                )

            verdict = safe_skip_until(cur, dawn_tick, sources, coverage_complete=True)
            checks += verdict.horizon_checks_cost
            nxt = verdict.safe_next_tick
            if nxt <= cur:
                nxt = cur + 1
            cur = nxt
            visited.append(cur)
            _apply_tick_events(cur)
            if cur >= overflow_tick:
                overflow_done = True
            if inspection_tick is not None and cur >= inspection_tick:
                inspection_done = True

        return OvernightBasinOutcome(
            mode=mode,
            wood_wet_at_inspection=wet_at_insp,
            wood_wet_at_dawn=wood_wet,
            drain_triggered_at=drain_triggered_at,
            visited_ticks=tuple(visited),
            checks_performed=checks,
        )

    raise ValueError(f"Unsupported basin evaluation mode: {mode!r}")


@dataclass(frozen=True)
class WarmingGearOutcome:
    """Result of the ``research/b02/sleep.md`` S3 internal-depletion counterexample.

    Strictly models physical/protective threshold timing; ``delivery_decision`` is
    always ``UNKNOWN`` (protection never decides delivery on the entity's behalf).
    """

    verdict_mode: str
    stopped_tick: int
    backup_heat_available_at_depletion: bool
    protection_triggered: bool
    avoided_freeze: bool
    delivery_decision: Any  # Always UNKNOWN (D11/D12 boundary)


def evaluate_warming_gear(
    *,
    sleep_start_tick: int,
    deplete_tick: int | None,
    backup_heat_end_tick: int,
    dawn_tick: int,
) -> WarmingGearOutcome:
    """Evaluate S3 internal-depletion horizon without external messages."""
    _require_int(sleep_start_tick, "sleep_start_tick", min_value=0)
    _require_int(backup_heat_end_tick, "backup_heat_end_tick", min_value=0)
    _require_int(dawn_tick, "dawn_tick", min_value=0)
    if deplete_tick is not None:
        _require_int(deplete_tick, "deplete_tick", min_value=0)

    sources = (
        CausalSource(
            source_id="warming_gear_depletion",
            category="body_internal",
            scope_id="body_thermal",
            earliest_tick=deplete_tick,
            requires_observer=False,
            description="Internal warming-gear charge reaches protective threshold",
        ),
    )
    verdict = safe_skip_until(sleep_start_tick, dawn_tick, sources, coverage_complete=True)

    if verdict.mode == "fallback_tick_by_tick":
        return WarmingGearOutcome(
            verdict_mode=verdict.mode,
            stopped_tick=verdict.safe_next_tick,
            backup_heat_available_at_depletion=verdict.safe_next_tick <= backup_heat_end_tick,
            protection_triggered=False,
            avoided_freeze=False,
            delivery_decision=UNKNOWN,
        )

    if verdict.can_skip_to_target:
        if deplete_tick is not None and deplete_tick > dawn_tick:
            return WarmingGearOutcome(
                verdict_mode=verdict.mode,
                stopped_tick=dawn_tick,
                backup_heat_available_at_depletion=dawn_tick <= backup_heat_end_tick,
                protection_triggered=False,
                avoided_freeze=True,
                delivery_decision=UNKNOWN,
            )

    stop_t = verdict.safe_next_tick
    backup_ok = stop_t <= backup_heat_end_tick
    return WarmingGearOutcome(
        verdict_mode=verdict.mode,
        stopped_tick=stop_t,
        backup_heat_available_at_depletion=backup_ok,
        protection_triggered=True,
        avoided_freeze=backup_ok,
        delivery_decision=UNKNOWN,
    )


@dataclass(frozen=True)
class HorizonCostReport:
    """Honest accounting of horizon-tracking cost vs tick-by-tick scanning."""

    span_ticks: int
    tick_by_tick_steps: int
    horizon_steps: int
    horizon_source_checks: int
    fell_back_to_tick_by_tick: bool
    saves_work: bool


def compare_horizon_vs_tick_by_tick(
    start_tick: int,
    end_tick: int,
    causal_sources: Sequence[CausalSource],
    *,
    coverage_complete: bool = True,
) -> HorizonCostReport:
    """Measure exact stepping and bound-check overhead across ``[start_tick, end_tick]``.

    Conservatively requires BOTH ``horizon_steps < span_ticks`` AND
    ``horizon_source_checks < span_ticks`` (with zero tick-by-tick fallbacks) to
    claim ``saves_work=True`` — directly aligning with ``world-cases.md`` and ``sleep.md``.
    """
    _require_int(start_tick, "start_tick", min_value=0)
    _require_int(end_tick, "end_tick", min_value=0)
    if not isinstance(coverage_complete, bool):
        raise TypeError("coverage_complete must be a bool.")
    if end_tick < start_tick:
        raise ValueError("end_tick must be >= start_tick")
    span = end_tick - start_tick
    if span == 0:
        return HorizonCostReport(
            span_ticks=0,
            tick_by_tick_steps=0,
            horizon_steps=0,
            horizon_source_checks=0,
            fell_back_to_tick_by_tick=False,
            saves_work=False,
        )

    cur = start_tick
    active = list(causal_sources)
    h_steps = 0
    h_checks = 0
    fell_back = False

    for _ in range(span + 1):
        if cur >= end_tick:
            break
        verdict = safe_skip_until(cur, end_tick, active, coverage_complete=coverage_complete)
        h_steps += 1
        h_checks += verdict.horizon_checks_cost
        if verdict.mode == "fallback_tick_by_tick":
            fell_back = True
            cur = verdict.safe_next_tick
            continue
        nxt = verdict.safe_next_tick
        if nxt <= cur:
            # Consume overdue sources at cur, then advance 1 tick if still needed.
            active = [s for s in active if s.earliest_tick is None or s.earliest_tick > cur]
            cur += 1
        else:
            cur = nxt
            active = [s for s in active if s.earliest_tick is None or s.earliest_tick > cur]

    saves_work = (not fell_back) and (h_steps < span) and (h_checks < span)
    return HorizonCostReport(
        span_ticks=span,
        tick_by_tick_steps=span,
        horizon_steps=h_steps,
        horizon_source_checks=h_checks,
        fell_back_to_tick_by_tick=fell_back,
        saves_work=saves_work,
    )
