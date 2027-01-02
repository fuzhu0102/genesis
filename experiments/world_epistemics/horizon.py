"""Conservative causal event-horizon, bilateral conflict adjudicator, and reconsideration.

First-principles Track 3 (W + S + D1) design:
- ``resolve_bridge_slot``:
  - Order-invariant simultaneous conflict resolution for bridge arch (W1) and contentious
    Phase-2 targets (boat rental, shared-permit channel transit, bilateral transfers).
  - **Bilateral transfer consent (Problem 4A)**: resource transfer requires BOTH giver's
    independent ``transfer_give`` request + permit AND receiver's independent matching
    ``transfer_receive`` request + permit. Unmatched/mismatched/unconsented transfers are
    blocked without altering inventory or consuming giver permit; matched commits defer
    recipient credits until all clusters finish (cross-cluster rename invariance) and
    decrement BOTH parties' permits.
- ``reconsideration_step`` (R1-R8): fail-closed continuity provenance with ``_UNSET``
  override semantics, ``EpistemicExposure``-based R3 trigger gating (never conflating
  hearsay with verified truth), strict state transitions (incl. ``decide_before_notice``),
  and ``permit_granted=False`` across all paths with separate ``execution_eligible``.
- ``HorizonCoverageCertificate`` & ``safe_skip_until`` (Problem 4B):
  - **Zero fail-open defaults**: skipping time requires an explicit coverage certificate
    proving ALL world entities (including distant silent ones), environment clocks, and
    in-flight channels are covered, PLUS explicit ``zero_pending_sources_attested=True``
    when ``causal_sources`` is empty. Overdue sources always stop at ``now_tick`` first.

Pure CPython 3.12+ standard library only. No closed-loop runner, no LLM calls,
no Frame 01 imports, and no hardcoded personal-decision overrides (D12).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from typing import Any, Mapping, Sequence

try:
    from .epistemic_matrix import UNKNOWN, EpistemicExposure, _all_values_agree, _values_equal_strict
except ImportError:  # pragma: no cover - direct script execution fallback
    from epistemic_matrix import (  # type: ignore[no-redef]
        UNKNOWN,
        EpistemicExposure,
        _all_values_agree,
        _values_equal_strict,
    )


_UNSET = object()

_VALID_CLOCK_KINDS = frozenset({"world_tick", "owner_awake_tick"})
_VALID_TRIGGER_KINDS = frozenset({"time_window", "epistemic_fact"})
_BILATERAL_ACTIONS = frozenset({"transfer_give", "transfer_receive"})


def _is_strict_int(val: object) -> bool:
    return type(val) is int


def _require_int(val: object, name: str, *, min_value: int | None = None) -> int:
    if not _is_strict_int(val):
        raise TypeError(f"{name} must be a non-bool int, got {type(val).__name__}: {val!r}")
    assert isinstance(val, int)
    if min_value is not None and val < min_value:
        raise ValueError(f"{name} must be >= {min_value}, got {val}")
    return val


# ---------------------------------------------------------------------------
# Part 1: Bridge/Boat Conflict Adjudicator & Bilateral Transfer (W1-W6, 4A)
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
    counterparty: str | None = None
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
        if self.action in _BILATERAL_ACTIONS:
            if not isinstance(self.counterparty, str) or not self.counterparty.strip():
                raise ValueError(f"{self.action} permit requires a non-blank counterparty.")
            if self.counterparty == self.issuer:
                raise ValueError(f"{self.action} permit counterparty cannot equal issuer.")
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
    status: str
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
    voyage_status: str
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
    """Candidate action submitted for world adjudication at ``state.tick``.

    Bilateral resource transfers require BOTH a giver's ``transfer_give`` AND a
    receiver's matching ``transfer_receive``, each backed by its own permit.
    """

    actor: str
    op_id: str
    action: str  # lower_beam | enter_arch | transit_channel | transfer_give | transfer_receive | cancel_voyage | rent_boat | revoke_permit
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
    """Explicit, order-invariant arbitration rule for simultaneous conflicts."""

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
            n = len(rank)
            return min(
                ordered,
                key=lambda r: (
                    rank.get(r.actor, n),
                    rank.get(r.counterparty or "", n),
                    r.canonical_key,
                ),
            )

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
                    rank.get(r.counterparty or "", n),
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

    First-principles guarantees:
    - Order-invariant across arbitrary permutations of ``requests``.
    - Bilateral transfer consent (Problem 4A): ``transfer_give`` commits ONLY when paired
      with an independent matching ``transfer_receive`` backed by the receiver's own active
      permit; missing/mismatched receiver consent leaves stock and giver permit untouched.
    - Deferred Phase-2D ``incoming_credits`` ensure same-tick incoming goods cannot be spent
      mid-tick, eliminating cross-cluster rename bias.
    - Every permit-consuming action validates ``permit.action`` and ``remaining_qty >= qty``
      and decrements ``remaining_qty`` on commit.
    - Scoped ``EntityOutcome`` never leaks hidden opponent identities (W4).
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

    canonical_requests = sorted(requests, key=lambda r: r.canonical_key)

    # Phase 0: Idempotent (actor, op_id) replay & payload-conflict check.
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

    # Phase 1: Permit revocations take effect before new permit-dependent commits.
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

    cancel_reqs: list[SlotRequest] = []
    rent_reqs: list[SlotRequest] = []
    transit_reqs: list[SlotRequest] = []
    give_reqs: list[SlotRequest] = []
    recv_reqs: list[SlotRequest] = []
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
        elif req.action == "transfer_give":
            give_reqs.append(req)
        elif req.action == "transfer_receive":
            recv_reqs.append(req)
        else:
            unsupported_reqs.append(req)

    for req in unsupported_reqs:
        _record(req, "blocked_unsupported_action", visible_fact=f"unknown_action={req.action}")

    # Phase 2A: Voluntary voyage cancellations (always precede same-tick rentals).
    for req in cancel_reqs:
        boat = boats.get(req.target_id)
        if boat is None:
            _record(req, "blocked_unknown_boat", visible_fact="boat_not_found")
            continue
        if boat.holder != req.actor:
            _record(req, "blocked_not_boat_holder", visible_fact="caller_does_not_hold_boat")
            continue
        boats[req.target_id] = replace(boat, holder=None, voyage_status="cancelled_voluntarily")
        _record(
            req,
            "committed",
            cost_paid=req.cost,
            visible_fact="voyage_cancelled_voluntarily",
            basis="voluntary_cancel_prior_to_bridge_knowledge",
        )

    # Phase 2B: Boat rentals grouped per boat_id and arbitrated via tie_rule.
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
        boats[boat_id] = replace(
            boat,
            holder=winner.actor,
            voyage_status="rented",
            freight_paid_by=boat.freight_paid_by + ((winner.actor, winner.cost),),
        )
        summary = ",".join(f"{c.actor}:{c.op_id}" for c in contenders)
        _record(
            winner,
            "committed",
            cost_paid=winner.cost,
            visible_fact="boat_rented",
            basis=(
                f"independent_rental_by:{winner.actor}"
                if len(contenders) == 1
                else f"tie_rule={tie_rule.mode};contenders=[{summary}];winner={winner.actor}:{winner.op_id}"
            ),
        )
        for loser in contenders:
            if loser is winner:
                continue
            _record(
                loser,
                "blocked_by_conflict",
                visible_fact="boat_unavailable_simultaneous_conflict",
                basis=f"tie_rule={tie_rule.mode};contenders=[{summary}];winner={winner.actor}:{winner.op_id}",
            )

    # Phase 2C: Independent channel transits (enforces permit.action, remaining_qty, decrement, tie_rule).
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
        summary = ",".join(f"{c.actor}:{c.op_id}" for c in pending_pool)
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
                    else f"tie_rule={tie_rule.mode};contenders=[{summary}];winner={winner.actor}:{winner.op_id}"
                ),
            )
        for loser in pending_pool:
            _record(
                loser,
                "blocked_by_conflict",
                visible_fact="permit_quota_exhausted_simultaneous_conflict",
                basis=f"tie_rule={tie_rule.mode};contenders=[{summary}];remaining={permits[pid].remaining_qty}",
            )

    # Phase 2D: Bilateral resource transfers (Problem 4A) — requires BOTH give & receive permits!
    valid_gives: list[SlotRequest] = []
    for req in give_reqs:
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
        if not req.counterparty or req.counterparty == req.actor:
            _record(req, "blocked_invalid_counterparty", visible_fact="valid_counterparty_required")
            continue
        if req.permit_id is None or req.permit_id not in permits:
            _record(req, "blocked_invalid_permit", visible_fact="give_permit_required")
            continue
        permit = permits[req.permit_id]
        if (
            permit.issuer != req.actor
            or permit.grantee != req.actor
            or permit.action != "transfer_give"
            or permit.target_id != req.target_id
            or permit.counterparty != req.counterparty
        ):
            _record(req, "blocked_invalid_permit", visible_fact="give_permit_scope_mismatch")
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
        valid_gives.append(req)

    valid_receives: list[SlotRequest] = []
    for req in recv_reqs:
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
        if not req.counterparty or req.counterparty == req.actor:
            _record(req, "blocked_invalid_counterparty", visible_fact="valid_counterparty_required")
            continue
        if req.permit_id is None or req.permit_id not in permits:
            _record(req, "blocked_invalid_permit", visible_fact="receive_permit_required")
            continue
        permit = permits[req.permit_id]
        if (
            permit.issuer != req.actor
            or permit.grantee != req.actor
            or permit.action != "transfer_receive"
            or permit.target_id != req.target_id
            or permit.counterparty != req.counterparty
        ):
            _record(req, "blocked_invalid_permit", visible_fact="receive_permit_scope_mismatch")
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
        valid_receives.append(req)

    # Exact bilateral pairing by (giver, receiver, resource_id, qty).
    # When one side has more identical requests than the other, select paired items via tie_rule.
    gives_by_key: dict[tuple[str, str, str, int], list[SlotRequest]] = {}
    receives_by_key: dict[tuple[str, str, str, int], list[SlotRequest]] = {}

    for g in valid_gives:
        assert g.counterparty is not None
        gives_by_key.setdefault((g.actor, g.counterparty, g.target_id, g.qty), []).append(g)
    for r in valid_receives:
        assert r.counterparty is not None
        receives_by_key.setdefault((r.counterparty, r.actor, r.target_id, r.qty), []).append(r)

    matched_pairs: list[tuple[SlotRequest, SlotRequest]] = []
    unmatched_gives: list[SlotRequest] = []
    unmatched_recvs: list[SlotRequest] = []

    for pkey in sorted(set(gives_by_key) | set(receives_by_key)):
        g_pool = list(gives_by_key.get(pkey, []))
        r_pool = list(receives_by_key.get(pkey, []))
        pair_count = min(len(g_pool), len(r_pool))
        selected_g: list[SlotRequest] = []
        selected_r: list[SlotRequest] = []
        for _ in range(pair_count):
            if len(g_pool) == pair_count - len(selected_g):
                wg = g_pool.pop(0)
            else:
                wg = tie_rule.select_winner(g_pool, state.tick)
                g_pool.remove(wg)
            if len(r_pool) == pair_count - len(selected_r):
                wr = r_pool.pop(0)
            else:
                wr = tie_rule.select_winner(r_pool, state.tick)
                r_pool.remove(wr)
            selected_g.append(wg)
            selected_r.append(wr)
        for wg, wr in zip(selected_g, selected_r):
            matched_pairs.append((wg, wr))
        unmatched_gives.extend(g_pool)
        unmatched_recvs.extend(r_pool)

    unmatched_recv_pairs = {(r.counterparty, r.actor) for r in unmatched_recvs if r.counterparty}
    unmatched_give_pairs = {(g.actor, g.counterparty) for g in unmatched_gives if g.counterparty}

    for ug in unmatched_gives:
        if (ug.actor, ug.counterparty) in unmatched_recv_pairs:
            _record(
                ug,
                "blocked_counterparty_mismatch",
                visible_fact="counterparty_resource_or_qty_mismatch",
                basis="bilateral_terms_mismatch_giver_permit_untouched",
            )
        else:
            _record(
                ug,
                "blocked_missing_counterparty_permit",
                visible_fact="counterparty_did_not_authorize_receipt",
                basis="no_valid_counterparty_receive_permit_giver_permit_untouched",
            )

    for ur in unmatched_recvs:
        if (ur.counterparty, ur.actor) in unmatched_give_pairs:
            _record(
                ur,
                "blocked_counterparty_mismatch",
                visible_fact="counterparty_resource_or_qty_mismatch",
                basis="bilateral_terms_mismatch_receiver_permit_untouched",
            )
        else:
            _record(
                ur,
                "blocked_missing_counterparty_permit",
                visible_fact="counterparty_did_not_authorize_delivery",
                basis="no_valid_counterparty_give_permit_receiver_permit_untouched",
            )

    # Group matched bilateral pairs into connected contention clusters sharing giver stock
    # or either party's permit_id, then arbitrate via tie_rule with deferred incoming_credits.
    clusters: list[list[tuple[SlotRequest, SlotRequest]]] = []
    for pair in matched_pairs:
        g_req, r_req = pair
        pair_keys = {
            ("stock", g_req.actor, g_req.target_id),
            ("permit", g_req.permit_id or ""),
            ("permit", r_req.permit_id or ""),
        }
        matched_idx: list[int] = []
        for idx, cluster in enumerate(clusters):
            c_keys = set()
            for cg, cr in cluster:
                c_keys.add(("stock", cg.actor, cg.target_id))
                c_keys.add(("permit", cg.permit_id or ""))
                c_keys.add(("permit", cr.permit_id or ""))
            if pair_keys & c_keys:
                matched_idx.append(idx)
        if not matched_idx:
            clusters.append([pair])
        else:
            primary = clusters[matched_idx[0]]
            primary.append(pair)
            for idx in reversed(matched_idx[1:]):
                primary.extend(clusters.pop(idx))

    incoming_credits: dict[tuple[str, str], int] = {}
    for cluster in clusters:
        pending_pairs = list(cluster)
        contenders_str = ",".join(f"{cg.actor}:{cg.op_id}<->{cr.actor}:{cr.op_id}" for cg, cr in pending_pairs)
        for _ in range(len(pending_pairs)):
            feasible_pairs = [
                (cg, cr)
                for cg, cr in pending_pairs
                if cg.permit_id is not None
                and cr.permit_id is not None
                and cg.qty <= permits[cg.permit_id].remaining_qty
                and cr.qty <= permits[cr.permit_id].remaining_qty
                and cg.qty <= resources.get((cg.actor, cg.target_id), 0)
            ]
            if not feasible_pairs:
                break
            give_to_pair = {cg: (cg, cr) for cg, cr in feasible_pairs}
            win_give = tie_rule.select_winner(tuple(give_to_pair.keys()), state.tick)
            win_pair = give_to_pair[win_give]
            pending_pairs.remove(win_pair)
            wg, wr = win_pair
            assert wg.permit_id is not None and wr.permit_id is not None

            g_permit = permits[wg.permit_id]
            r_permit = permits[wr.permit_id]
            avail = resources.get((wg.actor, wg.target_id), 0)
            resources[(wg.actor, wg.target_id)] = avail - wg.qty
            credit_key = (wr.actor, wr.target_id)
            incoming_credits[credit_key] = incoming_credits.get(credit_key, 0) + wg.qty
            permits[wg.permit_id] = replace(g_permit, remaining_qty=g_permit.remaining_qty - wg.qty)
            permits[wr.permit_id] = replace(r_permit, remaining_qty=r_permit.remaining_qty - wr.qty)

            basis_suffix = (
                f"bilateral:give_permit={wg.permit_id}(rem={permits[wg.permit_id].remaining_qty}),"
                f"recv_permit={wr.permit_id}(rem={permits[wr.permit_id].remaining_qty})"
            )
            full_basis = (
                basis_suffix
                if len(cluster) == 1
                else f"tie_rule={tie_rule.mode};contenders=[{contenders_str}];{basis_suffix}"
            )
            _record(
                wg,
                "committed",
                committed_qty=wg.qty,
                cost_paid=wg.cost,
                visible_fact=f"gave_qty={wg.qty}",
                basis=full_basis,
            )
            _record(
                wr,
                "committed",
                committed_qty=wr.qty,
                cost_paid=wr.cost,
                visible_fact=f"received_qty={wr.qty}",
                basis=full_basis,
            )

        for lg, lr in pending_pairs:
            conflict_basis = f"tie_rule={tie_rule.mode};contenders=[{contenders_str}]"
            _record(
                lg,
                "blocked_by_conflict",
                visible_fact="stock_or_permit_exhausted_simultaneous_conflict",
                basis=conflict_basis,
            )
            _record(
                lr,
                "blocked_by_conflict",
                visible_fact="stock_or_permit_exhausted_simultaneous_conflict",
                basis=conflict_basis,
            )

    for credit_key, credit_qty in incoming_credits.items():
        resources[credit_key] = resources.get(credit_key, 0) + credit_qty

    # Phase 3: Bridge arch conflict set (W1, W2, W4, W6) with permit qty check & decrement.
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
    """Reference free-recall formula from docs/continuity/reconsideration.md (R1)."""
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
    """Explicit owner-registered reconsideration opportunity (fail-closed continuity & triggers).

    - ``allow_unverified_claim_trigger`` defaults fail-closed to ``False`` (hearsay alone
      returns ``trigger_unverified_claim_only`` unless owner explicitly opted in).
    - ``trigger_on_conflict`` defaults fail-closed to ``False`` (conflicting evidence
      returns ``trigger_conflicting_evidence`` unless owner explicitly opted in to a
      conflict-inspection alert).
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
    allow_unverified_claim_trigger: bool = False
    trigger_on_conflict: bool = False
    linked_permit_id: str | None = None
    state: str = "registered"
    satisfied_at: int | None = None
    delivery_attempts: tuple[int, ...] = ()
    delivered_at: int | None = None
    noticed_at: int | None = None
    decided_at: int | None = None
    decision_outcome: str | None = None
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
        if type(self.allow_unverified_claim_trigger) is not bool:
            raise TypeError("allow_unverified_claim_trigger must be a bool.")
        if type(self.trigger_on_conflict) is not bool:
            raise TypeError("trigger_on_conflict must be a bool.")
        if self.continuity_proven is not None and type(self.continuity_proven) is not bool:
            raise TypeError("continuity_proven must be bool or None.")


