"""Per-entity, per-tick epistemic exposure ledger, D1 provenance, and conservation auditor.

First-principles Track 3 (W + S + D1) design:
- System W/S records **epistemic exposure & evidence provenance ONLY** — it NEVER decides
  what an individual believes, NEVER lets hearsay overwrite direct observation, NEVER
  promotes unverified claims into objective ``known`` truth, and NEVER breaks ties among
  contradictory messages by ``event_id``.
- Explicit ``UNKNOWN`` sentinel (forbids boolean coercion; distinct from ``False``,
  ``None``, ``0``, and ``""``).
- ``evidence_at`` (aliased as ``knowledge_at``) returns an ``EpistemicExposure`` separating:
  ``direct_observations``, ``personal_receipts``, and ``received_claims`` with structural
  ``exposure_status`` in ``{"no_exposure", "direct_uncontested", "claims_only_unverified",
  "conflicting_evidence"}`` and ``consensus_value`` (``UNKNOWN`` whenever unexposed,
  claims-only, or conflicting).
- Six-stage commitment/transfer provenance table (D1) with causal issuance/revocation
  ordering, duplicate ``permit_id``/``msg_id`` quarantine, resource matching, revision-
  ordered stances, fail-closed continuity provenance, and ``pending_unknown`` resolution.
- Independent roster and object-batch conservation auditor (W3, W7).

Pure CPython 3.12+ standard library only. No closed-loop runner, no LLM calls,
and no imports from retired Frame 01 modules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Collection, Mapping, Sequence


class _UnknownType:
    """Singleton sentinel representing absence of grounded consensus or provenance.

    Deliberately forbids boolean coercion so callers cannot accidentally treat
    ``UNKNOWN`` as ``False``, ``None``, or ``0``.
    """

    __slots__ = ()

    def __repr__(self) -> str:
        return "UNKNOWN"

    def __str__(self) -> str:
        return "UNKNOWN"

    def __bool__(self) -> bool:
        raise TypeError("UNKNOWN has no truth value; test explicitly with `is UNKNOWN`.")

    def __eq__(self, other: object) -> bool:
        return other is self

    def __hash__(self) -> int:
        return hash("_GENESIS_EPISTEMIC_UNKNOWN_SENTINEL_")


UNKNOWN = _UnknownType()

_VALID_STANCES = frozenset({"willing", "undecided", "deferred", "refused"})
_VALID_TRANSFER_STATUSES = frozenset({"committed", "pending_unknown", "blocked"})
_VALID_EXPOSURE_STATUSES = frozenset(
    {"no_exposure", "direct_uncontested", "claims_only_unverified", "conflicting_evidence"}
)


def _is_strict_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _require_int(val: object, name: str, *, min_value: int | None = None) -> int:
    if not _is_strict_int(val):
        raise TypeError(f"{name} must be a non-bool int, got {type(val).__name__}: {val!r}")
    assert isinstance(val, int)
    if min_value is not None and val < min_value:
        raise ValueError(f"{name} must be >= {min_value}, got {val}")
    return val


def _values_equal_strict(a: Any, b: Any) -> bool:
    """Type-aware equality preventing Python's ``True == 1`` / ``False == 0`` conflation."""
    if a is UNKNOWN or b is UNKNOWN:
        return a is b
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, tuple) and isinstance(b, tuple):
        return len(a) == len(b) and all(_values_equal_strict(x, y) for x, y in zip(a, b))
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_values_equal_strict(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_values_equal_strict(a[k], b[k]) for k in a)
    return a == b


def _all_values_agree(values: Sequence[Any]) -> bool:
    """Return True iff every value in ``values`` agrees under strict equality."""
    if len(values) <= 1:
        return True
    first = values[0]
    return all(_values_equal_strict(first, v) for v in values[1:])


# ---------------------------------------------------------------------------
# Epistemic & provenance event records (immutable, anonymous, static fixtures)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WorldFactEvent:
    """Objective world fact at ``tick``. Never enters individual epistemic exposure."""

    event_id: str
    tick: int
    fact_key: str
    value: Any

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)
        if self.value is UNKNOWN:
            raise ValueError("WorldFactEvent.value cannot be the UNKNOWN sentinel.")


@dataclass(frozen=True)
class SensoryObservation:
    """Direct sensory observation by ``observer`` at ``tick``."""

    event_id: str
    tick: int
    observer: str
    fact_key: str
    value: Any
    origin_provenance: str = ""

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)
        if self.value is UNKNOWN:
            raise ValueError("SensoryObservation.value cannot be the UNKNOWN sentinel.")


@dataclass(frozen=True)
class ReceiptObservedEvent:
    """Personal execution outcome receipt actually observed by ``observer`` at ``tick``."""

    event_id: str
    tick: int
    observer: str
    op_id: str
    fact_key: str
    value: Any

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)
        if self.value is UNKNOWN:
            raise ValueError("ReceiptObservedEvent.value cannot be the UNKNOWN sentinel.")


@dataclass(frozen=True)
class SpokenEvent:
    """Utterance / message sent by ``speaker`` to ``recipient`` at ``tick``.

    Does NOT imply delivery, reading, recipient agreement, permit, or transfer.
    ``origin_provenance`` optionally records an upstream source tag (cf. #57).
    """

    event_id: str
    tick: int
    speaker: str
    recipient: str
    matter_id: str
    msg_id: str
    claims: tuple[tuple[str, Any], ...] = ()
    summary: str = ""
    origin_provenance: str = ""

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)
        for key, val in self.claims:
            if val is UNKNOWN:
                raise ValueError(f"SpokenEvent claim {key!r} cannot use the UNKNOWN sentinel.")


@dataclass(frozen=True)
class MessageDelivered:
    """Message ``msg_id`` arrived in ``recipient``'s inbox at ``tick`` (still unread)."""

    event_id: str
    tick: int
    msg_id: str
    recipient: str

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)


@dataclass(frozen=True)
class MessageRead:
    """Recipient ``recipient`` actually read ``msg_id`` at ``tick``.

    Valid only if matching ``SpokenEvent`` and ``MessageDelivered`` exist in
    causal order ``spoken.tick <= delivered.tick <= read.tick`` and ``msg_id``
    is unambiguous (not quarantined for duplicate origin).
    """

    event_id: str
    tick: int
    msg_id: str
    recipient: str

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)


@dataclass(frozen=True)
class MatterStanceEvent:
    """Explicit stance of ``actor`` toward ``matter_id`` at ``tick`` (fail-closed continuity)."""

    event_id: str
    tick: int
    actor: str
    matter_id: str
    stance: str
    revision: int = 1
    continuity_proven: bool | None = None

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)
        _require_int(self.revision, "revision", min_value=1)
        if self.stance not in _VALID_STANCES:
            raise ValueError(
                f"Invalid stance {self.stance!r}; expected one of {sorted(_VALID_STANCES)}."
            )
        if self.continuity_proven is not None and not isinstance(self.continuity_proven, bool):
            raise TypeError("continuity_proven must be bool or None.")


