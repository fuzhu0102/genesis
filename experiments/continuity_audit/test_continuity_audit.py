"""Independent offline synthetic tests for PRNG isolation, fencing tokens, per-tick D06 gate, and E3 boundary.

Strict D08 independent-input rule:
- `TestPRNGIsolation`, `TestFencedStore`, and `TestDisasterGateAndE3` each construct their own
  hand-written anonymous synthetic inputs and NEVER pass one component's runtime output into another.
- Verified statically by `TestStaticBoundaryCompliance.test_d08_independent_inputs_no_cross_component_chaining`.

Run standalone from repository root:
    py -3.12 -ISB -X utf8 experiments/continuity_audit/test_continuity_audit.py -v
    py -3.14 -ISB -X utf8 experiments/continuity_audit/test_continuity_audit.py -v
"""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import random
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from fencing import (  # noqa: E402
    ContinuityAssessment,
    DisasterAuditDecision,
    DisasterGate,
    E3_STATUS_UNPROVEN,
    EntitySnapshotRecord,
    FencedStore,
    FencingError,
    IrreversibilityAttestation,
    LeaseToken,
    NON_SUBSTITUTABLE_BOUNDARIES,
    PopulationEpoch,
    PopulationTimeline,
    RecoveryProposal,
    StorageFenceAttestation,
    TerminationAttestation,
    WorldSnapshotManifest,
    build_snapshot_manifest,
    check_pre_step_fence,
    classify_continuity,
    verify_manifest_digest,
)
from prng_isolation import (  # noqa: E402
    PRNGCursor,
    PRNGCursorLedger,
    PRNGScope,
    ScopedPRNG,
    demonstrate_global_prng_coupling,
    demonstrate_scoped_prng_non_interference,
)


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode('utf-8')).hexdigest()


def _make_valid_snapshot(
    *,
    snapshot_id: str,
    epoch: int,
    tick: int,
    roster: frozenset[str],
    objects: frozenset[str],
    complete: bool = True,
    entity_tick_overrides: dict[str, int] | None = None,
    entity_model_overrides: dict[str, str] | None = None,
    omit_entities: set[str] | None = None,
    omit_objects: set[str] | None = None,
    manifest_expected_roster: frozenset[str] | None = None,
    manifest_expected_objects: frozenset[str] | None = None,
    world_seed_label: str = 'world-seed-synth',
    salt: str = 'v1',
) -> WorldSnapshotManifest:
    """Build an independent static synthetic snapshot manifest (no PRNG or FencedStore calls)."""
    tick_overrides = entity_tick_overrides or {}
    model_overrides = entity_model_overrides or {}
    omit_e = omit_entities or set()
    omit_o = omit_objects or set()

    entities = tuple(
        EntitySnapshotRecord(
            entity_id=eid,
            tick=tick_overrides.get(eid, tick),
            status='inactive' if 'silent' in eid else 'active',
            state_digest=_digest(f'state:{eid}:{tick}:{salt}'),
            prng_cursor_digest=_digest(f'static-prng-cursor:{eid}:{tick}:{salt}'),
            model_identity=model_overrides.get(eid, 'model-synth-v1'),
        )
        for eid in sorted(roster - omit_e)
    )
    obj_digests = tuple(
        (oid, _digest(f'obj:{oid}:{tick}:{salt}'))
        for oid in sorted(objects - omit_o)
    )
    return build_snapshot_manifest(
        snapshot_id=snapshot_id,
        epoch=epoch,
        tick=tick,
        world_seed_digest=_digest(world_seed_label),
        expected_roster=manifest_expected_roster if manifest_expected_roster is not None else roster,
        expected_objects=manifest_expected_objects if manifest_expected_objects is not None else objects,
        entities=entities,
        object_digests=obj_digests,
        in_flight_messages_digest=_digest(f'inflight:{tick}:{salt}'),
        prng_ledger_digest=_digest(f'static-prng-ledger:{tick}:{salt}'),
        complete=complete,
    )


