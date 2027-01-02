"""Independent anonymous synthetic unit tests for Track 3 (W + S + D1).

Strict boundary compliance (D06-D12):
- Pure CPython 3.12+ standard library only.
- Every test builds its own independent handwritten anonymous synthetic fixtures;
  no test chains outputs from one component into another.
- No closed-loop runner, no LLM calls, and no Frame 01 imports.
"""

from __future__ import annotations

import ast
import pathlib
import sys
import unittest

_THIS_DIR = pathlib.Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from epistemic_matrix import (  # noqa: E402
    UNKNOWN,
    CoverageAttestation,
    FactStatus,
    MatterStanceEvent,
    MessageDelivered,
    MessageRead,
    ObjectBatch,
    ObjectConsumeEvent,
    ObjectSplitEvent,
    PermitIssuedEvent,
    PermitRevokedEvent,
    PhysicalTransferEvent,
    ReceiptObservedEvent,
    SensoryObservation,
    SpokenEvent,
    WorldAuditLog,
    WorldFactEvent,
    audit_epistemic_leakage,
    audit_roster_and_objects,
    build_epistemic_matrix,
    commitment_stages_at,
    format_epistemic_table,
    knowledge_at,
)
from horizon import (  # noqa: E402
    BoatRecord,
    CausalSource,
    OpRecord,
    PermitRecord,
    ReconsiderationItem,
    SlotRequest,
    SlotState,
    TieRule,
    audit_reconsideration_coverage,
    compare_horizon_vs_tick_by_tick,
    evaluate_overnight_basin,
    evaluate_warming_gear,
    free_recall_probability,
    reconsideration_step,
    register_reconsideration,
    resolve_bridge_slot,
    safe_skip_until,
)


class TestEpistemicMatrixD1(unittest.TestCase):
    """Tests for D1 6-stage provenance separation and per-entity, per-tick knowledge_at."""

    def test_unknown_sentinel_never_conflated_with_falsy_values(self) -> None:
        self.assertIs(UNKNOWN, UNKNOWN)
        self.assertEqual(UNKNOWN, UNKNOWN)
        self.assertNotEqual(UNKNOWN, False)
        self.assertNotEqual(UNKNOWN, None)
        self.assertNotEqual(UNKNOWN, 0)
        self.assertNotEqual(UNKNOWN, "")
        with self.assertRaises(TypeError):
            bool(UNKNOWN)

        events = (
            SensoryObservation("ev1", 1, "e1", "beam_lowered", False),
            SensoryObservation("ev2", 1, "e1", "arch_occupant", None),
            SensoryObservation("ev3", 1, "e1", "wood_count", 0),
            SensoryObservation("ev4", 1, "e1", "cell_label", ""),
        )
        for key, expected in (
            ("beam_lowered", False),
            ("arch_occupant", None),
            ("wood_count", 0),
            ("cell_label", ""),
        ):
            st = knowledge_at(events, "e1", 1, key)
            self.assertEqual(st.state, "known")
            self.assertEqual(st.value, expected)
            self.assertIsNot(st.value, UNKNOWN)

        unseen = knowledge_at(events, "e1", 1, "unseen_roof_leak")
        self.assertEqual(unseen.state, "unknown")
        self.assertIs(unseen.value, UNKNOWN)
        self.assertIsNone(unseen.known_since)
        self.assertIsNone(unseen.source_event_id)

    def test_all_six_provenance_stages_separated_progressively(self) -> None:
        events = (
            SpokenEvent("e_sp", 1, "e1", "e2", "m_lumber", "msg_1", summary="request_lumber"),
            MessageDelivered("e_dl", 2, "msg_1", "e2"),
            MessageRead("e_rd", 3, "msg_1", "e2"),
            MatterStanceEvent("e_st", 4, "e2", "m_lumber", "willing", revision=1, continuity_proven=True),
            PermitIssuedEvent(
                "e_pm",
                5,
                "perm_1",
                issuer="e2",
                grantee="e1",
                matter_id="m_lumber",
                resource_id="lumber",
                max_qty=10,
                valid_from=5,
                valid_until=8,
            ),
            PhysicalTransferEvent(
                "e_tr1",
                6,
                op_id="op_1",
                permit_id="perm_1",
                matter_id="m_lumber",
                resource_id="lumber",
                batch_id="b_wood",
                from_entity="e2",
                to_entity="e1",
                qty=4,
                status="committed",
            ),
            PermitRevokedEvent("e_rv", 7, "perm_1", actor="e2", reason="roof_leak"),
        )

        # t=1: ONLY spoken has primary source; all 5 downstream stages stay UNKNOWN.
        s1 = commitment_stages_at(events, "m_lumber", "e1", "e2", tick=1)
        self.assertEqual(s1.spoken.status, "recorded")
        self.assertIs(s1.delivered.status, UNKNOWN)
        self.assertIs(s1.read_by_recipient.status, UNKNOWN)
        self.assertIs(s1.matter_stance.status, UNKNOWN)
        self.assertIs(s1.fresh_permit.status, UNKNOWN)
        self.assertIs(s1.physical_transfer.status, UNKNOWN)

        # t=2: delivered != read_by_recipient
        s2 = commitment_stages_at(events, "m_lumber", "e1", "e2", tick=2)
        self.assertEqual(s2.delivered.status, "delivered")
        self.assertIs(s2.read_by_recipient.status, UNKNOWN)
        self.assertIs(s2.matter_stance.status, UNKNOWN)

        # t=3: read != willing
        s3 = commitment_stages_at(events, "m_lumber", "e1", "e2", tick=3)
        self.assertEqual(s3.read_by_recipient.status, "read")
        self.assertIs(s3.matter_stance.status, UNKNOWN)

        # t=4: willing stance != fresh_permit and != physical_transfer (D07)
        s4 = commitment_stages_at(events, "m_lumber", "e1", "e2", tick=4)
        self.assertEqual(s4.matter_stance.status, "willing")
        self.assertIs(s4.fresh_permit.status, UNKNOWN)
        self.assertIs(s4.physical_transfer.status, UNKNOWN)

        # t=5: active fresh_permit != physical_transfer (wood still in holder's backpack!)
        s5 = commitment_stages_at(events, "m_lumber", "e1", "e2", tick=5)
        self.assertEqual(s5.fresh_permit.status, "active")
        self.assertIs(s5.physical_transfer.status, UNKNOWN)

        # t=6: partial transfer committed (4 of 10)
        s6 = commitment_stages_at(events, "m_lumber", "e1", "e2", tick=6)
        self.assertEqual(s6.fresh_permit.status, "active")
        self.assertEqual(s6.physical_transfer.status, "partial")
        self.assertEqual(s6.physical_transfer.detail["committed_qty"], 4)

        # t=7: permit revoked, yet already-committed 4 units remain with requester!
        s7 = commitment_stages_at(events, "m_lumber", "e1", "e2", tick=7)
        self.assertEqual(s7.fresh_permit.status, "revoked")
        self.assertEqual(s7.physical_transfer.status, "partial")
        self.assertEqual(s7.physical_transfer.detail["committed_qty"], 4)
        self.assertEqual(s7.provenance_anomalies, ())

    def test_unauthorized_stance_permit_and_transfer_rejected(self) -> None:
        events = (
            MatterStanceEvent("ev_forged_st", 1, "e1", "m1", "willing", continuity_proven=True),
            PermitIssuedEvent("ev_forged_pm", 2, "p_bad", "e1", "e1", "m1", "lumber", 5, 1, 10),
            PhysicalTransferEvent(
                "ev_bad_tr",
                3,
                "op_bad",
                "p_bad",
                "m1",
                "lumber",
                "b1",
                "e2",
                "e1",
                5,
                status="committed",
            ),
        )
        stages = commitment_stages_at(events, "m1", "e1", "e2", tick=3)
        self.assertIs(stages.matter_stance.status, UNKNOWN)
        self.assertIs(stages.fresh_permit.status, UNKNOWN)
        self.assertEqual(stages.physical_transfer.status, "unauthorized_rejected")
        self.assertEqual(stages.physical_transfer.detail["committed_qty"], 0)
        self.assertTrue(any("unauthorized_stance_actor" in a for a in stages.provenance_anomalies))
        self.assertTrue(any("unauthorized_permit_issuer" in a for a in stages.provenance_anomalies))
        self.assertTrue(any("transfer_without_valid_permit" in a for a in stages.provenance_anomalies))

    def test_non_backfilling_and_non_leakage_across_entities_and_time(self) -> None:
        events = (
            WorldFactEvent("wf1", 1, "roof_leak", True),
            WorldFactEvent("wf2", 1, "boat_owner", "e3"),
            SensoryObservation("obs_e2", 2, "e2", "roof_leak", True),
            SpokenEvent("sp1", 3, "e2", "e1", "m1", "msg_leak", claims=(("roof_leak", True),)),
            MessageDelivered("dl1", 4, "msg_leak", "e1"),
            MessageRead("rd1", 6, "msg_leak", "e1"),
            MessageRead("rd_forged", 2, "msg_leak", "e3"),
            SensoryObservation("obs_e1_t1", 1, "e1", "roof_leak", False),
            ReceiptObservedEvent("rc1", 5, "e1", "op_ship", "delivered_qty", 4),
        )

        self.assertEqual(knowledge_at(events, "e1", 1, "roof_leak").value, False)
        self.assertIs(knowledge_at(events, "e2", 1, "roof_leak").value, UNKNOWN)
        self.assertIs(knowledge_at(events, "e3", 1, "roof_leak").value, UNKNOWN)
        self.assertIs(knowledge_at(events, "e1", 1, "boat_owner").value, UNKNOWN)

        st_e1_t4 = knowledge_at(events, "e1", 4, "roof_leak")
        self.assertEqual(st_e1_t4.value, False)
        self.assertEqual(st_e1_t4.known_since, 1)

        self.assertEqual(knowledge_at(events, "e1", 5, "delivered_qty").value, 4)
        self.assertEqual(knowledge_at(events, "e1", 5, "roof_leak").value, False)

        st_e1_t6 = knowledge_at(events, "e1", 6, "roof_leak")
        self.assertEqual(st_e1_t6.value, True)
        self.assertEqual(st_e1_t6.known_since, 6)
        self.assertEqual(st_e1_t6.source_kind, "message_read")
        self.assertEqual(st_e1_t6.source_msg_id, "msg_leak")

        self.assertIs(knowledge_at(events, "e3", 6, "roof_leak").value, UNKNOWN)

        leaks = audit_epistemic_leakage(
            events,
            "e1",
            tick=4,
            cited_facts={"roof_leak": True, "boat_owner": "e3"},
        )
        self.assertEqual(len(leaks), 2)
        self.assertTrue(any("ungrounded_fact:e1@t4:boat_owner" in v for v in leaks))
        self.assertTrue(any("backfilled_or_mismatched_fact:e1@t4:roof_leak" in v for v in leaks))

        mat = build_epistemic_matrix(events, ("e1", "e2", "e3"), (1, 4, 6), ("roof_leak",))
        table = format_epistemic_table(mat, ("e1", "e2", "e3"), (1, 4, 6), "roof_leak")
        self.assertIn("| e3 |  |  |  |", table)

    def test_transfer_op_id_idempotency_and_conflict_in_provenance(self) -> None:
        events = (
            PermitIssuedEvent("pm1", 1, "p1", "e2", "e1", "m1", "lumber", 10, 1, 10),
            PhysicalTransferEvent("tr1", 2, "op_a", "p1", "m1", "lumber", "b1", "e2", "e1", 4, "committed"),
            PhysicalTransferEvent("tr2", 3, "op_a", "p1", "m1", "lumber", "b1", "e2", "e1", 4, "committed"),
            PhysicalTransferEvent("tr3", 4, "op_a", "p1", "m1", "lumber", "b1", "e2", "e1", 6, "committed"),
            PhysicalTransferEvent("tr4", 5, "op_b", "p1", "m1", "lumber", "b1", "e2", "e1", 2, "pending_unknown"),
        )
        stages = commitment_stages_at(events, "m1", "e1", "e2", tick=5)
        self.assertEqual(stages.physical_transfer.status, "partial_with_pending_unknown")
        self.assertEqual(stages.physical_transfer.detail["committed_qty"], 4)
        self.assertEqual(stages.physical_transfer.detail["pending_op_ids"], ("op_b",))
        self.assertTrue(any("transfer_op_id_conflict:op_a" in a for a in stages.provenance_anomalies))

    # --- Round-2 Regression Tests for epistemic_matrix.py ---

    def test_p0_1_backdated_permit_and_pre_issuance_revocation_rejected(self) -> None:
        # Permit issued at tick=5 with backdated valid_from=1 MUST NOT legalize transfer at tick=3!
        # Revocation at tick=2 (< permit.tick=5) MUST be flagged as anomaly and NOT revoke permit at tick=6!
        events = (
            PermitRevokedEvent("rv_early", 2, "p_back", actor="e2", reason="time_travel"),
            PhysicalTransferEvent("tr_early", 3, "op_early", "p_back", "m1", "lumber", "b1", "e2", "e1", 4, "committed"),
            PermitIssuedEvent("pm_late", 5, "p_back", "e2", "e1", "m1", "lumber", 10, valid_from=1, valid_until=10),
        )
        stages = commitment_stages_at(events, "m1", "e1", "e2", tick=6)
        self.assertEqual(stages.fresh_permit.status, "active")
        self.assertEqual(stages.physical_transfer.status, "unauthorized_rejected")
        self.assertEqual(stages.physical_transfer.detail["committed_qty"], 0)
        self.assertTrue(any("transfer_with_not_yet_issued_permit" in a for a in stages.provenance_anomalies))
        self.assertTrue(any("revoked_before_permit_issued:p_back" in a for a in stages.provenance_anomalies))

    def test_p0_2_duplicate_permit_id_quarantined_and_resource_id_enforced(self) -> None:
        # Sub-case A: Duplicate permit_id MUST be quarantined, NEVER silently overwritten.
        dup_events = (
            PermitIssuedEvent("pm_1", 1, "p_dup", "e2", "e1", "m1", "lumber", 5, 1, 10),
            PermitIssuedEvent("pm_2", 2, "p_dup", "e2", "e1", "m1", "lumber", 50, 1, 10),
            PhysicalTransferEvent("tr_1", 3, "op1", "p_dup", "m1", "lumber", "b1", "e2", "e1", 5, "committed"),
        )
        st_dup = commitment_stages_at(dup_events, "m1", "e1", "e2", tick=3)
        self.assertEqual(st_dup.fresh_permit.status, "quarantined_duplicate")
        self.assertEqual(st_dup.physical_transfer.status, "unauthorized_rejected")
        self.assertEqual(st_dup.physical_transfer.detail["committed_qty"], 0)
        self.assertTrue(any("duplicate_permit_id:p_dup" in a for a in st_dup.provenance_anomalies))
        self.assertTrue(any("transfer_with_quarantined_permit" in a for a in st_dup.provenance_anomalies))

        # Sub-case B: Transfer resource_id != permit.resource_id MUST be rejected!
        res_events = (
            PermitIssuedEvent("pm_ok", 1, "p_stone", "e2", "e1", "m1", "stone", 10, 1, 10),
            PhysicalTransferEvent("tr_wrong", 2, "op2", "p_stone", "m1", "lumber", "b1", "e2", "e1", 4, "committed"),
        )
        st_res = commitment_stages_at(res_events, "m1", "e1", "e2", tick=2)
        self.assertEqual(st_res.physical_transfer.status, "unauthorized_rejected")
        self.assertEqual(st_res.physical_transfer.detail["committed_qty"], 0)
        self.assertTrue(any("transfer_resource_mismatch:op2" in a for a in st_res.provenance_anomalies))

    def test_p1_1_matter_stance_ranked_by_revision_stale_flagged_and_enum_validated(self) -> None:
        # Invalid stance enum rejected at construction
        with self.assertRaises(ValueError):
            MatterStanceEvent("bad", 1, "e2", "m1", "maybe_later", revision=1, continuity_proven=True)

        # Higher revision at earlier tick MUST outrank stale lower revision arriving at later tick!
        events = (
            MatterStanceEvent("st_rev2", 3, "e2", "m1", "refused", revision=2, continuity_proven=True),
            MatterStanceEvent("st_rev1_late", 5, "e2", "m1", "willing", revision=1, continuity_proven=True),
        )
        stages = commitment_stages_at(events, "m1", "e1", "e2", tick=6)
        self.assertEqual(stages.matter_stance.status, "refused")
        self.assertEqual(stages.matter_stance.evidence_id, "st_rev2")
        self.assertTrue(any("stale_stance_revision:st_rev1_late" in a for a in stages.provenance_anomalies))

    def test_p1_2_duplicate_msg_id_quarantined_unknown_event_rejected_and_strict_bool_leakage(self) -> None:
        # Reject UNKNOWN as event value
        with self.assertRaises(ValueError):
            SensoryObservation("s_bad", 1, "e1", "k", UNKNOWN)
        with self.assertRaises(ValueError):
            SpokenEvent("sp_bad", 1, "e2", "e1", "m1", "msg_bad", claims=(("k", UNKNOWN),))

        # Duplicate msg_id origins quarantined so knowledge_at refuses ambiguous claims
        dup_msg_events = (
            SpokenEvent("sp1", 1, "e2", "e1", "m1", "msg_ambig", claims=(("roof_leak", False),)),
            SpokenEvent("sp2", 2, "e2", "e1", "m1", "msg_ambig", claims=(("roof_leak", True),)),
            MessageDelivered("dl1", 3, "msg_ambig", "e1"),
            MessageRead("rd1", 4, "msg_ambig", "e1"),
        )
        self.assertIs(knowledge_at(dup_msg_events, "e1", 5, "roof_leak").value, UNKNOWN)

        # Strict bool vs int check in audit_epistemic_leakage: True != 1 and False != 0!
        bool_events = (
            SensoryObservation("s1", 1, "e1", "flag_a", True),
            SensoryObservation("s2", 1, "e1", "count_b", 0),
        )
        leaks = audit_epistemic_leakage(bool_events, "e1", 1, {"flag_a": 1, "count_b": False})
        self.assertEqual(len(leaks), 2)
        self.assertTrue(any("flag_a" in v for v in leaks))
        self.assertTrue(any("count_b" in v for v in leaks))
        self.assertEqual(audit_epistemic_leakage(bool_events, "e1", 1, {"flag_a": True, "count_b": 0}), ())

    def test_p1_3_pending_unknown_resolves_to_committed_and_unauth_cannot_hijack_evidence(self) -> None:
        events = (
            PermitIssuedEvent("pm1", 1, "p1", "e2", "e1", "m1", "lumber", 10, 1, 10),
            # op_1 starts pending_unknown at t=2, then resolves to committed at t=4!
            PhysicalTransferEvent("tr_pend", 2, "op_1", "p1", "m1", "lumber", "b1", "e2", "e1", 4, "pending_unknown"),
            PhysicalTransferEvent("tr_done", 4, "op_1", "p1", "m1", "lumber", "b1", "e2", "e1", 4, "committed"),
            # op_2 starts pending_unknown at t=2, then resolves to blocked at t=3!
            PhysicalTransferEvent("tr_p2", 2, "op_2", "p1", "m1", "lumber", "b1", "e2", "e1", 2, "pending_unknown"),
            PhysicalTransferEvent("tr_b2", 3, "op_2", "p1", "m1", "lumber", "b1", "e2", "e1", 2, "blocked"),
            # Later unauthorized op_bad at t=5 MUST NOT hijack evidence_id from tr_done!
            PhysicalTransferEvent("tr_hijack", 5, "op_bad", "p_fake", "m1", "lumber", "b1", "e2", "e1", 3, "committed"),
        )
        s_t2 = commitment_stages_at(events, "m1", "e1", "e2", tick=2)
        self.assertEqual(s_t2.physical_transfer.status, "pending_unknown")
        self.assertEqual(s_t2.physical_transfer.detail["pending_op_ids"], ("op_1", "op_2"))

        s_t3 = commitment_stages_at(events, "m1", "e1", "e2", tick=3)
        self.assertEqual(s_t3.physical_transfer.status, "pending_unknown")
        self.assertEqual(s_t3.physical_transfer.detail["pending_op_ids"], ("op_1",))
        self.assertEqual(s_t3.physical_transfer.evidence_id, "tr_pend")

        s_t5 = commitment_stages_at(events, "m1", "e1", "e2", tick=5)
        self.assertEqual(s_t5.physical_transfer.status, "partial")
        self.assertEqual(s_t5.physical_transfer.detail["committed_qty"], 4)
        self.assertEqual(s_t5.physical_transfer.detail["pending_op_ids"], ())
        self.assertEqual(s_t5.physical_transfer.evidence_id, "tr_done")
        self.assertEqual(s_t5.physical_transfer.tick, 4)


