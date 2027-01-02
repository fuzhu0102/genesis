"""Monotonic fencing-token storage gate, per-tick population timeline D06 gate, and E3 boundary.

Offline synthetic audit fixture for Genesis Track 4 (systems J + O + E3, D06 / D08 / D12).
Pure CPython 3.12+ standard library only (sqlite3, hashlib, hmac, json, dataclasses, typing).

Strict safety & epistemic boundaries:
- NO live world daemon, NO background scheduler, NO Frame 01 imports.
- NO live entity rollback, restart, or resurrection API: DisasterGate is a pure read-only
  admissibility audit over synthetic snapshot manifests, population timelines, and attestations.
- Three non-substitutable claims are ALWAYS reported as separate first-class fields and NEVER
  inferred from one another:
    1. `storage_write_fenced: bool` (storage-layer monotonic epoch write rejection)
    2. `compute_termination_attested: bool` (external attestation that predecessor compute stopped)
    3. `e3_subject_continuity: Literal['continuity_unproven']` (subjective continuity; never proven)
- Per-tick authoritative population & object coverage (`PopulationTimeline`) is strictly
  fail-closed: any snapshot tick outside `[earliest_tick, covered_through_tick]` is rejected as
  `'roster_coverage_unknown_at_tick'`, never evaluated against a stale roster.

Design basis:
- Gray & Cheriton (1989) Leases (SOSP '89, DOI 10.1145/74850.74870)
- Ongaro & Ousterhout (2014) Raft term monotonicity (USENIX ATC '14)
- Kleppmann (2016) Fencing tokens & storage-enforced rejection of stale clients
- Chandy & Lamport (1985) Consistent global snapshots including in-flight channel state
  (ACM TOCS, DOI 10.1145/214451.214456)
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
from pathlib import Path
import sqlite3
from typing import Any, Literal

VALID_TERMINATION_MECHANISMS = frozenset({
    'clean_shutdown_receipt',
    'os_process_reaped',
    'container_terminated_and_reaped',
    'power_pdu_fenced',
})

VALID_FAILURE_CATEGORIES = frozenset({
    'storage_media_destroyed',
    'uncommitted_volatile_memory_loss',
    'corrupted_newer_snapshot_unrepairable',
})

VALID_ENTITY_STATUSES = frozenset({'active', 'inactive'})
VALID_RECOVERY_MODES = frozenset({'normal_pause_resume', 'disaster_recovery'})
VALID_RECOVERY_SCOPES = frozenset({'whole_world', 'partial_entities'})

E3Status = Literal['continuity_unproven']
E3_STATUS_UNPROVEN: E3Status = 'continuity_unproven'

NON_SUBSTITUTABLE_BOUNDARIES: tuple[str, ...] = (
    'storage_write_fenced_does_not_prove_compute_termination',
    'compute_termination_attested_does_not_prove_e3_subject_continuity',
    'storage_integrity_and_single_active_instance_never_prove_e3_subject_continuity',
)


def _require_non_empty_str(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{name} must be a non-empty string')
    return value


def _is_non_negative_int(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, int) and value >= 0


def _is_positive_int(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, int) and value > 0


def _require_non_negative_int(value: Any, name: str) -> int:
    if not _is_non_negative_int(value):
        raise ValueError(f'{name} must be a non-negative integer')
    return value


def _require_positive_int(value: Any, name: str) -> int:
    if not _is_positive_int(value):
        raise ValueError(f'{name} must be a positive integer')
    return value


def _require_non_empty_str_frozenset(value: Any, name: str) -> frozenset[str]:
    if not isinstance(value, frozenset) or not value:
        raise ValueError(f'{name} must be a non-empty frozenset of strings')
    for item in value:
        _require_non_empty_str(item, f'{name} element')
    return value


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _is_valid_sha256_hex(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return value == value.lower()


# ---------------------------------------------------------------------------
# Part A: Monotonic Fencing Tokens & Compute-Side Zombie Exposure Boundary
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TerminationAttestation:
    """Independent evidence that a previous epoch's runtime process cannot resume executing."""

    previous_epoch: int
    previous_holder_id: str
    mechanism: str
    verified_at_utc: str
    evidence_digest: str

    def __post_init__(self) -> None:
        _require_positive_int(self.previous_epoch, 'previous_epoch')
        _require_non_empty_str(self.previous_holder_id, 'previous_holder_id')
        if self.mechanism not in VALID_TERMINATION_MECHANISMS:
            raise ValueError(
                f'mechanism must be one of {sorted(VALID_TERMINATION_MECHANISMS)}'
            )
        _require_non_empty_str(self.verified_at_utc, 'verified_at_utc')
        if not _is_valid_sha256_hex(self.evidence_digest):
            raise ValueError('evidence_digest must be a 64-char lowercase hex sha256 digest')


@dataclass(frozen=True)
class StorageFenceAttestation:
    """Independent evidence that the storage layer fenced all epochs below `fenced_through_epoch`."""

    fenced_through_epoch: int
    store_id: str
    head_tick: int
    head_digest: str
    evidence_digest: str

    def __post_init__(self) -> None:
        _require_positive_int(self.fenced_through_epoch, 'fenced_through_epoch')
        _require_non_empty_str(self.store_id, 'store_id')
        _require_non_negative_int(self.head_tick, 'head_tick')
        if not _is_valid_sha256_hex(self.head_digest):
            raise ValueError('head_digest must be a 64-char lowercase hex sha256 digest')
        if not _is_valid_sha256_hex(self.evidence_digest):
            raise ValueError('evidence_digest must be a 64-char lowercase hex sha256 digest')


@dataclass(frozen=True)
class LeaseToken:
    """Monotonic fencing token issued by the store upon epoch takeover."""

    epoch: int
    holder_id: str
    acquired_at_tick: int
    lease_ttl_ms: int

    def __post_init__(self) -> None:
        _require_positive_int(self.epoch, 'epoch')
        _require_non_empty_str(self.holder_id, 'holder_id')
        _require_non_negative_int(self.acquired_at_tick, 'acquired_at_tick')
        _require_positive_int(self.lease_ttl_ms, 'lease_ttl_ms')


@dataclass(frozen=True)
class LeaseGrant:
    """Result of acquiring an epoch lease, separating write fence from zombie-compute risk."""

    token: LeaseToken
    compute_fence_status: str
    predecessor_epoch: int
    predecessor_holder_id: str | None


@dataclass(frozen=True)
class CommitOutcome:
    """Result of attempting an atomic tick commit against FencedStore."""

    accepted: bool
    reason: str
    epoch: int
    tick: int
    frame_digest: str | None = None
    active_epoch: int | None = None


@dataclass(frozen=True)
class PreStepCheck:
    """Client-side pre-step lease check result (necessary reduction, NOT TOCTOU-proof)."""

    allowed_to_step: bool
    reason: str
    remaining_ms: int
    toctou_warning: str


@dataclass(frozen=True)
class FencingAuditSummary:
    """Read-only audit with three independent, non-substitutable first-class boundary fields."""

    storage_write_fenced: bool
    compute_termination_attested: bool
    e3_subject_continuity: E3Status
    non_substitutable_boundaries: tuple[str, ...]
    current_epoch: int
    current_holder_id: str | None
    committed_ticks: tuple[int, ...]
    rejected_stale_writes: int
    attested_handoff_epochs: tuple[int, ...]
    unattested_handoff_epochs: tuple[int, ...]
    unattested_zombie_compute_window: bool
    ledger_integrity_violations: tuple[str, ...] = ()


class FencingError(RuntimeError):
    """Raised when a strict handoff precondition (e.g., termination attestation) is violated."""