@dataclass(frozen=True)
class ReconsiderationResult:
    """Result of one reconsideration registration, trigger/delivery, or owner decision step."""

    item: ReconsiderationItem | None
    status: str
    permit_granted: bool = False  # Always False: reconsideration never mints permits (R7)
    execution_eligible: bool = False
    existing_permit_revoked: bool = False
    focus_acquired: bool = False
    trigger_basis: str | None = None  # "time_window" | "direct_uncontested" | "unverified_claim" | "conflicting_evidence_alert"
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
    allow_unverified_claim_trigger: bool = False,
    trigger_on_conflict: bool = False,
    linked_permit_id: str | None = None,
    capacity_available: bool = True,
    continuity_proven: bool | None = None,
) -> ReconsiderationResult:
    """Register a reconsideration item strictly on ``owner``'s explicit choice (R2, R5, R8)."""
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
    if type(allow_unverified_claim_trigger) is not bool:
        raise TypeError("allow_unverified_claim_trigger must be a bool.")
    if type(trigger_on_conflict) is not bool:
        raise TypeError("trigger_on_conflict must be a bool.")
    if type(capacity_available) is not bool:
        raise TypeError("capacity_available must be a bool.")
    if continuity_proven is not None and type(continuity_proven) is not bool:
        raise TypeError("continuity_proven must be bool or None.")

    if requester != owner:
        return ReconsiderationResult(
            item=None,
            status="plain_suggestion_only",
            note=f"requester={requester} cannot register reconsideration for owner={owner}",
        )
    if continuity_proven is not True:
        return ReconsiderationResult(
            item=None,
            status="continuity_unproven",
            note="cannot_register_private_reconsideration_without_continuity_basis",
        )
    if not capacity_available:
        return ReconsiderationResult(
            item=None,
            status="rejected_capacity",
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
        allow_unverified_claim_trigger=allow_unverified_claim_trigger,
        trigger_on_conflict=trigger_on_conflict,
        linked_permit_id=linked_permit_id,
        state="registered",
        history_log=(f"registered:rev=1:basis={source_basis}",),
        continuity_proven=True,
    )
    return ReconsiderationResult(item=item, status="registered")