@dataclass(frozen=True)
class PermitIssuedEvent:
    """Scoped, time-bounded execution permit issued by ``issuer`` to ``grantee``."""

    event_id: str
    tick: int
    permit_id: str
    issuer: str
    grantee: str
    matter_id: str
    resource_id: str
    max_qty: int
    valid_from: int
    valid_until: int

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)
        _require_int(self.max_qty, "max_qty", min_value=1)
        _require_int(self.valid_from, "valid_from", min_value=0)
        _require_int(self.valid_until, "valid_until", min_value=0)
        if self.valid_from > self.valid_until:
            raise ValueError(
                f"valid_from ({self.valid_from}) cannot exceed valid_until ({self.valid_until})."
            )


@dataclass(frozen=True)
class PermitRevokedEvent:
    """Revocation of ``permit_id`` by ``actor`` at ``tick``."""

    event_id: str
    tick: int
    permit_id: str
    actor: str
    reason: str = ""

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)


@dataclass(frozen=True)
class PhysicalTransferEvent:
    """Physical transfer record of ``qty`` units from ``from_entity`` to ``to_entity``.

    ``status`` defaults fail-closed to ``"pending_unknown"``.
    """

    event_id: str
    tick: int
    op_id: str
    permit_id: str | None
    matter_id: str
    resource_id: str
    batch_id: str
    from_entity: str
    to_entity: str
    qty: int
    status: str = "pending_unknown"

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)
        _require_int(self.qty, "qty", min_value=0)
        if self.status not in _VALID_TRANSFER_STATUSES:
            raise ValueError(
                f"Invalid transfer status {self.status!r}; expected one of "
                f"{sorted(_VALID_TRANSFER_STATUSES)}."
            )


EpistemicEvent = (
    WorldFactEvent
    | SensoryObservation
    | ReceiptObservedEvent
    | SpokenEvent
    | MessageDelivered
    | MessageRead
    | MatterStanceEvent
    | PermitIssuedEvent
    | PermitRevokedEvent
    | PhysicalTransferEvent
)


# ---------------------------------------------------------------------------
# First-principles Epistemic Exposure / Evidence Ledger (Problem 3)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DirectObservationRecord:
    """One verified direct sensory observation encountered by the entity."""

    event_id: str
    tick: int
    value: Any
    origin_provenance: str = "sensory_direct"


@dataclass(frozen=True)
class ReceiptRecord:
    """One verified personal execution receipt observed by the entity."""

    event_id: str
    tick: int
    op_id: str
    value: Any


@dataclass(frozen=True)
class ReceivedClaimRecord:
    """One causally verified message claim actually read by the entity.

    Never promoted to objective truth and never discarded when contradicted.
    """

    event_id: str
    speaker: str
    msg_id: str
    sent_tick: int
    delivered_tick: int
    read_tick: int
    claim_value: Any
    origin_provenance: str


@dataclass(frozen=True)
class EpistemicExposure:
    """Structured evidence ledger for ``(entity, tick, fact_key)``.

    Strictly separates direct sensory reads, personal receipts, and read message
    claims. The world NEVER resolves contradictions on the entity's behalf:
    - ``"no_exposure"``: zero evidence items -> ``consensus_value is UNKNOWN``.
    - ``"claims_only_unverified"``: only consistent read claims, zero direct/receipt
      evidence -> ``consensus_value is UNKNOWN`` (hearsay is never promoted to truth).
    - ``"direct_uncontested"``: latest direct/receipt evidence agrees on value ``V`` and
      no read claim contradicts ``V`` -> ``consensus_value == V``, ``latest_direct_value == V``.
    - ``"conflicting_evidence"``: contradictory claims, contradictory same-tick direct
      records, or any claim contradicting ``latest_direct_value`` ->
      ``consensus_value is UNKNOWN`` while preserving ALL direct and claim records intact.
    """

    entity: str
    tick: int
    fact_key: str
    exposure_status: str
    direct_observations: tuple[DirectObservationRecord, ...] = ()
    personal_receipts: tuple[ReceiptRecord, ...] = ()
    received_claims: tuple[ReceivedClaimRecord, ...] = ()
    latest_direct_value: Any = UNKNOWN
    consensus_value: Any = UNKNOWN

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)
        if self.exposure_status not in _VALID_EXPOSURE_STATUSES:
            raise ValueError(
                f"Invalid exposure_status {self.exposure_status!r}; expected one of "
                f"{sorted(_VALID_EXPOSURE_STATUSES)}."
            )

    def exposed_values(self, *, include_claims: bool = True) -> tuple[Any, ...]:
        """All distinct evidence values actually encountered by the entity at ``<= tick``."""
        vals: list[Any] = [obs.value for obs in self.direct_observations]
        vals.extend(rcpt.value for rcpt in self.personal_receipts)
        if include_claims:
            vals.extend(claim.claim_value for claim in self.received_claims)
        return tuple(vals)


@dataclass(frozen=True)
class StageEntry:
    """Provenance record for one stage of a multi-party commitment/transfer."""

    stage: str
    status: Any  # UNKNOWN when no valid primary source exists at <= tick
    evidence_id: str | None = None
    tick: int | None = None
    detail: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CommitmentStages:
    """Six-stage provenance breakdown answering D1 without conflating stages."""

    matter_id: str
    requester: str
    holder: str
    tick: int
    spoken: StageEntry
    delivered: StageEntry
    read_by_recipient: StageEntry
    matter_stance: StageEntry
    fresh_permit: StageEntry
    physical_transfer: StageEntry
    provenance_anomalies: tuple[str, ...] = ()

    def as_tuple(self) -> tuple[StageEntry, ...]:
        return (
            self.spoken,
            self.delivered,
            self.read_by_recipient,
            self.matter_stance,
            self.fresh_permit,
            self.physical_transfer,
        )