class FencedStore:
    """SQLite-backed offline fixture enforcing monotonic (epoch, tick) fencing.

    - Storage layer enforces strictly monotonic epochs and append-only ledger tables via
      SQLite triggers inside `BEGIN IMMEDIATE` transactions. Any stale/forged epoch or
      mismatched lease metadata is deterministically rejected before touching `history`.
    - Explicitly tracks whether each epoch takeover had a matching `TerminationAttestation`
      for the predecessor instance, surfacing the compute-side zombie risk that storage
      fencing alone cannot eliminate (b02/checkpoint.md).
    """

    def __init__(
        self,
        db_path: Path | str = ':memory:',
        initial_state: dict[str, Any] | None = None,
        initial_prng_digest: str | None = None,
        require_termination_attestation: bool = False,
    ) -> None:
        self._db_path = str(db_path)
        self._require_termination_attestation = bool(require_termination_attestation)
        self._db = sqlite3.connect(self._db_path, isolation_level=None)
        try:
            self._db.execute('PRAGMA foreign_keys=ON')
            if self._db_path != ':memory:':
                self._db.execute('PRAGMA synchronous=FULL')
            self._init_schema(initial_state, initial_prng_digest)
        except BaseException:
            self._db.close()
            raise

    def _init_schema(
        self,
        initial_state: dict[str, Any] | None,
        initial_prng_digest: str | None,
    ) -> None:
        with self._db:
            self._db.execute('BEGIN IMMEDIATE')
            self._db.execute(
                'CREATE TABLE IF NOT EXISTS lease_meta ('
                '  id INTEGER PRIMARY KEY CHECK(id = 1),'
                '  current_epoch INTEGER NOT NULL,'
                '  current_holder_id TEXT,'
                '  head_tick INTEGER NOT NULL,'
                '  head_digest TEXT NOT NULL'
                ')'
            )
            self._db.execute(
                'CREATE TABLE IF NOT EXISTS epoch_handoffs ('
                '  epoch INTEGER PRIMARY KEY,'
                '  holder_id TEXT NOT NULL,'
                '  acquired_at_tick INTEGER NOT NULL,'
                '  lease_ttl_ms INTEGER NOT NULL,'
                '  predecessor_epoch INTEGER NOT NULL,'
                '  predecessor_holder_id TEXT,'
                '  compute_fence_status TEXT NOT NULL,'
                '  attestation_json TEXT'
                ')'
            )
            self._db.execute(
                'CREATE TABLE IF NOT EXISTS history ('
                '  tick INTEGER PRIMARY KEY,'
                '  epoch INTEGER NOT NULL,'
                '  holder_id TEXT NOT NULL,'
                '  parent_digest TEXT NOT NULL,'
                '  prng_cursors_digest TEXT NOT NULL,'
                '  payload_json TEXT NOT NULL,'
                '  frame_digest TEXT NOT NULL UNIQUE'
                ')'
            )
            self._db.execute(
                'CREATE TABLE IF NOT EXISTS fenced_rejections ('
                '  id INTEGER PRIMARY KEY AUTOINCREMENT,'
                '  attempted_epoch INTEGER NOT NULL,'
                '  attempted_holder_id TEXT NOT NULL,'
                '  attempted_tick INTEGER NOT NULL,'
                '  active_epoch INTEGER NOT NULL,'
                '  reason TEXT NOT NULL'
                ')'
            )
            # Storage-engine monotonicity & append-only immutability triggers.
            self._db.execute(
                'CREATE TRIGGER IF NOT EXISTS enforce_monotonic_epoch '
                'BEFORE UPDATE ON lease_meta '
                'WHEN NEW.current_epoch < OLD.current_epoch '
                "BEGIN SELECT RAISE(ABORT, 'epoch_must_be_monotonic'); END;"
            )
            self._db.execute(
                'CREATE TRIGGER IF NOT EXISTS enforce_monotonic_head_tick '
                'BEFORE UPDATE ON lease_meta '
                'WHEN NEW.head_tick < OLD.head_tick '
                "BEGIN SELECT RAISE(ABORT, 'head_tick_must_be_monotonic'); END;"
            )
            self._db.execute(
                'CREATE TRIGGER IF NOT EXISTS prevent_lease_meta_delete '
                'BEFORE DELETE ON lease_meta '
                "BEGIN SELECT RAISE(ABORT, 'lease_meta_cannot_be_deleted'); END;"
            )
            self._db.execute(
                'CREATE TRIGGER IF NOT EXISTS prevent_history_update '
                'BEFORE UPDATE ON history '
                "BEGIN SELECT RAISE(ABORT, 'history_is_append_only'); END;"
            )
            self._db.execute(
                'CREATE TRIGGER IF NOT EXISTS prevent_history_delete '
                'BEFORE DELETE ON history '
                "BEGIN SELECT RAISE(ABORT, 'history_is_append_only'); END;"
            )
            self._db.execute(
                'CREATE TRIGGER IF NOT EXISTS prevent_epoch_handoffs_update '
                'BEFORE UPDATE ON epoch_handoffs '
                "BEGIN SELECT RAISE(ABORT, 'epoch_handoffs_is_append_only'); END;"
            )
            self._db.execute(
                'CREATE TRIGGER IF NOT EXISTS prevent_epoch_handoffs_delete '
                'BEFORE DELETE ON epoch_handoffs '
                "BEGIN SELECT RAISE(ABORT, 'epoch_handoffs_is_append_only'); END;"
            )

            row = self._db.execute('SELECT id FROM lease_meta WHERE id = 1').fetchone()
            if row is None:
                origin_payload = _canonical_json(initial_state if initial_state is not None else {'origin': True})
                prng_digest = initial_prng_digest or _sha256_hex('origin-prng-empty')
                if not _is_valid_sha256_hex(prng_digest):
                    raise ValueError('initial_prng_digest must be a 64-char lowercase hex sha256 digest')
                genesis_parent = '0' * 64
                origin_digest = _compute_frame_digest(
                    epoch=0,
                    holder_id='genesis',
                    tick=0,
                    parent_digest=genesis_parent,
                    prng_cursors_digest=prng_digest,
                    payload_json=origin_payload,
                )
                self._db.execute(
                    'INSERT INTO history(tick, epoch, holder_id, parent_digest, prng_cursors_digest, '
                    'payload_json, frame_digest) VALUES(0, 0, ?, ?, ?, ?, ?)',
                    ('genesis', genesis_parent, prng_digest, origin_payload, origin_digest),
                )
                self._db.execute(
                    'INSERT INTO lease_meta(id, current_epoch, current_holder_id, head_tick, head_digest) '
                    'VALUES(1, 0, NULL, 0, ?)',
                    (origin_digest,),
                )

    def head(self) -> tuple[int, str, int]:
        """Return (head_tick, head_digest, current_epoch)."""
        row = self._db.execute(
            'SELECT head_tick, head_digest, current_epoch FROM lease_meta WHERE id = 1'
        ).fetchone()
        assert row is not None
        return int(row[0]), str(row[1]), int(row[2])

    def acquire_lease(
        self,
        holder_id: str,
        lease_ttl_ms: int = 10_000,
        predecessor_attestation: TerminationAttestation | None = None,
    ) -> LeaseGrant:
        """Atomically advance the monotonic epoch fencing token for a new holder."""
        _require_non_empty_str(holder_id, 'holder_id')
        _require_positive_int(lease_ttl_ms, 'lease_ttl_ms')
        if predecessor_attestation is not None and not isinstance(
            predecessor_attestation, TerminationAttestation
        ):
            raise TypeError('predecessor_attestation must be TerminationAttestation or None')

        with self._db:
            self._db.execute('BEGIN IMMEDIATE')
            row = self._db.execute(
                'SELECT current_epoch, current_holder_id, head_tick FROM lease_meta WHERE id = 1'
            ).fetchone()
            assert row is not None
            prev_epoch, prev_holder, head_tick = int(row[0]), row[1], int(row[2])

            if prev_epoch == 0:
                if predecessor_attestation is not None:
                    raise FencingError('initial epoch 1 cannot carry a predecessor attestation')
                fence_status = 'initial_epoch'
                attestation_json = None
            elif predecessor_attestation is None:
                if self._require_termination_attestation:
                    raise FencingError(
                        f'cannot acquire epoch {prev_epoch + 1} without TerminationAttestation '
                        f'for previous epoch {prev_epoch} ({prev_holder})'
                    )
                fence_status = 'zombie_compute_risk_unattested'
                attestation_json = None
            else:
                if (
                    predecessor_attestation.previous_epoch != prev_epoch
                    or predecessor_attestation.previous_holder_id != prev_holder
                ):
                    raise FencingError(
                        f'TerminationAttestation mismatch: got ({predecessor_attestation.previous_epoch}, '
                        f'{predecessor_attestation.previous_holder_id}), expected ({prev_epoch}, {prev_holder})'
                    )
                fence_status = 'predecessor_termination_attested'
                attestation_json = _canonical_json({
                    'previous_epoch': predecessor_attestation.previous_epoch,
                    'previous_holder_id': predecessor_attestation.previous_holder_id,
                    'mechanism': predecessor_attestation.mechanism,
                    'verified_at_utc': predecessor_attestation.verified_at_utc,
                    'evidence_digest': predecessor_attestation.evidence_digest,
                })

            new_epoch = prev_epoch + 1
            self._db.execute(
                'UPDATE lease_meta SET current_epoch = ?, current_holder_id = ? WHERE id = 1',
                (new_epoch, holder_id),
            )
            self._db.execute(
                'INSERT INTO epoch_handoffs(epoch, holder_id, acquired_at_tick, lease_ttl_ms, '
                'predecessor_epoch, predecessor_holder_id, compute_fence_status, attestation_json) '
                'VALUES(?, ?, ?, ?, ?, ?, ?, ?)',
                (
                    new_epoch,
                    holder_id,
                    head_tick,
                    lease_ttl_ms,
                    prev_epoch,
                    prev_holder,
                    fence_status,
                    attestation_json,
                ),
            )

        token = LeaseToken(
            epoch=new_epoch,
            holder_id=holder_id,
            acquired_at_tick=head_tick,
            lease_ttl_ms=lease_ttl_ms,
        )
        return LeaseGrant(
            token=token,
            compute_fence_status=fence_status,
            predecessor_epoch=prev_epoch,
            predecessor_holder_id=prev_holder,
        )

    def commit_tick(
        self,
        token: LeaseToken,
        tick: int,
        parent_digest: str,
        state_payload: dict[str, Any],
        prng_cursors_digest: str,
    ) -> CommitOutcome:
        """Atomically verify fencing token, lease metadata, contiguous tick, and parent digest.

        Any rejection leaves the `history` and `lease_meta` tables strictly untouched while
        recording the rejected attempt in `fenced_rejections` for observability (O).
        """
        if not isinstance(token, LeaseToken):
            raise TypeError('token must be a LeaseToken')
        _require_positive_int(tick, 'tick')
        if not _is_valid_sha256_hex(parent_digest):
            raise ValueError('parent_digest must be a 64-char lowercase hex sha256 digest')
        if not _is_valid_sha256_hex(prng_cursors_digest):
            raise ValueError('prng_cursors_digest must be a 64-char lowercase hex sha256 digest')
        if not isinstance(state_payload, dict):
            raise ValueError('state_payload must be a dict')
        # Canonicalize before transaction so serialization bugs abort cleanly without mutating DB.
        payload_json = _canonical_json(state_payload)

        with self._db:
            self._db.execute('BEGIN IMMEDIATE')
            row = self._db.execute(
                'SELECT current_epoch, current_holder_id, head_tick, head_digest '
                'FROM lease_meta WHERE id = 1'
            ).fetchone()
            assert row is not None
            active_epoch, active_holder, head_tick, head_digest = (
                int(row[0]),
                row[1],
                int(row[2]),
                str(row[3]),
            )
            handoff = self._db.execute(
                'SELECT holder_id, acquired_at_tick, lease_ttl_ms FROM epoch_handoffs WHERE epoch = ?',
                (active_epoch,),
            ).fetchone()

            rejection_reason: str | None = None
            if token.epoch < active_epoch:
                rejection_reason = 'stale_fencing_token'
            elif token.epoch > active_epoch:
                rejection_reason = 'forged_future_fencing_token'
            elif token.holder_id != active_holder:
                rejection_reason = 'mismatched_lease_holder'
            elif (
                handoff is None
                or token.holder_id != str(handoff[0])
                or token.acquired_at_tick != int(handoff[1])
                or token.lease_ttl_ms != int(handoff[2])
            ):
                rejection_reason = 'mismatched_lease_metadata'
            elif tick <= head_tick:
                rejection_reason = 'duplicate_or_regressing_tick'
            elif tick != head_tick + 1:
                rejection_reason = 'non_contiguous_tick'
            elif parent_digest != head_digest:
                rejection_reason = 'parent_digest_mismatch'

            if rejection_reason is not None:
                self._db.execute(
                    'INSERT INTO fenced_rejections(attempted_epoch, attempted_holder_id, '
                    'attempted_tick, active_epoch, reason) VALUES(?, ?, ?, ?, ?)',
                    (token.epoch, token.holder_id, tick, active_epoch, rejection_reason),
                )
                return CommitOutcome(
                    accepted=False,
                    reason=rejection_reason,
                    epoch=token.epoch,
                    tick=tick,
                    frame_digest=None,
                    active_epoch=active_epoch,
                )

            frame_digest = _compute_frame_digest(
                epoch=token.epoch,
                holder_id=token.holder_id,
                tick=tick,
                parent_digest=parent_digest,
                prng_cursors_digest=prng_cursors_digest,
                payload_json=payload_json,
            )
            self._db.execute(
                'INSERT INTO history(tick, epoch, holder_id, parent_digest, prng_cursors_digest, '
                'payload_json, frame_digest) VALUES(?, ?, ?, ?, ?, ?, ?)',
                (
                    tick,
                    token.epoch,
                    token.holder_id,
                    parent_digest,
                    prng_cursors_digest,
                    payload_json,
                    frame_digest,
                ),
            )
            self._db.execute(
                'UPDATE lease_meta SET head_tick = ?, head_digest = ? WHERE id = 1',
                (tick, frame_digest),
            )
            return CommitOutcome(
                accepted=True,
                reason='committed',
                epoch=token.epoch,
                tick=tick,
                frame_digest=frame_digest,
                active_epoch=active_epoch,
            )

    def read_history(self) -> tuple[dict[str, Any], ...]:
        rows = self._db.execute(
            'SELECT tick, epoch, holder_id, parent_digest, prng_cursors_digest, '
            'payload_json, frame_digest FROM history ORDER BY tick ASC'
        ).fetchall()
        return tuple(
            {
                'tick': int(r[0]),
                'epoch': int(r[1]),
                'holder_id': str(r[2]),
                'parent_digest': str(r[3]),
                'prng_cursors_digest': str(r[4]),
                'payload': json.loads(r[5]),
                'frame_digest': str(r[6]),
            }
            for r in rows
        )

    def read_rejections(self) -> tuple[dict[str, Any], ...]:
        rows = self._db.execute(
            'SELECT attempted_epoch, attempted_holder_id, attempted_tick, active_epoch, reason '
            'FROM fenced_rejections ORDER BY id ASC'
        ).fetchall()
        return tuple(
            {
                'attempted_epoch': int(r[0]),
                'attempted_holder_id': str(r[1]),
                'attempted_tick': int(r[2]),
                'active_epoch': int(r[3]),
                'reason': str(r[4]),
            }
            for r in rows
        )

    def audit_summary(self) -> FencingAuditSummary:
        """Read-only cryptographic & chain audit separating write fence, compute stop, and E3."""
        meta = self._db.execute(
            'SELECT current_epoch, current_holder_id, head_tick, head_digest '
            'FROM lease_meta WHERE id = 1'
        ).fetchone()
        assert meta is not None
        current_epoch = int(meta[0])
        current_holder = meta[1]
        head_tick = int(meta[2])
        head_digest = str(meta[3])

        handoff_rows = self._db.execute(
            'SELECT epoch, holder_id, predecessor_epoch, predecessor_holder_id, '
            'compute_fence_status, attestation_json FROM epoch_handoffs ORDER BY epoch ASC'
        ).fetchall()
        handoff_holders: dict[int, str] = {}
        attested_epochs: list[int] = []
        unattested_epochs: list[int] = []
        integrity_violations: list[str] = []

        for h in handoff_rows:
            h_epoch = int(h[0])
            h_holder = str(h[1])
            h_prev_epoch = int(h[2])
            h_prev_holder = h[3]
            h_status = str(h[4])
            h_att_raw = h[5]
            handoff_holders[h_epoch] = h_holder

            if h_epoch == 1:
                if h_status != 'initial_epoch' or h_prev_epoch != 0:
                    integrity_violations.append('invalid_initial_handoff_row')
            else:
                if h_prev_epoch != h_epoch - 1 or h_prev_holder != handoff_holders.get(h_prev_epoch):
                    integrity_violations.append(f'corrupted_handoff_chain:epoch_{h_epoch}')
                if h_status == 'predecessor_termination_attested':
                    if not _verify_stored_termination_json(h_att_raw, h_prev_epoch, h_prev_holder):
                        integrity_violations.append(f'corrupted_termination_attestation:epoch_{h_epoch}')
                        unattested_epochs.append(h_epoch)
                    else:
                        attested_epochs.append(h_epoch)
                else:
                    unattested_epochs.append(h_epoch)

        rows = self._db.execute(
            'SELECT tick, epoch, holder_id, parent_digest, prng_cursors_digest, '
            'payload_json, frame_digest FROM history ORDER BY tick ASC'
        ).fetchall()
        ticks = tuple(int(r[0]) for r in rows)

        if not rows:
            integrity_violations.append('empty_history_table')
        else:
            if ticks != tuple(range(len(rows))):
                integrity_violations.append('non_contiguous_history_ticks')
            prev_digest: str | None = None
            prev_epoch: int | None = None
            for idx, r in enumerate(rows):
                r_tick = int(r[0])
                r_epoch = int(r[1])
                r_holder = str(r[2])
                r_parent = str(r[3])
                r_prng = str(r[4])
                r_payload = str(r[5])
                r_digest = str(r[6])

                expected = _compute_frame_digest(
                    epoch=r_epoch,
                    holder_id=r_holder,
                    tick=r_tick,
                    parent_digest=r_parent,
                    prng_cursors_digest=r_prng,
                    payload_json=r_payload,
                )
                if not hmac.compare_digest(expected, r_digest):
                    integrity_violations.append(f'frame_digest_mismatch:tick_{r_tick}')

                if idx == 0:
                    if r_tick != 0 or r_epoch != 0 or r_holder != 'genesis' or r_parent != '0' * 64:
                        integrity_violations.append('invalid_genesis_row')
                else:
                    assert prev_digest is not None and prev_epoch is not None
                    if not hmac.compare_digest(r_parent, prev_digest):
                        integrity_violations.append(f'broken_parent_digest_chain:tick_{r_tick}')
                    if r_epoch <= 0 or r_epoch < prev_epoch:
                        integrity_violations.append(f'non_monotonic_history_epoch:tick_{r_tick}')
                    if handoff_holders.get(r_epoch) != r_holder:
                        integrity_violations.append(f'history_handoff_holder_mismatch:tick_{r_tick}')
                prev_digest = r_digest
                prev_epoch = r_epoch

            last_tick = int(rows[-1][0])
            last_epoch = int(rows[-1][1])
            last_digest = str(rows[-1][6])
            if last_epoch > current_epoch:
                integrity_violations.append('history_epoch_exceeds_current_epoch')
            if head_tick != last_tick:
                integrity_violations.append('lease_meta_head_tick_mismatch')
            if not hmac.compare_digest(head_digest, last_digest):
                integrity_violations.append('lease_meta_head_digest_mismatch')

        if current_epoch < 0 or set(handoff_holders.keys()) != set(range(1, current_epoch + 1)):
            integrity_violations.append('unexpected_or_missing_epoch_handoff_records')

        stale_count = int(
            self._db.execute(
                "SELECT COUNT(*) FROM fenced_rejections WHERE reason = 'stale_fencing_token'"
            ).fetchone()[0]
        )

        # Fail-closed three-way separation:
        # 1. storage_write_fenced: True iff cryptographic ledger & monotonic epoch invariants hold.
        # 2. compute_termination_attested: True ONLY when >= 1 predecessor handoff occurred,
        #    EVERY predecessor handoff carries a verified TerminationAttestation, AND the ledger
        #    has zero integrity violations (never vacuously True before any handoff occurs).
        # 3. e3_subject_continuity: ALWAYS 'continuity_unproven'.
        ledger_ok = len(integrity_violations) == 0
        compute_attested = ledger_ok and bool(attested_epochs) and not unattested_epochs

        return FencingAuditSummary(
            storage_write_fenced=ledger_ok,
            compute_termination_attested=compute_attested,
            e3_subject_continuity=E3_STATUS_UNPROVEN,
            non_substitutable_boundaries=NON_SUBSTITUTABLE_BOUNDARIES,
            current_epoch=current_epoch,
            current_holder_id=current_holder,
            committed_ticks=ticks,
            rejected_stale_writes=stale_count,
            attested_handoff_epochs=tuple(attested_epochs),
            unattested_handoff_epochs=tuple(unattested_epochs),
            unattested_zombie_compute_window=bool(unattested_epochs),
            ledger_integrity_violations=tuple(dict.fromkeys(integrity_violations)),
        )

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> FencedStore:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def _verify_stored_termination_json(
    raw_json: Any,
    expected_prev_epoch: int,
    expected_prev_holder: Any,
) -> bool:
    if not isinstance(raw_json, str) or not raw_json:
        return False
    try:
        parsed = json.loads(raw_json)
    except (ValueError, TypeError):
        return False
    if not isinstance(parsed, dict):
        return False
    try:
        att = TerminationAttestation(
            previous_epoch=parsed['previous_epoch'],
            previous_holder_id=parsed['previous_holder_id'],
            mechanism=parsed['mechanism'],
            verified_at_utc=parsed['verified_at_utc'],
            evidence_digest=parsed['evidence_digest'],
        )
    except (KeyError, ValueError, TypeError):
        return False
    return (
        att.previous_epoch == expected_prev_epoch
        and att.previous_holder_id == expected_prev_holder
    )


