"""Independent offline synthetic tests for PRNG isolation, fencing tokens, D06 gate, and E3 boundary.

Run standalone from repository root:
    py -3.12 -ISB -X utf8 -m unittest discover -s experiments/continuity_audit -p test_continuity_audit.py -v
    py -3.14 -ISB -X utf8 -m unittest discover -s experiments/continuity_audit -p test_continuity_audit.py -v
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
    DisasterGate,
    E3_STATUS_UNPROVEN,
    EntitySnapshotRecord,
    FencedStore,
    FencingError,
    IrreversibilityAttestation,
    LeaseToken,
    RecoveryProposal,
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
    world_seed_label: str = 'world-seed-synth',
    salt: str = 'v1',
) -> WorldSnapshotManifest:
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
            prng_cursor_digest=_digest(f'prng:{eid}:{tick}:{salt}'),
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
        expected_objects=objects,
        entities=entities,
        object_digests=obj_digests,
        in_flight_messages_digest=_digest(f'inflight:{tick}:{salt}'),
        prng_ledger_digest=_digest(f'ledger:{tick}:{salt}'),
        complete=complete,
    )


class TestPRNGIsolation(unittest.TestCase):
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

        # Lazy skip directly to tick 100 without evaluating ticks 0..99.
        lazy = ScopedPRNG('lazy-seed')
        s_lazy = lazy.stream(scope_c, tick=100)
        first_half = [s_lazy.next_float() for _ in range(3)]

        # Pause, serialize cursor to compact JSON, restore into fresh PRNG instance.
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
        # Hardcoded known-answer vector verifies exact bit-for-bit identity on CPython 3.12 & 3.14.
        prng = ScopedPRNG('genesis-kat-v1')
        scope = PRNGScope('entity', 'boatman_c', 'navigation')
        self.assertEqual(
            prng.seed_digest,
            'c6ef7e5cfbb28c323eed3bfe590f0f9ce42d2c64155c7d4b76d7c5020b9ecfef',
        )
        self.assertEqual(prng.uint64_at(scope, 100, 0), 3703530054863930768)
        self.assertEqual(prng.unit_float_at(scope, 100, 0), 0.20076876656744158)
        self.assertEqual(prng.randint_at(scope, 100, 0, -50, 50), 45)

        # Global sequential PRNG fails lazy tick-skip when another entity draws at ticks 0..9.
        g_ticked = random.Random(999)
        for _ in range(10):
            _ = g_ticked.random()  # Entity A draws during ticks 0..9
        c_at_10_ticked = g_ticked.random()
        g_skipped = random.Random(999)
        c_at_10_skipped = g_skipped.random()
        self.assertNotEqual(c_at_10_ticked, c_at_10_skipped)

    def test_domain_separation_and_input_validation(self) -> None:
        prng = ScopedPRNG('sep-seed')
        # Length-prefixing prevents concatenation boundary collisions.
        a = prng.uint64_at(PRNGScope('entity', 'a|b', 'c'), tick=1, draw_index=0)
        b = prng.uint64_at(PRNGScope('entity', 'a', 'b|c'), tick=1, draw_index=0)
        c = prng.uint64_at(PRNGScope('entity', 'ab', 'c'), tick=1, draw_index=0)
        d = prng.uint64_at(PRNGScope('region', 'ab', 'c'), tick=1, draw_index=0)
        e = ScopedPRNG('sep-seed-2').uint64_at(PRNGScope('entity', 'ab', 'c'), tick=1, draw_index=0)
        self.assertEqual(len({a, b, c, d, e}), 5)

        # Unbiased randint range checks & draw_index independence.
        scope = PRNGScope('entity', 'probe', 'choice')
        for idx in range(50):
            val = prng.randint_at(scope, tick=5, draw_index=idx, low=3, high=9)
            self.assertGreaterEqual(val, 3)
            self.assertLessEqual(val, 9)
        self.assertEqual(prng.randint_at(scope, tick=5, draw_index=0, low=7, high=7), 7)
        # Next draw_index is independent of what range was used at draw_index=0.
        u1 = prng.uint64_at(scope, tick=5, draw_index=1)
        s = prng.stream(scope, tick=5)
        _ = s.next_randint(0, 2**60 + 17)
        self.assertEqual(s.next_uint64(), u1)

        # Ledger digest is independent of cursor insertion order.
        c1 = PRNGCursor('entity', 'alpha', 'thought', tick=3, draw_index=2)
        c2 = PRNGCursor('entity', 'beta', 'thought', tick=3, draw_index=0)
        self.assertEqual(
            PRNGCursorLedger((c1, c2)).digest(),
            PRNGCursorLedger((c2, c1)).digest(),
        )
        with self.assertRaises(ValueError):
            PRNGCursorLedger((c1, c1))

        # Reject invalid inputs including bool-as-int trap.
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

    def test_p1_6_stream_validation_atomicity_degenerate_guards_and_uint64_max(self) -> None:
        prng = ScopedPRNG('p1-6-seed')
        scope = PRNGScope('entity', 'alpha', 'choice')

        # Degenerate nbytes==0 and low==high must STILL validate scope/tick/draw_index first.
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

        # Failed next_randint / next_bytes must NEVER advance or corrupt draw_index.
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
        # Subsequent valid draw still reads draw_index 0.
        self.assertEqual(stream.next_uint64(), prng.uint64_at(scope, 2, 0))
        self.assertEqual(stream.cursor.draw_index, 1)

        # Final valid uint64 draw (2**64 - 1) succeeds cleanly, then marks stream exhausted.
        max_u64 = (1 << 64) - 1
        edge = prng.stream(scope, tick=9, draw_index=max_u64)
        self.assertFalse(edge.exhausted)
        val = edge.next_uint64()
        self.assertEqual(val, prng.uint64_at(scope, 9, max_u64))
        self.assertTrue(edge.exhausted)
        # Calling advance_to_tick with same tick cannot reset exhaustion.
        edge.advance_to_tick(9)
        self.assertTrue(edge.exhausted)
        with self.assertRaises(OverflowError):
            edge.next_uint64()
        # Advancing to tick 10 cleanly resets draw_index=0 and clears exhaustion.
        edge.advance_to_tick(10)
        self.assertFalse(edge.exhausted)
        self.assertEqual(edge.cursor.draw_index, 0)
        self.assertEqual(edge.next_uint64(), prng.uint64_at(scope, 10, 0))


class TestFencedStore(unittest.TestCase):
    def test_zombie_stale_epoch_rejected_on_same_and_later_tick(self) -> None:
        with FencedStore(':memory:') as store:
            head_tick, head_digest, epoch0 = store.head()
            self.assertEqual((head_tick, epoch0), (0, 0))

            grant1 = store.acquire_lease('host-alpha')
            self.assertEqual(grant1.token.epoch, 1)
            self.assertEqual(grant1.compute_fence_status, 'initial_epoch')

            res1 = store.commit_tick(
                token=grant1.token,
                tick=1,
                parent_digest=head_digest,
                state_payload={'bridge_planks': 1},
                prng_cursors_digest=_digest('prng-t1'),
            )
            self.assertTrue(res1.accepted)
            assert res1.frame_digest is not None

            # Simulate host-alpha freezing in GC pause; host-beta takes over epoch 2.
            grant2 = store.acquire_lease('host-beta')
            self.assertEqual(grant2.token.epoch, 2)
            self.assertEqual(grant2.compute_fence_status, 'zombie_compute_risk_unattested')

            res2 = store.commit_tick(
                token=grant2.token,
                tick=2,
                parent_digest=res1.frame_digest,
                state_payload={'bridge_planks': 2, 'author': 'host-beta'},
                prng_cursors_digest=_digest('prng-t2'),
            )
            self.assertTrue(res2.accepted)
            assert res2.frame_digest is not None

            # Zombie host-alpha wakes up and tries to commit tick 2 with stale epoch 1.
            zombie_same = store.commit_tick(
                token=grant1.token,
                tick=2,
                parent_digest=res1.frame_digest,
                state_payload={'bridge_planks': 99, 'author': 'zombie-alpha'},
                prng_cursors_digest=_digest('prng-zombie-t2'),
            )
            self.assertFalse(zombie_same.accepted)
            self.assertEqual(zombie_same.reason, 'stale_fencing_token')
            self.assertEqual(zombie_same.active_epoch, 2)

            # Even if zombie reads the latest head digest and tries to advance tick 3, stale epoch fails.
            zombie_next = store.commit_tick(
                token=grant1.token,
                tick=3,
                parent_digest=res2.frame_digest,
                state_payload={'bridge_planks': 100, 'author': 'zombie-alpha'},
                prng_cursors_digest=_digest('prng-zombie-t3'),
            )
            self.assertFalse(zombie_next.accepted)
            self.assertEqual(zombie_next.reason, 'stale_fencing_token')

            # Ledger remained completely uncorrupted, while audit exposes the unattested zombie window.
            history = store.read_history()
            self.assertEqual([h['tick'] for h in history], [0, 1, 2])
            self.assertEqual(history[-1]['payload']['author'], 'host-beta')

            summary = store.audit_summary()
            self.assertTrue(summary.storage_split_brain_prevented)
            self.assertEqual(summary.ledger_integrity_violations, ())
            self.assertEqual(summary.rejected_stale_writes, 2)
            self.assertTrue(summary.unattested_zombie_compute_window)
            self.assertEqual(summary.unattested_handoff_epochs, (2,))

            rejections = store.read_rejections()
            self.assertEqual(len(rejections), 2)
            self.assertEqual(
                [(r['attempted_epoch'], r['attempted_tick'], r['active_epoch'], r['reason']) for r in rejections],
                [
                    (1, 2, 2, 'stale_fencing_token'),
                    (1, 3, 2, 'stale_fencing_token'),
                ],
            )

            # Storage-engine triggers block downward epoch/head_tick regression and history mutation.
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
            ok1 = store.commit_tick(token, 1, d0, {'step': 1}, _digest('p1'))
            self.assertTrue(ok1.accepted)
            assert ok1.frame_digest is not None

            dup = store.commit_tick(token, 1, d0, {'step': 1}, _digest('p1'))
            self.assertFalse(dup.accepted)
            self.assertEqual(dup.reason, 'duplicate_or_regressing_tick')

            skip = store.commit_tick(token, 3, ok1.frame_digest, {'step': 3}, _digest('p3'))
            self.assertFalse(skip.accepted)
            self.assertEqual(skip.reason, 'non_contiguous_tick')

            bad_parent = store.commit_tick(token, 2, _digest('wrong-parent'), {'step': 2}, _digest('p2'))
            self.assertFalse(bad_parent.accepted)
            self.assertEqual(bad_parent.reason, 'parent_digest_mismatch')

            forged = store.commit_tick(
                LeaseToken(epoch=99, holder_id='host-a', acquired_at_tick=0, lease_ttl_ms=8_000),
                2,
                ok1.frame_digest,
                {'step': 2},
                _digest('p2'),
            )
            self.assertFalse(forged.accepted)
            self.assertEqual(forged.reason, 'forged_future_fencing_token')

            wrong_holder = store.commit_tick(
                LeaseToken(epoch=1, holder_id='impostor-host', acquired_at_tick=0, lease_ttl_ms=8_000),
                2,
                ok1.frame_digest,
                {'step': 2},
                _digest('p2'),
            )
            self.assertFalse(wrong_holder.accepted)
            self.assertEqual(wrong_holder.reason, 'mismatched_lease_holder')

            # P1-7: Spoofing acquired_at_tick or lease_ttl_ms on active (epoch, holder_id) is rejected.
            spoofed_ttl = store.commit_tick(
                LeaseToken(epoch=1, holder_id='host-a', acquired_at_tick=0, lease_ttl_ms=99_999),
                2,
                ok1.frame_digest,
                {'step': 2},
                _digest('p2'),
            )
            self.assertFalse(spoofed_ttl.accepted)
            self.assertEqual(spoofed_ttl.reason, 'mismatched_lease_metadata')

            spoofed_acq = store.commit_tick(
                LeaseToken(epoch=1, holder_id='host-a', acquired_at_tick=1, lease_ttl_ms=8_000),
                2,
                ok1.frame_digest,
                {'step': 2},
                _digest('p2'),
            )
            self.assertFalse(spoofed_acq.accepted)
            self.assertEqual(spoofed_acq.reason, 'mismatched_lease_metadata')
            self.assertEqual(len(store.read_history()), 2)

    def test_p1_7_audit_summary_detects_offline_tampered_sqlite_holder_digest_and_chain(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / 'tamper_audit.sqlite3'
            with FencedStore(db_path) as store:
                _, d0, _ = store.head()
                tok1 = store.acquire_lease('host-a').token
                ok1 = store.commit_tick(tok1, 1, d0, {'step': 1}, _digest('p1'))
                self.assertTrue(ok1.accepted)
                assert ok1.frame_digest is not None
                ok2 = store.commit_tick(tok1, 2, ok1.frame_digest, {'step': 2}, _digest('p2'))
                self.assertTrue(ok2.accepted)
                self.assertTrue(store.audit_summary().storage_split_brain_prevented)

            # Simulate offline attacker dropping immutability trigger and tampering holder_id in SQLite.
            raw = sqlite3.connect(db_path)
            try:
                raw.execute('DROP TRIGGER prevent_history_update')
                raw.execute("UPDATE history SET holder_id = 'forged-holder' WHERE tick = 1")
                raw.commit()
            finally:
                raw.close()

            with FencedStore(db_path) as reopened:
                summary = reopened.audit_summary()
                self.assertFalse(summary.storage_split_brain_prevented)
                self.assertIn('frame_digest_mismatch:tick_1', summary.ledger_integrity_violations)

            # Simulate broken parent chain + head_digest mismatch.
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
                self.assertFalse(summary2.storage_split_brain_prevented)
                self.assertIn('broken_parent_digest_chain:tick_2', summary2.ledger_integrity_violations)
                self.assertIn('lease_meta_head_digest_mismatch', summary2.ledger_integrity_violations)

    def test_strict_termination_attestation_blocks_zombie_compute_takeover(self) -> None:
        with FencedStore(':memory:', require_termination_attestation=True) as store:
            g1 = store.acquire_lease('host-a')
            self.assertEqual(g1.token.epoch, 1)

            # Without TerminationAttestation, strict mode refuses takeover.
            with self.assertRaises(FencingError):
                store.acquire_lease('host-b')

            # Mismatched holder_id is rejected.
            wrong_att = TerminationAttestation(
                previous_epoch=1,
                previous_holder_id='wrong-host',
                mechanism='os_process_reaped',
                verified_at_utc='2027-01-02T12:00:00Z',
                evidence_digest=_digest('reap-receipt-wrong'),
            )
            with self.assertRaises(FencingError):
                store.acquire_lease('host-b', predecessor_attestation=wrong_att)

            # Valid attestation clears zombie-compute window.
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
            self.assertFalse(summary.unattested_zombie_compute_window)
            self.assertEqual(summary.unattested_handoff_epochs, ())

    def test_atomic_sqlite_disk_rollback_on_fault(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / 'fenced_fixture.sqlite3'
            with FencedStore(db_path) as store:
                _, d0, _ = store.head()
                token = store.acquire_lease('host-disk').token
                ok1 = store.commit_tick(token, 1, d0, {'val': 1}, _digest('dp1'))
                self.assertTrue(ok1.accepted)
                assert ok1.frame_digest is not None

                # Non-JSON-serializable value (NaN) fails before touching SQLite.
                with self.assertRaises(ValueError):
                    store.commit_tick(token, 2, ok1.frame_digest, {'val': float('nan')}, _digest('dp2'))

                # Inject a SQLite trigger fault mid-transaction after history INSERT to verify
                # full transaction rollback across both `history` and `lease_meta`.
                store._db.execute(
                    "CREATE TRIGGER abort_tick2 BEFORE UPDATE ON lease_meta "
                    "WHEN NEW.head_tick = 2 "
                    "BEGIN SELECT RAISE(ABORT, 'injected_io_fault'); END;"
                )
                with self.assertRaises(sqlite3.IntegrityError):
                    store.commit_tick(token, 2, ok1.frame_digest, {'val': 2}, _digest('dp2'))

            # Reopen SQLite file from disk to verify atomic persistence & rollback.
            with FencedStore(db_path) as reopened:
                head_tick, head_digest, current_epoch = reopened.head()
                self.assertEqual(head_tick, 1)
                self.assertEqual(current_epoch, 1)
                self.assertEqual(head_digest, ok1.frame_digest)
                self.assertEqual(len(reopened.read_history()), 2)
                self.assertTrue(reopened.audit_summary().storage_split_brain_prevented)

    def test_pre_step_local_lease_check_and_toctou_warning(self) -> None:
        # P1-7: Fake duck-typed LeaseToken is rejected by check_pre_step_fence.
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
    def setUp(self) -> None:
        self.roster = frozenset({'entity_a', 'entity_b', 'entity_c_silent'})
        self.objects = frozenset({'timber_01', 'bridge_01', 'boat_01'})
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

    def test_rejects_outcome_cherry_picking_earlier_snapshot(self) -> None:
        s5 = _make_valid_snapshot(snapshot_id='snap-5', epoch=1, tick=5, roster=self.roster, objects=self.objects)
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)
        proposal = RecoveryProposal(
            mode='disaster_recovery',
            candidate_snapshot_id='snap-5',
            available_snapshots=(s5, s8),
            authoritative_roster=self.roster,
            authoritative_objects=self.objects,
            irreversibility_attestation=self.irrev_t10,
        )
        audit = DisasterGate.evaluate_recovery(proposal)
        self.assertEqual(audit.verdict, 'rejected')
        self.assertIn('cherry_picking_earlier_snapshot', audit.violations)
        self.assertEqual(audit.latest_valid_tick, 8)
        self.assertEqual(audit.e3_status, E3_STATUS_UNPROVEN)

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
        proposal = RecoveryProposal(
            mode='disaster_recovery',
            candidate_snapshot_id='snap-8',
            available_snapshots=(s8, s10_torn),
            authoritative_roster=self.roster,
            authoritative_objects=self.objects,
            irreversibility_attestation=self.irrev_t10,
            original_process_continuous=False,
        )
        audit = DisasterGate.evaluate_recovery(proposal)
        self.assertEqual(audit.verdict, 'admissible_for_audit')
        self.assertEqual(audit.violations, ())
        self.assertEqual(audit.latest_valid_tick, 8)
        self.assertEqual(audit.e3_status, E3_STATUS_UNPROVEN)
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
        proposal = RecoveryProposal(
            mode='normal_pause_resume',
            candidate_snapshot_id='snap-8',
            available_snapshots=(s8, s10_torn),
            authoritative_roster=self.roster,
            authoritative_objects=self.objects,
        )
        audit = DisasterGate.evaluate_recovery(proposal)
        self.assertEqual(audit.verdict, 'rejected')
        self.assertIn('lossy_disguised_as_normal_pause', audit.violations)
        self.assertEqual(audit.e3_status, E3_STATUS_UNPROVEN)

    def test_p0_11_rejects_fake_termination_or_irreversibility_attestation_objects(self) -> None:
        # Constructor rejects duck-typed fake TerminationAttestation.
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

        # Defensive check in DisasterGate also rejects spoofed objects bypassing __post_init__.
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
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=bypassed_att,
            )
        )
        self.assertEqual(audit_bypass.verdict, 'rejected')
        self.assertIn('invalid_termination_attestation_type', audit_bypass.violations)

        # Fake IrreversibilityAttestation itself is also rejected cleanly without crashing.
        fake_irrev = SimpleNamespace(
            lost_from_tick=99,
            newer_artifacts_checked=('wal-9',),
            old_instance_terminated=self.term_e2,
        )
        audit_fake_irrev = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=fake_irrev,  # type: ignore[arg-type]
            )
        )
        self.assertEqual(audit_fake_irrev.verdict, 'rejected')
        self.assertIn('invalid_irreversibility_attestation_type', audit_fake_irrev.violations)

    def test_p0_12_requires_lost_from_tick_at_least_max_known_tick(self) -> None:
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)
        s12_torn = _make_valid_snapshot(
            snapshot_id='snap-12-torn',
            epoch=2,
            tick=12,
            roster=self.roster,
            objects=self.objects,
            complete=False,
        )
        # lost_from_tick=10 > candidate.tick(8), YET < max_known_tick(12) -> MUST reject!
        att_under = IrreversibilityAttestation(
            lost_from_tick=10,
            failure_category='corrupted_newer_snapshot_unrepairable',
            unrecoverable_reason='Only accounted for ticks 9..10, ignoring tick 12 artifact',
            newer_artifacts_checked=('snap-12-torn',),
            independent_verifier_id='auditor-1',
            old_instance_terminated=self.term_e2,
        )
        audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8, s12_torn),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=att_under,
            )
        )
        self.assertEqual(audit.verdict, 'rejected')
        self.assertIn('irreversibility_attestation_does_not_cover_max_known_tick', audit.violations)

    def test_p0_13_detects_same_tick_higher_epoch_torn_snapshot_in_both_modes(self) -> None:
        s8_e2 = _make_valid_snapshot(snapshot_id='snap-8-e2', epoch=2, tick=8, roster=self.roster, objects=self.objects)
        s8_e3_torn = _make_valid_snapshot(
            snapshot_id='snap-8-e3-torn',
            epoch=3,
            tick=8,
            roster=self.roster,
            objects=self.objects,
            complete=False,
        )

        # In normal_pause_resume, same-tick higher-epoch torn snapshot must be rejected!
        normal_audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8-e2',
                available_snapshots=(s8_e2, s8_e3_torn),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
            )
        )
        self.assertEqual(normal_audit.verdict, 'rejected')
        self.assertIn('higher_epoch_artifact_present', normal_audit.violations)
        self.assertIn('lossy_disguised_as_normal_pause', normal_audit.violations)

        # In disaster_recovery, snap-8-e3-torn MUST be listed in newer_artifacts_checked
        # AND epoch 3 MUST be terminated.
        term_e3 = TerminationAttestation(
            previous_epoch=3,
            previous_holder_id='host-gamma',
            mechanism='power_pdu_fenced',
            verified_at_utc='2027-01-02T16:30:00Z',
            evidence_digest=_digest('pdu-off-epoch3'),
        )
        att_missing_same_tick = IrreversibilityAttestation(
            lost_from_tick=9,
            failure_category='corrupted_newer_snapshot_unrepairable',
            unrecoverable_reason='Epoch 3 failed during rewrite at tick 8..9',
            newer_artifacts_checked=('wal-0009',),  # omits snap-8-e3-torn!
            independent_verifier_id='auditor-1',
            old_instance_terminated=term_e3,
        )
        dr_missing = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8-e2',
                available_snapshots=(s8_e2, s8_e3_torn),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=att_missing_same_tick,
            )
        )
        self.assertEqual(dr_missing.verdict, 'rejected')
        self.assertIn('newer_snapshots_not_audited_in_attestation', dr_missing.violations)

        # Once snap-8-e3-torn is audited AND epoch 3 is terminated, audit succeeds with E3 unproven.
        att_complete = IrreversibilityAttestation(
            lost_from_tick=9,
            failure_category='corrupted_newer_snapshot_unrepairable',
            unrecoverable_reason='Epoch 3 failed during rewrite at tick 8..9',
            newer_artifacts_checked=('wal-0009', 'snap-8-e3-torn'),
            independent_verifier_id='auditor-1',
            old_instance_terminated=term_e3,
        )
        dr_ok = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8-e2',
                available_snapshots=(s8_e2, s8_e3_torn),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=att_complete,
            )
        )
        self.assertEqual(dr_ok.verdict, 'admissible_for_audit')
        self.assertEqual(dr_ok.e3_status, E3_STATUS_UNPROVEN)

    def test_p1_8_model_swap_contradiction_blank_models_malformed_snapshots_and_seed_mismatch(self) -> None:
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)

        # 1. Contradictory original_process_continuous=True + model swap -> REJECTED + absent factor!
        contra = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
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
        self.assertEqual(contra.e3_status, E3_STATUS_UNPROVEN)

        # 2. Blank target model string rejected cleanly.
        blank_model = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                target_model_identities=(('entity_a', '   '),),
            )
        )
        self.assertEqual(blank_model.verdict, 'rejected')
        self.assertIn('blank_target_model_identity', blank_model.violations)

        # 3. Any non-None irreversibility_attestation under normal_pause_resume is rejected.
        same_tick_att = IrreversibilityAttestation(
            lost_from_tick=8,
            failure_category='uncommitted_volatile_memory_loss',
            unrecoverable_reason='Should not be present in normal pause',
            newer_artifacts_checked=('none',),
            independent_verifier_id='auditor-1',
            old_instance_terminated=self.term_e2,
        )
        att_in_normal = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=same_tick_att,
            )
        )
        self.assertEqual(att_in_normal.verdict, 'rejected')
        self.assertIn('irreversibility_attestation_forbidden_in_normal_pause', att_in_normal.violations)

        # 4. Malformed non-candidate snapshot with non-int/bool tick/epoch returns rejected (no TypeError).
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
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
            )
        )
        self.assertEqual(malformed_audit.verdict, 'rejected')
        self.assertIn('malformed_snapshot_metadata', malformed_audit.violations)

        # 5. Inconsistent world_seed_digest across valid snapshots is rejected.
        s5_other_world = _make_valid_snapshot(
            snapshot_id='snap-5-other-world',
            epoch=1,
            tick=5,
            roster=self.roster,
            objects=self.objects,
            world_seed_label='different-world-seed',
        )
        seed_mismatch = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s5_other_world, s8),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
            )
        )
        self.assertEqual(seed_mismatch.verdict, 'rejected')
        self.assertIn('inconsistent_world_seed_across_snapshots', seed_mismatch.violations)

        # 6. Empty authoritative_objects rejected; classify_continuity validates mode & target models.
        empty_objs = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=self.roster,
                authoritative_objects=frozenset(),
            )
        )
        self.assertEqual(empty_objs.verdict, 'rejected')
        self.assertIn('empty_authoritative_objects', empty_objs.violations)

        with self.assertRaises(ValueError):
            classify_continuity(mode='bogus_mode', original_process_continuous=False, candidate=s8)
        with self.assertRaises(ValueError):
            classify_continuity(
                mode='normal_pause_resume',
                original_process_continuous=False,
                candidate=s8,
                target_model_identities=(('entity_a', '   '),),
            )

    def test_round3_non_bool_continuous_flag_and_non_monotonic_epoch_across_snapshots(self) -> None:
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)

        # NEW-P1-B: Non-bool original_process_continuous must yield verdict='rejected' with violation.
        bad_flag = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                original_process_continuous='yes',  # type: ignore[arg-type]
            )
        )
        self.assertEqual(bad_flag.verdict, 'rejected')
        self.assertIn('invalid_original_process_continuous', bad_flag.violations)
        self.assertEqual(bad_flag.engineering_continuity_tier, 'rejected_engineering_preconditions')
        self.assertEqual(bad_flag.e3_status, E3_STATUS_UNPROVEN)

        # RESIDUAL-P1-C: Epoch regression across valid snapshots (tick 5 epoch 3 -> tick 8 epoch 2)
        # must be rejected in BOTH disaster_recovery and normal_pause_resume modes.
        s5_e3 = _make_valid_snapshot(snapshot_id='snap-5-e3', epoch=3, tick=5, roster=self.roster, objects=self.objects)
        term_e3 = TerminationAttestation(
            previous_epoch=3,
            previous_holder_id='host-gamma',
            mechanism='power_pdu_fenced',
            verified_at_utc='2027-01-02T17:00:00Z',
            evidence_digest=_digest('pdu-off-epoch3-r3'),
        )
        att_e3 = IrreversibilityAttestation(
            lost_from_tick=10,
            failure_category='uncommitted_volatile_memory_loss',
            unrecoverable_reason='Volatile frames 9..10 lost',
            newer_artifacts_checked=('volatile-ram-absent', 'snap-5-e3'),
            independent_verifier_id='auditor-1',
            old_instance_terminated=term_e3,
        )
        dr_regress = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s5_e3, s8),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=att_e3,
            )
        )
        self.assertEqual(dr_regress.verdict, 'rejected')
        self.assertIn('non_monotonic_epoch_across_snapshots', dr_regress.violations)

        normal_regress = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s5_e3, s8),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
            )
        )
        self.assertEqual(normal_regress.verdict, 'rejected')
        self.assertIn('non_monotonic_epoch_across_snapshots', normal_regress.violations)

    def test_rejects_single_entity_partial_rollback(self) -> None:
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)
        proposal = RecoveryProposal(
            mode='disaster_recovery',
            candidate_snapshot_id='snap-8',
            available_snapshots=(s8,),
            authoritative_roster=self.roster,
            authoritative_objects=self.objects,
            scope='partial_entities',
            selected_entities=frozenset({'entity_a'}),
            irreversibility_attestation=self.irrev_t10,
        )
        audit = DisasterGate.evaluate_recovery(proposal)
        self.assertEqual(audit.verdict, 'rejected')
        self.assertIn('partial_rollback_forbidden', audit.violations)

    def test_rejects_mixed_tick_entities(self) -> None:
        s8_mixed = _make_valid_snapshot(
            snapshot_id='snap-8-mixed',
            epoch=2,
            tick=8,
            roster=self.roster,
            objects=self.objects,
            entity_tick_overrides={'entity_c_silent': 7},
        )
        proposal = RecoveryProposal(
            mode='disaster_recovery',
            candidate_snapshot_id='snap-8-mixed',
            available_snapshots=(s8_mixed,),
            authoritative_roster=self.roster,
            authoritative_objects=self.objects,
            irreversibility_attestation=self.irrev_t10,
        )
        audit = DisasterGate.evaluate_recovery(proposal)
        self.assertEqual(audit.verdict, 'rejected')
        self.assertIn('mixed_tick_entity_state', audit.violations)

    def test_rejects_incomplete_roster_even_when_snapshot_self_certifies(self) -> None:
        # Snapshot omits silent downstream boatman AND omits them from its own expected_roster;
        # external authoritative_roster catches the silent omission (E1 / Pitfall 7).
        reduced = frozenset({'entity_a', 'entity_b'})
        s8_missing_c = _make_valid_snapshot(
            snapshot_id='snap-8-no-c',
            epoch=2,
            tick=8,
            roster=self.roster,
            objects=self.objects,
            omit_entities={'entity_c_silent'},
            manifest_expected_roster=reduced,
        )
        proposal = RecoveryProposal(
            mode='disaster_recovery',
            candidate_snapshot_id='snap-8-no-c',
            available_snapshots=(s8_missing_c,),
            authoritative_roster=self.roster,
            authoritative_objects=self.objects,
            irreversibility_attestation=self.irrev_t10,
        )
        audit = DisasterGate.evaluate_recovery(proposal)
        self.assertEqual(audit.verdict, 'rejected')
        self.assertIn('incomplete_entity_roster', audit.violations)

    def test_rejects_incomplete_object_manifest_and_tampered_digest(self) -> None:
        s8_no_obj = _make_valid_snapshot(
            snapshot_id='snap-8-no-timber',
            epoch=2,
            tick=8,
            roster=self.roster,
            objects=self.objects,
            omit_objects={'timber_01'},
        )
        audit_obj = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8-no-timber',
                available_snapshots=(s8_no_obj,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=self.irrev_t10,
            )
        )
        self.assertEqual(audit_obj.verdict, 'rejected')
        self.assertIn('incomplete_object_manifest', audit_obj.violations)

        # Tamper with checksum on an otherwise complete snapshot.
        s8_good = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)
        s8_tampered = WorldSnapshotManifest(
            snapshot_id=s8_good.snapshot_id,
            epoch=s8_good.epoch,
            tick=s8_good.tick,
            world_seed_digest=s8_good.world_seed_digest,
            expected_roster=s8_good.expected_roster,
            expected_objects=s8_good.expected_objects,
            entities=s8_good.entities,
            object_digests=s8_good.object_digests,
            in_flight_messages_digest=s8_good.in_flight_messages_digest,
            prng_ledger_digest=s8_good.prng_ledger_digest,
            complete=s8_good.complete,
            manifest_digest=_digest('tampered-checksum'),
        )
        self.assertFalse(verify_manifest_digest(s8_tampered))
        audit_tampered = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8_tampered,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=self.irrev_t10,
            )
        )
        self.assertEqual(audit_tampered.verdict, 'rejected')
        self.assertIn('manifest_digest_mismatch', audit_tampered.violations)

    def test_rejects_missing_irreversibility_and_missing_termination_attestation(self) -> None:
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)
        no_att = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=None,
            )
        )
        self.assertEqual(no_att.verdict, 'rejected')
        self.assertIn('missing_irreversibility_attestation', no_att.violations)

        no_term = IrreversibilityAttestation(
            lost_from_tick=10,
            failure_category='uncommitted_volatile_memory_loss',
            unrecoverable_reason='Host power loss dropped volatile frames 9..10',
            newer_artifacts_checked=('volatile-ram-absent',),
            independent_verifier_id='auditor-offline-1',
            old_instance_terminated=None,
        )
        audit_no_term = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=no_term,
            )
        )
        self.assertEqual(audit_no_term.verdict, 'rejected')
        self.assertIn('missing_old_instance_termination_attestation', audit_no_term.violations)

        # Newer torn snapshot at epoch 3 requires BOTH inspecting snap-10-e3 AND terminating epoch 3.
        s10_e3_torn = _make_valid_snapshot(
            snapshot_id='snap-10-e3-torn',
            epoch=3,
            tick=10,
            roster=self.roster,
            objects=self.objects,
            complete=False,
        )
        audit_stale_term = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8, s10_e3_torn),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=self.irrev_t10,  # only attests epoch 2 & snap-10-torn
            )
        )
        self.assertEqual(audit_stale_term.verdict, 'rejected')
        self.assertIn('newer_snapshots_not_audited_in_attestation', audit_stale_term.violations)
        self.assertIn('termination_attestation_stale_for_latest_epoch', audit_stale_term.violations)

        # Pure volatile-RAM loss (no newer snapshot file exists on disk) passes audit when attested,
        # while lost_from_tick == candidate.tick is rejected as not attesting newer lost progress.
        ram_loss_att = IrreversibilityAttestation(
            lost_from_tick=10,
            failure_category='uncommitted_volatile_memory_loss',
            unrecoverable_reason='Sudden power cut lost volatile frames 9..10 before snapshot',
            newer_artifacts_checked=('volatile-ram-absent',),
            independent_verifier_id='auditor-offline-1',
            old_instance_terminated=self.term_e2,
        )
        ram_audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=ram_loss_att,
            )
        )
        self.assertEqual(ram_audit.verdict, 'admissible_for_audit')
        self.assertEqual(ram_audit.e3_status, E3_STATUS_UNPROVEN)

        no_newer_loss = IrreversibilityAttestation(
            lost_from_tick=8,
            failure_category='uncommitted_volatile_memory_loss',
            unrecoverable_reason='Claimed loss at same tick as candidate',
            newer_artifacts_checked=('none-newer',),
            independent_verifier_id='auditor-offline-1',
            old_instance_terminated=self.term_e2,
        )
        bad_tick_audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=no_newer_loss,
            )
        )
        self.assertEqual(bad_tick_audit.verdict, 'rejected')
        self.assertIn('irreversibility_attestation_does_not_cover_newer_progress', bad_tick_audit.violations)

        # Empty authoritative roster must never be silently accepted.
        empty_roster_audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=frozenset(),
                authoritative_objects=self.objects,
            )
        )
        self.assertEqual(empty_roster_audit.verdict, 'rejected')
        self.assertIn('empty_authoritative_roster', empty_roster_audit.violations)

    def test_rejects_divergent_split_brain_snapshots_at_same_tick(self) -> None:
        s8_a = _make_valid_snapshot(
            snapshot_id='snap-8-branch-a',
            epoch=2,
            tick=8,
            roster=self.roster,
            objects=self.objects,
            salt='branch-a',
        )
        s8_b = _make_valid_snapshot(
            snapshot_id='snap-8-branch-b',
            epoch=3,
            tick=8,
            roster=self.roster,
            objects=self.objects,
            salt='branch-b',
        )
        audit = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='disaster_recovery',
                candidate_snapshot_id='snap-8-branch-b',
                available_snapshots=(s8_a, s8_b),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                irreversibility_attestation=IrreversibilityAttestation(
                    lost_from_tick=10,
                    failure_category='storage_media_destroyed',
                    unrecoverable_reason='Disk loss after tick 8',
                    newer_artifacts_checked=('wal-9', 'snap-8-branch-a'),
                    independent_verifier_id='auditor-1',
                    old_instance_terminated=TerminationAttestation(
                        previous_epoch=3,
                        previous_holder_id='host-c',
                        mechanism='power_pdu_fenced',
                        verified_at_utc='2027-01-02T16:00:00Z',
                        evidence_digest=_digest('pdu-off-3'),
                    ),
                ),
            )
        )
        self.assertEqual(audit.verdict, 'rejected')
        self.assertIn('divergent_history_at_same_tick', audit.violations)

    def test_e3_classifier_never_claims_proven_and_detects_model_swap(self) -> None:
        s8 = _make_valid_snapshot(snapshot_id='snap-8', epoch=2, tick=8, roster=self.roster, objects=self.objects)

        # Even a clean in-memory pause with same process and same models stays continuity_unproven.
        clean_pause = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                original_process_continuous=True,
                target_model_identities=tuple((eid, 'model-synth-v1') for eid in sorted(self.roster)),
            )
        )
        self.assertEqual(clean_pause.verdict, 'admissible_for_audit')
        self.assertEqual(clean_pause.e3_status, E3_STATUS_UNPROVEN)
        self.assertEqual(clean_pause.engineering_continuity_tier, 'same_process_in_memory_pause')
        self.assertIn('storage_integrity_cannot_prove_subjective_identity', clean_pause.epistemic_factors)

        # Cold archive reload (process restarted, same models) cannot distinguish original vs successor.
        cold_reload = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                original_process_continuous=False,
                target_model_identities=tuple((eid, 'model-synth-v1') for eid in sorted(self.roster)),
            )
        )
        self.assertEqual(cold_reload.verdict, 'admissible_for_audit')
        self.assertEqual(cold_reload.e3_status, E3_STATUS_UNPROVEN)
        self.assertEqual(cold_reload.engineering_continuity_tier, 'archive_reload_successor_indistinguishable')
        self.assertIn('original_process_continuity_absent', cold_reload.epistemic_factors)

        # Swapping entity_b's model flags substrate change explicitly.
        swapped = DisasterGate.evaluate_recovery(
            RecoveryProposal(
                mode='normal_pause_resume',
                candidate_snapshot_id='snap-8',
                available_snapshots=(s8,),
                authoritative_roster=self.roster,
                authoritative_objects=self.objects,
                original_process_continuous=False,
                target_model_identities=(
                    ('entity_a', 'model-synth-v1'),
                    ('entity_b', 'model-synth-v2-swapped'),
                    ('entity_c_silent', 'model-synth-v1'),
                ),
            )
        )
        self.assertEqual(swapped.verdict, 'admissible_for_audit')
        self.assertEqual(swapped.e3_status, E3_STATUS_UNPROVEN)
        self.assertEqual(swapped.engineering_continuity_tier, 'substrate_swapped')
        self.assertIn('substrate_or_model_changed:entity_b', swapped.epistemic_factors)
        self.assertIn('original_process_continuity_absent', swapped.epistemic_factors)

        # Direct classifier check confirms it never returns any proven status.
        direct = classify_continuity(
            mode='normal_pause_resume',
            original_process_continuous=True,
            candidate=s8,
            engineering_admissible=True,
        )
        self.assertEqual(direct.e3_status, E3_STATUS_UNPROVEN)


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

    def test_no_live_rollback_or_resurrection_execution_api(self) -> None:
        forbidden_api_fragments = ('rollback', 'resurrect', 'restore_world', 'run_world', 'start_daemon')
        for cls in (DisasterGate, FencedStore, ScopedPRNG):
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