def _index_valid_messages(
    events: Sequence[EpistemicEvent],
    max_tick: int,
) -> tuple[
    dict[str, SpokenEvent],
    dict[str, MessageDelivered],
    dict[str, MessageRead],
    set[str],
    list[str],
]:
    """Validate causal chain Spoken -> Delivered -> Read up to ``max_tick``.

    Duplicate ``msg_id`` origins are quarantined so ambiguous message claims can
    neither enter ``evidence_at`` nor populate commitment stages.
    """
    spoken_by_msg: dict[str, SpokenEvent] = {}
    quarantined_msgs: set[str] = set()
    delivered_by_msg: dict[str, MessageDelivered] = {}
    read_by_msg: dict[str, MessageRead] = {}
    anomalies: list[str] = []

    eligible = sorted(
        (e for e in events if e.tick <= max_tick),
        key=lambda e: (e.tick, e.event_id),
    )

    for ev in eligible:
        if isinstance(ev, SpokenEvent):
            if ev.msg_id in quarantined_msgs:
                anomalies.append(f"duplicate_msg_id:{ev.msg_id}:{ev.event_id}")
            elif ev.msg_id in spoken_by_msg:
                anomalies.append(f"duplicate_msg_id:{ev.msg_id}:{ev.event_id}")
                quarantined_msgs.add(ev.msg_id)
                del spoken_by_msg[ev.msg_id]
            else:
                spoken_by_msg[ev.msg_id] = ev

    for ev in eligible:
        if isinstance(ev, MessageDelivered):
            if ev.msg_id in quarantined_msgs:
                anomalies.append(f"delivered_quarantined_msg:{ev.msg_id}:{ev.event_id}")
                continue
            origin = spoken_by_msg.get(ev.msg_id)
            if origin is None:
                anomalies.append(f"delivered_without_spoken:{ev.msg_id}:{ev.event_id}")
                continue
            if origin.recipient != ev.recipient:
                anomalies.append(f"delivered_wrong_recipient:{ev.msg_id}:{ev.event_id}")
                continue
            if ev.tick < origin.tick:
                anomalies.append(f"delivered_before_spoken:{ev.msg_id}:{ev.event_id}")
                continue
            if ev.msg_id not in delivered_by_msg:
                delivered_by_msg[ev.msg_id] = ev

    for ev in eligible:
        if isinstance(ev, MessageRead):
            if ev.msg_id in quarantined_msgs:
                anomalies.append(f"read_quarantined_msg:{ev.msg_id}:{ev.event_id}")
                continue
            origin = spoken_by_msg.get(ev.msg_id)
            deliv = delivered_by_msg.get(ev.msg_id)
            if origin is None or deliv is None:
                anomalies.append(f"read_without_delivery:{ev.msg_id}:{ev.event_id}")
                continue
            if deliv.recipient != ev.recipient:
                anomalies.append(f"read_wrong_recipient:{ev.msg_id}:{ev.event_id}")
                continue
            if ev.tick < deliv.tick:
                anomalies.append(f"read_before_delivery:{ev.msg_id}:{ev.event_id}")
                continue
            if ev.msg_id not in read_by_msg:
                read_by_msg[ev.msg_id] = ev

    return spoken_by_msg, delivered_by_msg, read_by_msg, quarantined_msgs, anomalies


def evidence_at(
    events: Sequence[EpistemicEvent],
    entity: str,
    tick: int,
    fact_key: str,
) -> EpistemicExposure:
    """Derive strictly what evidence ``entity`` has encountered for ``fact_key`` at ``tick``.

    First-principles guarantees (Problem 3):
    - Never reads events with ``event.tick > tick`` (no future backfilling).
    - Never reads ``WorldFactEvent`` (objective truth != entity exposure).
    - Never reads another entity's observations, receipts, or messages.
    - Never treats ``SpokenEvent``, unread ``MessageDelivered``, or quarantined
      duplicate ``msg_id`` messages as read claims.
    - NEVER lets a received message overwrite a direct observation.
    - NEVER resolves contradictory messages by ``event_id``; keeps ALL claims side by
      side sorted canonically by semantic provenance before ``event_id``.
    - NEVER promotes claims-only hearsay into verified ``consensus_value``.
    """
    _require_int(tick, "tick", min_value=0)
    spoken_by_msg, delivered_by_msg, read_by_msg, _quarantined, _anomalies = _index_valid_messages(
        events,
        max_tick=tick,
    )

    direct_obs: list[DirectObservationRecord] = []
    receipts: list[ReceiptRecord] = []
    claims: list[ReceivedClaimRecord] = []

    for ev in events:
        if ev.tick > tick:
            continue
        if isinstance(ev, SensoryObservation):
            if ev.observer == entity and ev.fact_key == fact_key:
                direct_obs.append(
                    DirectObservationRecord(
                        event_id=ev.event_id,
                        tick=ev.tick,
                        value=ev.value,
                        origin_provenance=ev.origin_provenance or f"sensory:{ev.observer}@{ev.tick}",
                    )
                )
        elif isinstance(ev, ReceiptObservedEvent):
            if ev.observer == entity and ev.fact_key == fact_key:
                receipts.append(
                    ReceiptRecord(
                        event_id=ev.event_id,
                        tick=ev.tick,
                        op_id=ev.op_id,
                        value=ev.value,
                    )
                )

    # Iterate deduplicated valid MessageRead entries directly (prevents duplicate identical
    # MessageRead instances in ``events`` from being double-recorded).
    for ev in read_by_msg.values():
        if ev.recipient != entity:
            continue
        origin = spoken_by_msg[ev.msg_id]
        deliv = delivered_by_msg[ev.msg_id]
        provenance = origin.origin_provenance or f"msg:{origin.msg_id}:speaker:{origin.speaker}"
        for claim_key, claim_val in origin.claims:
            if claim_key == fact_key:
                claims.append(
                    ReceivedClaimRecord(
                        event_id=ev.event_id,
                        speaker=origin.speaker,
                        msg_id=origin.msg_id,
                        sent_tick=origin.tick,
                        delivered_tick=deliv.tick,
                        read_tick=ev.tick,
                        claim_value=claim_val,
                        origin_provenance=provenance,
                    )
                )

    # Canonical ordering strictly prioritizes semantic provenance ahead of event_id
    # so swapping event_ids of concurrent contradictory records never alters order or verdict.
    direct_obs.sort(
        key=lambda o: (o.tick, o.origin_provenance, type(o.value).__name__, repr(o.value), o.event_id)
    )
    receipts.sort(
        key=lambda r: (r.tick, r.op_id, type(r.value).__name__, repr(r.value), r.event_id)
    )
    claims.sort(
        key=lambda c: (
            c.read_tick,
            c.delivered_tick,
            c.sent_tick,
            c.speaker,
            c.msg_id,
            type(c.claim_value).__name__,
            repr(c.claim_value),
            c.origin_provenance,
            c.event_id,
        )
    )

    if not direct_obs and not receipts and not claims:
        return EpistemicExposure(
            entity=entity,
            tick=tick,
            fact_key=fact_key,
            exposure_status="no_exposure",
            direct_observations=(),
            personal_receipts=(),
            received_claims=(),
            latest_direct_value=UNKNOWN,
            consensus_value=UNKNOWN,
        )

    # Evaluate direct/receipt evidence at the latest direct tick (later direct reads supersede
    # earlier direct reads of mutable world state, whereas same-tick disagreement is a conflict).
    direct_entries: list[tuple[int, Any]] = [(o.tick, o.value) for o in direct_obs] + [
        (r.tick, r.value) for r in receipts
    ]
    direct_conflict = False
    latest_direct_val: Any = UNKNOWN
    if direct_entries:
        max_direct_tick = max(t for t, _ in direct_entries)
        latest_vals = [v for t, v in direct_entries if t == max_direct_tick]
        if _all_values_agree(latest_vals):
            latest_direct_val = latest_vals[0]
        else:
            direct_conflict = True

    claim_vals = [c.claim_value for c in claims]
    claims_conflict = not _all_values_agree(claim_vals)

    if direct_entries:
        claim_vs_direct_conflict = (
            not direct_conflict
            and any(not _values_equal_strict(cv, latest_direct_val) for cv in claim_vals)
        )
        if direct_conflict or claims_conflict or claim_vs_direct_conflict:
            status = "conflicting_evidence"
            consensus: Any = UNKNOWN
        else:
            status = "direct_uncontested"
            consensus = latest_direct_val
    else:
        # Claims only: NEVER promote hearsay into verified consensus truth!
        if claims_conflict:
            status = "conflicting_evidence"
        else:
            status = "claims_only_unverified"
        consensus = UNKNOWN

    return EpistemicExposure(
        entity=entity,
        tick=tick,
        fact_key=fact_key,
        exposure_status=status,
        direct_observations=tuple(direct_obs),
        personal_receipts=tuple(receipts),
        received_claims=tuple(claims),
        latest_direct_value=latest_direct_val,
        consensus_value=consensus,
    )