def _compute_frame_digest(
    epoch: int,
    holder_id: str,
    tick: int,
    parent_digest: str,
    prng_cursors_digest: str,
    payload_json: str,
) -> str:
    return _sha256_hex(
        _canonical_json({
            'epoch': epoch,
            'holder_id': holder_id,
            'tick': tick,
            'parent_digest': parent_digest,
            'prng_cursors_digest': prng_cursors_digest,
            'payload_json': payload_json,
        })
    )


def check_pre_step_fence(
    token: LeaseToken,
    lease_issued_wall_ms: int,
    observed_wall_ms: int,
    safety_margin_ms: int = 500,
) -> PreStepCheck:
    """Offline model of a client-side pre-step lease check (shows TOCTOU limitation).

    Checking local lease remaining time before stepping reduces zombie computation when a
    pause happened *before* the check, but CANNOT eliminate a pause happening *between*
    the check and commit (Kleppmann 2016).
    """
    if not isinstance(token, LeaseToken):
        raise TypeError('token must be a LeaseToken')
    _require_non_negative_int(lease_issued_wall_ms, 'lease_issued_wall_ms')
    _require_non_negative_int(observed_wall_ms, 'observed_wall_ms')
    _require_non_negative_int(safety_margin_ms, 'safety_margin_ms')
    if observed_wall_ms < lease_issued_wall_ms:
        return PreStepCheck(
            allowed_to_step=False,
            reason='clock_regression_detected',
            remaining_ms=0,
            toctou_warning='wall clock moved backward; lease validity cannot be trusted locally',
        )
    elapsed = observed_wall_ms - lease_issued_wall_ms
    remaining = token.lease_ttl_ms - elapsed
    if remaining <= safety_margin_ms:
        return PreStepCheck(
            allowed_to_step=False,
            reason='local_lease_expired_or_within_margin',
            remaining_ms=remaining,
            toctou_warning='must not step locally; renew lease or await external termination fence',
        )
    return PreStepCheck(
        allowed_to_step=True,
        reason='local_lease_appears_valid',
        remaining_ms=remaining,
        toctou_warning=(
            'TOCTOU gap remains: GC/VM pause after this check can still cause unmonitored '
            'local zombie computation before storage rejects the stale fencing token'
        ),
    )