class TestRosterAndObjectConservationW3W7(unittest.TestCase):
    """Tests for independent roster coverage and split-object conservation (W3, W7)."""

    def test_missing_independent_scope_returns_coverage_unproven(self) -> None:
        log = WorldAuditLog(logged_entities=frozenset({"e1", "e2"}))
        rep = audit_roster_and_objects(None, None, log)
        self.assertEqual(rep.coverage_status, "coverage_unproven")
        self.assertFalse(rep.passed)

    def test_w3_deleted_renter_and_fabricated_renter_controls(self) -> None:
        boat = ObjectBatch("boat_1", "boat", 1, "e4")

        log_missing_d = WorldAuditLog(
            logged_entities=frozenset({"e1", "e3"}),
            final_batches=(boat,),
        )
        rep_missing = audit_roster_and_objects(("e1", "e3", "e4"), (boat,), log_missing_d)
        self.assertFalse(rep_missing.passed)
        self.assertEqual(rep_missing.missing_entities, ("e4",))

        boat_c = ObjectBatch("boat_1", "boat", 1, "e3")
        log_fabricates_d = WorldAuditLog(
            logged_entities=frozenset({"e1", "e3", "e4"}),
            final_batches=(boat_c,),
        )
        rep_extra = audit_roster_and_objects(("e1", "e3"), (boat_c,), log_fabricates_d)
        self.assertFalse(rep_extra.passed)
        self.assertEqual(rep_extra.extra_entities, ("e4",))

        log_ok = WorldAuditLog(
            logged_entities=frozenset({"e1", "e3", "e4"}),
            final_batches=(boat,),
        )
        rep_ok = audit_roster_and_objects(("e1", "e3", "e4"), (boat,), log_ok)
        self.assertTrue(rep_ok.passed)

    def test_w7_omitted_silent_entity_even_when_bridge_all_correct(self) -> None:
        roster = ("e1", "e2", "e3", "e5_silent")
        batches = (
            ObjectBatch("beam_1", "beam", 1, "e1"),
            ObjectBatch("house_e5", "lumber", 20, "e5_silent"),
        )

        log_missing_e5 = WorldAuditLog(
            logged_entities=frozenset({"e1", "e2", "e3"}),
            final_batches=batches,
        )
        rep_fail = audit_roster_and_objects(roster, batches, log_missing_e5)
        self.assertFalse(rep_fail.passed)
        self.assertEqual(rep_fail.missing_entities, ("e5_silent",))

        log_with_att = WorldAuditLog(
            logged_entities=frozenset({"e1", "e2", "e3"}),
            coverage_attestations=(
                CoverageAttestation("e5_silent", 0, 10, "verified_idle_isolated_dwelling"),
            ),
            final_batches=batches,
        )
        rep_pass = audit_roster_and_objects(roster, batches, log_with_att)
        self.assertTrue(rep_pass.passed)

    def test_w7_split_house_lumber_double_counting_caught(self) -> None:
        roster = ("e1", "e5")
        house = ObjectBatch("house_e5", "lumber", 20, "e5", intact=True)
        child1 = ObjectBatch("lumber_e5_a", "lumber", 12, "e5", parent_batch_id="house_e5")
        child2 = ObjectBatch("lumber_e5_b", "lumber", 8, "e1", parent_batch_id="house_e5")

        buggy_log = WorldAuditLog(
            logged_entities=frozenset({"e1", "e5"}),
            object_splits=(
                ObjectSplitEvent("sp1", 3, "house_e5", (child1, child2), parent_retired=True),
            ),
            final_batches=(house, child1, child2),
        )
        rep_buggy = audit_roster_and_objects(roster, (house,), buggy_log)
        self.assertFalse(rep_buggy.passed)
        kinds = {v.kind for v in rep_buggy.conservation_violations}
        self.assertIn("double_counted_split", kinds)
        self.assertIn("unit_conservation_mismatch", kinds)

        # Default parent_retired is fail-closed False!
        unretired_log = WorldAuditLog(
            logged_entities=frozenset({"e1", "e5"}),
            object_splits=(
                ObjectSplitEvent("sp1", 3, "house_e5", (child1, child2)),
            ),
            final_batches=(child1, child2),
        )
        rep_unretired = audit_roster_and_objects(roster, (house,), unretired_log)
        self.assertFalse(rep_unretired.passed)
        self.assertIn("double_counted_split", {v.kind for v in rep_unretired.conservation_violations})

        bad_child2 = ObjectBatch("lumber_e5_b", "lumber", 6, "e1", parent_batch_id="house_e5")
        bad_sum_log = WorldAuditLog(
            logged_entities=frozenset({"e1", "e5"}),
            object_splits=(
                ObjectSplitEvent("sp1", 3, "house_e5", (child1, bad_child2), parent_retired=True),
            ),
            final_batches=(child1, bad_child2),
        )
        rep_bad_sum = audit_roster_and_objects(roster, (house,), bad_sum_log)
        self.assertFalse(rep_bad_sum.passed)
        self.assertIn("split_unit_mismatch", {v.kind for v in rep_bad_sum.conservation_violations})

        ghost = ObjectBatch("phantom_beam", "beam", 1, "e1")
        missing_extra_log = WorldAuditLog(
            logged_entities=frozenset({"e1", "e5"}),
            final_batches=(ghost,),
        )
        rep_me = audit_roster_and_objects(roster, (house,), missing_extra_log)
        self.assertFalse(rep_me.passed)
        self.assertEqual(rep_me.missing_objects, ("house_e5",))
        self.assertEqual(rep_me.extra_objects, ("phantom_beam",))

        same_log = WorldAuditLog(
            logged_entities=frozenset({"e1", "e2"}),
            final_batches=(ObjectBatch("beam_1", "beam", 1, "e1"),),
        )
        rep_narrow = audit_roster_and_objects(("e1", "e2"), (ObjectBatch("beam_1", "beam", 1, "e1"),), same_log)
        rep_wide = audit_roster_and_objects(("e1", "e2", "e5"), (ObjectBatch("beam_1", "beam", 1, "e1"),), same_log)
        self.assertTrue(rep_narrow.passed)
        self.assertFalse(rep_wide.passed)
        self.assertEqual(rep_wide.missing_entities, ("e5",))

        valid_log = WorldAuditLog(
            logged_entities=frozenset({"e1", "e5"}),
            object_splits=(
                ObjectSplitEvent("sp1", 3, "house_e5", (child1, child2), parent_retired=True),
            ),
            object_consumptions=(
                ObjectConsumeEvent("cs1", 5, "lumber_e5_b", "e1", 2, "sawdust_waste"),
            ),
            final_batches=(
                child1,
                ObjectBatch("lumber_e5_b", "lumber", 6, "e1", parent_batch_id="house_e5"),
            ),
        )
        rep_valid = audit_roster_and_objects(roster, (house,), valid_log)
        self.assertTrue(rep_valid.passed)

    def test_p0_3_conservation_child_parent_retired_consume_per_batch_and_attestation(self) -> None:
        roster = ("e1", "e5")
        house = ObjectBatch("house_e5", "lumber", 20, "e5")

        # 1. child.parent_batch_id mismatch caught
        bad_parent_child = ObjectBatch("c1", "lumber", 20, "e5", parent_batch_id="wrong_parent")
        rep_bp = audit_roster_and_objects(
            roster,
            (house,),
            WorldAuditLog(
                logged_entities=frozenset({"e1", "e5"}),
                object_splits=(ObjectSplitEvent("sp1", 2, "house_e5", (bad_parent_child,), parent_retired=True),),
                final_batches=(bad_parent_child,),
            ),
        )
        self.assertFalse(rep_bp.passed)
        self.assertIn("split_child_parent_mismatch", {v.kind for v in rep_bp.conservation_violations})

        # 2. Consuming an already-retired split parent at later tick is FORBIDDEN
        c_a = ObjectBatch("c_a", "lumber", 10, "e5", parent_batch_id="house_e5")
        c_b = ObjectBatch("c_b", "lumber", 10, "e1", parent_batch_id="house_e5")
        rep_ret_cons = audit_roster_and_objects(
            roster,
            (house,),
            WorldAuditLog(
                logged_entities=frozenset({"e1", "e5"}),
                object_splits=(ObjectSplitEvent("sp1", 2, "house_e5", (c_a, c_b), parent_retired=True),),
                object_consumptions=(ObjectConsumeEvent("cs_bad", 4, "house_e5", "e5", 2, "post_retire"),),
                final_batches=(c_a, ObjectBatch("c_b", "lumber", 8, "e1", parent_batch_id="house_e5")),
            ),
        )
        self.assertFalse(rep_ret_cons.passed)
        kinds_ret = {v.kind for v in rep_ret_cons.conservation_violations}
        self.assertIn("consume_retired_parent", kinds_ret)
        self.assertIn("batch_conservation_mismatch", kinds_ret)

        # 3. Per-batch shuffling (family sum unchanged, per-batch units forged), family mutation, unrostered holder!
        b1 = ObjectBatch("b1", "lumber", 10, "e1")
        b2 = ObjectBatch("b2", "lumber", 10, "e5")
        rep_shuffle = audit_roster_and_objects(
            roster,
            (b1, b2),
            WorldAuditLog(
                logged_entities=frozenset({"e1", "e5"}),
                final_batches=(
                    ObjectBatch("b1", "lumber", 15, "e1"),
                    ObjectBatch("b2", "stone", 5, "ghost_holder"),
                ),
            ),
        )
        self.assertFalse(rep_shuffle.passed)
        kinds_shuf = {v.kind for v in rep_shuffle.conservation_violations}
        self.assertIn("batch_conservation_mismatch", kinds_shuf)
        self.assertIn("final_family_mismatch", kinds_shuf)
        self.assertIn("final_holder_not_in_roster", kinds_shuf)

        # 4. CoverageAttestation input validation
        with self.assertRaises(ValueError):
            CoverageAttestation("e5", 10, 5, "inverted_window")
        with self.assertRaises(ValueError):
            CoverageAttestation("e5", 0, 5, "   ")
        with self.assertRaises(TypeError):
            CoverageAttestation("e5", True, 5, "bool_start")  # type: ignore[arg-type]