class TestPRNGIsolation(unittest.TestCase):
    """Independent PRNG isolation tests using only hand-written seeds and scopes."""

    def test_global_prng_coupling_counterexample_vs_scoped_prng(self) -> None:
        coupled = demonstrate_global_prng_coupling(seed=20270102, extra_draws_for_a=1, c_draw_count=4)
        self.assertTrue(coupled.corrupted_by_extra_draw)
        self.assertTrue(coupled.corrupted_by_eval_order)
        self.assertNotEqual(coupled.baseline_c_draws, coupled.perturbed_c_draws)
        self.assertNotEqual(coupled.baseline_c_draws, coupled.order_swapped_c_draws)

        isolated = demonstrate_scoped_prng_non_interference(
            world_seed='synth-bridge-world',
            extra_draws_for_a=100,
            c_draw_count=4,
            tick=42,
        )
        self.assertFalse(isolated.corrupted_by_extra_draw)
        self.assertFalse(isolated.corrupted_by_eval_order)
        self.assertEqual(isolated.baseline_c_draws, isolated.perturbed_c_draws)
        self.assertEqual(isolated.baseline_c_draws, isolated.order_swapped_c_draws)

    def test_zero_cross_entity_interference_across_draw_counts_and_channels(self) -> None:
        scope_a = PRNGScope('entity', 'entity_a', 'perception')
        scope_a_alt = PRNGScope('entity', 'entity_a', 'recall')
        scope_c = PRNGScope('entity', 'entity_c_boatman', 'perception')

        reference = ScopedPRNG('world-seed-alpha')
        ref_stream_c = reference.stream(scope_c, tick=7)
        expected_u64 = [ref_stream_c.next_uint64() for _ in range(5)]
        expected_flt = [ref_stream_c.next_float() for _ in range(5)]
        expected_int = [ref_stream_c.next_randint(-10, 10) for _ in range(5)]

        for extra_draws in (0, 1, 37, 250):
            prng = ScopedPRNG('world-seed-alpha')
            sa = prng.stream(scope_a, tick=7)
            sa_alt = prng.stream(scope_a_alt, tick=7)
            sc = prng.stream(scope_c, tick=7)
            for _ in range(extra_draws):
                sa.next_float()
                sa_alt.next_randint(0, 999)
            got_u64 = [sc.next_uint64() for _ in range(5)]
            got_flt = [sc.next_float() for _ in range(5)]
            got_int = [sc.next_randint(-10, 10) for _ in range(5)]
            self.assertEqual(got_u64, expected_u64)
            self.assertEqual(got_flt, expected_flt)
            self.assertEqual(got_int, expected_int)

    def test_evaluation_order_invariance(self) -> None:
        scopes = [
            PRNGScope('entity', 'alpha', 'motor'),
            PRNGScope('entity', 'beta', 'motor'),
            PRNGScope('entity', 'gamma', 'motor'),
            PRNGScope('region', 'river_downstream', 'weather'),
        ]
        prng1 = ScopedPRNG('order-seed')
        out1 = {s: [prng1.stream(s, tick=12).next_uint64() for _ in range(1)] for s in scopes}

        prng2 = ScopedPRNG('order-seed')
        streams2 = {s: prng2.stream(s, tick=12) for s in reversed(scopes)}
        out2 = {s: [streams2[s].next_uint64()] for s in reversed(scopes)}
        self.assertEqual(out1, out2)

    def test_pause_resume_and_lazy_tick_skip_invariance_and_small_cursor(self) -> None:
        scope_c = PRNGScope('entity', 'boatman_c', 'navigation')
        continuous = ScopedPRNG('lazy-seed')
        s_cont = continuous.stream(scope_c, tick=0)
        for t in range(1, 101):
            s_cont.advance_to_tick(t)
        cont_draws = [s_cont.next_float() for _ in range(6)]

        lazy = ScopedPRNG('lazy-seed')
        s_lazy = lazy.stream(scope_c, tick=100)
        first_half = [s_lazy.next_float() for _ in range(3)]

        saved_json = s_lazy.cursor.to_json()
        self.assertLess(len(saved_json), 200)
        mt_blob_size = len(json.dumps(random.Random(42).getstate()))
        self.assertGreater(mt_blob_size, 4000)

        resumed = ScopedPRNG('lazy-seed').restore_stream(saved_json)
        second_half = [resumed.next_float() for _ in range(3)]
        self.assertEqual(first_half + second_half, cont_draws)
        self.assertEqual(resumed.cursor.tick, 100)
        self.assertEqual(resumed.cursor.draw_index, 6)

    def test_cross_version_known_answer_vector_and_global_skip_failure(self) -> None:
        prng = ScopedPRNG('genesis-kat-v1')
        scope = PRNGScope('entity', 'boatman_c', 'navigation')
        self.assertEqual(
            prng.seed_digest,
            'c6ef7e5cfbb28c323eed3bfe590f0f9ce42d2c64155c7d4b76d7c5020b9ecfef',
        )
        self.assertEqual(prng.uint64_at(scope, 100, 0), 3703530054863930768)
        self.assertEqual(prng.unit_float_at(scope, 100, 0), 0.20076876656744158)
        self.assertEqual(prng.randint_at(scope, 100, 0, -50, 50), 45)

        g_ticked = random.Random(999)
        for _ in range(10):
            _ = g_ticked.random()
        c_at_10_ticked = g_ticked.random()
        g_skipped = random.Random(999)
        c_at_10_skipped = g_skipped.random()
        self.assertNotEqual(c_at_10_ticked, c_at_10_skipped)

    def test_domain_separation_and_input_validation(self) -> None:
        prng = ScopedPRNG('sep-seed')
        a = prng.uint64_at(PRNGScope('entity', 'a|b', 'c'), tick=1, draw_index=0)
        b = prng.uint64_at(PRNGScope('entity', 'a', 'b|c'), tick=1, draw_index=0)
        c = prng.uint64_at(PRNGScope('entity', 'ab', 'c'), tick=1, draw_index=0)
        d = prng.uint64_at(PRNGScope('region', 'ab', 'c'), tick=1, draw_index=0)
        e = ScopedPRNG('sep-seed-2').uint64_at(PRNGScope('entity', 'ab', 'c'), tick=1, draw_index=0)
        self.assertEqual(len({a, b, c, d, e}), 5)

        scope = PRNGScope('entity', 'probe', 'choice')
        for idx in range(50):
            val = prng.randint_at(scope, tick=5, draw_index=idx, low=3, high=9)
            self.assertGreaterEqual(val, 3)
            self.assertLessEqual(val, 9)
        self.assertEqual(prng.randint_at(scope, tick=5, draw_index=0, low=7, high=7), 7)
        u1 = prng.uint64_at(scope, tick=5, draw_index=1)
        s = prng.stream(scope, tick=5)
        _ = s.next_randint(0, 2**60 + 17)
        self.assertEqual(s.next_uint64(), u1)

        c1 = PRNGCursor('entity', 'alpha', 'thought', tick=3, draw_index=2)
        c2 = PRNGCursor('entity', 'beta', 'thought', tick=3, draw_index=0)
        self.assertEqual(
            PRNGCursorLedger((c1, c2)).digest(),
            PRNGCursorLedger((c2, c1)).digest(),
        )
        with self.assertRaises(ValueError):
            PRNGCursorLedger((c1, c1))

        with self.assertRaises(ValueError):
            ScopedPRNG('')
        with self.assertRaises(ValueError):
            PRNGScope('invalid_kind', 'x', 'c')
        with self.assertRaises(ValueError):
            prng.uint64_at(scope, tick=True, draw_index=0)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            prng.uint64_at(scope, tick=0, draw_index=False)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            prng.uint64_at(scope, tick=-1, draw_index=0)
        with self.assertRaises(ValueError):
            prng.randint_at(scope, tick=0, draw_index=0, low=5, high=4)
        stream = prng.stream(scope, tick=5)
        with self.assertRaises(ValueError):
            stream.advance_to_tick(4)

    def test_stream_validation_atomicity_degenerate_guards_and_uint64_max(self) -> None:
        prng = ScopedPRNG('p1-6-seed')
        scope = PRNGScope('entity', 'alpha', 'choice')

        with self.assertRaises(TypeError):
            prng.bytes_at('not-a-scope', 0, 0, 0)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            prng.bytes_at(scope, -1, 0, 0)
        with self.assertRaises(ValueError):
            prng.bytes_at(scope, 0, True, 0)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            prng.randint_at('not-a-scope', 0, 0, 5, 5)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            prng.randint_at(scope, -1, 0, 5, 5)
        with self.assertRaises(ValueError):
            prng.randint_at(scope, 0, -2, 5, 5)

        stream = prng.stream(scope, tick=2, draw_index=0)
        with self.assertRaises(ValueError):
            stream.next_randint(10, 5)
        self.assertEqual(stream.cursor.draw_index, 0)
        with self.assertRaises(ValueError):
            stream.next_bytes(-4)
        self.assertEqual(stream.cursor.draw_index, 0)
        with self.assertRaises(ValueError):
            stream.next_bytes(True)  # type: ignore[arg-type]
        self.assertEqual(stream.cursor.draw_index, 0)
        self.assertEqual(stream.next_uint64(), prng.uint64_at(scope, 2, 0))
        self.assertEqual(stream.cursor.draw_index, 1)

        max_u64 = (1 << 64) - 1
        edge = prng.stream(scope, tick=9, draw_index=max_u64)
        self.assertFalse(edge.exhausted)
        val = edge.next_uint64()
        self.assertEqual(val, prng.uint64_at(scope, 9, max_u64))
        self.assertTrue(edge.exhausted)
        edge.advance_to_tick(9)
        self.assertTrue(edge.exhausted)
        with self.assertRaises(OverflowError):
            edge.next_uint64()
        edge.advance_to_tick(10)
        self.assertFalse(edge.exhausted)
        self.assertEqual(edge.cursor.draw_index, 0)
        self.assertEqual(edge.next_uint64(), prng.uint64_at(scope, 10, 0))