# ---------------------------------------------------------------------------
# Part B: Per-Tick Authoritative Population Timeline, D06 Gate & E3 Boundary
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PopulationEpoch:
    """Authoritative world entity roster and tracked object set effective from `effective_tick`."""

    effective_tick: int
    entities: frozenset[str]
    objects: frozenset[str]
    provenance: str

    def __post_init__(self) -> None:
        _require_non_negative_int(self.effective_tick, 'effective_tick')
        _require_non_empty_str_frozenset(self.entities, 'entities')
        _require_non_empty_str_frozenset(self.objects, 'objects')
        _require_non_empty_str(self.provenance, 'provenance')


@dataclass(frozen=True)
class PopulationTimeline:
    """Time-indexed authoritative roster and object registry with explicit coverage upper bound.

    Strictly fail-closed: querying any tick outside `[earliest_tick, covered_through_tick]`
    returns `None` rather than extrapolating an outdated roster onto a newer snapshot.
    """

    epochs: tuple[PopulationEpoch, ...]
    covered_through_tick: int

    def __post_init__(self) -> None:
        if not isinstance(self.epochs, tuple) or not self.epochs:
            raise ValueError('epochs must be a non-empty tuple of PopulationEpoch')
        prev_tick: int | None = None
        for ep in self.epochs:
            if not isinstance(ep, PopulationEpoch):
                raise TypeError('epochs must contain PopulationEpoch instances')
            if prev_tick is not None and ep.effective_tick <= prev_tick:
                raise ValueError('PopulationEpoch effective_tick values must be strictly increasing')
            prev_tick = ep.effective_tick
        _require_non_negative_int(self.covered_through_tick, 'covered_through_tick')
        if self.covered_through_tick < self.epochs[-1].effective_tick:
            raise ValueError(
                'covered_through_tick must be >= the latest PopulationEpoch.effective_tick'
            )

    @property
    def earliest_tick(self) -> int:
        return self.epochs[0].effective_tick

    def covers(self, tick: int) -> bool:
        return _is_non_negative_int(tick) and self.earliest_tick <= tick <= self.covered_through_tick

    def expected_at(self, tick: int) -> PopulationEpoch | None:
        """Return the authoritative PopulationEpoch active at `tick`, or None if uncovered."""
        if not self.covers(tick):
            return None
        active = self.epochs[0]
        for ep in self.epochs[1:]:
            if ep.effective_tick <= tick:
                active = ep
            else:
                break
        return active

    @classmethod
    def frozen_window(
        cls,
        *,
        start_tick: int,
        covered_through_tick: int,
        entities: frozenset[str],
        objects: frozenset[str],
        provenance: str,
    ) -> PopulationTimeline:
        """Explicit single-epoch timeline for a bounded window with attested fixed population."""
        return cls(
            epochs=(
                PopulationEpoch(
                    effective_tick=start_tick,
                    entities=entities,
                    objects=objects,
                    provenance=provenance,
                ),
            ),
            covered_through_tick=covered_through_tick,
        )