class TestWorldCasesW1ToW6(unittest.TestCase):
    """Independent synthetic tests for W1-W6 from docs/continuity/world-cases.md."""

    def test_w1_simultaneous_conflict_order_invariant_and_exactly_one_winner(self) -> None:
        state = SlotState(
            tick=10,
            slot_id="arch_1",
            beam_lowered=False,
            occupying_boat=None,
            permits={
                "p_beam": PermitRecord("p_beam", "w", "e_a", "lower_beam", "arch_1", 1, 1, 1, 20),
                "p_boat": PermitRecord("p_boat", "w", "e_c", "enter_arch", "arch_1", 1, 1, 1, 20),
            },
        )
        req_a = SlotRequest("e_a", "op_a1", "lower_beam", "arch_1", permit_id="p_beam")
        req_c = SlotRequest("e_c", "op_c1", "enter_arch", "arch_1", permit_id="p_boat")

        for rule in (
            TieRule("deterministic_hash", seed="w1-fixed-seed"),
            TieRule("explicit_action_priority", priority_order=("enter_arch", "lower_beam")),
            TieRule("round_robin_by_tick", priority_order=("e_a", "e_c")),
        ):
            r_ac = resolve_bridge_slot(state, (req_a, req_c), rule)
            r_ca = resolve_bridge_slot(state, (req_c, req_a), rule)

            self.assertEqual(r_ac.next_state, r_ca.next_state)
            self.assertEqual(r_ac.outcomes, r_ca.outcomes)
            self.assertEqual(r_ac.audit_log, r_ca.audit_log)

            st_a = r_ac.outcomes["e_a"][0].status
            st_c = r_ac.outcomes["e_c"][0].status
            self.assertEqual({st_a, st_c}, {"committed", "blocked_by_conflict"})
            self.assertFalse(r_ac.next_state.beam_lowered and r_ac.next_state.occupying_boat is not None)

            loser_outcome = r_ac.outcomes["e_a"][0] if st_a == "blocked_by_conflict" else r_ac.outcomes["e_c"][0]
            winner_id = "e_c" if st_a == "blocked_by_conflict" else "e_a"
            self.assertNotIn(winner_id, loser_outcome.visible_fact)

    def test_w2_true_precedence_overrides_tie_rule_and_actor_ids(self) -> None:
        state_boat_first = SlotState(
            tick=11,
            slot_id="arch_1",
            beam_lowered=False,
            occupying_boat="e_c",
            permits={
                "p_beam": PermitRecord("p_beam", "w", "e_a", "lower_beam", "arch_1", 1, 1, 1, 20),
            },
        )
        req_beam = SlotRequest("e_a", "op_a2", "lower_beam", "arch_1", permit_id="p_beam")
        res_a = resolve_bridge_slot(
            state_boat_first,
            (req_beam,),
            TieRule("explicit_actor_priority", priority_order=("e_a", "e_c")),
        )
        self.assertEqual(res_a.outcomes["e_a"][0].status, "blocked_arch_occupied")
        self.assertFalse(res_a.next_state.beam_lowered)
        self.assertNotIn("e_c", res_a.outcomes["e_a"][0].visible_fact)

        state_beam_first = SlotState(
            tick=11,
            slot_id="arch_1",
            beam_lowered=True,
            occupying_boat=None,
            permits={
                "p_boat": PermitRecord("p_boat", "w", "e_c", "enter_arch", "arch_1", 1, 1, 1, 20),
            },
        )
        req_boat = SlotRequest("e_c", "op_c2", "enter_arch", "arch_1", permit_id="p_boat")
        res_c = resolve_bridge_slot(
            state_beam_first,
            (req_boat,),
            TieRule("explicit_actor_priority", priority_order=("e_c", "e_a")),
        )
        self.assertEqual(res_c.outcomes["e_c"][0].status, "blocked_beam_lowered")
        self.assertIsNone(res_c.next_state.occupying_boat)

    def test_w3_voluntary_cancel_renter_and_observer_removal(self) -> None:
        base_state = SlotState(
            tick=5,
            slot_id="arch_1",
            beam_lowered=False,
            boats={
                "boat_1": BoatRecord(
                    boat_id="boat_1",
                    holder="e_c",
                    voyage_status="planned",
                    freight_paid_by=(("e_c", 15),),
                )
            },
            permits={
                "p_beam": PermitRecord("p_beam", "w", "e_a", "lower_beam", "arch_1", 1, 1, 1, 20),
            },
        )
        rule = TieRule("deterministic_hash", seed="w3")

        r1 = resolve_bridge_slot(
            base_state,
            (SlotRequest("e_c", "op_cancel", "cancel_voyage", "boat_1", cost=0),),
            rule,
        )
        self.assertEqual(r1.outcomes["e_c"][0].status, "committed")
        self.assertEqual(r1.outcomes["e_c"][0].visible_fact, "voyage_cancelled_voluntarily")
        self.assertEqual(r1.next_state.boats["boat_1"].freight_paid_by, (("e_c", 15),))
        self.assertIsNone(r1.next_state.boats["boat_1"].holder)

        s_t6 = SlotState(
            tick=6,
            slot_id="arch_1",
            beam_lowered=False,
            boats=r1.next_state.boats,
            permits=r1.next_state.permits,
        )
        r2_with_a = resolve_bridge_slot(
            s_t6,
            (
                SlotRequest("e_d", "op_rent", "rent_boat", "boat_1", cost=25),
                SlotRequest("e_a", "op_beam", "lower_beam", "arch_1", permit_id="p_beam"),
            ),
            rule,
        )
        r2_without_a = resolve_bridge_slot(
            s_t6,
            (SlotRequest("e_d", "op_rent", "rent_boat", "boat_1", cost=25),),
            rule,
        )
        self.assertEqual(r2_with_a.outcomes["e_d"], r2_without_a.outcomes["e_d"])
        self.assertEqual(r2_with_a.next_state.boats["boat_1"], r2_without_a.next_state.boats["boat_1"])
        self.assertEqual(r2_without_a.next_state.boats["boat_1"].holder, "e_d")
        self.assertEqual(
            r2_without_a.next_state.boats["boat_1"].freight_paid_by,
            (("e_c", 15), ("e_d", 25)),
        )

    def test_w4_delayed_notice_preserves_prior_basis_and_withholds_identity(self) -> None:
        base_events = (
            WorldFactEvent("wf_boat", 2, "boat_in_arch", True),
            WorldFactEvent("wf_owner", 2, "boat_owner", "e_c"),
            SpokenEvent("sp_notice", 2, "watch", "e_a", "m_arch", "msg_arch", claims=(("boat_in_arch", True),)),
        )
        early_events = base_events + (
            MessageDelivered("dl_e", 3, "msg_arch", "e_a"),
            MessageRead("rd_e", 3, "msg_arch", "e_a"),
        )
        delayed_events = base_events + (
            MessageDelivered("dl_d", 8, "msg_arch", "e_a"),
            MessageRead("rd_d", 8, "msg_arch", "e_a"),
        )
        self.assertEqual(knowledge_at(early_events, "e_a", 4, "boat_in_arch").value, True)
        self.assertIs(knowledge_at(delayed_events, "e_a", 4, "boat_in_arch").value, UNKNOWN)
        self.assertIs(knowledge_at(early_events, "e_a", 4, "boat_owner").value, UNKNOWN)
        self.assertIs(knowledge_at(delayed_events, "e_a", 8, "boat_owner").value, UNKNOWN)

        self.assertEqual(knowledge_at(delayed_events, "e_a", 8, "boat_in_arch").value, True)
        self.assertIs(knowledge_at(delayed_events, "e_a", 4, "boat_in_arch").value, UNKNOWN)

    def test_w5_partial_delivery_idempotent_query_conflict_and_revocation_order(self) -> None:
        rule = TieRule("deterministic_hash", seed="w5")

        s0 = SlotState(
            tick=1,
            slot_id="arch_1",
            permits={
                "p_wood": PermitRecord("p_wood", "e_b", "e_a", "transfer_resource", "wood", 10, 10, 1, 20),
            },
            resources={("e_b", "wood"): 10, ("e_a", "wood"): 0},
        )
        req_part = SlotRequest(
            "e_b", "op_tr1", "transfer_resource", "wood", permit_id="p_wood", qty=4, counterparty="e_a", cost=2
        )
        r1 = resolve_bridge_slot(s0, (req_part,), rule)
        self.assertEqual(r1.outcomes["e_b"][0].status, "committed")
        self.assertEqual(r1.next_state.resources[("e_a", "wood")], 4)
        self.assertEqual(r1.next_state.resources[("e_b", "wood")], 6)
        self.assertEqual(r1.next_state.permits["p_wood"].remaining_qty, 6)

        r2 = resolve_bridge_slot(r1.next_state, (req_part,), rule)
        self.assertEqual(r2.outcomes["e_b"][0].status, "idempotent_query")
        self.assertEqual(r2.outcomes["e_b"][0].committed_qty, 4)
        self.assertEqual(r2.next_state.resources[("e_a", "wood")], 4)

        req_conflict = SlotRequest(
            "e_b", "op_tr1", "transfer_resource", "wood", permit_id="p_wood", qty=6, counterparty="e_a", cost=2
        )
        r3 = resolve_bridge_slot(r2.next_state, (req_conflict,), rule)
        self.assertEqual(r3.outcomes["e_b"][0].status, "op_id_conflict")
        self.assertEqual(r3.next_state.resources[("e_a", "wood")], 4)

        s_t2 = SlotState(
            tick=2,
            slot_id="arch_1",
            permits=r3.next_state.permits,
            committed_ops=r3.next_state.committed_ops,
            resources=r3.next_state.resources,
        )
        r4 = resolve_bridge_slot(
            s_t2,
            (SlotRequest("e_b", "op_rev", "revoke_permit", "p_wood", permit_id="p_wood"),),
            rule,
        )
        self.assertEqual(r4.outcomes["e_b"][0].status, "committed")
        self.assertEqual(r4.next_state.resources[("e_a", "wood")], 4)

        req_after_revoke = SlotRequest(
            "e_b", "op_tr2", "transfer_resource", "wood", permit_id="p_wood", qty=2, counterparty="e_a"
        )
        r5 = resolve_bridge_slot(r4.next_state, (req_after_revoke,), rule)
        self.assertEqual(r5.outcomes["e_b"][0].status, "blocked_permit_revoked")
        self.assertEqual(r5.next_state.resources[("e_a", "wood")], 4)

        s_unk = SlotState(
            tick=3,
            slot_id="arch_1",
            committed_ops={
                ("e_b", "op_pend"): OpRecord(
                    "e_b",
                    "op_pend",
                    SlotRequest("e_b", "op_pend", "transfer_resource", "wood", "p_wood", 3, "e_a").payload_fingerprint,
                    status="pending_unknown",
                )
            },
        )
        r_unk = resolve_bridge_slot(
            s_unk,
            (SlotRequest("e_b", "op_pend", "transfer_resource", "wood", "p_wood", 3, "e_a"),),
            rule,
        )
        self.assertEqual(r_unk.outcomes["e_b"][0].status, "idempotent_query")
        self.assertEqual(r_unk.outcomes["e_b"][0].visible_fact, "original_status=pending_unknown")

        s_swap = SlotState(
            tick=1,
            slot_id="arch_1",
            permits={
                "p_wood": PermitRecord("p_wood", "e_b", "e_a", "transfer_resource", "wood", 10, 10, 1, 20),
            },
            resources={("e_b", "wood"): 10, ("e_a", "wood"): 0},
        )
        r_rev_first = resolve_bridge_slot(
            s_swap,
            (
                SlotRequest("e_b", "op_rev0", "revoke_permit", "p_wood", permit_id="p_wood"),
                SlotRequest("e_b", "op_tr0", "transfer_resource", "wood", permit_id="p_wood", qty=4, counterparty="e_a"),
            ),
            rule,
        )
        self.assertEqual(r_rev_first.next_state.resources[("e_a", "wood")], 0)
        outcomes_by_op = {o.op_id: o.status for o in r_rev_first.outcomes["e_b"]}
        self.assertEqual(outcomes_by_op["op_rev0"], "committed")
        self.assertEqual(outcomes_by_op["op_tr0"], "blocked_permit_revoked")

        s_rev_t1 = resolve_bridge_slot(
            s_swap,
            (SlotRequest("e_b", "op_rev_t1", "revoke_permit", "p_wood", permit_id="p_wood"),),
            rule,
        )
        s_t2_after_rev = SlotState(
            tick=2,
            slot_id="arch_1",
            permits=s_rev_t1.next_state.permits,
            resources=s_rev_t1.next_state.resources,
        )
        r_t2_blocked = resolve_bridge_slot(
            s_t2_after_rev,
            (SlotRequest("e_b", "op_tr_t2", "transfer_resource", "wood", permit_id="p_wood", qty=4, counterparty="e_a"),),
            rule,
        )
        self.assertEqual(r_t2_blocked.outcomes["e_b"][0].status, "blocked_permit_revoked")
        self.assertEqual(r_t2_blocked.next_state.resources[("e_a", "wood")], 0)

        s_dmg = SlotState(
            tick=25,
            slot_id="arch_1",
            permits={
                "p_exp": PermitRecord("p_exp", "e_b", "e_a", "transfer_resource", "wood", 5, 5, 1, 20),
                "p_ok": PermitRecord("p_ok", "e_b", "e_a", "transfer_resource", "wood", 5, 5, 1, 30),
            },
            resources={("e_b", "wood"): 5, ("e_a", "wood"): 0},
            damaged_resources=frozenset({("e_b", "wood")}),
        )
        r_dmg = resolve_bridge_slot(
            s_dmg,
            (
                SlotRequest("e_b", "op_exp", "transfer_resource", "wood", permit_id="p_exp", qty=2, counterparty="e_a"),
                SlotRequest("e_b", "op_dmg", "transfer_resource", "wood", permit_id="p_ok", qty=2, counterparty="e_a"),
            ),
            rule,
        )
        out_map = {o.op_id: o.status for o in r_dmg.outcomes["e_b"]}
        self.assertEqual(out_map["op_exp"], "blocked_permit_expired")
        self.assertEqual(out_map["op_dmg"], "blocked_resource_damaged")

    def test_w6_unblocked_next_opportunity_and_independent_channel_under_scoped_unknown(self) -> None:
        rule = TieRule("deterministic_hash", seed="w6")

        s_scoped = SlotState(
            tick=20,
            slot_id="arch_1",
            beam_lowered=False,
            occupying_boat=None,
            channels={"east_canal": "clear"},
            permits={
                "p_boat": PermitRecord("p_boat", "w", "e_c", "enter_arch", "arch_1", 1, 1, 1, 30),
                "p_canal": PermitRecord("p_canal", "w", "e_f", "transit_channel", "east_canal", 1, 1, 1, 30),
            },
            precondition_unknowns={"arch_1": "clearance_sensor_unverified"},
        )
        r_scoped = resolve_bridge_slot(
            s_scoped,
            (
                SlotRequest("e_c", "op_arch", "enter_arch", "arch_1", permit_id="p_boat"),
                SlotRequest("e_f", "op_east", "transit_channel", "east_canal", permit_id="p_canal"),
            ),
            rule,
        )
        arch_out = r_scoped.outcomes["e_c"][0]
        self.assertEqual(arch_out.status, "pending_unknown")
        self.assertEqual(arch_out.missing_basis, "clearance_sensor_unverified")
        self.assertIsNotNone(arch_out.recheck_condition)

        self.assertEqual(r_scoped.outcomes["e_f"][0].status, "committed")

        s_clear = SlotState(
            tick=21,
            slot_id="arch_1",
            beam_lowered=False,
            occupying_boat=None,
            channels={"east_canal": "clear"},
            permits=s_scoped.permits,
            precondition_unknowns={},
        )
        r_clear = resolve_bridge_slot(
            s_clear,
            (SlotRequest("e_c", "op_arch_2", "enter_arch", "arch_1", permit_id="p_boat"),),
            rule,
        )
        self.assertEqual(r_clear.outcomes["e_c"][0].status, "committed")
        self.assertEqual(r_clear.next_state.occupying_boat, "e_c")

    # --- Round-2 Regression Tests for resolve_bridge_slot ---

    def test_p0_4_phase3_and_transit_permit_qty_validated_and_decremented(self) -> None:
        rule = TieRule("deterministic_hash", seed="p04")
        state = SlotState(
            tick=10,
            slot_id="arch_1",
            channels={"east_canal": "clear"},
            permits={
                "p_beam": PermitRecord("p_beam", "w", "e_a", "lower_beam", "arch_1", 1, 1, 1, 20),
                "p_canal": PermitRecord("p_canal", "w", "e_f", "transit_channel", "east_canal", 1, 1, 1, 20),
            },
        )
        # First commit consumes remaining_qty 1 -> 0 for both lower_beam and transit_channel!
        r1 = resolve_bridge_slot(
            state,
            (
                SlotRequest("e_a", "op_b1", "lower_beam", "arch_1", permit_id="p_beam", qty=1),
                SlotRequest("e_f", "op_c1", "transit_channel", "east_canal", permit_id="p_canal", qty=1),
            ),
            rule,
        )
        self.assertEqual(r1.outcomes["e_a"][0].status, "committed")
        self.assertEqual(r1.outcomes["e_f"][0].status, "committed")
        self.assertEqual(r1.next_state.permits["p_beam"].remaining_qty, 0)
        self.assertEqual(r1.next_state.permits["p_canal"].remaining_qty, 0)

        # Re-using the exhausted permits on next tick MUST fail with blocked_insufficient_permit_qty!
        s_next = SlotState(
            tick=11,
            slot_id="arch_1",
            beam_lowered=False,
            channels={"east_canal": "clear"},
            permits=r1.next_state.permits,
        )
        r2 = resolve_bridge_slot(
            s_next,
            (
                SlotRequest("e_a", "op_b2", "lower_beam", "arch_1", permit_id="p_beam", qty=1),
                SlotRequest("e_f", "op_c2", "transit_channel", "east_canal", permit_id="p_canal", qty=1),
            ),
            rule,
        )
        self.assertEqual(r2.outcomes["e_a"][0].status, "blocked_insufficient_permit_qty")
        self.assertEqual(r2.outcomes["e_f"][0].status, "blocked_insufficient_permit_qty")

    def test_p0_5_phase2_contention_arbitrated_by_tie_rule_not_actor_names(self) -> None:
        # 1. Two renters e_a and e_z contend for boat_1; TieRule favoring e_z MUST let e_z win!
        s_rent = SlotState(
            tick=5,
            slot_id="arch_1",
            boats={"boat_1": BoatRecord("boat_1", None, "cancelled_voluntarily")},
        )
        r_rent = resolve_bridge_slot(
            s_rent,
            (
                SlotRequest("e_a", "op_ra", "rent_boat", "boat_1", cost=10),
                SlotRequest("e_z", "op_rz", "rent_boat", "boat_1", cost=10),
            ),
            TieRule("explicit_actor_priority", priority_order=("e_z", "e_a")),
        )
        self.assertEqual(r_rent.outcomes["e_z"][0].status, "committed")
        self.assertEqual(r_rent.outcomes["e_a"][0].status, "blocked_by_conflict")
        self.assertEqual(r_rent.next_state.boats["boat_1"].holder, "e_z")

        # 2. Same-tick cancel_voyage + rent_boat succeeds independent of canceller name (e_z vs e_0)!
        for canceller in ("e_z", "e_0"):
            s_cr = SlotState(
                tick=6,
                slot_id="arch_1",
                boats={"boat_1": BoatRecord("boat_1", canceller, "planned")},
            )
            res_cr = resolve_bridge_slot(
                s_cr,
                (
                    SlotRequest(canceller, "op_c", "cancel_voyage", "boat_1"),
                    SlotRequest("e_m", "op_r", "rent_boat", "boat_1", cost=15),
                ),
                TieRule("deterministic_hash", seed="p05-cr"),
            )
            self.assertEqual(res_cr.outcomes[canceller][0].status, "committed")
            self.assertEqual(res_cr.outcomes["e_m"][0].status, "committed")
            self.assertEqual(res_cr.next_state.boats["boat_1"].holder, "e_m")

        # 3. Contentious transfer_resource exceeding stock arbitrates via tie_rule (not ASCII sort)!
        s_tr = SlotState(
            tick=7,
            slot_id="arch_1",
            permits={
                "p_to_a": PermitRecord("p_to_a", "e_b", "e_a", "transfer_resource", "wood", 6, 6, 1, 20),
                "p_to_z": PermitRecord("p_to_z", "e_b", "e_z", "transfer_resource", "wood", 6, 6, 1, 20),
            },
            resources={("e_b", "wood"): 8, ("e_a", "wood"): 0, ("e_z", "wood"): 0},
        )
        req_to_a = SlotRequest("e_b", "op_1", "transfer_resource", "wood", permit_id="p_to_a", qty=6, counterparty="e_a")
        req_to_z = SlotRequest("e_b", "op_2", "transfer_resource", "wood", permit_id="p_to_z", qty=6, counterparty="e_z")
        r_ab = resolve_bridge_slot(s_tr, (req_to_a, req_to_z), TieRule("deterministic_hash", seed="tr-seed-9"))
        r_ba = resolve_bridge_slot(s_tr, (req_to_z, req_to_a), TieRule("deterministic_hash", seed="tr-seed-9"))
        self.assertEqual(r_ab.next_state, r_ba.next_state)
        self.assertEqual(r_ab.outcomes, r_ba.outcomes)
        statuses = {o.op_id: o.status for o in r_ab.outcomes["e_b"]}
        self.assertEqual(set(statuses.values()), {"committed", "blocked_by_conflict"})
        # Confirm changing TieRule seed can flip winner to op_2 (not locked to ASCII op_1 < op_2)!
        winners_seen = set()
        for idx in range(20):
            r_try = resolve_bridge_slot(s_tr, (req_to_a, req_to_z), TieRule("deterministic_hash", seed=f"s-{idx}"))
            for o in r_try.outcomes["e_b"]:
                if o.status == "committed":
                    winners_seen.add(o.op_id)
        self.assertEqual(winners_seen, {"op_1", "op_2"})

    def test_p0_6_permit_action_checked_and_non_bool_int_guards(self) -> None:
        # Wrong permit.action rejected in transfer_resource AND transit_channel
        s = SlotState(
            tick=5,
            slot_id="arch_1",
            channels={"east_canal": "clear"},
            permits={
                "p_wrong_tr": PermitRecord("p_wrong_tr", "e_b", "e_a", "enter_arch", "wood", 10, 10, 1, 20),
                "p_wrong_ch": PermitRecord("p_wrong_ch", "w", "e_f", "lower_beam", "east_canal", 1, 1, 1, 20),
            },
            resources={("e_b", "wood"): 10, ("e_a", "wood"): 0},
        )
        res = resolve_bridge_slot(
            s,
            (
                SlotRequest("e_b", "op1", "transfer_resource", "wood", permit_id="p_wrong_tr", qty=2, counterparty="e_a"),
                SlotRequest("e_f", "op2", "transit_channel", "east_canal", permit_id="p_wrong_ch", qty=1),
            ),
            TieRule("deterministic_hash", seed="p06"),
        )
        self.assertEqual(res.outcomes["e_b"][0].status, "blocked_invalid_permit")
        self.assertEqual(res.outcomes["e_f"][0].status, "blocked_invalid_permit")

        # Strict non-bool int guards and non-negative cost/tick
        with self.assertRaises(TypeError):
            SlotRequest("e_b", "op", "transfer_resource", "wood", qty=True)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            SlotRequest("e_b", "op", "transfer_resource", "wood", qty=0)
        with self.assertRaises(ValueError):
            SlotRequest("e_b", "op", "transfer_resource", "wood", cost=-1)
        with self.assertRaises(TypeError):
            SlotState(tick=False, slot_id="arch_1")  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            PermitRecord("p", "e_b", "e_a", "transfer_resource", "wood", True, 1, 0, 10)  # type: ignore[arg-type]

    def test_p1_4_canonical_json_payload_fingerprint_no_pipe_collision(self) -> None:
        # Previously "|"-joining could collide ("a|b", "c") vs ("a", "b|c")!
        r1 = SlotRequest("e_b", "op1", "transfer_resource", "wood|1", permit_id="p2", qty=1, counterparty="e_a")
        r2 = SlotRequest("e_b", "op1", "transfer_resource", "wood", permit_id="1|p2", qty=1, counterparty="e_a")
        self.assertNotEqual(r1.payload_fingerprint, r2.payload_fingerprint)

    def test_new_p1_a_phase2d_cross_cluster_rename_invariance(self) -> None:
        # Upstream sender sends +6 wood to e_a in the same tick that e_a attempts two 4-wood
        # outgoing transfers while starting with 6 wood at tick start.
        # Whether upstream is named "e_b" (sorts after e_a) or "e_0" (sorts before e_a),
        # same-tick incoming credits MUST NOT become spendable mid-tick: exactly ONE of e_a's
        # outgoing 4-wood transfers commits, and e_a ends with 6 - 4 + 6 = 8 wood!
        rule = TieRule("explicit_actor_priority", priority_order=("e_a",))
        results_by_name: dict[str, tuple[set[str], int]] = {}
        for upstream in ("e_b", "e_0"):
            state = SlotState(
                tick=10,
                slot_id="arch_1",
                permits={
                    "p_in": PermitRecord("p_in", upstream, "e_a", "transfer_resource", "wood", 6, 6, 1, 20),
                    "p_out1": PermitRecord("p_out1", "e_a", "e_x", "transfer_resource", "wood", 4, 4, 1, 20),
                    "p_out2": PermitRecord("p_out2", "e_a", "e_y", "transfer_resource", "wood", 4, 4, 1, 20),
                },
                resources={(upstream, "wood"): 6, ("e_a", "wood"): 6, ("e_x", "wood"): 0, ("e_y", "wood"): 0},
            )
            res = resolve_bridge_slot(
                state,
                (
                    SlotRequest(upstream, "op_in", "transfer_resource", "wood", permit_id="p_in", qty=6, counterparty="e_a"),
                    SlotRequest("e_a", "op_out1", "transfer_resource", "wood", permit_id="p_out1", qty=4, counterparty="e_x"),
                    SlotRequest("e_a", "op_out2", "transfer_resource", "wood", permit_id="p_out2", qty=4, counterparty="e_y"),
                ),
                rule,
            )
            self.assertEqual(res.outcomes[upstream][0].status, "committed")
            ea_statuses = {o.status for o in res.outcomes["e_a"]}
            self.assertEqual(ea_statuses, {"committed", "blocked_by_conflict"})
            self.assertEqual(res.next_state.resources[("e_a", "wood")], 8)
            results_by_name[upstream] = (ea_statuses, res.next_state.resources[("e_a", "wood")])
        self.assertEqual(results_by_name["e_b"], results_by_name["e_0"])