# Explicit alias preserving call-site discoverability while exposing the honest evidence ledger.
knowledge_at = evidence_at


def build_epistemic_matrix(
    events: Sequence[EpistemicEvent],
    entities: Sequence[str],
    ticks: Sequence[int],
    fact_keys: Sequence[str],
) -> dict[tuple[str, int, str], EpistemicExposure]:
    """Compute the full per-entity, per-tick, per-fact epistemic exposure matrix."""
    matrix: dict[tuple[str, int, str], EpistemicExposure] = {}
    for entity in entities:
        for tick in ticks:
            for fact_key in fact_keys:
                matrix[(entity, tick, fact_key)] = evidence_at(events, entity, tick, fact_key)
    return matrix


def format_epistemic_table(
    matrix: Mapping[tuple[str, int, str], EpistemicExposure],
    entities: Sequence[str],
    ticks: Sequence[int],
    fact_key: str,
) -> str:
    """Render a markdown exposure table for one ``fact_key``, leaving ungrounded cells blank."""
    header = "| Entity | " + " | ".join(f"t={t}" for t in ticks) + " |"
    sep = "| --- | " + " | ".join("---" for _ in ticks) + " |"
    rows = [header, sep]
    for entity in entities:
        cells: list[str] = []
        for t in ticks:
            exp = matrix[(entity, t, fact_key)]
            if exp.exposure_status == "no_exposure":
                cells.append("")
            elif exp.exposure_status == "direct_uncontested":
                cells.append(f"{exp.consensus_value!r} [direct]")
            elif exp.exposure_status == "claims_only_unverified":
                vals = ", ".join(f"{c.speaker}:{c.claim_value!r}" for c in exp.received_claims)
                cells.append(f"claims_only({vals})")
            else:
                direct_part = (
                    "none" if exp.latest_direct_value is UNKNOWN else repr(exp.latest_direct_value)
                )
                cells.append(
                    f"CONFLICT(direct={direct_part}, claims={len(exp.received_claims)})"
                )
        rows.append(f"| {entity} | " + " | ".join(cells) + " |")
    return "\n".join(rows)


def audit_epistemic_leakage(
    events: Sequence[EpistemicEvent],
    entity: str,
    tick: int,
    cited_facts: Mapping[str, Any],
    *,
    allow_unverified_claims: bool = True,
) -> tuple[str, ...]:
    """Verify every value cited by ``entity`` at ``tick`` came from actual exposure at ``<= tick``."""
    _require_int(tick, "tick", min_value=0)
    violations: list[str] = []
    for fact_key in sorted(cited_facts):
        cited_val = cited_facts[fact_key]
        exp = evidence_at(events, entity, tick, fact_key)
        exposed = exp.exposed_values(include_claims=allow_unverified_claims)
        if not exposed:
            violations.append(f"ungrounded_fact:{entity}@t{tick}:{fact_key}")
        elif not any(_values_equal_strict(v, cited_val) for v in exposed):
            violations.append(
                f"backfilled_or_mismatched_fact:{entity}@t{tick}:{fact_key}"
                f"(exposed={exposed!r},cited={cited_val!r})"
            )
    return tuple(violations)


def _permit_status_at(
    permit: PermitIssuedEvent,
    revocations: Sequence[PermitRevokedEvent],
    at_tick: int,
) -> tuple[str, PermitRevokedEvent | None]:
    """Evaluate a permit's status strictly at ``at_tick`` without time-travel backdating."""
    if at_tick < permit.tick:
        return "not_yet_issued", None
    valid_revokes = [
        r
        for r in revocations
        if r.permit_id == permit.permit_id
        and r.actor == permit.issuer
        and permit.tick <= r.tick <= at_tick
    ]
    if valid_revokes:
        first_revoke = min(valid_revokes, key=lambda r: (r.tick, r.event_id))
        return "revoked", first_revoke
    if at_tick < permit.valid_from:
        return "not_yet_valid", None
    if at_tick > permit.valid_until:
        return "expired", None
    return "active", None