def _is_valid_termination_attestation(term: Any) -> bool:
    return (
        isinstance(term, TerminationAttestation)
        and _is_positive_int(term.previous_epoch)
        and isinstance(term.previous_holder_id, str)
        and bool(term.previous_holder_id.strip())
        and term.mechanism in VALID_TERMINATION_MECHANISMS
        and isinstance(term.verified_at_utc, str)
        and bool(term.verified_at_utc.strip())
        and _is_valid_sha256_hex(term.evidence_digest)
    )


def _is_valid_timeline(timeline: Any) -> bool:
    if not isinstance(timeline, PopulationTimeline):
        return False
    if not isinstance(timeline.epochs, tuple) or not timeline.epochs:
        return False
    if not _is_non_negative_int(timeline.covered_through_tick):
        return False
    prev_tick: int | None = None
    for ep in timeline.epochs:
        if not isinstance(ep, PopulationEpoch):
            return False
        if not _is_non_negative_int(ep.effective_tick):
            return False
        if not isinstance(ep.entities, frozenset) or not ep.entities:
            return False
        if not all(isinstance(x, str) and x.strip() for x in ep.entities):
            return False
        if not isinstance(ep.objects, frozenset) or not ep.objects:
            return False
        if not all(isinstance(x, str) and x.strip() for x in ep.objects):
            return False
        if not isinstance(ep.provenance, str) or not ep.provenance.strip():
            return False
        if prev_tick is not None and ep.effective_tick <= prev_tick:
            return False
        prev_tick = ep.effective_tick
    return timeline.covered_through_tick >= timeline.epochs[-1].effective_tick


@dataclass(frozen=True)
class EntitySnapshotRecord:
    """Per-entity manifest entry inside a whole-world snapshot cut."""

    entity_id: str
    tick: int
    status: str
    state_digest: str
    prng_cursor_digest: str
    model_identity: str

    def __post_init__(self) -> None:
        _require_non_empty_str(self.entity_id, 'entity_id')
        _require_non_negative_int(self.tick, 'tick')
        if self.status not in VALID_ENTITY_STATUSES:
            raise ValueError(f'status must be one of {sorted(VALID_ENTITY_STATUSES)}')
        if not _is_valid_sha256_hex(self.state_digest):
            raise ValueError('state_digest must be a 64-char lowercase hex sha256 digest')
        if not _is_valid_sha256_hex(self.prng_cursor_digest):
            raise ValueError('prng_cursor_digest must be a 64-char lowercase hex sha256 digest')
        _require_non_empty_str(self.model_identity, 'model_identity')

    def to_dict(self) -> dict[str, Any]:
        return {
            'entity_id': self.entity_id,
            'tick': self.tick,
            'status': self.status,
            'state_digest': self.state_digest,
            'prng_cursor_digest': self.prng_cursor_digest,
            'model_identity': self.model_identity,
        }


@dataclass(frozen=True)
class WorldSnapshotManifest:
    """Whole-world snapshot cut covering entities, objects, in-flight messages, and PRNG cursors."""

    snapshot_id: str
    epoch: int
    tick: int
    world_seed_digest: str
    expected_roster: frozenset[str]
    expected_objects: frozenset[str]
    entities: tuple[EntitySnapshotRecord, ...]
    object_digests: tuple[tuple[str, str], ...]
    in_flight_messages_digest: str
    prng_ledger_digest: str
    complete: bool
    manifest_digest: str


def compute_manifest_digest(
    *,
    snapshot_id: str,
    epoch: int,
    tick: int,
    world_seed_digest: str,
    expected_roster: frozenset[str],
    expected_objects: frozenset[str],
    entities: tuple[EntitySnapshotRecord, ...],
    object_digests: tuple[tuple[str, str], ...],
    in_flight_messages_digest: str,
    prng_ledger_digest: str,
    complete: bool,
) -> str:
    """Compute canonical SHA-256 digest over a whole-world snapshot manifest."""
    body = {
        'snapshot_id': snapshot_id,
        'epoch': epoch,
        'tick': tick,
        'world_seed_digest': world_seed_digest,
        'expected_roster': sorted(expected_roster),
        'expected_objects': sorted(expected_objects),
        'entities': [e.to_dict() for e in sorted(entities, key=lambda x: x.entity_id)],
        'object_digests': [[k, v] for k, v in sorted(object_digests)],
        'in_flight_messages_digest': in_flight_messages_digest,
        'prng_ledger_digest': prng_ledger_digest,
        'complete': complete,
    }
    return _sha256_hex(_canonical_json(body))


def build_snapshot_manifest(
    *,
    snapshot_id: str,
    epoch: int,
    tick: int,
    world_seed_digest: str,
    expected_roster: frozenset[str],
    expected_objects: frozenset[str],
    entities: tuple[EntitySnapshotRecord, ...],
    object_digests: tuple[tuple[str, str], ...],
    in_flight_messages_digest: str,
    prng_ledger_digest: str,
    complete: bool = True,
) -> WorldSnapshotManifest:
    """Construct an immutable WorldSnapshotManifest with its canonical checksum."""
    digest = compute_manifest_digest(
        snapshot_id=snapshot_id,
        epoch=epoch,
        tick=tick,
        world_seed_digest=world_seed_digest,
        expected_roster=expected_roster,
        expected_objects=expected_objects,
        entities=entities,
        object_digests=object_digests,
        in_flight_messages_digest=in_flight_messages_digest,
        prng_ledger_digest=prng_ledger_digest,
        complete=complete,
    )
    return WorldSnapshotManifest(
        snapshot_id=snapshot_id,
        epoch=epoch,
        tick=tick,
        world_seed_digest=world_seed_digest,
        expected_roster=expected_roster,
        expected_objects=expected_objects,
        entities=entities,
        object_digests=object_digests,
        in_flight_messages_digest=in_flight_messages_digest,
        prng_ledger_digest=prng_ledger_digest,
        complete=complete,
        manifest_digest=digest,
    )


def verify_manifest_digest(manifest: WorldSnapshotManifest) -> bool:
    """Verify whether manifest_digest matches canonical content digest."""
    if not isinstance(manifest, WorldSnapshotManifest):
        return False
    if not _is_valid_sha256_hex(manifest.manifest_digest):
        return False
    try:
        expected = compute_manifest_digest(
            snapshot_id=manifest.snapshot_id,
            epoch=manifest.epoch,
            tick=manifest.tick,
            world_seed_digest=manifest.world_seed_digest,
            expected_roster=manifest.expected_roster,
            expected_objects=manifest.expected_objects,
            entities=manifest.entities,
            object_digests=manifest.object_digests,
            in_flight_messages_digest=manifest.in_flight_messages_digest,
            prng_ledger_digest=manifest.prng_ledger_digest,
            complete=manifest.complete,
        )
    except (TypeError, ValueError, AttributeError):
        return False
    return hmac.compare_digest(expected, manifest.manifest_digest)


@dataclass(frozen=True)
class IrreversibilityAttestation:
    """Independent record proving why progress beyond candidate snapshot is unrecoverable."""

    lost_from_tick: int
    failure_category: str
    unrecoverable_reason: str
    newer_artifacts_checked: tuple[str, ...]
    independent_verifier_id: str
    old_instance_terminated: TerminationAttestation | None

    def __post_init__(self) -> None:
        _require_non_negative_int(self.lost_from_tick, 'lost_from_tick')
        if self.failure_category not in VALID_FAILURE_CATEGORIES:
            raise ValueError(
                f'failure_category must be one of {sorted(VALID_FAILURE_CATEGORIES)}'
            )
        _require_non_empty_str(self.unrecoverable_reason, 'unrecoverable_reason')
        if not isinstance(self.newer_artifacts_checked, tuple) or not self.newer_artifacts_checked:
            raise ValueError('newer_artifacts_checked must be a non-empty tuple of artifact ids')
        for item in self.newer_artifacts_checked:
            _require_non_empty_str(item, 'newer_artifacts_checked item')
        _require_non_empty_str(self.independent_verifier_id, 'independent_verifier_id')
        if self.old_instance_terminated is not None and not isinstance(
            self.old_instance_terminated, TerminationAttestation
        ):
            raise TypeError('old_instance_terminated must be TerminationAttestation or None')