class TestReconsiderationR1ToR8(unittest.TestCase):
    """Independent synthetic tests for R1-R8 from docs/continuity/reconsideration.md."""

    def test_r1_cold_pool_rank_32_vs_33_invariance(self) -> None:
        self.assertGreater(free_recall_probability(32, draws=10), 0.0)
        self.assertEqual(free_recall_probability(33, draws=10), 0.0)

        item = ReconsiderationItem(
            item_id="rec_r1",
            owner="e_b",
            matter_id="m_wood",
            source_basis="owner_explicit_evening_choice",
            revision=1,
            clock_kind="world_tick",
            trigger_kind="time_window",
            window_start=10,
            window_end=20,
            trigger_tick=10,
            continuity_proven=True,
        )
        res32 = reconsideration_step(item, action="deliver", actor="sys", current_clock=12, cold_pool_rank=32)
        res33 = reconsideration_step(item, action="deliver", actor="sys", current_clock=12, cold_pool_rank=33)
        self.assertEqual(res32.status, "delivered")
        self.assertEqual(res33.status, "delivered")
        self.assertEqual(res32.item, res33.item)
        self.assertFalse(res32.permit_granted)

    def test_r2_owner_registration_vs_other_party_suggestion(self) -> None:
        sug = register_reconsideration(
            item_id="rec_sug",
            requester="e_a",
            owner="e_b",
            matter_id="m_wood",
            source_basis="a_urged_b",
            clock_kind="world_tick",
            trigger_kind="time_window",
            window_start=10,
            window_end=20,
            continuity_proven=True,
        )
        self.assertEqual(sug.status, "plain_suggestion_only")
        self.assertIsNone(sug.item)
        self.assertFalse(sug.permit_granted)

        reg = register_reconsideration(
            item_id="rec_own",
            requester="e_b",
            owner="e_b",
            matter_id="m_wood",
            source_basis="b_explicit_choice",
            clock_kind="world_tick",
            trigger_kind="time_window",
            window_start=10,
            window_end=20,
            linked_permit_id="p_existing",
            continuity_proven=True,
        )
        self.assertEqual(reg.status, "registered")
        self.assertIsNotNone(reg.item)
        self.assertFalse(reg.permit_granted)
        self.assertFalse(reg.existing_permit_revoked)

    def test_r3_epistemic_trigger_undelivered_unread_vs_read(self) -> None:
        item = ReconsiderationItem(
            item_id="rec_r3",
            owner="e_b",
            matter_id="m_wood",
            source_basis="reconsider_if_overrun_learned",
            revision=1,
            clock_kind="world_tick",
            trigger_kind="epistemic_fact",
            window_start=1,
            window_end=50,
            trigger_fact_key="cost_overrun",
            continuity_proven=True,
        )

        fact_undelivered = FactStatus("e_b", 10, "cost_overrun", "unknown", UNKNOWN)
        r_undeliv = reconsideration_step(
            item, action="deliver", actor="sys", current_clock=10, epistemic_fact=fact_undelivered
        )
        self.assertEqual(r_undeliv.status, "trigger_unknown_or_unmet")

        fact_unread = FactStatus("e_b", 12, "cost_overrun", "unknown", UNKNOWN)
        r_unread = reconsideration_step(
            item, action="deliver", actor="sys", current_clock=12, epistemic_fact=fact_unread
        )
        self.assertEqual(r_unread.status, "trigger_unknown_or_unmet")

        fact_other = FactStatus("e_a", 12, "cost_overrun", "known", True, 12, "ev_a", "sensory_read")
        r_other = reconsideration_step(
            item, action="deliver", actor="sys", current_clock=12, epistemic_fact=fact_other
        )
        self.assertEqual(r_other.status, "trigger_unknown_or_unmet")

        fact_read = FactStatus("e_b", 15, "cost_overrun", "known", True, 15, "ev_rd", "message_read", "m9")
        r_read = reconsideration_step(
            item, action="deliver", actor="sys", current_clock=15, epistemic_fact=fact_read
        )
        self.assertEqual(r_read.status, "delivered")
        self.assertFalse(r_read.permit_granted)

    def test_r4_duplicate_cancelled_stale_and_rescheduled_before_notice(self) -> None:
        item = ReconsiderationItem(
            item_id="rec_r4",
            owner="e_b",
            matter_id="m_wood",
            source_basis="owner_choice",
            revision=1,
            clock_kind="world_tick",
            trigger_kind="time_window",
            window_start=10,
            window_end=20,
            trigger_tick=10,
            continuity_proven=True,
        )
        d1 = reconsideration_step(item, action="deliver", actor="sys", current_clock=10, incoming_revision=1)
        assert d1.item is not None
        self.assertEqual(d1.status, "delivered")
        d2 = reconsideration_step(d1.item, action="deliver", actor="sys", current_clock=11, incoming_revision=1)
        self.assertEqual(d2.status, "duplicate_ignored")
        self.assertFalse(d2.focus_acquired)

        c1 = reconsideration_step(d1.item, action="cancel", actor="e_b", current_clock=12)
        assert c1.item is not None
        self.assertEqual(c1.status, "cancelled")
        self.assertFalse(c1.existing_permit_revoked)
        self.assertEqual(c1.item.delivered_at, 10)
        stale_after_cancel = reconsideration_step(
            c1.item, action="deliver", actor="sys", current_clock=13, incoming_revision=1
        )
        self.assertEqual(stale_after_cancel.status, "stale_or_cancelled_rejected")
        self.assertFalse(stale_after_cancel.focus_acquired)

        rs = reconsideration_step(
            d1.item, action="reschedule", actor="e_b", current_clock=12, new_window=(30, 40)
        )
        assert rs.item is not None
        self.assertEqual(rs.item.revision, 2)
        old_notice = reconsideration_step(
            rs.item, action="notice", actor="e_b", current_clock=13, incoming_revision=1
        )
        self.assertEqual(old_notice.status, "stale_or_cancelled_rejected")
        self.assertFalse(old_notice.focus_acquired)
        early_r2 = reconsideration_step(
            rs.item, action="deliver", actor="sys", current_clock=25, incoming_revision=2
        )
        self.assertEqual(early_r2.status, "not_yet_in_window")
        ok_r2 = reconsideration_step(
            rs.item, action="deliver", actor="sys", current_clock=35, incoming_revision=2
        )
        self.assertEqual(ok_r2.status, "delivered")
        self.assertFalse(ok_r2.permit_granted)

    def test_r5_safety_priority_missed_window_capacity_and_positive_control(self) -> None:
        cap = register_reconsideration(
            item_id="rec_cap",
            requester="e_b",
            owner="e_b",
            matter_id="m_wood",
            source_basis="owner_choice",
            clock_kind="world_tick",
            trigger_kind="time_window",
            window_start=10,
            window_end=20,
            capacity_available=False,
            continuity_proven=True,
        )
        self.assertEqual(cap.status, "rejected_capacity")

        base_item = ReconsiderationItem(
            item_id="rec_r5",
            owner="e_b",
            matter_id="m_wood",
            source_basis="owner_choice",
            revision=1,
            clock_kind="world_tick",
            trigger_kind="time_window",
            window_start=10,
            window_end=20,
            trigger_tick=10,
            continuity_proven=True,
        )

        haz = reconsideration_step(
            base_item, action="deliver", actor="sys", current_clock=12, safety_priority_active=True
        )
        self.assertEqual(haz.status, "deferred_safety")
        self.assertFalse(haz.focus_acquired)

        missed = reconsideration_step(base_item, action="deliver", actor="sys", current_clock=25)
        assert missed.item is not None
        self.assertEqual(missed.status, "missed_window")
        self.assertNotEqual(missed.item.decision_outcome, "refused")

        deliv = reconsideration_step(base_item, action="deliver", actor="sys", current_clock=14)
        assert deliv.item is not None
        self.assertEqual(deliv.status, "delivered")
        noti = reconsideration_step(deliv.item, action="notice", actor="e_b", current_clock=15)
        self.assertEqual(noti.status, "noticed")
        self.assertTrue(noti.focus_acquired)

        awake_item = ReconsiderationItem(
            item_id="rec_awake",
            owner="e_b",
            matter_id="m_wood",
            source_basis="owner_choice",
            revision=1,
            clock_kind="owner_awake_tick",
            trigger_kind="time_window",
            window_start=10,
            window_end=20,
            trigger_tick=10,
            continuity_proven=True,
        )
        clocks = {"world_tick": 25, "owner_awake_tick": 15}
        r_world = reconsideration_step(base_item, action="deliver", actor="sys", clock_readings=clocks)
        r_awake = reconsideration_step(awake_item, action="deliver", actor="sys", clock_readings=clocks)
        r_missing_clk = reconsideration_step(
            awake_item, action="deliver", actor="sys", clock_readings={"world_tick": 15}
        )
        self.assertEqual(r_world.status, "missed_window")
        self.assertEqual(r_awake.status, "delivered")
        self.assertEqual(r_missing_clk.status, "clock_reading_unknown")

    def test_r6_audit_detects_lost_registered_reminders(self) -> None:
        recorded = (
            ReconsiderationItem(
                "rec_1", "e_b", "m1", "owner", 1, "world_tick", "time_window", 1, 10, continuity_proven=True
            ),
        )
        missing = audit_reconsideration_coverage(("rec_1", "rec_2_lost"), recorded)
        self.assertEqual(missing, ("rec_2_lost",))

        s_no_rem = SlotState(
            tick=9,
            slot_id="arch_1",
            permits={
                "p_ind": PermitRecord("p_ind", "e_b", "e_a", "transfer_resource", "wood", 10, 6, 1, 20),
            },
            resources={("e_b", "wood"): 6, ("e_a", "wood"): 4},
        )
        res_rev = resolve_bridge_slot(
            s_no_rem,
            (SlotRequest("e_b", "op_rev_no_rem", "revoke_permit", "p_ind", permit_id="p_ind"),),
            TieRule("deterministic_hash", seed="r6"),
        )
        self.assertEqual(res_rev.outcomes["e_b"][0].status, "committed")
        self.assertEqual(res_rev.next_state.resources[("e_a", "wood")], 4)
        self.assertEqual(res_rev.next_state.permits["p_ind"].revoked_at_tick, 9)

    def test_r7_owner_choices_and_damaged_resource_not_refusal(self) -> None:
        noticed_item = ReconsiderationItem(
            item_id="rec_r7",
            owner="e_b",
            matter_id="m_wood",
            source_basis="owner_choice",
            revision=1,
            clock_kind="world_tick",
            trigger_kind="time_window",
            window_start=10,
            window_end=20,
            state="noticed",
            delivered_at=10,
            noticed_at=11,
            delivered_revisions=frozenset({1}),
            continuity_proven=True,
        )

        u = reconsideration_step(noticed_item, action="decide_undecided", actor="e_b", current_clock=12)
        assert u.item is not None
        self.assertEqual(u.status, "kept_undecided")
        self.assertEqual(u.item.decision_outcome, "undecided")
        self.assertFalse(u.permit_granted)
        self.assertFalse(u.execution_eligible)

        ref = reconsideration_step(noticed_item, action="decide_refuse", actor="e_b", current_clock=12)
        assert ref.item is not None
        self.assertEqual(ref.status, "refused")
        self.assertEqual(ref.item.decision_outcome, "refused")
        self.assertFalse(ref.permit_granted)
        self.assertFalse(ref.execution_eligible)

        no_pm = reconsideration_step(
            noticed_item, action="decide_re_agree", actor="e_b", current_clock=12, fresh_permit_active=False
        )
        assert no_pm.item is not None
        self.assertEqual(no_pm.status, "re_agreed_requires_fresh_permit")
        self.assertEqual(no_pm.item.decision_outcome, "re_agreed")
        self.assertFalse(no_pm.permit_granted)
        self.assertFalse(no_pm.execution_eligible)

        dmg = reconsideration_step(
            noticed_item,
            action="decide_re_agree",
            actor="e_b",
            current_clock=12,
            fresh_permit_active=True,
            resource_damaged=True,
        )
        assert dmg.item is not None
        self.assertEqual(dmg.status, "blocked_resource_damaged")
        self.assertEqual(dmg.item.decision_outcome, "re_agreed")
        self.assertFalse(dmg.permit_granted)
        self.assertFalse(dmg.execution_eligible)

        # P1-5: Reconsideration NEVER mints permits (permit_granted=False always), exposes execution_eligible=True!
        ok = reconsideration_step(
            noticed_item,
            action="decide_re_agree",
            actor="e_b",
            current_clock=12,
            fresh_permit_active=True,
            resource_damaged=False,
        )
        self.assertEqual(ok.status, "re_agreed_and_eligible")
        self.assertFalse(ok.permit_granted)
        self.assertTrue(ok.execution_eligible)

    def test_r8_masked_continuity_returns_continuity_unproven(self) -> None:
        reg = register_reconsideration(
            item_id="rec_r8",
            requester="e_b",
            owner="e_b",
            matter_id="m_wood",
            source_basis="same_archive_text",
            clock_kind="world_tick",
            trigger_kind="time_window",
            window_start=10,
            window_end=20,
            continuity_proven=None,
        )
        self.assertEqual(reg.status, "continuity_unproven")
        self.assertIsNone(reg.item)

        item = ReconsiderationItem(
            item_id="rec_r8_exist",
            owner="e_b",
            matter_id="m_wood",
            source_basis="owner_choice",
            revision=1,
            clock_kind="world_tick",
            trigger_kind="time_window",
            window_start=10,
            window_end=20,
            state="noticed",
            delivered_at=10,
            delivered_revisions=frozenset({1}),
            continuity_proven=False,
        )
        dec = reconsideration_step(
            item,
            action="decide_re_agree",
            actor="e_b",
            current_clock=12,
            fresh_permit_active=True,
            resource_damaged=False,
        )
        self.assertEqual(dec.status, "continuity_unproven")
        self.assertFalse(dec.permit_granted)
        self.assertFalse(dec.execution_eligible)

    # --- Round-2 Regression Tests for Reconsideration ---

    def test_p0_7_continuity_fail_closed_defaults_and_explicit_none_override(self) -> None:
        # 1. Omitting continuity_proven defaults fail-closed to None -> continuity_unproven!
        reg_default = register_reconsideration(
            item_id="rec_def",
            requester="e_b",
            owner="e_b",
            matter_id="m1",
            source_basis="owner",
            clock_kind="world_tick",
            trigger_kind="time_window",
            window_start=10,
            window_end=20,
        )
        self.assertEqual(reg_default.status, "continuity_unproven")

        stance_default = MatterStanceEvent("st_def", 1, "e2", "m1", "willing")
        st_res = commitment_stages_at((stance_default,), "m1", "e1", "e2", tick=1)
        self.assertEqual(st_res.matter_stance.status, "continuity_unproven")

        # 2. Item with continuity_proven=True MUST fail closed when continuity_proven=None is passed explicitly!
        verified_item = ReconsiderationItem(
            item_id="rec_ver",
            owner="e_b",
            matter_id="m1",
            source_basis="owner",
            revision=1,
            clock_kind="world_tick",
            trigger_kind="time_window",
            window_start=10,
            window_end=20,
            state="noticed",
            delivered_at=10,
            delivered_revisions=frozenset({1}),
            continuity_proven=True,
        )
        masked_step = reconsideration_step(
            verified_item,
            action="decide_re_agree",
            actor="e_b",
            current_clock=12,
            continuity_proven=None,
            fresh_permit_active=True,
        )
        self.assertEqual(masked_step.status, "continuity_unproven")
        self.assertFalse(masked_step.permit_granted)
        self.assertFalse(masked_step.execution_eligible)

    def test_p0_8_epistemic_trigger_rejects_future_and_unprovenanced_fact_status(self) -> None:
        item = ReconsiderationItem(
            item_id="rec_p08",
            owner="e_b",
            matter_id="m_wood",
            source_basis="reconsider_on_overrun",
            revision=1,
            clock_kind="world_tick",
            trigger_kind="epistemic_fact",
            window_start=1,
            window_end=50,
            trigger_fact_key="cost_overrun",
            continuity_proven=True,
        )
        # Future-dated FactStatus (tick=20, known_since=20) MUST NOT trigger at current_clock=10!
        future_fact = FactStatus("e_b", 20, "cost_overrun", "known", True, 20, "ev_20", "message_read", "m1")
        r_fut = reconsideration_step(
            item, action="deliver", actor="sys", current_clock=10, epistemic_fact=future_fact
        )
        self.assertEqual(r_fut.status, "trigger_unknown_or_unmet")

        # Zero-provenance FactStatus (missing source_event_id or invalid source_kind or missing known_since) rejected!
        unprov_1 = FactStatus("e_b", 10, "cost_overrun", "known", True, None, "ev_10", "message_read")
        unprov_2 = FactStatus("e_b", 10, "cost_overrun", "known", True, 10, None, "message_read")
        unprov_3 = FactStatus("e_b", 10, "cost_overrun", "known", True, 10, "ev_10", "world_fact_cheat")
        for bad_fact in (unprov_1, unprov_2, unprov_3):
            res = reconsideration_step(
                item, action="deliver", actor="sys", current_clock=10, epistemic_fact=bad_fact
            )
            self.assertEqual(res.status, "trigger_unknown_or_unmet")

        # Grounded non-future FactStatus triggers cleanly at current_clock=20!
        r_ok = reconsideration_step(
            item, action="deliver", actor="sys", current_clock=20, epistemic_fact=future_fact
        )
        self.assertEqual(r_ok.status, "delivered")

    def test_p0_9_reconsideration_state_machine_and_constructor_validation(self) -> None:
        # Constructor validation
        with self.assertRaises(ValueError):
            ReconsiderationItem("r", "e_b", "m", "b", 1, "bad_clock", "time_window", 1, 10, continuity_proven=True)
        with self.assertRaises(ValueError):
            ReconsiderationItem("r", "e_b", "m", "b", 1, "world_tick", "epistemic_fact", 1, 10, continuity_proven=True)
        with self.assertRaises(ValueError):
            ReconsiderationItem("r", "e_b", "m", "b", 1, "world_tick", "time_window", 20, 10, continuity_proven=True)
        with self.assertRaises(TypeError):
            ReconsiderationItem("r", "e_b", "m", "b", True, "world_tick", "time_window", 1, 10, continuity_proven=True)  # type: ignore[arg-type]

        # Notice before delivered_at rejected
        item = ReconsiderationItem(
            "r_sm", "e_b", "m", "b", 1, "world_tick", "time_window", 10, 20, continuity_proven=True
        )
        d = reconsideration_step(item, action="deliver", actor="sys", current_clock=12)
        assert d.item is not None
        early_n = reconsideration_step(d.item, action="notice", actor="e_b", current_clock=11)
        self.assertEqual(early_n.status, "notice_before_delivery_rejected")

        # Notice -> decide before noticed_at rejected (prevents time-travel decisions!)
        n = reconsideration_step(d.item, action="notice", actor="e_b", current_clock=12)
        assert n.item is not None
        early_dec = reconsideration_step(
            n.item, action="decide_re_agree", actor="e_b", current_clock=11, fresh_permit_active=True
        )
        self.assertEqual(early_dec.status, "decide_before_notice_rejected")
        self.assertFalse(early_dec.permit_granted)
        self.assertFalse(early_dec.execution_eligible)

        # Notice -> decide -> FORBID re-notice, re-decide, cancel, reschedule, deliver!
        dec = reconsideration_step(n.item, action="decide_refuse", actor="e_b", current_clock=13)
        assert dec.item is not None
        self.assertEqual(
            reconsideration_step(dec.item, action="notice", actor="e_b", current_clock=14).status,
            "already_decided_rejected",
        )
        self.assertEqual(
            reconsideration_step(dec.item, action="decide_re_agree", actor="e_b", current_clock=14).status,
            "already_decided_rejected",
        )
        self.assertEqual(
            reconsideration_step(dec.item, action="cancel", actor="e_b", current_clock=14).status,
            "already_decided_rejected",
        )
        self.assertEqual(
            reconsideration_step(dec.item, action="reschedule", actor="e_b", current_clock=14, new_window=(30, 40)).status,
            "already_decided_rejected",
        )
        self.assertEqual(
            reconsideration_step(dec.item, action="deliver", actor="sys", current_clock=14).status,
            "already_decided_rejected",
        )

        # Forbid deliver after missed_window!
        missed = reconsideration_step(item, action="deliver", actor="sys", current_clock=25)
        assert missed.item is not None
        self.assertEqual(missed.status, "missed_window")
        self.assertEqual(
            reconsideration_step(missed.item, action="deliver", actor="sys", current_clock=15).status,
            "already_missed_window_rejected",
        )