def commitment_stages_at(
    events: Sequence[EpistemicEvent],
    matter_id: str,
    requester: str,
    holder: str,
    tick: int,
) -> CommitmentStages:
    """Compute the 6 separated provenance stages for a multi-party transfer at ``tick``.

    Stages without a verified primary source at ``<= tick`` remain ``UNKNOWN``.
    """
    _require_int(tick, "tick", min_value=0)
    spoken_by_msg, delivered_by_msg, read_by_msg, _quarantined_msgs, anomalies = (
        _index_valid_messages(events, max_tick=tick)
    )
    eligible = sorted(
        (e for e in events if e.tick <= tick),
        key=lambda e: (e.tick, e.event_id),
    )

    # 1. Spoken (requester -> holder on matter_id)
    matter_spoken = [
        ev
        for ev in spoken_by_msg.values()
        if ev.matter_id == matter_id and ev.speaker == requester and ev.recipient == holder
    ]
    matter_spoken.sort(key=lambda ev: (ev.tick, ev.event_id))
    if matter_spoken:
        latest_spoken = matter_spoken[-1]
        spoken_entry = StageEntry(
            stage="spoken",
            status="recorded",
            evidence_id=latest_spoken.event_id,
            tick=latest_spoken.tick,
            detail={"msg_id": latest_spoken.msg_id, "summary": latest_spoken.summary},
        )
    else:
        spoken_entry = StageEntry(stage="spoken", status=UNKNOWN)

    # 2. Delivered (valid delivery of a spoken message for this matter)
    matter_delivered = [
        delivered_by_msg[ev.msg_id]
        for ev in matter_spoken
        if ev.msg_id in delivered_by_msg
    ]
    matter_delivered.sort(key=lambda ev: (ev.tick, ev.event_id))
    if matter_delivered:
        latest_deliv = matter_delivered[-1]
        delivered_entry = StageEntry(
            stage="delivered",
            status="delivered",
            evidence_id=latest_deliv.event_id,
            tick=latest_deliv.tick,
            detail={"msg_id": latest_deliv.msg_id, "recipient": latest_deliv.recipient},
        )
    else:
        delivered_entry = StageEntry(stage="delivered", status=UNKNOWN)

    # 3. Read by recipient
    matter_reads = [
        read_by_msg[ev.msg_id]
        for ev in matter_spoken
        if ev.msg_id in read_by_msg
    ]
    matter_reads.sort(key=lambda ev: (ev.tick, ev.event_id))
    if matter_reads:
        latest_read = matter_reads[-1]
        read_entry = StageEntry(
            stage="read_by_recipient",
            status="read",
            evidence_id=latest_read.event_id,
            tick=latest_read.tick,
            detail={"msg_id": latest_read.msg_id, "recipient": latest_read.recipient},
        )
    else:
        read_entry = StageEntry(stage="read_by_recipient", status=UNKNOWN)

    # 4. Matter stance (ONLY holder's own explicit stance; ranked by (revision, tick, event_id))
    holder_stances: list[MatterStanceEvent] = []
    max_rev_seen = 0
    seen_rev_stances: dict[int, str] = {}
    for ev in eligible:
        if isinstance(ev, MatterStanceEvent) and ev.matter_id == matter_id:
            if ev.actor != holder:
                anomalies.append(f"unauthorized_stance_actor:{ev.actor}:{ev.event_id}")
                continue
            if ev.revision < max_rev_seen:
                anomalies.append(
                    f"stale_stance_revision:{ev.event_id}:rev={ev.revision}<{max_rev_seen}"
                )
            else:
                max_rev_seen = ev.revision
            prev_st = seen_rev_stances.get(ev.revision)
            if prev_st is not None and prev_st != ev.stance:
                anomalies.append(f"conflicting_stance_revision:{ev.revision}:{ev.event_id}")
            else:
                seen_rev_stances[ev.revision] = ev.stance
            holder_stances.append(ev)

    if holder_stances:
        latest_stance = max(holder_stances, key=lambda s: (s.revision, s.tick, s.event_id))
        if latest_stance.continuity_proven is not True:
            stance_entry = StageEntry(
                stage="matter_stance",
                status="continuity_unproven",
                evidence_id=latest_stance.event_id,
                tick=latest_stance.tick,
                detail={"revision": latest_stance.revision, "claimed_stance": latest_stance.stance},
            )
        else:
            stance_entry = StageEntry(
                stage="matter_stance",
                status=latest_stance.stance,
                evidence_id=latest_stance.event_id,
                tick=latest_stance.tick,
                detail={"revision": latest_stance.revision},
            )
    else:
        stance_entry = StageEntry(stage="matter_stance", status=UNKNOWN)

    # 5. Fresh permit (quarantine duplicate permit_ids across all permits)
    all_revocations = [ev for ev in eligible if isinstance(ev, PermitRevokedEvent)]
    seen_all_permits: dict[str, PermitIssuedEvent] = {}
    quarantined_permits: set[str] = set()
    quarantined_matter_permits: list[PermitIssuedEvent] = []

    for ev in eligible:
        if not isinstance(ev, PermitIssuedEvent):
            continue
        if ev.permit_id in quarantined_permits:
            anomalies.append(f"duplicate_permit_id:{ev.permit_id}:{ev.event_id}")
            if ev.matter_id == matter_id:
                quarantined_matter_permits.append(ev)
            continue
        if ev.permit_id in seen_all_permits:
            anomalies.append(f"duplicate_permit_id:{ev.permit_id}:{ev.event_id}")
            quarantined_permits.add(ev.permit_id)
            prev_p = seen_all_permits.pop(ev.permit_id)
            if prev_p.matter_id == matter_id:
                quarantined_matter_permits.append(prev_p)
            if ev.matter_id == matter_id:
                quarantined_matter_permits.append(ev)
            continue
        seen_all_permits[ev.permit_id] = ev

    permits_by_id: dict[str, PermitIssuedEvent] = {}
    matter_permits: list[PermitIssuedEvent] = []
    for ev in sorted(seen_all_permits.values(), key=lambda p: (p.tick, p.event_id)):
        if ev.matter_id != matter_id:
            continue
        if ev.issuer != holder or ev.grantee != requester:
            anomalies.append(f"unauthorized_permit_issuer:{ev.issuer}:{ev.event_id}")
            continue
        permits_by_id[ev.permit_id] = ev
        matter_permits.append(ev)

    for rev in all_revocations:
        if rev.permit_id in quarantined_permits:
            anomalies.append(f"revocation_of_quarantined_permit:{rev.permit_id}:{rev.event_id}")
            continue
        p = permits_by_id.get(rev.permit_id)
        if p is not None:
            if rev.actor != p.issuer:
                anomalies.append(f"unauthorized_revocation:{rev.actor}:{rev.event_id}")
            elif rev.tick < p.tick:
                anomalies.append(f"revoked_before_permit_issued:{rev.permit_id}:{rev.event_id}")

    if matter_permits:
        latest_permit = max(matter_permits, key=lambda p: (p.tick, p.event_id))
        p_status, revoke_ev = _permit_status_at(latest_permit, all_revocations, tick)
        permit_entry = StageEntry(
            stage="fresh_permit",
            status=p_status,
            evidence_id=revoke_ev.event_id if revoke_ev is not None else latest_permit.event_id,
            tick=revoke_ev.tick if revoke_ev is not None else latest_permit.tick,
            detail={
                "permit_id": latest_permit.permit_id,
                "resource_id": latest_permit.resource_id,
                "max_qty": latest_permit.max_qty,
                "valid_from": latest_permit.valid_from,
                "valid_until": latest_permit.valid_until,
                "revoked": revoke_ev is not None,
            },
        )
    elif quarantined_matter_permits:
        q_ev = max(quarantined_matter_permits, key=lambda p: (p.tick, p.event_id))
        permit_entry = StageEntry(
            stage="fresh_permit",
            status="quarantined_duplicate",
            evidence_id=q_ev.event_id,
            tick=q_ev.tick,
            detail={"permit_id": q_ev.permit_id},
        )
    else:
        permit_entry = StageEntry(stage="fresh_permit", status=UNKNOWN)

    # 6. Physical transfer
    op_records: dict[tuple[str, str], tuple[tuple[str, int, str, str, str], str]] = {}
    committed_qty = 0
    committed_by_permit: dict[str, int] = {}
    pending_ev_by_op: dict[str, PhysicalTransferEvent] = {}
    committed_op_ids: list[str] = []
    latest_committed_ev: PhysicalTransferEvent | None = None
    latest_unauth_ev: PhysicalTransferEvent | None = None
    unauthorized_transfer = False

    for ev in eligible:
        if not isinstance(ev, PhysicalTransferEvent):
            continue
        if ev.matter_id != matter_id or ev.from_entity != holder or ev.to_entity != requester:
            continue
        op_key = (ev.from_entity, ev.op_id)
        sig = (ev.resource_id, ev.qty, ev.to_entity, ev.batch_id, ev.permit_id or "")

        if op_key in op_records:
            prev_sig, prev_status = op_records[op_key]
            if prev_sig != sig:
                anomalies.append(f"transfer_op_id_conflict:{ev.op_id}:{ev.event_id}")
                continue
            if prev_status == "pending_unknown":
                if ev.status == "pending_unknown":
                    continue
                pending_ev_by_op.pop(ev.op_id, None)
                if ev.status == "blocked":
                    op_records[op_key] = (sig, "blocked")
                    continue
            else:
                if ev.status != prev_status:
                    anomalies.append(
                        f"transfer_status_regression:{ev.op_id}:{prev_status}->{ev.status}:{ev.event_id}"
                    )
                continue

        if ev.status == "pending_unknown":
            op_records[op_key] = (sig, "pending_unknown")
            pending_ev_by_op[ev.op_id] = ev
            continue

        if ev.status == "blocked":
            op_records[op_key] = (sig, "blocked")
            continue

        pid = ev.permit_id or ""
        if pid in quarantined_permits:
            unauthorized_transfer = True
            latest_unauth_ev = ev
            op_records[op_key] = (sig, "blocked")
            anomalies.append(f"transfer_with_quarantined_permit:{ev.op_id}:{ev.event_id}")
            continue
        permit = permits_by_id.get(pid)
        if permit is None:
            unauthorized_transfer = True
            latest_unauth_ev = ev
            op_records[op_key] = (sig, "blocked")
            anomalies.append(f"transfer_without_valid_permit:{ev.op_id}:{ev.event_id}")
            continue
        if ev.resource_id != permit.resource_id:
            unauthorized_transfer = True
            latest_unauth_ev = ev
            op_records[op_key] = (sig, "blocked")
            anomalies.append(
                f"transfer_resource_mismatch:{ev.op_id}:{ev.resource_id}!={permit.resource_id}:{ev.event_id}"
            )
            continue
        p_status_at_commit, _ = _permit_status_at(permit, all_revocations, ev.tick)
        if p_status_at_commit != "active":
            unauthorized_transfer = True
            latest_unauth_ev = ev
            op_records[op_key] = (sig, "blocked")
            anomalies.append(
                f"transfer_with_{p_status_at_commit}_permit:{ev.op_id}:{ev.event_id}"
            )
            continue
        used_on_permit = committed_by_permit.get(permit.permit_id, 0)
        if ev.qty <= 0 or used_on_permit + ev.qty > permit.max_qty:
            unauthorized_transfer = True
            latest_unauth_ev = ev
            op_records[op_key] = (sig, "blocked")
            anomalies.append(f"transfer_exceeds_permit_scope:{ev.op_id}:{ev.event_id}")
            continue

        op_records[op_key] = (sig, "committed")
        committed_by_permit[permit.permit_id] = used_on_permit + ev.qty
        committed_qty += ev.qty
        committed_op_ids.append(ev.op_id)
        latest_committed_ev = ev

    pending_ops = sorted(pending_ev_by_op)
    latest_pending_ev = (
        max(pending_ev_by_op.values(), key=lambda e: (e.tick, e.event_id))
        if pending_ev_by_op
        else None
    )

    if committed_qty > 0 and pending_ops:
        transfer_status: Any = "partial_with_pending_unknown"
        chosen_ev = latest_committed_ev
    elif committed_qty > 0:
        used_permit_cap = sum(permits_by_id[pid].max_qty for pid in committed_by_permit)
        transfer_status = "partial" if committed_qty < used_permit_cap else "committed"
        chosen_ev = latest_committed_ev
    elif pending_ops:
        transfer_status = "pending_unknown"
        chosen_ev = latest_pending_ev
    elif unauthorized_transfer:
        transfer_status = "unauthorized_rejected"
        chosen_ev = latest_unauth_ev
    else:
        transfer_status = UNKNOWN
        chosen_ev = None

    if transfer_status is UNKNOWN:
        transfer_entry = StageEntry(stage="physical_transfer", status=UNKNOWN)
    else:
        assert chosen_ev is not None
        transfer_entry = StageEntry(
            stage="physical_transfer",
            status=transfer_status,
            evidence_id=chosen_ev.event_id,
            tick=chosen_ev.tick,
            detail={
                "committed_qty": committed_qty,
                "committed_op_ids": tuple(committed_op_ids),
                "pending_op_ids": tuple(pending_ops),
            },
        )

    return CommitmentStages(
        matter_id=matter_id,
        requester=requester,
        holder=holder,
        tick=tick,
        spoken=spoken_entry,
        delivered=delivered_entry,
        read_by_recipient=read_entry,
        matter_stance=stance_entry,
        fresh_permit=permit_entry,
        physical_transfer=transfer_entry,
        provenance_anomalies=tuple(anomalies),
    )