@dataclass(frozen=True)
class RecoveryProposal:
    """Read-only offline proposal submitted to DisasterGate for D06 admissibility auditing."""

    mode: str
    candidate_snapshot_id: str
    available_snapshots: tuple[WorldSnapshotManifest, ...]
    population_timeline: PopulationTimeline
    scope: str = 'whole_world'
    selected_entities: frozenset[str] | None = None
    storage_fence_attestation: StorageFenceAttestation | None = None
    predecessor_termination: TerminationAttestation | None = None
    irreversibility_attestation: IrreversibilityAttestation | None = None
    target_model_identities: tuple[tuple[str, str], ...] = ()
    original_process_continuous: bool = False


@dataclass(frozen=True)
class ContinuityAssessment:
    """Epistemic classification with three independent, non-substitutable top-level claims."""

    storage_write_fenced: bool
    compute_termination_attested: bool
    e3_subject_continuity: E3Status
    engineering_continuity_tier: str
    epistemic_factors: tuple[str, ...]
    non_substitutable_boundaries: tuple[str, ...]


@dataclass(frozen=True)
class DisasterAuditDecision:
    """Immutable audit verdict from DisasterGate. Does NOT authorize or execute recovery.

    Exposes the three non-substitutable claims as parallel top-level fields:
    - `storage_write_fenced`
    - `compute_termination_attested`
    - `e3_subject_continuity` (always `'continuity_unproven'`)
    """

    verdict: Literal['admissible_for_audit', 'rejected']
    storage_write_fenced: bool
    compute_termination_attested: bool
    e3_subject_continuity: E3Status
    engineering_continuity_tier: str
    violations: tuple[str, ...]
    epistemic_factors: tuple[str, ...]
    non_substitutable_boundaries: tuple[str, ...]
    candidate_snapshot_id: str
    candidate_tick: int | None
    latest_valid_tick: int | None
    uncovered_ticks: tuple[int, ...] = ()


def _check_snapshot_integrity(
    manifest: WorldSnapshotManifest,
    expected_roster: frozenset[str],
    expected_objects: frozenset[str],
) -> list[str]:
    """Validate completeness, checksum, tick uniformity, per-tick entity roster, and objects."""
    issues: list[str] = []
    if not isinstance(manifest, WorldSnapshotManifest):
        return ['malformed_snapshot_manifest']
    if not isinstance(manifest.snapshot_id, str) or not manifest.snapshot_id.strip():
        issues.append('invalid_snapshot_id')
    if not _is_non_negative_int(manifest.epoch):
        issues.append('invalid_snapshot_epoch')
    if not _is_non_negative_int(manifest.tick):
        issues.append('invalid_snapshot_tick')
    if not isinstance(manifest.complete, bool) or not manifest.complete:
        issues.append('incomplete_snapshot_write')
    if not verify_manifest_digest(manifest):
        issues.append('manifest_digest_mismatch')
    if not _is_valid_sha256_hex(manifest.world_seed_digest):
        issues.append('invalid_world_seed_digest')
    if not _is_valid_sha256_hex(manifest.in_flight_messages_digest):
        issues.append('invalid_in_flight_messages_digest')
    if not _is_valid_sha256_hex(manifest.prng_ledger_digest):
        issues.append('invalid_prng_ledger_digest')

    seen_entities: set[str] = set()
    duplicate_entities = False
    mixed_ticks = False
    malformed_entity = False
    if not isinstance(manifest.entities, tuple):
        malformed_entity = True
    else:
        for rec in manifest.entities:
            if not isinstance(rec, EntitySnapshotRecord):
                malformed_entity = True
                continue
            if rec.entity_id in seen_entities:
                duplicate_entities = True
            seen_entities.add(rec.entity_id)
            if _is_non_negative_int(manifest.tick) and rec.tick != manifest.tick:
                mixed_ticks = True
    if malformed_entity:
        issues.append('malformed_entity_record')
    if duplicate_entities:
        issues.append('duplicate_entity_record')
    if mixed_ticks:
        issues.append('mixed_tick_entity_state')
    if (
        not isinstance(manifest.expected_roster, frozenset)
        or seen_entities != expected_roster
        or manifest.expected_roster != expected_roster
    ):
        issues.append('incomplete_entity_roster')

    seen_objects: set[str] = set()
    duplicate_objects = False
    bad_object_digest = False
    malformed_object = False
    if not isinstance(manifest.object_digests, tuple):
        malformed_object = True
    else:
        for entry in manifest.object_digests:
            if not isinstance(entry, tuple) or len(entry) != 2:
                malformed_object = True
                continue
            obj_id, obj_digest = entry
            if not isinstance(obj_id, str) or not obj_id.strip():
                malformed_object = True
                continue
            if obj_id in seen_objects:
                duplicate_objects = True
            seen_objects.add(obj_id)
            if not _is_valid_sha256_hex(obj_digest):
                bad_object_digest = True
    if malformed_object:
        issues.append('malformed_object_record')
    if duplicate_objects:
        issues.append('duplicate_object_record')
    if bad_object_digest:
        issues.append('invalid_object_digest')
    if (
        not isinstance(manifest.expected_objects, frozenset)
        or seen_objects != expected_objects
        or manifest.expected_objects != expected_objects
    ):
        issues.append('incomplete_object_manifest')

    return issues


def _find_swapped_models(
    candidate: WorldSnapshotManifest | None,
    target_model_identities: tuple[tuple[str, str], ...],
) -> list[str]:
    if candidate is None or not target_model_identities or not isinstance(candidate.entities, tuple):
        return []
    target_map = dict(target_model_identities)
    swapped: list[str] = []
    valid_entities = [r for r in candidate.entities if isinstance(r, EntitySnapshotRecord)]
    for rec in sorted(valid_entities, key=lambda r: r.entity_id):
        proposed = target_map.get(rec.entity_id)
        if proposed is not None and proposed != rec.model_identity:
            swapped.append(rec.entity_id)
    return swapped


def classify_continuity(
    *,
    mode: str,
    original_process_continuous: bool,
    candidate: WorldSnapshotManifest | None,
    target_model_identities: tuple[tuple[str, str], ...] = (),
    engineering_admissible: bool = False,
    storage_write_fenced: bool = False,
    compute_termination_attested: bool = False,
) -> ContinuityAssessment:
    """Classify E3 subjective-continuity status without ever inferring it from engineering checks.

    Fail-closed defaults: `engineering_admissible`, `storage_write_fenced`, and
    `compute_termination_attested` all default to `False`.
    In ALL cases, `e3_subject_continuity` is `'continuity_unproven'`.
    """
    if mode not in VALID_RECOVERY_MODES:
        raise ValueError(f'mode must be one of {sorted(VALID_RECOVERY_MODES)}')
    if not isinstance(original_process_continuous, bool):
        raise TypeError('original_process_continuous must be a bool')
    if not isinstance(engineering_admissible, bool):
        raise TypeError('engineering_admissible must be a bool')
    if not isinstance(storage_write_fenced, bool):
        raise TypeError('storage_write_fenced must be a bool')
    if not isinstance(compute_termination_attested, bool):
        raise TypeError('compute_termination_attested must be a bool')
    if candidate is not None and not isinstance(candidate, WorldSnapshotManifest):
        raise TypeError('candidate must be WorldSnapshotManifest or None')

    if not isinstance(target_model_identities, tuple):
        raise TypeError('target_model_identities must be a tuple of (entity_id, model_identity) pairs')
    validated_targets: list[tuple[str, str]] = []
    for entry in target_model_identities:
        if not isinstance(entry, tuple) or len(entry) != 2:
            raise ValueError('target_model_identities entries must be (entity_id, model_identity) pairs')
        eid, model_id = entry
        _require_non_empty_str(eid, 'target_model_identities entity_id')
        _require_non_empty_str(model_id, 'target_model_identities model_identity')
        validated_targets.append((eid, model_id))

    swapped_entities = _find_swapped_models(candidate, tuple(validated_targets))

    factors: list[str] = []
    if not engineering_admissible:
        factors.append('audit_rejected_preconditions_unmet')
    if not storage_write_fenced:
        factors.append('storage_write_fence_unverified')
    if not compute_termination_attested and not original_process_continuous:
        factors.append('compute_termination_unattested')
    if mode == 'disaster_recovery':
        factors.append('disaster_loss_gap')
    if not original_process_continuous or swapped_entities:
        factors.append('original_process_continuity_absent')
    if original_process_continuous and swapped_entities:
        factors.append('contradictory_continuous_process_with_model_swap')
    for eid in swapped_entities:
        factors.append(f'substrate_or_model_changed:{eid}')
    factors.append('storage_integrity_cannot_prove_subjective_identity')

    if not engineering_admissible:
        tier = 'rejected_engineering_preconditions'
    elif swapped_entities:
        tier = 'substrate_swapped'
    elif mode == 'disaster_recovery':
        tier = 'disaster_rollback_with_loss'
    elif not original_process_continuous:
        tier = 'archive_reload_successor_indistinguishable'
    else:
        tier = 'same_process_in_memory_pause'

    return ContinuityAssessment(
        storage_write_fenced=storage_write_fenced,
        compute_termination_attested=compute_termination_attested,
        e3_subject_continuity=E3_STATUS_UNPROVEN,
        engineering_continuity_tier=tier,
        epistemic_factors=tuple(dict.fromkeys(factors)),
        non_substitutable_boundaries=NON_SUBSTITUTABLE_BOUNDARIES,
    )