class TestConservativeEventHorizon(unittest.TestCase):
    """Tests for conservative earliest-event horizon and sleep.md counterexamples."""

    def test_safe_skip_until_all_blocking_and_unknown_conditions(self) -> None:
        v_inc = safe_skip_until(10, 50, (), coverage_complete=False)
        self.assertFalse(v_inc.can_skip_to_target)
        self.assertEqual(v_inc.mode, "fallback_tick_by_tick")
        self.assertEqual(v_inc.safe_next_tick, 11)

        s_unk_scope = CausalSource("weather_storm", "region_env", None, 40)
        v_scope = safe_skip_until(10, 50, (s_unk_scope,), coverage_complete=True)
        self.assertFalse(v_scope.can_skip_to_target)
        self.assertEqual(v_scope.mode, "fallback_tick_by_tick")
        self.assertEqual(v_scope.safe_next_tick, 11)
        self.assertEqual(v_scope.unknown_scope_sources, (s_unk_scope,))

        s_unk_bound = CausalSource("dynamic_drain", "body_internal", "body_1", None)
        s_known_20 = CausalSource("known_20", "object_timer", "wood_1", 20)
        s_later = CausalSource("permit_exp", "permit_expiry", "wood_1", 60)
        v_bound = safe_skip_until(10, 50, (s_later, s_known_20, s_unk_bound), coverage_complete=True)
        self.assertFalse(v_bound.can_skip_to_target)
        self.assertEqual(v_bound.mode, "fallback_tick_by_tick")
        self.assertEqual(v_bound.safe_next_tick, 11)
        self.assertEqual(v_bound.unknown_bound_sources, (s_unk_bound,))

        s_msg = CausalSource("msg_in_flight", "in_flight_message", "e1", 35, requires_observer=False)
        s_dev = CausalSource("downstream_sluice", "downstream_device", "river_2", 22, requires_observer=False)
        v_stop = safe_skip_until(10, 50, (s_msg, s_later, s_dev), coverage_complete=True)
        self.assertFalse(v_stop.can_skip_to_target)
        self.assertEqual(v_stop.mode, "stop_at_horizon")
        self.assertEqual(v_stop.safe_next_tick, 22)
        self.assertEqual(v_stop.blocking_sources, (s_dev, s_msg))

        s_overdue = CausalSource("pending_revoke", "pending_revocation", "p1", 8)
        v_over = safe_skip_until(10, 50, (s_overdue,), coverage_complete=True)
        self.assertFalse(v_over.can_skip_to_target)
        self.assertEqual(v_over.safe_next_tick, 10)
        self.assertEqual(v_over.reason, "overdue_causal_source")

        v_ok = safe_skip_until(10, 50, (s_later,), coverage_complete=True)
        self.assertTrue(v_ok.can_skip_to_target)
        self.assertEqual(v_ok.mode, "skip_to_target")
        self.assertEqual(v_ok.safe_next_tick, 50)
        self.assertEqual(v_ok.blocking_sources, ())

    def test_p0_10_safe_skip_until_overdue_precedes_uncertainty_and_input_validation(self) -> None:
        s_overdue = CausalSource("overdue_evt", "pending_revocation", "p1", 8)
        s_unk_bound = CausalSource("unk_bound", "body_internal", "b1", None)
        s_blank_scope = CausalSource("blank_scope", "region_env", "   ", 30)

        # Overdue source MUST stop at now_tick=10 even under coverage_complete=False,
        # unknown bound, blank/unknown scope, OR zero-span (target_tick == now_tick)!
        for kwargs, srcs in (
            ({"coverage_complete": False}, (s_overdue,)),
            ({"coverage_complete": True}, (s_overdue, s_unk_bound)),
            ({"coverage_complete": True}, (s_overdue, s_blank_scope)),
        ):
            v = safe_skip_until(10, 50, srcs, **kwargs)
            self.assertEqual(v.mode, "stop_at_horizon")
            self.assertEqual(v.safe_next_tick, 10)
            self.assertEqual(v.reason, "overdue_causal_source")
            self.assertIn(s_overdue, v.blocking_sources)

        v_zero = safe_skip_until(10, 10, (s_overdue,), coverage_complete=True)
        self.assertFalse(v_zero.can_skip_to_target)
        self.assertEqual(v_zero.safe_next_tick, 10)
        self.assertEqual(v_zero.reason, "overdue_causal_source")

        # Blank/whitespace scope_id without overdue source triggers global fallback_tick_by_tick!
        v_blank = safe_skip_until(10, 50, (s_blank_scope,), coverage_complete=True)
        self.assertEqual(v_blank.mode, "fallback_tick_by_tick")
        self.assertEqual(v_blank.unknown_scope_sources, (s_blank_scope,))

        # Input validation: bool ticks, negative ticks, non-bool coverage_complete
        with self.assertRaises(TypeError):
            safe_skip_until(True, 10, ())  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            safe_skip_until(-1, 10, ())
        with self.assertRaises(TypeError):
            safe_skip_until(0, 10, (), coverage_complete=1)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            CausalSource("s", "region_env", "r1", True)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            CausalSource("s", "region_env", "r1", -5)

    def test_sleep_overnight_basin_overflow_before_vs_after_inspection(self) -> None:
        ref_before = evaluate_overnight_basin(
            start_tick=0, overflow_tick=30, inspection_tick=50, dawn_tick=80, mode="tick_by_tick"
        )
        hor_before = evaluate_overnight_basin(
            start_tick=0, overflow_tick=30, inspection_tick=50, dawn_tick=80, mode="conservative_horizon"
        )
        self.assertTrue(ref_before.wood_wet_at_inspection)
        self.assertTrue(ref_before.wood_wet_at_dawn)
        self.assertEqual(ref_before.checks_performed, 81)
        self.assertEqual(hor_before.wood_wet_at_inspection, True)
        self.assertEqual(hor_before.wood_wet_at_dawn, True)
        self.assertEqual(hor_before.visited_ticks, (0, 30, 50, 80))
        self.assertEqual(hor_before.checks_performed, 3)

        ref_after = evaluate_overnight_basin(
            start_tick=0, overflow_tick=65, inspection_tick=50, dawn_tick=80, mode="tick_by_tick"
        )
        hor_after = evaluate_overnight_basin(
            start_tick=0, overflow_tick=65, inspection_tick=50, dawn_tick=80, mode="conservative_horizon"
        )
        naive_after = evaluate_overnight_basin(
            start_tick=0, overflow_tick=65, inspection_tick=50, dawn_tick=80, mode="naive_dawn_lazy"
        )
        self.assertTrue(ref_after.wood_wet_at_dawn)
        self.assertFalse(ref_after.wood_wet_at_inspection)
        self.assertEqual(hor_after.wood_wet_at_inspection, False)
        self.assertEqual(hor_after.wood_wet_at_dawn, True)
        self.assertEqual(hor_after.visited_ticks, (0, 50, 65, 80))
        self.assertEqual(hor_after.checks_performed, 3)
        self.assertTrue(naive_after.wood_wet_at_inspection)
        self.assertNotEqual(naive_after.wood_wet_at_inspection, ref_after.wood_wet_at_inspection)

        hor_dry = evaluate_overnight_basin(
            start_tick=0,
            overflow_tick=120,
            inspection_tick=50,
            dawn_tick=80,
            drain_device_enabled=True,
            mode="conservative_horizon",
        )
        self.assertFalse(hor_dry.wood_wet_at_inspection)
        self.assertFalse(hor_dry.wood_wet_at_dawn)
        self.assertIsNone(hor_dry.drain_triggered_at)

    def test_sleep_overnight_basin_unobserved_independent_drain_device(self) -> None:
        ref = evaluate_overnight_basin(
            start_tick=0,
            overflow_tick=42,
            inspection_tick=None,
            dawn_tick=80,
            drain_device_enabled=True,
            mode="tick_by_tick",
        )
        hor = evaluate_overnight_basin(
            start_tick=0,
            overflow_tick=42,
            inspection_tick=None,
            dawn_tick=80,
            drain_device_enabled=True,
            mode="conservative_horizon",
        )
        naive = evaluate_overnight_basin(
            start_tick=0,
            overflow_tick=42,
            inspection_tick=None,
            dawn_tick=80,
            drain_device_enabled=True,
            mode="naive_dawn_lazy",
        )
        self.assertEqual(ref.drain_triggered_at, 42)
        self.assertEqual(hor.drain_triggered_at, 42)
        self.assertEqual(hor.visited_ticks, (0, 42, 80))
        self.assertEqual(hor.checks_performed, 2)
        self.assertEqual(naive.drain_triggered_at, 80)

    def test_sleep_s3_warming_gear_depletion_controls(self) -> None:
        g1 = evaluate_warming_gear(
            sleep_start_tick=0, deplete_tick=40, backup_heat_end_tick=60, dawn_tick=100
        )
        self.assertEqual(g1.verdict_mode, "stop_at_horizon")
        self.assertEqual(g1.stopped_tick, 40)
        self.assertTrue(g1.protection_triggered)
        self.assertTrue(g1.avoided_freeze)
        self.assertIs(g1.delivery_decision, UNKNOWN)

        g2 = evaluate_warming_gear(
            sleep_start_tick=0, deplete_tick=75, backup_heat_end_tick=60, dawn_tick=100
        )
        self.assertEqual(g2.verdict_mode, "stop_at_horizon")
        self.assertEqual(g2.stopped_tick, 75)
        self.assertTrue(g2.protection_triggered)
        self.assertFalse(g2.avoided_freeze)
        self.assertIs(g2.delivery_decision, UNKNOWN)

        g3 = evaluate_warming_gear(
            sleep_start_tick=0, deplete_tick=120, backup_heat_end_tick=60, dawn_tick=100
        )
        self.assertEqual(g3.verdict_mode, "skip_to_target")
        self.assertEqual(g3.stopped_tick, 100)
        self.assertFalse(g3.protection_triggered)
        self.assertIs(g3.delivery_decision, UNKNOWN)

        g4 = evaluate_warming_gear(
            sleep_start_tick=0, deplete_tick=None, backup_heat_end_tick=60, dawn_tick=100
        )
        self.assertEqual(g4.verdict_mode, "fallback_tick_by_tick")
        self.assertEqual(g4.stopped_tick, 1)
        self.assertIs(g4.delivery_decision, UNKNOWN)

    def test_p1_9_p1_10_horizon_cost_model_and_exact_doc_table_reproduction(self) -> None:
        # 1. Sparse100: span=100, steps=1, checks=1, saves_work=True
        sparse = compare_horizon_vs_tick_by_tick(
            0, 100, (CausalSource("late_evt", "region_env", "r1", 120),)
        )
        self.assertTrue(sparse.saves_work)
        self.assertEqual(sparse.horizon_steps, 1)
        self.assertEqual(sparse.horizon_source_checks, 1)

        # 2. Mid2of80: span=80, 2 sources (t=30, t=50) -> steps=3, checks=3, saves_work=True
        mid = compare_horizon_vs_tick_by_tick(
            0,
            80,
            (
                CausalSource("overflow", "region_env", "r1", 30),
                CausalSource("inspect", "observer_schedule", "r1", 50),
            ),
        )
        self.assertTrue(mid.saves_work)
        self.assertEqual(mid.horizon_steps, 3)
        self.assertEqual(mid.horizon_source_checks, 3)

        # 3. Dense10: span=10, 10 sources at t=1..10 -> steps=10, checks=55, saves_work=False
        dense = compare_horizon_vs_tick_by_tick(
            0, 10, tuple(CausalSource(f"s_{t}", "object_timer", "r1", t) for t in range(1, 11))
        )
        self.assertFalse(dense.saves_work)
        self.assertEqual(dense.horizon_steps, 10)
        self.assertEqual(dense.horizon_source_checks, 55)

        # 4. Unk20 (2 sources: 1 unknown + 1 known at t=15) -> overdue e retired at t=15, steps=20, checks=36
        unk2 = compare_horizon_vs_tick_by_tick(
            0,
            20,
            (
                CausalSource("u", "body_internal", "b1", None),
                CausalSource("e", "permit_expiry", "w1", 15),
            ),
        )
        self.assertTrue(unk2.fell_back_to_tick_by_tick)
        self.assertFalse(unk2.saves_work)
        self.assertEqual(unk2.horizon_steps, 20)
        self.assertEqual(unk2.horizon_source_checks, 36)

        # 5. P1-9 strict h_checks < span check: 12 sources over span=10 with 2 stops -> steps=2 < 10
        #    yet h_checks = 12 + 11 = 23 >= 10 -> saves_work MUST be False!
        many_sources = tuple(
            CausalSource(f"m_{i}", "region_env", "r1", 5 if i == 0 else 50) for i in range(12)
        )
        heavy = compare_horizon_vs_tick_by_tick(0, 10, many_sources)
        self.assertEqual(heavy.horizon_steps, 2)
        self.assertEqual(heavy.horizon_source_checks, 23)
        self.assertFalse(heavy.saves_work)