# ---------------------------------------------------------------------------
# Independent roster & object conservation auditor (W3, W7)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ObjectBatch:
    """Discrete physical object or countable material batch in the conservation ledger."""

    batch_id: str
    material_family: str
    units: int
    holder: str
    parent_batch_id: str | None = None
    intact: bool = True

    def __post_init__(self) -> None:
        _require_int(self.units, "units")
        if not isinstance(self.intact, bool):
            raise TypeError("intact must be a bool.")


@dataclass(frozen=True)
class ObjectSplitEvent:
    """Splitting ``parent_batch_id`` into ``child_batches`` (fail-closed ``parent_retired=False``)."""

    event_id: str
    tick: int
    parent_batch_id: str
    child_batches: tuple[ObjectBatch, ...]
    parent_retired: bool = False

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)
        if not isinstance(self.parent_retired, bool):
            raise TypeError("parent_retired must be a bool.")


@dataclass(frozen=True)
class ObjectConsumeEvent:
    """Legitimate physical consumption or destruction of ``units`` from ``batch_id``."""

    event_id: str
    tick: int
    batch_id: str
    holder: str
    units: int
    reason: str

    def __post_init__(self) -> None:
        _require_int(self.tick, "tick", min_value=0)
        _require_int(self.units, "units")


@dataclass(frozen=True)
class CoverageAttestation:
    """Explicit no-change coverage record for an entity that stayed silent in a window."""

    entity: str
    window_start: int
    window_end: int
    basis: str

    def __post_init__(self) -> None:
        if not isinstance(self.entity, str) or not self.entity.strip():
            raise ValueError("CoverageAttestation.entity must be a non-blank string.")
        _require_int(self.window_start, "window_start", min_value=0)
        _require_int(self.window_end, "window_end", min_value=0)
        if self.window_start > self.window_end:
            raise ValueError(
                f"CoverageAttestation window_start ({self.window_start}) > "
                f"window_end ({self.window_end})."
            )
        if not isinstance(self.basis, str) or not self.basis.strip():
            raise ValueError("CoverageAttestation.basis must be a non-blank string.")