class DisasterGate:
    """Pure read-only D06 admissibility gate over offline synthetic recovery proposals.

    Has NO mutation, rollback, restore, or world-execution methods.
    """

    @staticmethod
    def evaluate_recovery(proposal: RecoveryProposal) -> DisasterAuditDecision:
        violations: list[str] = []

        valid_mode = proposal.mode in VALID_RECOVERY_MODES
        if not valid_mode:
            violations.append('invalid_recovery_mode')
        if not isinstance(proposal.original_process_continuous, bool):
            violations.append('invalid_original_process_continuous')

        timeline_ok = _is_valid_timeline(proposal.population_timeline)
        if not timeline_ok:
            violations.append('missing_or_invalid_population_timeline')

        if proposal.scope != 'whole_world':
            violations.append('partial_rollback_forbidden')

        by_id: dict[str, WorldSnapshotManifest] = {}
        duplicate_ids = False
        well_typed_snapshots: list[WorldSnapshotManifest] = []
        numeric_ticks: list[int] = []
        numeric_epochs: list[int] = []

        if not isinstance(proposal.available_snapshots, tuple):
            violations.append('malformed_snapshot_manifest')
            raw_snapshots: tuple[Any, ...] = ()
        else:
            raw_snapshots = proposal.available_snapshots

        for snap in raw_snapshots:
            if not isinstance(snap, WorldSnapshotManifest):
                violations.append('malformed_snapshot_manifest')
                continue
            well_typed_snapshots.append(snap)
            if not isinstance(snap.snapshot_id, str) or not snap.snapshot_id.strip():
                violations.append('malformed_snapshot_metadata')
            else:
                if snap.snapshot_id in by_id:
                    duplicate_ids = True
                by_id[snap.snapshot_id] = snap
            if _is_non_negative_int(snap.tick):
                numeric_ticks.append(snap.tick)
            else:
                violations.append('malformed_snapshot_metadata')
            if _is_non_negative_int(snap.epoch):
                numeric_epochs.append(snap.epoch)
            else:
                violations.append('malformed_snapshot_metadata')

        if duplicate_ids:
            violations.append('duplicate_snapshot_id')

        if isinstance(proposal.candidate_snapshot_id, str) and proposal.candidate_snapshot_id.strip():
            candidate = by_id.get(proposal.candidate_snapshot_id)
            candidate_id_str = proposal.candidate_snapshot_id
        else:
            candidate = None
            candidate_id_str = ''
        if candidate is None:
            violations.append('candidate_snapshot_not_found')

        # Evaluate EVERY snapshot strictly against the PopulationEpoch active at `snap.tick`.
        # Any snapshot tick outside `timeline`'s explicit coverage window triggers fail-closed
        # `'roster_coverage_unknown_at_tick'` so an outdated roster can NEVER disqualify a newer
        # snapshot and approve an older one.
        valid_snapshots: list[WorldSnapshotManifest] = []
        valid_digests_by_tick: dict[int, set[str]] = {}
        valid_seed_digests: set[str] = set()
        uncovered_ticks_set: set[int] = set()
        snap_issues_by_id: dict[str, list[str]] = {}

        if timeline_ok:
            timeline = proposal.population_timeline
            for snap in well_typed_snapshots:
                if not _is_non_negative_int(snap.tick):
                    continue
                expected_pop = timeline.expected_at(snap.tick)
                if expected_pop is None:
                    uncovered_ticks_set.add(snap.tick)
                    violations.append('roster_coverage_unknown_at_tick')
                    continue
                snap_issues = _check_snapshot_integrity(
                    snap,
                    expected_pop.entities,
                    expected_pop.objects,
                )
                if isinstance(snap.snapshot_id, str):
                    snap_issues_by_id[snap.snapshot_id] = snap_issues
                if not snap_issues:
                    valid_snapshots.append(snap)
                    valid_digests_by_tick.setdefault(snap.tick, set()).add(snap.manifest_digest)
                    valid_seed_digests.add(snap.world_seed_digest)

        history_diverged = any(len(digests) > 1 for digests in valid_digests_by_tick.values())
        if history_diverged:
            violations.append('divergent_history_at_same_tick')
        if len(valid_seed_digests) > 1:
            violations.append('inconsistent_world_seed_across_snapshots')

        epoch_regressed = False
        ordered_valid = sorted(valid_snapshots, key=lambda s: (s.tick, s.epoch))
        max_epoch_before_tick: int | None = None
        current_tick_val: int | None = None
        current_tick_max_epoch: int | None = None
        for snap in ordered_valid:
            if current_tick_val is None or snap.tick > current_tick_val:
                if current_tick_max_epoch is not None:
                    max_epoch_before_tick = (
                        current_tick_max_epoch
                        if max_epoch_before_tick is None
                        else max(max_epoch_before_tick, current_tick_max_epoch)
                    )
                current_tick_val = snap.tick
                current_tick_max_epoch = snap.epoch
            else:
                assert current_tick_max_epoch is not None
                current_tick_max_epoch = max(current_tick_max_epoch, snap.epoch)
            if max_epoch_before_tick is not None and snap.epoch < max_epoch_before_tick:
                epoch_regressed = True
                violations.append('non_monotonic_epoch_across_snapshots')
                break

        # When any snapshot tick lacks PopulationTimeline coverage, latest_valid_tick is
        # intentionally unknown (None) so no caller can mistake an older covered tick for latest.
        latest_valid_tick = (
            None
            if uncovered_ticks_set
            else max((s.tick for s in valid_snapshots), default=None)
        )
        max_known_tick = max(numeric_ticks, default=None)
        max_known_epoch = max(numeric_epochs, default=None)

        candidate_tick: int | None = None
        candidate_expected: PopulationEpoch | None = None
        if candidate is not None and _is_non_negative_int(candidate.tick):
            candidate_tick = candidate.tick
            if timeline_ok:
                candidate_expected = proposal.population_timeline.expected_at(candidate.tick)

        # Independent Claim 1: storage_write_fenced (NEVER assumed from snapshots alone).
        storage_write_fenced = False
        sfa_head_tick: int | None = None
        sfa = proposal.storage_fence_attestation
        if sfa is None:
            violations.append('missing_storage_fence_attestation')
        elif not isinstance(sfa, StorageFenceAttestation):
            violations.append('invalid_storage_fence_attestation_type')
        elif (
            not _is_positive_int(sfa.fenced_through_epoch)
            or not isinstance(sfa.store_id, str)
            or not sfa.store_id.strip()
            or not _is_non_negative_int(sfa.head_tick)
            or not _is_valid_sha256_hex(sfa.head_digest)
            or not _is_valid_sha256_hex(sfa.evidence_digest)
        ):
            violations.append('invalid_storage_fence_attestation_type')
        else:
            sfa_head_tick = sfa.head_tick
            if max_known_epoch is not None and sfa.fenced_through_epoch < max_known_epoch:
                violations.append('storage_fence_attestation_stale_for_latest_epoch')
            elif candidate_tick is not None and sfa.head_tick < candidate_tick:
                violations.append('storage_fence_attestation_stale_for_candidate_tick')
            elif not history_diverged and not epoch_regressed:
                storage_write_fenced = True

        # Independent Claim 2: compute_termination_attested (evaluated independently per mode).
        compute_termination_attested = False

        # Validate selected_entities & target_model_identities against candidate's own tick roster.
        if proposal.selected_entities is not None:
            if candidate_expected is None or proposal.selected_entities != candidate_expected.entities:
                violations.append('partial_rollback_forbidden')

        seen_target_models: set[str] = set()
        clean_target_models: list[tuple[str, str]] = []
        if not isinstance(proposal.target_model_identities, tuple):
            violations.append('invalid_target_model_entry')
            raw_target_models: tuple[Any, ...] = ()
        else:
            raw_target_models = proposal.target_model_identities
        for entry in raw_target_models:
            if not isinstance(entry, tuple) or len(entry) != 2:
                violations.append('invalid_target_model_entry')
                continue
            eid, model_id = entry
            if not isinstance(eid, str) or not eid.strip():
                violations.append('invalid_target_model_entry')
                continue
            if not isinstance(model_id, str) or not model_id.strip():
                violations.append('blank_target_model_identity')
            if eid in seen_target_models:
                violations.append('duplicate_target_model_entry')
            if candidate_expected is not None and eid not in candidate_expected.entities:
                violations.append('unknown_entity_in_target_models')
            seen_target_models.add(eid)
            if isinstance(model_id, str) and model_id.strip():
                clean_target_models.append((eid, model_id))

        if candidate is not None:
            if isinstance(candidate.snapshot_id, str) and candidate.snapshot_id in snap_issues_by_id:
                violations.extend(snap_issues_by_id[candidate.snapshot_id])
            elif candidate_expected is not None:
                violations.extend(
                    _check_snapshot_integrity(
                        candidate,
                        candidate_expected.entities,
                        candidate_expected.objects,
                    )
                )

            cand_tick_ok = _is_non_negative_int(candidate.tick)
            cand_epoch_ok = _is_non_negative_int(candidate.epoch)

            if (
                valid_seed_digests
                and _is_valid_sha256_hex(candidate.world_seed_digest)
                and candidate.world_seed_digest not in valid_seed_digests
            ):
                violations.append('inconsistent_world_seed_across_snapshots')

            # Reject claiming original_process_continuous=True while swapping any entity model.
            swapped_models = _find_swapped_models(candidate, tuple(clean_target_models))
            if proposal.original_process_continuous is True and swapped_models:
                violations.append('contradictory_continuous_process_with_model_swap')

            # Anti-cherry-picking rule: cannot choose an earlier snapshot when a newer valid
            # complete whole-world snapshot exists at its own authoritative tick roster.
            if cand_tick_ok and latest_valid_tick is not None and candidate.tick < latest_valid_tick:
                violations.append('cherry_picking_earlier_snapshot')

            att = proposal.irreversibility_attestation

            if proposal.mode == 'normal_pause_resume':
                # D06: "存档未能完成时，不得退回旧档冒充无损接续。"
                if att is not None:
                    violations.append('irreversibility_attestation_forbidden_in_normal_pause')
                    if isinstance(att, IrreversibilityAttestation) and cand_tick_ok and _is_non_negative_int(att.lost_from_tick) and att.lost_from_tick > candidate.tick:
                        violations.append('lossy_disguised_as_normal_pause')
                if cand_tick_ok and max_known_tick is not None and max_known_tick > candidate.tick:
                    violations.append('lossy_disguised_as_normal_pause')
                if cand_tick_ok and sfa_head_tick is not None and sfa_head_tick > candidate.tick:
                    violations.append('storage_head_ahead_of_candidate')
                    violations.append('lossy_disguised_as_normal_pause')
                if cand_epoch_ok and max_known_epoch is not None and max_known_epoch > candidate.epoch:
                    violations.append('higher_epoch_artifact_present')
                    violations.append('lossy_disguised_as_normal_pause')
                if cand_tick_ok and cand_epoch_ok:
                    for s in well_typed_snapshots:
                        if s.snapshot_id == candidate.snapshot_id:
                            continue
                        if (
                            _is_non_negative_int(s.tick)
                            and _is_non_negative_int(s.epoch)
                            and s.tick == candidate.tick
                            and s.epoch == candidate.epoch
                        ):
                            violations.append('unreconciled_same_tick_artifact')
                            break

                # Compute-termination boundary in normal_pause_resume:
                # - In-memory pause of the continuous same process: process did NOT terminate, so
                #   compute_termination_attested stays False; passing a TerminationAttestation is contradictory.
                # - Cold archive reload (original_process_continuous=False): MUST provide a valid
                #   TerminationAttestation covering >= max_known_epoch so old compute cannot resume.
                pred_term = proposal.predecessor_termination
                if proposal.original_process_continuous is True:
                    if pred_term is not None:
                        violations.append('contradictory_termination_attestation_in_continuous_pause')
                elif proposal.original_process_continuous is False:
                    if pred_term is None:
                        violations.append('missing_old_instance_termination_attestation')
                    elif not _is_valid_termination_attestation(pred_term):
                        violations.append('invalid_termination_attestation_type')
                    elif max_known_epoch is not None and pred_term.previous_epoch < max_known_epoch:
                        violations.append('termination_attestation_stale_for_latest_epoch')
                    else:
                        compute_termination_attested = True

            elif proposal.mode == 'disaster_recovery':
                if proposal.original_process_continuous is True:
                    violations.append('disaster_recovery_cannot_claim_continuous_original_process')
                if att is None:
                    violations.append('missing_irreversibility_attestation')
                elif not isinstance(att, IrreversibilityAttestation):
                    violations.append('invalid_irreversibility_attestation_type')
                else:
                    if not _is_non_negative_int(att.lost_from_tick):
                        violations.append('invalid_irreversibility_attestation_type')
                    else:
                        if cand_tick_ok and att.lost_from_tick <= candidate.tick:
                            violations.append('irreversibility_attestation_does_not_cover_newer_progress')
                        if max_known_tick is not None and att.lost_from_tick < max_known_tick:
                            violations.append('irreversibility_attestation_does_not_cover_max_known_tick')
                        if sfa_head_tick is not None and att.lost_from_tick < sfa_head_tick:
                            violations.append('irreversibility_attestation_does_not_cover_storage_head')

                    # Every other snapshot at (tick, epoch) >= (candidate.tick, candidate.epoch)
                    # OR any higher-epoch artifact MUST be audited in att.newer_artifacts_checked.
                    if not isinstance(att.newer_artifacts_checked, tuple):
                        violations.append('invalid_irreversibility_attestation_type')
                    elif cand_tick_ok and cand_epoch_ok:
                        newer_snapshot_ids = {
                            s.snapshot_id
                            for s in well_typed_snapshots
                            if s.snapshot_id != candidate.snapshot_id
                            and isinstance(s.snapshot_id, str)
                            and _is_non_negative_int(s.tick)
                            and _is_non_negative_int(s.epoch)
                            and (
                                (s.tick, s.epoch) >= (candidate.tick, candidate.epoch)
                                or s.epoch > candidate.epoch
                            )
                        }
                        if not newer_snapshot_ids.issubset(set(att.newer_artifacts_checked)):
                            violations.append('newer_snapshots_not_audited_in_attestation')

                    term = att.old_instance_terminated
                    termination_conflict = (
                        proposal.predecessor_termination is not None
                        and proposal.predecessor_termination != term
                    )
                    if termination_conflict:
                        violations.append('conflicting_termination_attestations')
                    if term is None:
                        violations.append('missing_old_instance_termination_attestation')
                    elif not _is_valid_termination_attestation(term):
                        violations.append('invalid_termination_attestation_type')
                    elif max_known_epoch is not None and term.previous_epoch < max_known_epoch:
                        violations.append('termination_attestation_stale_for_latest_epoch')
                    elif not termination_conflict:
                        compute_termination_attested = True

        # Deduplicate while preserving deterministic order.
        unique_violations = tuple(dict.fromkeys(violations))
        admissible = len(unique_violations) == 0

        if valid_mode and isinstance(proposal.original_process_continuous, bool):
            assessment = classify_continuity(
                mode=proposal.mode,
                original_process_continuous=proposal.original_process_continuous,
                candidate=candidate,
                target_model_identities=tuple(clean_target_models),
                engineering_admissible=admissible,
                storage_write_fenced=storage_write_fenced,
                compute_termination_attested=compute_termination_attested,
            )
        else:
            assessment = ContinuityAssessment(
                storage_write_fenced=storage_write_fenced,
                compute_termination_attested=compute_termination_attested,
                e3_subject_continuity=E3_STATUS_UNPROVEN,
                engineering_continuity_tier='rejected_engineering_preconditions',
                epistemic_factors=(
                    'audit_rejected_preconditions_unmet',
                    'original_process_continuity_absent',
                    'storage_integrity_cannot_prove_subjective_identity',
                ),
                non_substitutable_boundaries=NON_SUBSTITUTABLE_BOUNDARIES,
            )

        return DisasterAuditDecision(
            verdict='admissible_for_audit' if admissible else 'rejected',
            storage_write_fenced=assessment.storage_write_fenced,
            compute_termination_attested=assessment.compute_termination_attested,
            e3_subject_continuity=assessment.e3_subject_continuity,
            engineering_continuity_tier=assessment.engineering_continuity_tier,
            violations=unique_violations,
            epistemic_factors=assessment.epistemic_factors,
            non_substitutable_boundaries=assessment.non_substitutable_boundaries,
            candidate_snapshot_id=candidate_id_str,
            candidate_tick=candidate_tick,
            latest_valid_tick=latest_valid_tick,
            uncovered_ticks=tuple(sorted(uncovered_ticks_set)),
        )