class TestStaticAstBoundaries(unittest.TestCase):
    """Static AST audit enforcing D08/D12, pure stdlib, zero Frame 01 imports, zero unbounded loops."""

    def test_modules_obey_stdlib_and_boundary_constraints(self) -> None:
        forbidden_modules = {
            "frame01",
            "b01",
            "b02",
            "controller",
            "subprocess",
            "socket",
            "urllib",
            "http",
            "requests",
            "openai",
            "google",
        }
        allowed_local = {"epistemic_matrix", "horizon"}

        for filename in ("epistemic_matrix.py", "horizon.py", "test_world_epistemics.py"):
            src_path = _THIS_DIR / filename
            tree = ast.parse(src_path.read_text(encoding="utf-8"), filename=filename)

            for node in ast.walk(tree):
                self.assertNotIsInstance(
                    node,
                    ast.While,
                    f"Unexpected while-loop in {filename}; keep offline checks strictly bounded.",
                )
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertNotIn(top, forbidden_modules, f"Forbidden import {alias.name} in {filename}")
                        self.assertTrue(
                            top in sys.stdlib_module_names or top in allowed_local,
                            f"Non-stdlib import {alias.name} in {filename}",
                        )
                elif isinstance(node, ast.ImportFrom):
                    if node.level > 0 and node.module in allowed_local:
                        continue
                    mod = (node.module or "").split(".")[0]
                    self.assertNotIn(mod, forbidden_modules, f"Forbidden from-import {node.module} in {filename}")
                    self.assertTrue(
                        mod in sys.stdlib_module_names or mod in allowed_local,
                        f"Non-stdlib from-import {node.module} in {filename}",
                    )
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotIn(
                        node.func.id,
                        {"eval", "exec", "__import__"},
                        f"Forbidden dynamic call {node.func.id} in {filename}",
                    )


if __name__ == "__main__":
    unittest.main()