class TestFencedStore(unittest.TestCase):
    """Independent FencedStore tests using static synthetic digests (never coupled to ScopedPRNG/DisasterGate)."""

    def test_zombie_stale_epoch_rejected_and_three_way_boundary_explicitly_separated(self) -> None:
        with FencedStore(':memory:') as store:
            head_tick, head_digest, epoch0 = store.head()
            self.assertEqual((head_tick, epoch0), (0, 0))
            # Before any handoff: storage intact, compute_termination_attested=False (zero fail-open!).
            init_summary = store.audit_summary()
            self.assertTrue(init_summary.storage_write_fenced)
            self.assertFalse(init_summary.compute_termination_attested)
            self.assertEqual(init_summary.e3_subject_continuity, E3_STATUS_UNPROVEN)
            self.assertEqual(init_summary.non_substitutable_boundaries, NON_SUBSTITUTABLE_BOUNDARIES)

            grant1 = store.acquire_lease('host-alpha')
            self.assertEqual(grant1.token.epoch, 1)
            self.assertEqual(grant1.compute_fence_status, 'initial_epoch')

            res1 = store.commit_tick(
                token=grant1.token,
                tick=1,
                parent_digest=head_digest,
                state_payload={'bridge_planks': 1},
                prng_cursors_digest=_digest('static-store-prng-t1'),
            )
            self.assertTrue(res1.accepted)
            assert res1.frame_digest is not None

            # Simulate GC pause on host-alpha; host-beta takes over epoch 2 WITHOUT TerminationAttestation.
            grant2 = store.acquire_lease('host-beta')
            self.assertEqual(grant2.token.epoch, 2)
            self.assertEqual(grant2.compute_fence_status, 'zombie_compute_risk_unattested')

            res2 = store.commit_tick(
                token=grant2.token,
                tick=2,
                parent_digest=res1.frame_digest,
                state_payload={'bridge_planks': 2, 'author': 'host-beta'},
                prng_cursors_digest=_digest('static-store-prng-t2'),
            )
            self.assertTrue(res2.accepted)
            assert res2.frame_digest is not None

            # Zombie host-alpha wakes up and tries to commit tick 2 and tick 3 with stale epoch 1.
            zombie_same = store.commit_tick(
                token=grant1.token,
                tick=2,
                parent_digest=res1.frame_digest,
                state_payload={'bridge_planks': 99, 'author': 'zombie-alpha'},
                prng_cursors_digest=_digest('static-store-zombie-t2'),
            )
            self.assertFalse(zombie_same.accepted)
            self.assertEqual(zombie_same.reason, 'stale_fencing_token')
            self.assertEqual(zombie_same.active_epoch, 2)

            zombie_next = store.commit_tick(
                token=grant1.token,
                tick=3,
                parent_digest=res2.frame_digest,
                state_payload={'bridge_planks': 100, 'author': 'zombie-alpha'},
                prng_cursors_digest=_digest('static-store-zombie-t3'),
            )
            self.assertFalse(zombie_next.accepted)
            self.assertEqual(zombie_next.reason, 'stale_fencing_token')

            # Three-way separation: write fence held (True), compute stop NOT attested (False), E3 unproven!
            summary = store.audit_summary()
            self.assertTrue(summary.storage_write_fenced)
            self.assertFalse(summary.compute_termination_attested)
            self.assertEqual(summary.e3_subject_continuity, E3_STATUS_UNPROVEN)
            self.assertEqual(summary.non_substitutable_boundaries, NON_SUBSTITUTABLE_BOUNDARIES)
            self.assertEqual(summary.ledger_integrity_violations, ())
            self.assertEqual(summary.rejected_stale_writes, 2)
            self.assertTrue(summary.unattested_zombie_compute_window)
            self.assertEqual(summary.unattested_handoff_epochs, (2,))
            self.assertEqual(summary.attested_handoff_epochs, ())

            rejections = store.read_rejections()
            self.assertEqual(
                [(r['attempted_epoch'], r['attempted_tick'], r['active_epoch'], r['reason']) for r in rejections],
                [(1, 2, 2, 'stale_fencing_token'), (1, 3, 2, 'stale_fencing_token')],
            )

            # Storage-engine triggers block downward epoch/head_tick regression and ledger mutation.
            with self.assertRaises(sqlite3.IntegrityError):
                store._db.execute('UPDATE lease_meta SET current_epoch = 1 WHERE id = 1')
            with self.assertRaises(sqlite3.IntegrityError):
                store._db.execute('UPDATE lease_meta SET head_tick = 1 WHERE id = 1')
            with self.assertRaises(sqlite3.IntegrityError):
                store._db.execute("UPDATE history SET payload_json = '{}' WHERE tick = 1")
            with self.assertRaises(sqlite3.IntegrityError):
                store._db.execute('DELETE FROM history WHERE tick = 2')
            with self.assertRaises(sqlite3.IntegrityError):
                store._db.execute("UPDATE epoch_handoffs SET holder_id = 'evil' WHERE epoch = 1")
            with self.assertRaises(sqlite3.IntegrityError):
                store._db.execute('DELETE FROM epoch_handoffs WHERE epoch = 1')

    def test_duplicate_skipped_tick_parent_mismatch_and_spoofed_lease_metadata_rejected(self) -> None:
        with FencedStore(':memory:') as store:
            _, d0, _ = store.head()
            token = store.acquire_lease('host-a', lease_ttl_ms=8_000).token
            ok1 = store.commit_tick(token, 1, d0, {'step': 1}, _digest('static-p1'))
            self.assertTrue(ok1.accepted)
            assert ok1.frame_digest is not None

            dup = store.commit_tick(token, 1, d0, {'step': 1}, _digest('static-p1'))
            self.assertFalse(dup.accepted)
            self.assertEqual(dup.reason, 'duplicate_or_regressing_tick')

            skip = store.commit_tick(token, 3, ok1.frame_digest, {'step': 3}, _digest('static-p3'))
            self.assertFalse(skip.accepted)
            self.assertEqual(skip.reason, 'non_contiguous_tick')

            bad_parent = store.commit_tick(token, 2, _digest('wrong-parent'), {'step': 2}, _digest('static-p2'))
            self.assertFalse(bad_parent.accepted)
            self.assertEqual(bad_parent.reason, 'parent_digest_mismatch')

            forged = store.commit_tick(
                LeaseToken(epoch=99, holder_id='host-a', acquired_at_tick=0, lease_ttl_ms=8_000),
                2,
                ok1.frame_digest,
                {'step': 2},
                _digest('static-p2'),
            )
            self.assertFalse(forged.accepted)
            self.assertEqual(forged.reason, 'forged_future_fencing_token')

            wrong_holder = store.commit_tick(
                LeaseToken(epoch=1, holder_id='impostor-host', acquired_at_tick=0, lease_ttl_ms=8_000),
                2,
                ok1.frame_digest,
                {'step': 2},
                _digest('static-p2'),
            )
            self.assertFalse(wrong_holder.accepted)
            self.assertEqual(wrong_holder.reason, 'mismatched_lease_holder')

            spoofed_ttl = store.commit_tick(
                LeaseToken(epoch=1, holder_id='host-a', acquired_at_tick=0, lease_ttl_ms=99_999),
                2,
                ok1.frame_digest,
                {'step': 2},
                _digest('static-p2'),
            )
            self.assertFalse(spoofed_ttl.accepted)
            self.assertEqual(spoofed_ttl.reason, 'mismatched_lease_metadata')

            spoofed_acq = store.commit_tick(
                LeaseToken(epoch=1, holder_id='host-a', acquired_at_tick=1, lease_ttl_ms=8_000),
                2,
                ok1.frame_digest,
                {'step': 2},
                _digest('static-p2'),
            )
            self.assertFalse(spoofed_acq.accepted)
            self.assertEqual(spoofed_acq.reason, 'mismatched_lease_metadata')
            self.assertEqual(len(store.read_history()), 2)

    def test_audit_summary_detects_offline_tampered_sqlite_holder_digest_chain_and_attestation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / 'tamper_audit.sqlite3'
            with FencedStore(db_path) as store:
                _, d0, _ = store.head()
                tok1 = store.acquire_lease('host-a').token
                ok1 = store.commit_tick(tok1, 1, d0, {'step': 1}, _digest('static-p1'))
                self.assertTrue(ok1.accepted)
                assert ok1.frame_digest is not None
                att = TerminationAttestation(
                    previous_epoch=1,
                    previous_holder_id='host-a',
                    mechanism='os_process_reaped',
                    verified_at_utc='2027-01-02T12:00:00Z',
                    evidence_digest=_digest('reap-1'),
                )
                tok2 = store.acquire_lease('host-b', predecessor_attestation=att).token
                ok2 = store.commit_tick(tok2, 2, ok1.frame_digest, {'step': 2}, _digest('static-p2'))
                self.assertTrue(ok2.accepted)
                clean = store.audit_summary()
                self.assertTrue(clean.storage_write_fenced)
                self.assertTrue(clean.compute_termination_attested)
                self.assertEqual(clean.e3_subject_continuity, E3_STATUS_UNPROVEN)

            # Tamper holder_id and corrupt stored attestation_json offline.
            raw = sqlite3.connect(db_path)
            try:
                raw.execute('DROP TRIGGER prevent_history_update')
                raw.execute('DROP TRIGGER prevent_epoch_handoffs_update')
                raw.execute("UPDATE history SET holder_id = 'forged-holder' WHERE tick = 1")
                raw.execute("UPDATE epoch_handoffs SET attestation_json = '{}' WHERE epoch = 2")
                raw.commit()
            finally:
                raw.close()

            with FencedStore(db_path) as reopened:
                summary = reopened.audit_summary()
                self.assertFalse(summary.storage_write_fenced)
                self.assertFalse(summary.compute_termination_attested)
                self.assertEqual(summary.e3_subject_continuity, E3_STATUS_UNPROVEN)
                self.assertIn('frame_digest_mismatch:tick_1', summary.ledger_integrity_violations)
                self.assertIn('corrupted_termination_attestation:epoch_2', summary.ledger_integrity_violations)

            # Also verify broken parent chain + head_digest mismatch.
            raw2 = sqlite3.connect(db_path)
            try:
                raw2.execute('DROP TRIGGER prevent_history_update')
                raw2.execute(
                    'UPDATE history SET parent_digest = ? WHERE tick = 2',
                    (_digest('broken-parent'),),
                )
                raw2.execute(
                    'UPDATE lease_meta SET head_digest = ? WHERE id = 1',
                    (_digest('wrong-head'),),
                )
                raw2.commit()
            finally:
                raw2.close()

            with FencedStore(db_path) as reopened2:
                summary2 = reopened2.audit_summary()
                self.assertFalse(summary2.storage_write_fenced)
                self.assertIn('broken_parent_digest_chain:tick_2', summary2.ledger_integrity_violations)
                self.assertIn('lease_meta_head_digest_mismatch', summary2.ledger_integrity_violations)

        # P1-4: Offline-inserted phantom epoch_handoffs row when current_epoch == 0 MUST be detected.
        with tempfile.TemporaryDirectory() as tmpdir2:
            db_path0 = Path(tmpdir2) / 'phantom_handoff_e0.sqlite3'
            with FencedStore(db_path0) as store0:
                self.assertTrue(store0.audit_summary().storage_write_fenced)
                self.assertFalse(store0.audit_summary().compute_termination_attested)

            raw0 = sqlite3.connect(db_path0)
            try:
                raw0.execute(
                    'INSERT INTO epoch_handoffs(epoch, holder_id, acquired_at_tick, lease_ttl_ms, '
                    'predecessor_epoch, predecessor_holder_id, compute_fence_status, attestation_json) '
                    "VALUES(1, 'phantom-host', 0, 5000, 0, NULL, 'initial_epoch', NULL)"
                )
                raw0.commit()
            finally:
                raw0.close()

            with FencedStore(db_path0) as reopened0:
                summary0 = reopened0.audit_summary()
                self.assertFalse(summary0.storage_write_fenced)
                self.assertFalse(summary0.compute_termination_attested)
                self.assertIn('unexpected_or_missing_epoch_handoff_records', summary0.ledger_integrity_violations)

    def test_strict_termination_attestation_blocks_zombie_compute_takeover(self) -> None:
        with FencedStore(':memory:', require_termination_attestation=True) as store:
            g1 = store.acquire_lease('host-a')
            self.assertEqual(g1.token.epoch, 1)

            with self.assertRaises(FencingError):
                store.acquire_lease('host-b')

            wrong_att = TerminationAttestation(
                previous_epoch=1,
                previous_holder_id='wrong-host',
                mechanism='os_process_reaped',
                verified_at_utc='2027-01-02T12:00:00Z',
                evidence_digest=_digest('reap-receipt-wrong'),
            )
            with self.assertRaises(FencingError):
                store.acquire_lease('host-b', predecessor_attestation=wrong_att)

            good_att = TerminationAttestation(
                previous_epoch=1,
                previous_holder_id='host-a',
                mechanism='os_process_reaped',
                verified_at_utc='2027-01-02T12:01:00Z',
                evidence_digest=_digest('reap-receipt-1'),
            )
            g2 = store.acquire_lease('host-b', predecessor_attestation=good_att)
            self.assertEqual(g2.token.epoch, 2)
            self.assertEqual(g2.compute_fence_status, 'predecessor_termination_attested')
            summary = store.audit_summary()
            self.assertTrue(summary.storage_write_fenced)
            self.assertTrue(summary.compute_termination_attested)
            self.assertEqual(summary.e3_subject_continuity, E3_STATUS_UNPROVEN)
            self.assertFalse(summary.unattested_zombie_compute_window)
            self.assertEqual(summary.attested_handoff_epochs, (2,))
            self.assertEqual(summary.unattested_handoff_epochs, ())

    def test_atomic_sqlite_disk_rollback_on_fault(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / 'fenced_fixture.sqlite3'
            with FencedStore(db_path) as store:
                _, d0, _ = store.head()
                token = store.acquire_lease('host-disk').token
                ok1 = store.commit_tick(token, 1, d0, {'val': 1}, _digest('static-dp1'))
                self.assertTrue(ok1.accepted)
                assert ok1.frame_digest is not None

                with self.assertRaises(ValueError):
                    store.commit_tick(token, 2, ok1.frame_digest, {'val': float('nan')}, _digest('static-dp2'))

                store._db.execute(
                    "CREATE TRIGGER abort_tick2 BEFORE UPDATE ON lease_meta "
                    "WHEN NEW.head_tick = 2 "
                    "BEGIN SELECT RAISE(ABORT, 'injected_io_fault'); END;"
                )
                with self.assertRaises(sqlite3.IntegrityError):
                    store.commit_tick(token, 2, ok1.frame_digest, {'val': 2}, _digest('static-dp2'))

            with FencedStore(db_path) as reopened:
                head_tick, head_digest, current_epoch = reopened.head()
                self.assertEqual(head_tick, 1)
                self.assertEqual(current_epoch, 1)
                self.assertEqual(head_digest, ok1.frame_digest)
                self.assertEqual(len(reopened.read_history()), 2)
                self.assertTrue(reopened.audit_summary().storage_write_fenced)

    def test_pre_step_local_lease_check_and_toctou_warning(self) -> None:
        with self.assertRaises(TypeError):
            check_pre_step_fence(
                SimpleNamespace(lease_ttl_ms=5_000),  # type: ignore[arg-type]
                lease_issued_wall_ms=1_000,
                observed_wall_ms=2_000,
            )
        with FencedStore(':memory:') as store:
            token = store.acquire_lease('host-a', lease_ttl_ms=5_000).token
            ok = check_pre_step_fence(token, lease_issued_wall_ms=1_000, observed_wall_ms=2_000)
            self.assertTrue(ok.allowed_to_step)
            self.assertIn('TOCTOU', ok.toctou_warning)

            expired = check_pre_step_fence(token, lease_issued_wall_ms=1_000, observed_wall_ms=5_700)
            self.assertFalse(expired.allowed_to_step)
            self.assertEqual(expired.reason, 'local_lease_expired_or_within_margin')

            regressed = check_pre_step_fence(token, lease_issued_wall_ms=2_000, observed_wall_ms=1_900)
            self.assertFalse(regressed.allowed_to_step)
            self.assertEqual(regressed.reason, 'clock_regression_detected')


class TestDisasterGateAndE3(unittest.TestCase):
    """Independent DisasterGate & E3 tests using only static hand-written manifests and timelines."""

    def setUp(self) -> None:
        self.roster = frozenset({'entity_a', 'entity_b', 'entity_c_silent'})
        self.objects = frozenset({'timber_01', 'bridge_01', 'boat_01'})
        self.timeline_to_10 = PopulationTimeline.frozen_window(
            start_tick=0,
            covered_through_tick=10,
            entities=self.roster,
            objects=self.objects,
            provenance='static_window_0_to_10_attested',
        )
        self.fence_e2 = StorageFenceAttestation(
            fenced_through_epoch=2,
            store_id='offline-store-synth-1',
            head_tick=8,
            head_digest=_digest('static-store-head-t8'),
            evidence_digest=_digest('static-fence-proof-e2'),
        )
        self.fence_e3 = StorageFenceAttestation(
            fenced_through_epoch=3,
            store_id='offline-store-synth-1',
            head_tick=8,
            head_digest=_digest('static-store-head-t8-e3'),
            evidence_digest=_digest('static-fence-proof-e3'),
        )
        self.term_e2 = TerminationAttestation(
            previous_epoch=2,
            previous_holder_id='host-beta',
            mechanism='power_pdu_fenced',
            verified_at_utc='2027-01-02T15:00:00Z',
            evidence_digest=_digest('pdu-off-epoch2'),
        )
        self.irrev_t10 = IrreversibilityAttestation(
            lost_from_tick=10,
            failure_category='storage_media_destroyed',
            unrecoverable_reason='NVMe sector corruption destroyed uncommitted WAL frames 9..10',
            newer_artifacts_checked=('wal-0009', 'snap-10-torn'),
            independent_verifier_id='auditor-offline-1',
            old_instance_terminated=self.term_e2,
        )

    # --- Core first-principles PopulationTimeline regression tests (Review Problem 6) ---

    def test_population_timeline_new_entity_added_prevents_cherry_picking_earlier_snapshot(self) -> None:
        """Exact counterexample from review: tick 5 has {A,B,C}, tick 7 adds D -> tick 8 has {A,B,C,D}.

        1) Picking s5 MUST be rejected as cherry_picking_earlier_snapshot (s8 is valid at tick 8!).
        2) Picking s8 MUST pass engineering admissibility while keeping e3_subject_continuity unproven.
        """
        roster_t5 = frozenset({'entity_a', 'entity_b', 'entity_c_silent'})
        roster_t8 = frozenset({'entity_a', 'entity_b', 'entity_c_silent', 'entity_d_new'})
        timeline = PopulationTimeline(
            epochs=(
                PopulationEpoch(
                    effective_tick=0,
                    entities=roster_t5,
                    objects=self.objects,
                    provenance='world_genesis_registry',
                ),
                PopulationEpoch(
                    effective_tick=7,
                    entities=roster_t8,
                    objects=self.objects,
                    provenance='entity_d_new_arrived_at_tick_7',
                ),
            ),
            covered_through_tick=10,
        )
        s5 = _make_valid_snapshot(snapshot_id='snap-5', epoch=1, tick=5, roster=roster_t5, objects=self.objects)
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=roster_t8, objects=self.objects)

        # Attempting to cherry-pick s5 while valid complete s8 exists -> REJECTED!
        cherry_pick = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-5',
                available_snapshots=(s5, s8),
                population_timeline=timeline,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='Volatile frames 9..10 lost',
                    newer_artifacts_checked=('volatile-ram-absent', 'snap-8'),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=self.term_e2,
                ),
            )
        )
        self.assertEqual(cherry_pick.verdict, 'rejected')
        self.assertIn('cherry_picking_earlier_snapshot', cherry_pick.violations)
        self.assertEqual(cherry_pick.latest_valid_tick, 8)
        self.assertEqual(cherry_pick.e3_subject_continuity, E3_STATUS_UNPROVEN)

        # Selecting s8 passes engineering admissibility with all three claims explicitly split.
        pick_s8 = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s5, s8),
                population_timeline=timeline,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='Volatile frames 9..10 lost after tick 8',
                    newer_artifacts_checked=('volatile-ram-absent',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=self.term_e2,
                ),
            )
        )
        self.assertEqual(pick_s8.verdict, 'admissible_for_audit')
        self.assertEqual(pick_s8.violations, ())
        self.assertTrue(pick_s8.storage_write_fenced)
        self.assertTrue(pick_s8.compute_termination_attested)
        self.assertEqual(pick_s8.e3_subject_continuity, E3_STATUS_UNPROVEN)
        self.assertEqual(pick_s8.latest_valid_tick, 8)

    def test_population_timeline_uncovered_newer_tick_fails_closed_never_approves_old_snapshot(self) -> None:
        """If PopulationTimeline only covers through tick 6, s8 (tick 8) has unknown roster coverage:

        Gate MUST fail-closed with 'roster_coverage_unknown_at_tick' and NEVER approve s5!
        """
        roster_t5 = frozenset({'entity_a', 'entity_b', 'entity_c_silent'})
        roster_t8 = frozenset({'entity_a', 'entity_b', 'entity_c_silent', 'entity_d_new'})
        stale_timeline = PopulationTimeline.frozen_window(
            start_tick=0,
            covered_through_tick=6,  # Stops before tick 8!
            entities=roster_t5,
            objects=self.objects,
            provenance='stale_registry_snapshot_through_tick_6',
        )
        s5 = _make_valid_snapshot(snapshot_id='snap-5', epoch=1, tick=5, roster=roster_t5, objects=self.objects)
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=roster_t8, objects=self.objects)

        audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-5',
                available_snapshots=(s5, s8),
                population_timeline=stale_timeline,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='Attempting to use stale tick-6 timeline to disqualify s8',
                    newer_artifacts_checked=('snap-8',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=self.term_e2,
                ),
            )
        )
        self.assertEqual(audit.verdict, 'rejected')
        self.assertIn('roster_coverage_unknown_at_tick', audit.violations)
        self.assertEqual(audit.uncovered_ticks, (8,))
        self.assertIsNone(audit.latest_valid_tick)
        self.assertEqual(audit.e3_subject_continuity, E3_STATUS_UNPROVEN)

        # Snapshot earlier than timeline.earliest_tick also fails closed.
        late_start_timeline = PopulationTimeline.frozen_window(
            start_tick=6,
            covered_through_tick=10,
            entities=roster_t8,
            objects=self.objects,
            provenance='registry_started_late_at_tick_6',
        )
        audit_early = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s5, s8),
                population_timeline=late_start_timeline,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='Volatile frames 9..10 lost',
                    newer_artifacts_checked=('volatile-ram-absent',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=self.term_e2,
                ),
            )
        )
        self.assertEqual(audit_early.verdict, 'rejected')
        self.assertIn('roster_coverage_unknown_at_tick', audit_early.violations)
        self.assertEqual(audit_early.uncovered_ticks, (5,))
        self.assertIsNone(audit_early.latest_valid_tick)

    def test_population_timeline_tracks_entity_departure_and_object_split_across_ticks(self) -> None:
        """Per-tick timeline verifies entity departure AND object split/consumption accurately."""
        e_t0 = frozenset({'entity_a', 'entity_b', 'entity_c_silent'})
        o_t0 = frozenset({'timber_raw', 'bridge_01', 'boat_01'})
        # Tick 6: timber_raw split into plank_01 + plank_02.
        o_t6 = frozenset({'plank_01', 'plank_02', 'bridge_01', 'boat_01'})
        # Tick 7: entity_b departed, entity_d joined.
        e_t7 = frozenset({'entity_a', 'entity_c_silent', 'entity_d'})

        timeline = PopulationTimeline(
            epochs=(
                PopulationEpoch(effective_tick=0, entities=e_t0, objects=o_t0, provenance='genesis'),
                PopulationEpoch(effective_tick=6, entities=e_t0, objects=o_t6, provenance='timber_split_tick_6'),
                PopulationEpoch(effective_tick=7, entities=e_t7, objects=o_t6, provenance='b_departed_d_joined_tick_7'),
            ),
            covered_through_tick=10,
        )
        s5 = _make_valid_snapshot(snapshot_id='snap-5', epoch=1, tick=5, roster=e_t0, objects=o_t0)
        s8_ok = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=e_t7, objects=o_t6)
        # Wrong tick-8 snapshot that kept old unsplit timber_raw instead of plank_01/plank_02.
        s8_stale_obj = _make_valid_snapshot(snapshot_id='snap-8-stale-obj', epoch=2, tick=8, roster=e_t7, objects=o_t0)
        # Wrong tick-8 snapshot that kept departed entity_b and omitted entity_d.
        s8_stale_ent = _make_valid_snapshot(snapshot_id='snap-8-stale-ent', epoch=2, tick=8, roster=e_t0, objects=o_t6)

        ok_audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s5, s8_ok),
                population_timeline=timeline,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='Volatile frames 9..10 lost',
                    newer_artifacts_checked=('volatile-ram-absent',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=self.term_e2,
                ),
                target_model_identities=(
                    ('entity_a', 'model-synth-v1'),
                    ('entity_c_silent', 'model-synth-v1'),
                    ('entity_d', 'model-synth-v1'),
                ),
            )
        )
        self.assertEqual(ok_audit.verdict, 'admissible_for_audit')
        self.assertEqual(ok_audit.violations, ())

        bad_obj_audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8-stale-obj',
                available_snapshots=(s5, s8_stale_obj),
                population_timeline=timeline,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='Volatile frames 9..10 lost',
                    newer_artifacts_checked=('volatile-ram-absent',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=self.term_e2,
                ),
            )
        )
        self.assertEqual(bad_obj_audit.verdict, 'rejected')
        self.assertIn('incomplete_object_manifest', bad_obj_audit.violations)

        bad_ent_audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8-stale-ent',
                available_snapshots=(s5, s8_stale_ent),
                population_timeline=timeline,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='Volatile frames 9..10 lost',
                    newer_artifacts_checked=('volatile-ram-absent',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=self.term_e2,
                ),
            )
        )
        self.assertEqual(bad_ent_audit.verdict, 'rejected')
        self.assertIn('incomplete_entity_roster', bad_ent_audit.violations)

    # --- Three non-substitutable boundary separation tests ---

    def test_three_non_substitutable_boundaries_all_four_engineering_combinations(self) -> None:
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)

        # (1) storage_write_fenced=False, compute_termination_attested=False -> REJECTED, E3 unproven.
        no_both = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=None,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='RAM lost',
                    newer_artifacts_checked=('ram-absent',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=None,
                ),
            )
        )
        self.assertIsInstance(no_both, DisasterAuditDecision)
        self.assertEqual(no_both.verdict, 'rejected')
        self.assertFalse(no_both.storage_write_fenced)
        self.assertFalse(no_both.compute_termination_attested)
        self.assertEqual(no_both.e3_subject_continuity, E3_STATUS_UNPROVEN)
        self.assertEqual(no_both.non_substitutable_boundaries, NON_SUBSTITUTABLE_BOUNDARIES)
        self.assertIn('missing_storage_fence_attestation', no_both.violations)
        self.assertIn('missing_old_instance_termination_attestation', no_both.violations)

        # (2) storage_write_fenced=True, compute_termination_attested=False -> write fence NEVER proves compute stopped!
        fence_only = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='RAM lost',
                    newer_artifacts_checked=('ram-absent',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=None,
                ),
            )
        )
        self.assertEqual(fence_only.verdict, 'rejected')
        self.assertTrue(fence_only.storage_write_fenced)
        self.assertFalse(fence_only.compute_termination_attested)
        self.assertEqual(fence_only.e3_subject_continuity, E3_STATUS_UNPROVEN)

        # (3) storage_write_fenced=False, compute_termination_attested=True -> termination NEVER substitutes for write fence!
        term_only = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=None,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='RAM lost',
                    newer_artifacts_checked=('ram-absent',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=self.term_e2,
                ),
            )
        )
        self.assertEqual(term_only.verdict, 'rejected')
        self.assertFalse(term_only.storage_write_fenced)
        self.assertTrue(term_only.compute_termination_attested)
        self.assertEqual(term_only.e3_subject_continuity, E3_STATUS_UNPROVEN)

        # (4) storage_write_fenced=True, compute_termination_attested=True -> BOTH pass, YET E3 STILL unproven!
        both_ok = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='RAM lost',
                    newer_artifacts_checked=('ram-absent',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=self.term_e2,
                ),
            )
        )
        self.assertEqual(both_ok.verdict, 'admissible_for_audit')
        self.assertTrue(both_ok.storage_write_fenced)
        self.assertTrue(both_ok.compute_termination_attested)
        self.assertEqual(both_ok.e3_subject_continuity, E3_STATUS_UNPROVEN)

    # --- Comprehensive D06 & adversarial edge-case tests ---

    def test_accepts_latest_valid_when_newer_snapshot_is_corrupted_and_keeps_e3_unproven(self) -> None:
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)
        s10_torn = _make_valid_snapshot(
            snapshot_id='snap-10-torn',
            epoch=2,
            tick=10,
            roster=self.roster,
            objects=self.objects,
            complete=False,
        )
        audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8, s10_torn),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=self.irrev_t10,
                original_process_continuous=False,
            )
        )
        self.assertEqual(audit.verdict, 'admissible_for_audit')
        self.assertEqual(audit.violations, ())
        self.assertTrue(audit.storage_write_fenced)
        self.assertTrue(audit.compute_termination_attested)
        self.assertEqual(audit.latest_valid_tick, 8)
        self.assertEqual(audit.e3_subject_continuity, E3_STATUS_UNPROVEN)
        self.assertEqual(audit.engineering_continuity_tier, 'disaster_rollback_with_loss')
        self.assertIn('disaster_loss_gap', audit.epistemic_factors)
        self.assertIn('original_process_continuity_absent', audit.epistemic_factors)
        self.assertIn('storage_integrity_cannot_prove_subjective_identity', audit.epistemic_factors)

    def test_rejects_lossy_fallback_disguised_as_normal_pause(self) -> None:
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)
        s10_torn = _make_valid_snapshot(
            snapshot_id='snap-10-torn',
            epoch=2,
            tick=10,
            roster=self.roster,
            objects=self.objects,
            complete=False,
        )
        audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8, s10_torn),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                predecessor_termination=self.term_e2,
            )
        )
        self.assertEqual(audit.verdict, 'rejected')
        self.assertIn('lossy_disguised_as_normal_pause', audit.violations)
        self.assertEqual(audit.e3_subject_continuity, E3_STATUS_UNPROVEN)

    def test_rejects_fake_attestation_objects_and_requires_lost_from_tick_at_least_max_known_tick(self) -> None:
        fake_term = SimpleNamespace(previous_epoch=999)
        with self.assertRaises(TypeError):
            IrreversibilityAttestation(
                lost_from_tick=10,
                failure_category='storage_media_destroyed',
                unrecoverable_reason='Corrupted frames',
                newer_artifacts_checked=('wal-9',),
                independent_verifier_id='auditor-1',
                old_instance_terminated=fake_term,  # type: ignore[arg-type]
            )

        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)
        bypassed_att = object.__new__(IrreversibilityAttestation)
        object.__setattr__(bypassed_att, 'lost_from_tick', 10)
        object.__setattr__(bypassed_att, 'failure_category', 'storage_media_destroyed')
        object.__setattr__(bypassed_att, 'unrecoverable_reason', 'bypassed')
        object.__setattr__(bypassed_att, 'newer_artifacts_checked', ('wal-9',))
        object.__setattr__(bypassed_att, 'independent_verifier_id', 'auditor-1')
        object.__setattr__(bypassed_att, 'old_instance_terminated', fake_term)

        audit_bypass = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=bypassed_att,
            )
        )
        self.assertEqual(audit_bypass.verdict, 'rejected')
        self.assertIn('invalid_termination_attestation_type', audit_bypass.violations)
        self.assertFalse(audit_bypass.compute_termination_attested)

        # lost_from_tick=10 < max_known_tick=12 must be rejected.
        tl_12 = PopulationTimeline.frozen_window(
            start_tick=0,
            covered_through_tick=12,
            entities=self.roster,
            objects=self.objects,
            provenance='window_0_to_12',
        )
        s12_torn = _make_valid_snapshot(
            snapshot_id='snap-12-torn',
            epoch=2,
            tick=12,
            roster=self.roster,
            objects=self.objects,
            complete=False,
        )
        att_under = IrreversibilityAttestation(
            lost_from_tick=10,
            failure_category='corrupted_newer_snapshot_unrepairable',
            unrecoverable_reason='Only accounted for ticks 9..10',
            newer_artifacts_checked=('snap-12-torn',),
            independent_verifier_id='auditor-1',
            old_instance_terminated=self.term_e2,
        )
        audit_under = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8, s12_torn),
                population_timeline=tl_12,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=att_under,
            )
        )
        self.assertEqual(audit_under.verdict, 'rejected')
        self.assertIn('irreversibility_attestation_does_not_cover_max_known_tick', audit_under.violations)

    def test_detects_same_tick_higher_epoch_torn_snapshot_in_both_modes(self) -> None:
        s8_e2 = _make_valid_snapshot(snapshot_id='snap-8-e2', epoch=2, tick=8, roster=self.roster, objects=self.objects)
        s8_e3_torn = _make_valid_snapshot(
            snapshot_id='snap-8-e3-torn',
            epoch=3,
            tick=8,
            roster=self.roster,
            objects=self.objects,
            complete=False,
        )
        term_e3 = TerminationAttestation(
            previous_epoch=3,
            previous_holder_id='host-gamma',
            mechanism='power_pdu_fenced',
            verified_at_utc='2027-01-02T16:30:00Z',
            evidence_digest=_digest('pdu-off-epoch3'),
        )

        normal_audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8-e2',
                available_snapshots=(s8_e2, s8_e3_torn),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e3,
                predecessor_termination=term_e3,
            )
        )
        self.assertEqual(normal_audit.verdict, 'rejected')
        self.assertIn('higher_epoch_artifact_present', normal_audit.violations)
        self.assertIn('lossy_disguised_as_normal_pause', normal_audit.violations)

        dr_missing = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8-e2',
                available_snapshots=(s8_e2, s8_e3_torn),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e3,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=9,
                    failure_category='corrupted_newer_snapshot_unrepairable',
                    unrecoverable_reason='Epoch 3 failed at tick 8..9',
                    newer_artifacts_checked=('wal-0009',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=term_e3,
                ),
            )
        )
        self.assertEqual(dr_missing.verdict, 'rejected')
        self.assertIn('newer_snapshots_not_audited_in_attestation', dr_missing.violations)

        dr_ok = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8-e2',
                available_snapshots=(s8_e2, s8_e3_torn),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e3,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=9,
                    failure_category='corrupted_newer_snapshot_unrepairable',
                    unrecoverable_reason='Epoch 3 failed at tick 8..9',
                    newer_artifacts_checked=('wal-0009', 'snap-8-e3-torn'),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=term_e3,
                ),
            )
        )
        self.assertEqual(dr_ok.verdict, 'admissible_for_audit')
        self.assertTrue(dr_ok.storage_write_fenced)
        self.assertTrue(dr_ok.compute_termination_attested)
        self.assertEqual(dr_ok.e3_subject_continuity, E3_STATUS_UNPROVEN)

    def test_rejects_partial_rollback_mixed_ticks_self_certified_omission_tampered_digest_and_split_brain(self) -> None:
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)

        # Partial rollback.
        partial = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                scope='partial_entities',
                selected_entities=frozenset({'entity_a'}),
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=self.irrev_t10,
            )
        )
        self.assertEqual(partial.verdict, 'rejected')
        self.assertIn('partial_rollback_forbidden', partial.violations)

        # Mixed-tick entities.
        s8_mixed = _make_valid_snapshot(
            snapshot_id='snap-8-mixed',
            epoch=2,
            tick=8,
            roster=self.roster,
            objects=self.objects,
            entity_tick_overrides={'entity_c_silent': 7},
        )
        mixed = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8-mixed',
                available_snapshots=(s8_mixed,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=self.irrev_t10,
            )
        )
        self.assertEqual(mixed.verdict, 'rejected')
        self.assertIn('mixed_tick_entity_state', mixed.violations)

        # Self-certified omission of silent downstream entity caught by timeline.
        s8_no_c = _make_valid_snapshot(
            snapshot_id='snap-8-no-c',
            epoch=2,
            tick=8,
            roster=self.roster,
            objects=self.objects,
            omit_entities={'entity_c_silent'},
            manifest_expected_roster=frozenset({'entity_a', 'entity_b'}),
        )
        omitted = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8-no-c',
                available_snapshots=(s8_no_c,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=self.irrev_t10,
            )
        )
        self.assertEqual(omitted.verdict, 'rejected')
        self.assertIn('incomplete_entity_roster', omitted.violations)

        # Tampered manifest checksum.
        s8_tampered = WorldSnapshotManifest(
            snapshot_id=s8.snapshot_id,
            epoch=s8.epoch,
            tick=s8.tick,
            world_seed_digest=s8.world_seed_digest,
            expected_roster=s8.expected_roster,
            expected_objects=s8.expected_objects,
            entities=s8.entities,
            object_digests=s8.object_digests,
            in_flight_messages_digest=s8.in_flight_messages_digest,
            prng_ledger_digest=s8.prng_ledger_digest,
            complete=s8.complete,
            manifest_digest=_digest('tampered-checksum'),
        )
        self.assertFalse(verify_manifest_digest(s8_tampered))
        tampered = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8_tampered,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                irreversibility_attestation=self.irrev_t10,
            )
        )
        self.assertEqual(tampered.verdict, 'rejected')
        self.assertIn('manifest_digest_mismatch', tampered.violations)

        # Divergent split-brain snapshots at same tick ALSO force storage_write_fenced=False!
        s8_a = _make_valid_snapshot(snapshot_id='snap-8-a', epoch=2, tick=8, roster=self.roster, objects=self.objects, salt='a')
        s8_b = _make_valid_snapshot(snapshot_id='snap-8-b', epoch=3, tick=8, roster=self.roster, objects=self.objects, salt='b')
        term_e3 = TerminationAttestation(
            previous_epoch=3,
            previous_holder_id='host-c',
            mechanism='power_pdu_fenced',
            verified_at_utc='2027-01-02T16:00:00Z',
            evidence_digest=_digest('pdu-off-3'),
        )
        divergent = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8-b',
                available_snapshots=(s8_a, s8_b),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e3,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='storage_media_destroyed',
                    unrecoverable_reason='Disk loss',
                    newer_artifacts_checked=('wal-9', 'snap-8-a'),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=term_e3,
                ),
            )
        )
        self.assertEqual(divergent.verdict, 'rejected')
        self.assertIn('divergent_history_at_same_tick', divergent.violations)
        self.assertFalse(divergent.storage_write_fenced)

    def test_rejects_contradictions_malformed_inputs_seed_mismatch_and_epoch_regression(self) -> None:
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)

        # Contradictory original_process_continuous=True + model swap.
        contra = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                original_process_continuous=True,
                target_model_identities=(
                    ('entity_a', 'model-synth-v1'),
                    ('entity_b', 'model-synth-v2-swapped'),
                    ('entity_c_silent', 'model-synth-v1'),
                ),
            )
        )
        self.assertEqual(contra.verdict, 'rejected')
        self.assertIn('contradictory_continuous_process_with_model_swap', contra.violations)
        self.assertIn('original_process_continuity_absent', contra.epistemic_factors)

        # Contradictory TerminationAttestation passed during continuous in-memory pause.
        contra_term = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                predecessor_termination=self.term_e2,
                original_process_continuous=True,
            )
        )
        self.assertEqual(contra_term.verdict, 'rejected')
        self.assertIn('contradictory_termination_attestation_in_continuous_pause', contra_term.violations)

        # Non-bool original_process_continuous rejected cleanly.
        bad_flag = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                original_process_continuous='yes',  # type: ignore[arg-type]
            )
        )
        self.assertEqual(bad_flag.verdict, 'rejected')
        self.assertIn('invalid_original_process_continuous', bad_flag.violations)

        # Blank target model & non-None irreversibility_attestation under normal_pause_resume.
        blank_and_att = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                predecessor_termination=self.term_e2,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=8,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='Forbidden in normal pause',
                    newer_artifacts_checked=('none',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=self.term_e2,
                ),
                target_model_identities=(('entity_a', '   '),),
            )
        )
        self.assertEqual(blank_and_att.verdict, 'rejected')
        self.assertIn('blank_target_model_identity', blank_and_att.violations)
        self.assertIn('irreversibility_attestation_forbidden_in_normal_pause', blank_and_att.violations)

        # Malformed non-candidate snapshot returns rejected without crashing.
        malformed_other = WorldSnapshotManifest(
            snapshot_id='snap-bad',
            epoch=True,  # type: ignore[arg-type]
            tick='not-an-int',  # type: ignore[arg-type]
            world_seed_digest=_digest('world-seed-synth'),
            expected_roster=self.roster,
            expected_objects=self.objects,
            entities=(),
            object_digests=(),
            in_flight_messages_digest=_digest('x'),
            prng_ledger_digest=_digest('y'),
            complete=False,
            manifest_digest=_digest('z'),
        )
        malformed_audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8, malformed_other),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                predecessor_termination=self.term_e2,
            )
        )
        self.assertEqual(malformed_audit.verdict, 'rejected')
        self.assertIn('malformed_snapshot_metadata', malformed_audit.violations)

        # Inconsistent world_seed_digest across valid snapshots.
        s5_other = _make_valid_snapshot(
            snapshot_id='snap-5-other',
            epoch=1,
            tick=5,
            roster=self.roster,
            objects=self.objects,
            world_seed_label='different-seed',
        )
        seed_audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s5_other, s8),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                predecessor_termination=self.term_e2,
            )
        )
        self.assertEqual(seed_audit.verdict, 'rejected')
        self.assertIn('inconsistent_world_seed_across_snapshots', seed_audit.violations)

        # Non-monotonic epoch regression across valid snapshots rejected in both modes.
        s5_e3 = _make_valid_snapshot(snapshot_id='snap-5-e3', epoch=3, tick=5, roster=self.roster, objects=self.objects)
        term_e3 = TerminationAttestation(
            previous_epoch=3,
            previous_holder_id='host-gamma',
            mechanism='power_pdu_fenced',
            verified_at_utc='2027-01-02T17:00:00Z',
            evidence_digest=_digest('pdu-off-epoch3-r3'),
        )
        dr_regress = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s5_e3, s8),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e3,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='Volatile frames 9..10 lost',
                    newer_artifacts_checked=('volatile-ram-absent', 'snap-5-e3'),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=term_e3,
                ),
            )
        )
        self.assertEqual(dr_regress.verdict, 'rejected')
        self.assertIn('non_monotonic_epoch_across_snapshots', dr_regress.violations)
        self.assertFalse(dr_regress.storage_write_fenced)

        # Invalid PopulationTimeline construction fails fast.
        with self.assertRaises(ValueError):
            PopulationTimeline(epochs=(), covered_through_tick=0)
        with self.assertRaises(ValueError):
            PopulationTimeline(
                epochs=(
                    PopulationEpoch(5, self.roster, self.objects, 'ep1'),
                    PopulationEpoch(5, self.roster, self.objects, 'dup-tick'),
                ),
                covered_through_tick=10,
            )
        with self.assertRaises(ValueError):
            PopulationTimeline(
                epochs=(PopulationEpoch(5, self.roster, self.objects, 'ep1'),),
                covered_through_tick=4,
            )

    def test_round4_storage_head_ahead_conflicting_termination_and_non_tuple_inputs(self) -> None:
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)

        # P0-2(a): normal_pause_resume with storage head_tick=12 > candidate.tick=8 must REJECT (silent 4-tick rollback!).
        fence_head_12 = StorageFenceAttestation(
            fenced_through_epoch=2,
            store_id='offline-store-synth-1',
            head_tick=12,
            head_digest=_digest('static-store-head-t12'),
            evidence_digest=_digest('static-fence-proof-t12'),
        )
        normal_ahead = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=fence_head_12,
                predecessor_termination=self.term_e2,
                original_process_continuous=False,
            )
        )
        self.assertEqual(normal_ahead.verdict, 'rejected')
        self.assertIn('storage_head_ahead_of_candidate', normal_ahead.violations)
        self.assertIn('lossy_disguised_as_normal_pause', normal_ahead.violations)
        self.assertEqual(normal_ahead.e3_subject_continuity, E3_STATUS_UNPROVEN)

        # P0-2(b): disaster_recovery with storage head_tick=15 but lost_from_tick=10 must REJECT!
        fence_head_15 = StorageFenceAttestation(
            fenced_through_epoch=2,
            store_id='offline-store-synth-1',
            head_tick=15,
            head_digest=_digest('static-store-head-t15'),
            evidence_digest=_digest('static-fence-proof-t15'),
        )
        dr_head_uncovered = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=fence_head_15,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='storage_media_destroyed',
                    unrecoverable_reason='Only attested through tick 10 while storage reached 15',
                    newer_artifacts_checked=('wal-9..10',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=self.term_e2,
                ),
            )
        )
        self.assertEqual(dr_head_uncovered.verdict, 'rejected')
        self.assertIn('irreversibility_attestation_does_not_cover_storage_head', dr_head_uncovered.violations)

        # Once lost_from_tick >= 15, disaster_recovery passes engineering gate (E3 remains unproven).
        dr_head_covered = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=fence_head_15,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=15,
                    failure_category='storage_media_destroyed',
                    unrecoverable_reason='Confirmed unrecoverable through tick 15',
                    newer_artifacts_checked=('wal-9..15',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=self.term_e2,
                ),
            )
        )
        self.assertEqual(dr_head_covered.verdict, 'admissible_for_audit')
        self.assertTrue(dr_head_covered.storage_write_fenced)
        self.assertTrue(dr_head_covered.compute_termination_attested)
        self.assertEqual(dr_head_covered.e3_subject_continuity, E3_STATUS_UNPROVEN)

        # P1-1: Conflicting predecessor_termination vs att.old_instance_terminated MUST keep compute_termination_attested=False!
        conflicting_term = TerminationAttestation(
            previous_epoch=2,
            previous_holder_id='host-other-conflicting',
            mechanism='os_process_reaped',
            verified_at_utc='2027-01-02T15:05:00Z',
            evidence_digest=_digest('conflicting-reap-e2'),
        )
        conflict_audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                predecessor_termination=conflicting_term,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='uncommitted_volatile_memory_loss',
                    unrecoverable_reason='RAM lost',
                    newer_artifacts_checked=('ram-absent',),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=self.term_e2,
                ),
            )
        )
        self.assertEqual(conflict_audit.verdict, 'rejected')
        self.assertIn('conflicting_termination_attestations', conflict_audit.violations)
        self.assertFalse(conflict_audit.compute_termination_attested)

        # P1-3: Non-tuple available_snapshots / target_model_identities / unhashable candidate_snapshot_id
        # must return structured verdict='rejected' without crashing with TypeError.
        non_tuple_audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id=['unhashable'],  # type: ignore[arg-type]
                available_snapshots=123,  # type: ignore[arg-type]
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                predecessor_termination=self.term_e2,
                target_model_identities=456,  # type: ignore[arg-type]
            )
        )
        self.assertEqual(non_tuple_audit.verdict, 'rejected')
        self.assertIn('malformed_snapshot_manifest', non_tuple_audit.violations)
        self.assertIn('invalid_target_model_entry', non_tuple_audit.violations)
        self.assertIn('candidate_snapshot_not_found', non_tuple_audit.violations)
        self.assertEqual(non_tuple_audit.e3_subject_continuity, E3_STATUS_UNPROVEN)

    def test_e3_assessment_never_claims_proven_across_pause_cold_reload_and_model_swap(self) -> None:
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)

        # Same-process in-memory pause: storage fenced, process did not terminate -> compute_termination_attested=False!
        clean_pause = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                original_process_continuous=True,
                target_model_identities=tuple((eid, 'model-synth-v1') for eid in sorted(self.roster)),
            )
        )
        self.assertEqual(clean_pause.verdict, 'admissible_for_audit')
        self.assertTrue(clean_pause.storage_write_fenced)
        self.assertFalse(clean_pause.compute_termination_attested)
        self.assertEqual(clean_pause.e3_subject_continuity, E3_STATUS_UNPROVEN)
        self.assertEqual(clean_pause.engineering_continuity_tier, 'same_process_in_memory_pause')

        # Cold archive reload with valid fence + termination attestation: both True, E3 STILL unproven!
        cold_reload = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                predecessor_termination=self.term_e2,
                original_process_continuous=False,
                target_model_identities=tuple((eid, 'model-synth-v1') for eid in sorted(self.roster)),
            )
        )
        self.assertEqual(cold_reload.verdict, 'admissible_for_audit')
        self.assertTrue(cold_reload.storage_write_fenced)
        self.assertTrue(cold_reload.compute_termination_attested)
        self.assertEqual(cold_reload.e3_subject_continuity, E3_STATUS_UNPROVEN)
        self.assertEqual(cold_reload.engineering_continuity_tier, 'archive_reload_successor_indistinguishable')
        self.assertIn('original_process_continuity_absent', cold_reload.epistemic_factors)

        # Model swap explicitly flagged while keeping E3 unproven.
        swapped = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                population_timeline=self.timeline_to_10,
                storage_fence_attestation=self.fence_e2,
                predecessor_termination=self.term_e2,
                original_process_continuous=False,
                target_model_identities=(
                    ('entity_a', 'model-synth-v1'),
                    ('entity_b', 'model-synth-v2-swapped'),
                    ('entity_c_silent', 'model-synth-v1'),
                ),
            )
        )
        self.assertEqual(swapped.verdict, 'admissible_for_audit')
        self.assertEqual(swapped.e3_subject_continuity, E3_STATUS_UNPROVEN)
        self.assertEqual(swapped.engineering_continuity_tier, 'substrate_swapped')
        self.assertIn('substrate_or_model_changed:entity_b', swapped.epistemic_factors)

        # Direct ContinuityAssessment check confirms fail-closed defaults and strict input validation.
        default_direct = classify_continuity(
            mode='normal_pause_resume',
            original_process_continuous=False,
            candidate=s8,
        )
        self.assertIsInstance(default_direct, ContinuityAssessment)
        self.assertFalse(default_direct.storage_write_fenced)
        self.assertFalse(default_direct.compute_termination_attested)
        self.assertEqual(default_direct.e3_subject_continuity, E3_STATUS_UNPROVEN)
        self.assertEqual(default_direct.engineering_continuity_tier, 'rejected_engineering_preconditions')

        with self.assertRaises(ValueError):
            classify_continuity(mode='bogus_mode', original_process_continuous=False, candidate=s8)
        with self.assertRaises(ValueError):
            classify_continuity(
                mode='normal_pause_resume',
                original_process_continuous=False,
                candidate=s8,
                target_model_identities=(('entity_a', '   '),),
            )