def _evaluate_epistemic_trigger(
    item: ReconsiderationItem,
    exposure: EpistemicExposure | None,
    now_clk: int,
) -> tuple[bool, str, str | None]:
    """Evaluate R3 epistemic trigger strictly without usurping individual belief (P0-1).

    Returns ``(triggered, status_if_not_triggered_or_delivered, trigger_basis)``:
    - ``direct_uncontested``: requires ``consensus_value is not UNKNOWN`` and ``bool(consensus_value)``,
      backed by grounded non-future direct/receipt records at the LATEST direct tick (never
      triggered by stale superseded observations or hidden conflicts).
    - ``conflicting_evidence``: fail-closed ``trigger_conflicting_evidence`` by default; only
      triggers as ``conflicting_evidence_alert`` when ``item.trigger_on_conflict=True``.
    - ``claims_only_unverified``: fail-closed ``trigger_unverified_claim_only`` by default; only
      triggers as ``unverified_claim`` when ``item.allow_unverified_claim_trigger=True`` and all
      grounded non-future read claims agree on a truthy value.
    """
    if (
        not isinstance(exposure, EpistemicExposure)
        or exposure.entity != item.owner
        or exposure.fact_key != item.trigger_fact_key
        or not _is_strict_int(exposure.tick)
        or exposure.tick < 0
        or exposure.exposure_status == "no_exposure"
    ):
        return False, "trigger_unknown_or_unmet", None
    if item.clock_kind == "world_tick" and exposure.tick > now_clk:
        return False, "trigger_unknown_or_unmet", None

    # Validate ALL direct observations, receipts, and read claims strictly (fail-closed on any malformed/future item).
    valid_direct: list[tuple[int, Any]] = []
    for obs in exposure.direct_observations:
        if not (
            isinstance(obs.event_id, str)
            and obs.event_id.strip()
            and _is_strict_int(obs.tick)
            and 0 <= obs.tick <= exposure.tick
            and (item.clock_kind != "world_tick" or obs.tick <= now_clk)
            and obs.value is not UNKNOWN
        ):
            return False, "trigger_unknown_or_unmet", None
        valid_direct.append((obs.tick, obs.value))
    for rcpt in exposure.personal_receipts:
        if not (
            isinstance(rcpt.event_id, str)
            and rcpt.event_id.strip()
            and isinstance(rcpt.op_id, str)
            and rcpt.op_id.strip()
            and _is_strict_int(rcpt.tick)
            and 0 <= rcpt.tick <= exposure.tick
            and (item.clock_kind != "world_tick" or rcpt.tick <= now_clk)
            and rcpt.value is not UNKNOWN
        ):
            return False, "trigger_unknown_or_unmet", None
        valid_direct.append((rcpt.tick, rcpt.value))

    valid_claims: list[Any] = []
    for claim in exposure.received_claims:
        if not (
            isinstance(claim.event_id, str)
            and claim.event_id.strip()
            and isinstance(claim.speaker, str)
            and claim.speaker.strip()
            and isinstance(claim.msg_id, str)
            and claim.msg_id.strip()
            and _is_strict_int(claim.sent_tick)
            and _is_strict_int(claim.delivered_tick)
            and _is_strict_int(claim.read_tick)
            and 0 <= claim.sent_tick <= claim.delivered_tick <= claim.read_tick <= exposure.tick
            and (item.clock_kind != "world_tick" or claim.read_tick <= now_clk)
            and claim.claim_value is not UNKNOWN
        ):
            return False, "trigger_unknown_or_unmet", None
        valid_claims.append(claim.claim_value)

    if not valid_direct and not valid_claims:
        return False, "trigger_unknown_or_unmet", None

    # Compute ground-truth structural conflict independently (defense-in-depth against forged status).
    latest_direct_vals: list[Any] = []
    direct_conflict = False
    if valid_direct:
        max_direct_tick = max(t for t, _ in valid_direct)
        latest_direct_vals = [v for t, v in valid_direct if t == max_direct_tick]
        direct_conflict = not _all_values_agree(latest_direct_vals)

    claims_conflict = not _all_values_agree(valid_claims)
    cross_conflict = (
        bool(latest_direct_vals)
        and not direct_conflict
        and any(not _values_equal_strict(cv, latest_direct_vals[0]) for cv in valid_claims)
    )
    effective_conflict = (
        exposure.exposure_status == "conflicting_evidence"
        or direct_conflict
        or claims_conflict
        or cross_conflict
    )

    if effective_conflict:
        if item.trigger_on_conflict:
            return True, "delivered", "conflicting_evidence_alert"
        return False, "trigger_conflicting_evidence", None

    if exposure.exposure_status == "direct_uncontested":
        if (
            not latest_direct_vals
            or exposure.consensus_value is UNKNOWN
            or not _values_equal_strict(latest_direct_vals[0], exposure.consensus_value)
            or not bool(exposure.consensus_value)
        ):
            return False, "trigger_unknown_or_unmet", None
        return True, "delivered", "direct_uncontested"

    if exposure.exposure_status == "claims_only_unverified":
        if not valid_claims or not bool(valid_claims[0]):
            return False, "trigger_unknown_or_unmet", None
        if item.allow_unverified_claim_trigger:
            return True, "delivered", "unverified_claim"
        return False, "trigger_unverified_claim_only", None

    return False, "trigger_unknown_or_unmet", None