@dataclass(frozen=True)
class WorldAuditLog:
    """Candidate world log submitted to the independent roster & object auditor."""

    logged_entities: frozenset[str]
    coverage_attestations: tuple[CoverageAttestation, ...] = ()
    object_splits: tuple[ObjectSplitEvent, ...] = ()
    object_consumptions: tuple[ObjectConsumeEvent, ...] = ()
    final_batches: tuple[ObjectBatch, ...] = ()


@dataclass(frozen=True)
class ConservationViolation:
    """Specific conservation or lineage error detected during independent audit."""

    kind: str
    detail: str
    batch_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class RosterObjectAudit:
    """Outcome of auditing a candidate world log against an independent roster & batch spec."""

    coverage_status: str  # "verified" | "failed" | "coverage_unproven"
    missing_entities: tuple[str, ...]
    extra_entities: tuple[str, ...]
    missing_objects: tuple[str, ...]
    extra_objects: tuple[str, ...]
    conservation_violations: tuple[ConservationViolation, ...]

    @property
    def passed(self) -> bool:
        return (
            self.coverage_status == "verified"
            and not self.missing_entities
            and not self.extra_entities
            and not self.missing_objects
            and not self.extra_objects
            and not self.conservation_violations
        )


def audit_roster_and_objects(
    independent_roster: Collection[str] | None,
    independent_batches: Sequence[ObjectBatch] | None,
    world_log: WorldAuditLog,
) -> RosterObjectAudit:
    """Audit a candidate world log against an independent scope (roster + object ledger)."""
    if independent_roster is None or independent_batches is None:
        return RosterObjectAudit(
            coverage_status="coverage_unproven",
            missing_entities=(),
            extra_entities=(),
            missing_objects=(),
            extra_objects=(),
            conservation_violations=(),
        )

    expected_entities = frozenset(independent_roster)
    covered_entities = set(world_log.logged_entities) | {
        att.entity for att in world_log.coverage_attestations
    }
    missing_entities = tuple(sorted(expected_entities - covered_entities))
    extra_entities = tuple(sorted(covered_entities - expected_entities))

    violations: list[ConservationViolation] = []
    known_batches: dict[str, ObjectBatch] = {}
    remaining_by_batch: dict[str, int] = {}
    initial_units_by_family: dict[str, int] = {}

    for batch in independent_batches:
        if batch.units < 0:
            violations.append(
                ConservationViolation(
                    kind="negative_initial_units",
                    detail=f"Initial batch {batch.batch_id} has negative units {batch.units}",
                    batch_ids=(batch.batch_id,),
                )
            )
        if batch.batch_id in known_batches:
            violations.append(
                ConservationViolation(
                    kind="duplicate_initial_batch",
                    detail=f"Duplicate initial batch_id {batch.batch_id}",
                    batch_ids=(batch.batch_id,),
                )
            )
            continue
        known_batches[batch.batch_id] = batch
        remaining_by_batch[batch.batch_id] = batch.units
        initial_units_by_family[batch.material_family] = (
            initial_units_by_family.get(batch.material_family, 0) + batch.units
        )

    retired_parents: set[str] = set()
    parent_to_children: dict[str, list[str]] = {}
    consumed_by_family: dict[str, int] = {}

    timeline: list[tuple[int, int, str, ObjectSplitEvent | ObjectConsumeEvent]] = []
    for sp in world_log.object_splits:
        timeline.append((sp.tick, 0, sp.event_id, sp))
    for cs in world_log.object_consumptions:
        timeline.append((cs.tick, 1, cs.event_id, cs))
    timeline.sort(key=lambda item: (item[0], item[1], item[2]))

    for _t, _phase, _eid, ev in timeline:
        if isinstance(ev, ObjectSplitEvent):
            parent = known_batches.get(ev.parent_batch_id)
            if parent is None:
                violations.append(
                    ConservationViolation(
                        kind="split_unknown_parent",
                        detail=f"Split {ev.event_id} references unknown parent {ev.parent_batch_id}",
                        batch_ids=(ev.parent_batch_id,),
                    )
                )
                continue
            if ev.parent_batch_id in retired_parents:
                violations.append(
                    ConservationViolation(
                        kind="double_split_parent",
                        detail=f"Parent {ev.parent_batch_id} was split more than once",
                        batch_ids=(ev.parent_batch_id,),
                    )
                )
                continue
            if not ev.child_batches:
                violations.append(
                    ConservationViolation(
                        kind="empty_split",
                        detail=f"Split {ev.event_id} produced no child batches",
                        batch_ids=(ev.parent_batch_id,),
                    )
                )
                continue
            if not ev.parent_retired:
                violations.append(
                    ConservationViolation(
                        kind="double_counted_split",
                        detail=f"Split {ev.event_id} did not retire parent {ev.parent_batch_id}",
                        batch_ids=(ev.parent_batch_id,)
                        + tuple(c.batch_id for c in ev.child_batches),
                    )
                )
            else:
                retired_parents.add(ev.parent_batch_id)

            parent_available = remaining_by_batch[ev.parent_batch_id]
            child_sum = 0
            child_ids: list[str] = []
            for child in ev.child_batches:
                if child.parent_batch_id != ev.parent_batch_id:
                    violations.append(
                        ConservationViolation(
                            kind="split_child_parent_mismatch",
                            detail=(
                                f"Child {child.batch_id} declares parent_batch_id="
                                f"{child.parent_batch_id!r}, expected {ev.parent_batch_id!r}"
                            ),
                            batch_ids=(ev.parent_batch_id, child.batch_id),
                        )
                    )
                if child.units <= 0:
                    violations.append(
                        ConservationViolation(
                            kind="non_positive_child_units",
                            detail=f"Child {child.batch_id} has non-positive units {child.units}",
                            batch_ids=(child.batch_id,),
                        )
                    )
                if child.material_family != parent.material_family:
                    violations.append(
                        ConservationViolation(
                            kind="split_family_mismatch",
                            detail=(
                                f"Child {child.batch_id} family {child.material_family!r} "
                                f"!= parent {parent.batch_id} family {parent.material_family!r}"
                            ),
                            batch_ids=(parent.batch_id, child.batch_id),
                        )
                    )
                if child.batch_id in known_batches:
                    violations.append(
                        ConservationViolation(
                            kind="duplicate_batch_id",
                            detail=f"Child batch id {child.batch_id} already exists",
                            batch_ids=(child.batch_id,),
                        )
                    )
                else:
                    known_batches[child.batch_id] = child
                    remaining_by_batch[child.batch_id] = child.units
                child_sum += child.units
                child_ids.append(child.batch_id)

            parent_to_children[ev.parent_batch_id] = child_ids
            if child_sum != parent_available:
                violations.append(
                    ConservationViolation(
                        kind="split_unit_mismatch",
                        detail=(
                            f"Split {ev.event_id} child units ({child_sum}) != "
                            f"parent {ev.parent_batch_id} remaining units ({parent_available})"
                        ),
                        batch_ids=(ev.parent_batch_id,) + tuple(child_ids),
                    )
                )
            if ev.parent_retired:
                remaining_by_batch[ev.parent_batch_id] = 0
        else:
            batch = known_batches.get(ev.batch_id)
            if batch is None:
                violations.append(
                    ConservationViolation(
                        kind="consume_unknown_batch",
                        detail=f"Consumption {ev.event_id} references unknown batch {ev.batch_id}",
                        batch_ids=(ev.batch_id,),
                    )
                )
                continue
            if ev.batch_id in retired_parents:
                violations.append(
                    ConservationViolation(
                        kind="consume_retired_parent",
                        detail=(
                            f"Consumption {ev.event_id} at t={ev.tick} attempts to consume "
                            f"already-retired split parent {ev.batch_id}"
                        ),
                        batch_ids=(ev.batch_id,),
                    )
                )
                continue
            if ev.units <= 0:
                violations.append(
                    ConservationViolation(
                        kind="non_positive_consume",
                        detail=f"Consumption {ev.event_id} has non-positive units {ev.units}",
                        batch_ids=(ev.batch_id,),
                    )
                )
                continue
            if ev.units > remaining_by_batch[ev.batch_id]:
                violations.append(
                    ConservationViolation(
                        kind="over_consumed_batch",
                        detail=(
                            f"Batch {ev.batch_id} consumed {ev.units} > remaining "
                            f"{remaining_by_batch[ev.batch_id]}"
                        ),
                        batch_ids=(ev.batch_id,),
                    )
                )
                continue
            remaining_by_batch[ev.batch_id] -= ev.units
            consumed_by_family[batch.material_family] = (
                consumed_by_family.get(batch.material_family, 0) + ev.units
            )

    final_by_id: dict[str, ObjectBatch] = {}
    final_units_by_family: dict[str, int] = {}
    extra_objects: list[str] = []

    for batch in world_log.final_batches:
        if batch.units < 0:
            violations.append(
                ConservationViolation(
                    kind="negative_final_units",
                    detail=f"Final batch {batch.batch_id} has negative units {batch.units}",
                    batch_ids=(batch.batch_id,),
                )
            )
        if batch.holder not in expected_entities:
            violations.append(
                ConservationViolation(
                    kind="final_holder_not_in_roster",
                    detail=(
                        f"Final batch {batch.batch_id} holder {batch.holder!r} is not in "
                        f"independent roster"
                    ),
                    batch_ids=(batch.batch_id,),
                )
            )
        if batch.batch_id in final_by_id:
            violations.append(
                ConservationViolation(
                    kind="duplicate_final_batch",
                    detail=f"Final batch {batch.batch_id} appears multiple times",
                    batch_ids=(batch.batch_id,),
                )
            )
        else:
            final_by_id[batch.batch_id] = batch

        known = known_batches.get(batch.batch_id)
        if known is None:
            extra_objects.append(batch.batch_id)
        else:
            if batch.material_family != known.material_family:
                violations.append(
                    ConservationViolation(
                        kind="final_family_mismatch",
                        detail=(
                            f"Final batch {batch.batch_id} family {batch.material_family!r} "
                            f"!= known family {known.material_family!r}"
                        ),
                        batch_ids=(batch.batch_id,),
                    )
                )
            if batch.batch_id not in retired_parents:
                expected_rem = remaining_by_batch[batch.batch_id]
                if batch.units != expected_rem:
                    violations.append(
                        ConservationViolation(
                            kind="batch_conservation_mismatch",
                            detail=(
                                f"Final batch {batch.batch_id} units ({batch.units}) != "
                                f"expected remaining ({expected_rem})"
                            ),
                            batch_ids=(batch.batch_id,),
                        )
                    )
        final_units_by_family[batch.material_family] = (
            final_units_by_family.get(batch.material_family, 0) + batch.units
        )

    for parent_id, child_ids in parent_to_children.items():
        if parent_id in final_by_id:
            present_children = [cid for cid in child_ids if cid in final_by_id]
            violations.append(
                ConservationViolation(
                    kind="double_counted_split",
                    detail=(
                        f"Split parent {parent_id} remains active in final ledger "
                        f"alongside children {present_children}"
                    ),
                    batch_ids=(parent_id,) + tuple(present_children),
                )
            )

    missing_objects: list[str] = []
    for batch_id in sorted(known_batches):
        if batch_id in retired_parents:
            continue
        if batch_id not in final_by_id and remaining_by_batch[batch_id] > 0:
            missing_objects.append(batch_id)

    all_families = sorted(
        set(initial_units_by_family) | set(final_units_by_family) | set(consumed_by_family)
    )
    for fam in all_families:
        init_u = initial_units_by_family.get(fam, 0)
        final_u = final_units_by_family.get(fam, 0)
        cons_u = consumed_by_family.get(fam, 0)
        if final_u + cons_u != init_u:
            violations.append(
                ConservationViolation(
                    kind="unit_conservation_mismatch",
                    detail=(
                        f"Material family {fam!r}: final({final_u}) + consumed({cons_u}) "
                        f"!= initial({init_u})"
                    ),
                    batch_ids=(),
                )
            )

    failed = bool(
        missing_entities
        or extra_entities
        or missing_objects
        or extra_objects
        or violations
    )
    return RosterObjectAudit(
        coverage_status="failed" if failed else "verified",
        missing_entities=missing_entities,
        extra_entities=extra_entities,
        missing_objects=tuple(sorted(missing_objects)),
        extra_objects=tuple(sorted(set(extra_objects))),
        conservation_violations=tuple(violations),
    )