class TestStaticBoundaryCompliance(unittest.TestCase):
    def test_ast_imports_stdlib_only_no_relative_imports_and_no_dynamic_exec(self) -> None:
        forbidden_modules = {
            'frame01',
            'controller',
            'wiring',
            'effects',
            'motor',
            'subprocess',
            'multiprocessing',
            'socket',
            'http',
            'urllib',
            'threading',
            'importlib',
        }
        forbidden_calls = {'eval', 'exec', '__import__', 'compile', 'import_module'}
        allowed_local = {'prng_isolation', 'fencing'}
        stdlib = set(sys.stdlib_module_names)

        for filename in ('prng_isolation.py', 'fencing.py', 'test_continuity_audit.py'):
            src = (HERE / filename).read_text(encoding='utf-8')
            tree = ast.parse(src, filename=filename)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split('.')[0]
                        self.assertNotIn(top, forbidden_modules, f'{filename} imported forbidden {top}')
                        self.assertTrue(
                            top in stdlib or top in allowed_local,
                            f'{filename} imported non-stdlib module {top}',
                        )
                elif isinstance(node, ast.ImportFrom):
                    self.assertEqual(
                        node.level,
                        0,
                        f'{filename} uses disallowed relative import (level={node.level})',
                    )
                    if node.module:
                        top = node.module.split('.')[0]
                        self.assertNotIn(top, forbidden_modules, f'{filename} imported forbidden {top}')
                        self.assertTrue(
                            top in stdlib or top in allowed_local,
                            f'{filename} imported non-stdlib module {top}',
                        )
                elif isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name):
                        self.assertNotIn(
                            node.func.id,
                            forbidden_calls,
                            f'{filename} calls forbidden builtin {node.func.id}',
                        )
                    elif isinstance(node.func, ast.Attribute):
                        self.assertNotIn(
                            node.func.attr,
                            forbidden_calls,
                            f'{filename} calls forbidden attribute {node.func.attr}',
                        )

    def test_d08_independent_inputs_no_cross_component_chaining(self) -> None:
        """AST verification that each test class uses independent inputs and never chains components."""
        src = (HERE / 'test_continuity_audit.py').read_text(encoding='utf-8')
        tree = ast.parse(src, filename='test_continuity_audit.py')
        forbidden_by_class = {
            'TestPRNGIsolation': {'FencedStore', 'DisasterGate', 'PopulationTimeline', 'classify_continuity'},
            'TestFencedStore': {'ScopedPRNG', 'PRNGScope', 'PRNGCursor', 'PRNGCursorLedger', 'DisasterGate'},
            'TestDisasterGateAndE3': {'ScopedPRNG', 'PRNGScope', 'PRNGCursor', 'PRNGCursorLedger', 'FencedStore'},
        }
        seen_classes: set[str] = set()
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == '_make_valid_snapshot':
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Name):
                        self.assertNotIn(
                            sub.id,
                            {'ScopedPRNG', 'PRNGScope', 'PRNGCursor', 'PRNGCursorLedger', 'FencedStore'},
                            f'D08 violation: helper _make_valid_snapshot references {sub.id}',
                        )
            elif isinstance(node, ast.ClassDef) and node.name in forbidden_by_class:
                seen_classes.add(node.name)
                banned = forbidden_by_class[node.name]
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Name):
                        self.assertNotIn(
                            sub.id,
                            banned,
                            f'D08 violation: {node.name} references cross-component symbol {sub.id}',
                        )
        self.assertEqual(seen_classes, set(forbidden_by_class.keys()))

    def test_no_live_rollback_or_resurrection_execution_api(self) -> None:
        forbidden_api_fragments = ('rollback', 'resurrect', 'restore_world', 'run_world', 'start_daemon')
        for cls in (DisasterGate, FencedStore, ScopedPRNG, PopulationTimeline):
            for attr in dir(cls):
                if attr.startswith('_'):
                    continue
                for banned in forbidden_api_fragments:
                    self.assertNotIn(
                        banned,
                        attr.lower(),
                        f'{cls.__name__}.{attr} violates offline-audit-only boundary',
                    )


if __name__ == '__main__':
    unittest.main()