def reconsideration_step(
    item: ReconsiderationItem,
    *,
    action: str,
    actor: str,
    current_clock: int | None = None,
    clock_readings: Mapping[str, int] | None = None,
    incoming_revision: int | None = None,
    epistemic_exposure: EpistemicExposure | None = None,
    safety_priority_active: bool = False,
    new_window: tuple[int, int] | None = None,
    new_trigger_tick: int | None = None,
    continuity_proven: Any = _UNSET,
    cold_pool_rank: int | None = None,
    fresh_permit_active: bool = False,
    resource_damaged: bool = False,
) -> ReconsiderationResult:
    """Advance one explicit step on ``ReconsiderationItem`` (R1-R8)."""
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
                note=f"missing_clock_reading_for:{item.clock_kind}",
            )
        now_clk = _require_int(
            clock_readings[item.clock_kind], f"clock_readings[{item.clock_kind!r}]", min_value=0
        )
    elif current_clock is not None:
        now_clk = _require_int(current_clock, "current_clock", min_value=0)
    else:
        return ReconsiderationResult(
            item=item,
            status="clock_reading_unknown",
            note="neither_current_clock_nor_clock_readings_provided",
        )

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
                note="cancelled_item_ignores_delayed_delivery_and_keeps_history",
            )
        if item.state == "decided":
            return ReconsiderationResult(item=item, status="already_decided_rejected")
        if item.state == "missed_window":
            return ReconsiderationResult(item=item, status="already_missed_window_rejected")
        if rev != item.revision:
            preserved = replace(
                item,
                history_log=item.history_log
                + (f"stale_revision_ignored:got={rev},cur={item.revision}@{now_clk}",),
            )
            return ReconsiderationResult(item=preserved, status="stale_revision_rejected")
        if rev in item.delivered_revisions:
            deduped = replace(
                item,
                history_log=item.history_log + (f"duplicate_delivery_ignored:rev={rev}@{now_clk}",),
            )
            return ReconsiderationResult(item=deduped, status="duplicate_ignored")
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
                note="clock_passed_window_end_no_auto_backfill",
            )
        if now_clk < item.window_start:
            return ReconsiderationResult(item=item, status="not_yet_in_window")

        trigger_basis: str | None
        if item.trigger_kind == "time_window":
            t_req = item.window_start if item.trigger_tick is None else item.trigger_tick
            if now_clk < t_req:
                return ReconsiderationResult(item=item, status="trigger_not_satisfied")
            trigger_basis = "time_window"
        elif item.trigger_kind == "epistemic_fact":
            ok, rej_status, trigger_basis = _evaluate_epistemic_trigger(item, epistemic_exposure, now_clk)
            if not ok:
                return ReconsiderationResult(
                    item=item,
                    status=rej_status,
                    note=f"epistemic_trigger_not_fired:{rej_status}",
                )
        else:
            raise ValueError(f"Unsupported trigger_kind: {item.trigger_kind!r}")

        if safety_priority_active:
            deferred = replace(
                item,
                state="deferred_safety",
                satisfied_at=item.satisfied_at if item.satisfied_at is not None else now_clk,
                delivery_attempts=item.delivery_attempts + (now_clk,),
                history_log=item.history_log + (f"deferred_safety:rev={rev}:basis={trigger_basis}@{now_clk}",),
            )
            return ReconsiderationResult(
                item=deferred,
                status="deferred_safety",
                trigger_basis=trigger_basis,
                note="safety_avoidance_takes_priority",
            )

        delivered = replace(
            item,
            state="delivered",
            satisfied_at=item.satisfied_at if item.satisfied_at is not None else now_clk,
            delivery_attempts=item.delivery_attempts + (now_clk,),
            delivered_at=now_clk,
            delivered_revisions=item.delivered_revisions | {rev},
            history_log=item.history_log + (f"delivered:rev={rev}:basis={trigger_basis}@{now_clk}",),
        )
        return ReconsiderationResult(item=delivered, status="delivered", trigger_basis=trigger_basis)

    if actor != item.owner:
        return ReconsiderationResult(
            item=item,
            status="unauthorized_actor",
            note=f"actor={actor} cannot act on owner={item.owner}'s reconsideration item",
        )

    if action == "notice":
        rev = item.revision if incoming_revision is None else incoming_revision
        if item.state == "cancelled" or rev != item.revision:
            return ReconsiderationResult(item=item, status="stale_or_cancelled_rejected")
        if item.state == "decided":
            return ReconsiderationResult(item=item, status="already_decided_rejected")
        if item.state == "noticed":
            return ReconsiderationResult(item=item, status="already_noticed")
        if item.state == "missed_window":
            return ReconsiderationResult(item=item, status="already_missed_window_rejected")
        if item.state not in {"delivered", "deferred_safety"} or rev not in item.delivered_revisions:
            return ReconsiderationResult(item=item, status="not_delivered_yet")
        if item.delivered_at is None or now_clk < item.delivered_at:
            return ReconsiderationResult(item=item, status="notice_before_delivery_rejected")
        if safety_priority_active:
            return ReconsiderationResult(
                item=replace(
                    item,
                    state="deferred_safety",
                    history_log=item.history_log + (f"notice_deferred_safety@{now_clk}",),
                ),
                status="deferred_safety",
            )
        if now_clk > item.window_end:
            return ReconsiderationResult(
                item=replace(
                    item,
                    state="missed_window",
                    history_log=item.history_log + (f"notice_missed_window@{now_clk}",),
                ),
                status="missed_window",
            )
        noticed = replace(
            item,
            state="noticed",
            noticed_at=now_clk,
            history_log=item.history_log + (f"noticed:rev={rev}@{now_clk}",),
        )
        return ReconsiderationResult(item=noticed, status="noticed", focus_acquired=True)

    if action == "cancel":
        if item.state == "cancelled":
            return ReconsiderationResult(item=item, status="stale_or_cancelled_rejected")
        if item.state == "decided":
            return ReconsiderationResult(item=item, status="already_decided_rejected")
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
            note="reminder_cancelled_without_revoking_independent_permit_or_erasing_history",
        )

    if action == "reschedule":
        if item.state == "cancelled":
            return ReconsiderationResult(item=item, status="stale_or_cancelled_rejected")
        if item.state == "decided":
            return ReconsiderationResult(item=item, status="already_decided_rejected")
        if new_window is None or len(new_window) != 2:
            raise ValueError("reschedule requires new_window=(start, end).")
        w_start = _require_int(new_window[0], "new_window[0]", min_value=0)
        w_end = _require_int(new_window[1], "new_window[1]", min_value=0)
        if w_start > w_end:
            raise ValueError("reschedule requires new_window start <= end.")
        if new_trigger_tick is not None:
            _require_int(new_trigger_tick, "new_trigger_tick", min_value=0)
        next_rev = item.revision + 1
        resolved_trigger_tick = (
            new_trigger_tick
            if new_trigger_tick is not None
            else (None if item.trigger_kind == "epistemic_fact" else w_start)
        )
        rescheduled = replace(
            item,
            revision=next_rev,
            window_start=w_start,
            window_end=w_end,
            trigger_tick=resolved_trigger_tick,
            state="registered",
            decision_outcome="deferred",
            history_log=item.history_log
            + (f"rescheduled:rev={next_rev}:window={(w_start, w_end)}@{now_clk}",),
        )
        return ReconsiderationResult(item=rescheduled, status="rescheduled")

    if action in {"decide_undecided", "decide_refuse", "decide_re_agree"}:
        if item.state == "cancelled":
            return ReconsiderationResult(item=item, status="stale_or_cancelled_rejected")
        if item.state == "decided":
            return ReconsiderationResult(item=item, status="already_decided_rejected")
        if item.state != "noticed":
            return ReconsiderationResult(
                item=item,
                status="must_notice_before_reconsideration_decision",
            )
        if item.noticed_at is not None and now_clk < item.noticed_at:
            return ReconsiderationResult(
                item=item,
                status="decide_before_notice_rejected",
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
            return ReconsiderationResult(item=updated, status="kept_undecided", focus_acquired=True)

        if action == "decide_refuse":
            updated = replace(
                item,
                state="decided",
                decided_at=now_clk,
                decision_outcome="refused",
                history_log=item.history_log + (f"decided:refused@{now_clk}",),
            )
            return ReconsiderationResult(item=updated, status="refused", focus_acquired=True)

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
                focus_acquired=True,
                note="decision_recorded_but_separate_permit_still_required",
            )
        if resource_damaged:
            return ReconsiderationResult(
                item=updated,
                status="blocked_resource_damaged",
                focus_acquired=True,
                note="physical_damage_blocked_execution_owner_decision_remains_re_agreed",
            )
        return ReconsiderationResult(
            item=updated,
            status="re_agreed_and_eligible",
            permit_granted=False,
            execution_eligible=True,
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
# Part 3: Fail-Closed Conservative Event-Horizon (world-cases.md, sleep.md, 4B)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class HorizonCoverageCertificate:
    """Mandatory fail-closed coverage certificate required by ``safe_skip_until`` (Problem 4B).

    Has ZERO fail-open defaults:
    - ``world_roster`` must be non-empty and list EVERY world entity (including distant
      silent/unvisited entities).
    - ``covered_entities`` must be a superset of ``world_roster``.
    - ``environment_clocks_covered`` and ``in_flight_channels_covered`` must both be ``True``.
    - ``zero_pending_sources_attested`` defaults fail-closed to ``False`` and must be
      explicitly ``True`` whenever ``causal_sources`` is empty.
    """

    world_roster: frozenset[str]
    covered_entities: frozenset[str]
    environment_clocks_covered: bool
    in_flight_channels_covered: bool
    zero_pending_sources_attested: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.world_roster, frozenset):
            raise TypeError("world_roster must be a frozenset[str].")
        if not isinstance(self.covered_entities, frozenset):
            raise TypeError("covered_entities must be a frozenset[str].")
        for label, group in (
            ("world_roster", self.world_roster),
            ("covered_entities", self.covered_entities),
        ):
            for entry in group:
                if not isinstance(entry, str) or not entry.strip():
                    raise ValueError(f"{label} entries must be non-blank strings.")
        for fname in (
            "environment_clocks_covered",
            "in_flight_channels_covered",
            "zero_pending_sources_attested",
        ):
            if not isinstance(getattr(self, fname), bool):
                raise TypeError(f"{fname} must be a bool.")


@dataclass(frozen=True)
class CausalSource:
    """One registered causal source capable of affecting world or body state."""

    source_id: str
    category: str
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
    uncovered_entities: tuple[str, ...] = ()


def _validate_causal_source_runtime(src: object) -> CausalSource:
    """Defensively validate a ``CausalSource`` instance against duck-typing or ``__new__`` bypasses."""
    if not isinstance(src, CausalSource):
        raise TypeError(f"causal_sources entries must be CausalSource instances, got {type(src).__name__}.")
    sid = getattr(src, "source_id", _UNSET)
    cat = getattr(src, "category", _UNSET)
    scope = getattr(src, "scope_id", _UNSET)
    et = getattr(src, "earliest_tick", _UNSET)
    req_obs = getattr(src, "requires_observer", _UNSET)
    if type(sid) is not str or not sid.strip():
        raise ValueError("CausalSource.source_id must be a non-blank str.")
    if type(cat) is not str or not cat.strip():
        raise ValueError("CausalSource.category must be a non-blank str.")
    if scope is not None and type(scope) is not str:
        raise TypeError("CausalSource.scope_id must be str or None.")
    if et is not None and (type(et) is not int or et < 0):
        raise TypeError(f"CausalSource.earliest_tick must be a non-negative non-bool int or None, got {et!r}.")
    if type(req_obs) is not bool:
        raise TypeError("CausalSource.requires_observer must be a bool.")
    return src


def _is_valid_coverage_certificate(coverage: object) -> tuple[bool, str]:
    """Defensively verify ``HorizonCoverageCertificate`` invariants even if ``__post_init__`` was bypassed."""
    if not isinstance(coverage, HorizonCoverageCertificate):
        return False, "invalid_coverage_certificate"
    roster = getattr(coverage, "world_roster", _UNSET)
    covered = getattr(coverage, "covered_entities", _UNSET)
    env_ok = getattr(coverage, "environment_clocks_covered", _UNSET)
    chan_ok = getattr(coverage, "in_flight_channels_covered", _UNSET)
    zero_ok = getattr(coverage, "zero_pending_sources_attested", _UNSET)

    if type(roster) is not frozenset or type(covered) is not frozenset:
        return False, "invalid_coverage_certificate"
    if any(type(e) is not str or not e.strip() for e in roster):
        return False, "invalid_coverage_certificate"
    if any(type(e) is not str or not e.strip() for e in covered):
        return False, "invalid_coverage_certificate"
    if type(env_ok) is not bool or type(chan_ok) is not bool or type(zero_ok) is not bool:
        return False, "invalid_coverage_certificate"
    if not roster:
        return False, "empty_world_roster"
    return True, "valid"


def safe_skip_until(
    now_tick: int,
    target_tick: int,
    causal_sources: Sequence[CausalSource],
    *,
    coverage: HorizonCoverageCertificate | None = None,
) -> SkipVerdict:
    """Compute the fail-closed conservative earliest-event horizon (Problem 4B, P1-2).

    Priority order:
    0. Strict input validation (non-bool ints >= 0; every item in ``causal_sources`` is a
       valid ``CausalSource``; ``coverage`` is a ``HorizonCoverageCertificate`` or ``None``).
    1. Overdue causal sources (``earliest_tick <= now_tick``) ALWAYS stop at ``now_tick``
       before zero-span and before every coverage/uncertainty fallback.
    2. Zero span (``target_tick == now_tick``) when no overdue source exists.
    3. Fail-closed ``HorizonCoverageCertificate`` verification (defensive against
       ``object.__new__`` bypasses):
       - missing certificate -> ``missing_coverage_certificate``;
       - forged/malformed certificate fields -> ``invalid_coverage_certificate``;
       - empty ``world_roster`` -> ``empty_world_roster``;
       - any entity in ``world_roster - covered_entities`` -> ``uncovered_world_entities``;
       - ``not environment_clocks_covered`` -> ``uncovered_environment_clocks``;
       - ``not in_flight_channels_covered`` -> ``uncovered_in_flight_channels``;
       - empty ``causal_sources`` without ``zero_pending_sources_attested=True`` ->
         ``unattested_empty_sources``.
    4. Unknown/blank impact scope -> global ``fallback_tick_by_tick``.
    5. Unknown earliest-tick bound -> ``fallback_tick_by_tick``.
    6. Known earlier blocking source (``< target_tick``) -> ``stop_at_horizon`` at min tick.
    7. All covered, attested, scoped, and bounded ``>= target_tick`` -> ``skip_to_target``.
    """
    _require_int(now_tick, "now_tick", min_value=0)
    _require_int(target_tick, "target_tick", min_value=0)
    if coverage is not None and not isinstance(coverage, HorizonCoverageCertificate):
        raise TypeError("coverage must be a HorizonCoverageCertificate or None.")
    if target_tick < now_tick:
        raise ValueError(f"target_tick ({target_tick}) cannot precede now_tick ({now_tick}).")

    validated_sources = tuple(_validate_causal_source_runtime(s) for s in causal_sources)
    checks_cost = len(validated_sources)
    unknown_scope = tuple(
        sorted(
            (s for s in validated_sources if s.scope_id is None or not s.scope_id.strip()),
            key=lambda s: s.source_id,
        )
    )
    unknown_bound = tuple(
        sorted((s for s in validated_sources if s.earliest_tick is None), key=lambda s: s.source_id)
    )
    overdue = tuple(
        sorted(
            (s for s in validated_sources if s.earliest_tick is not None and s.earliest_tick <= now_tick),
            key=lambda s: (s.earliest_tick if s.earliest_tick is not None else -1, s.source_id),
        )
    )

    cert_valid, cert_err = (
        _is_valid_coverage_certificate(coverage) if coverage is not None else (False, "missing_coverage_certificate")
    )
    uncovered = (
        tuple(sorted(coverage.world_roster - coverage.covered_entities))
        if (coverage is not None and cert_valid)
        else ()
    )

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
            uncovered_entities=uncovered,
        )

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
            uncovered_entities=uncovered,
        )

    def _fallback(reason: str, blocking: Sequence[CausalSource] = ()) -> SkipVerdict:
        return SkipVerdict(
            now_tick=now_tick,
            target_tick=target_tick,
            can_skip_to_target=False,
            safe_next_tick=now_tick + 1,
            mode="fallback_tick_by_tick",
            blocking_sources=tuple(blocking),
            unknown_bound_sources=unknown_bound,
            unknown_scope_sources=unknown_scope,
            reason=reason,
            horizon_checks_cost=checks_cost,
            uncovered_entities=uncovered,
        )

    if not cert_valid:
        return _fallback(cert_err, sorted(validated_sources, key=lambda s: s.source_id))
    assert coverage is not None
    if uncovered:
        return _fallback("uncovered_world_entities", sorted(validated_sources, key=lambda s: s.source_id))
    if not coverage.environment_clocks_covered:
        return _fallback("uncovered_environment_clocks", sorted(validated_sources, key=lambda s: s.source_id))
    if not coverage.in_flight_channels_covered:
        return _fallback("uncovered_in_flight_channels", sorted(validated_sources, key=lambda s: s.source_id))
    if not validated_sources and not coverage.zero_pending_sources_attested:
        return _fallback("unattested_empty_sources")
    if unknown_scope:
        return _fallback("unknown_impact_scope_cannot_localize", unknown_scope)
    if unknown_bound:
        return _fallback("unknown_earliest_tick_bound", unknown_bound)

    blocking = sorted(
        (s for s in validated_sources if s.earliest_tick is not None and s.earliest_tick < target_tick),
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

    mode: str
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
    world_roster: frozenset[str] = frozenset({"e_a", "e_b", "e_c_downstream"}),
    covered_entities: frozenset[str] | None = None,
) -> OvernightBasinOutcome:
    """Pure physical-environment evaluator for the ``sleep.md`` basin overflow scenario."""
    _require_int(start_tick, "start_tick", min_value=0)
    _require_int(overflow_tick, "overflow_tick", min_value=0)
    _require_int(dawn_tick, "dawn_tick", min_value=0)
    if inspection_tick is not None:
        _require_int(inspection_tick, "inspection_tick", min_value=0)
    if start_tick > dawn_tick:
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
        actual_covered = world_roster if covered_entities is None else covered_entities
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
                    )
                )

            cert = HorizonCoverageCertificate(
                world_roster=world_roster,
                covered_entities=actual_covered,
                environment_clocks_covered=True,
                in_flight_channels_covered=True,
                zero_pending_sources_attested=not sources,
            )
            verdict = safe_skip_until(cur, dawn_tick, sources, coverage=cert)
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
    """Result of the ``research/b02/sleep.md`` S3 internal-depletion counterexample."""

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
        ),
    )
    roster = frozenset({"e_sleeper", "e_downstream"})
    cert = HorizonCoverageCertificate(
        world_roster=roster,
        covered_entities=roster,
        environment_clocks_covered=True,
        in_flight_channels_covered=True,
        zero_pending_sources_attested=False,
    )
    verdict = safe_skip_until(sleep_start_tick, dawn_tick, sources, coverage=cert)

    if verdict.mode == "fallback_tick_by_tick":
        return WarmingGearOutcome(
            verdict_mode=verdict.mode,
            stopped_tick=verdict.safe_next_tick,
            backup_heat_available_at_depletion=verdict.safe_next_tick <= backup_heat_end_tick,
            protection_triggered=False,
            avoided_freeze=False,
            delivery_decision=UNKNOWN,
        )

    if verdict.can_skip_to_target and deplete_tick is not None and deplete_tick > dawn_tick:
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
    coverage: HorizonCoverageCertificate | None = None,
) -> HorizonCostReport:
    """Measure stepping and bound-check overhead under an explicit coverage certificate.

    Requires an explicit ``HorizonCoverageCertificate`` (no fail-open default).
    """
    _require_int(start_tick, "start_tick", min_value=0)
    _require_int(end_tick, "end_tick", min_value=0)
    if coverage is not None and not isinstance(coverage, HorizonCoverageCertificate):
        raise TypeError("coverage must be a HorizonCoverageCertificate or None.")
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
        verdict = safe_skip_until(cur, end_tick, active, coverage=coverage)
        h_steps += 1
        h_checks += verdict.horizon_checks_cost
        if verdict.mode == "fallback_tick_by_tick":
            fell_back = True
            cur = verdict.safe_next_tick
            continue
        nxt = verdict.safe_next_tick
        if nxt <= cur:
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
