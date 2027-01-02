"""Independent anonymous synthetic unit tests for Track 3 (W + S + D1).

Strict boundary compliance (D06-D12):
- Pure CPython 3.12+ standard library only.
- Every test builds its own independent handwritten anonymous synthetic fixtures;
  ZERO chaining of outputs from one component into another (strict D08).
- No closed-loop runner, no LLM calls, and no Frame 01 imports.
"""

from __future__ import annotations

import ast
import pathlib
import sys
import types
import unittest

_THIS_DIR = pathlib.Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from epistemic_matrix import (  # noqa: E402
    UNKNOWN,
    CoverageAttestation,
    DirectObservationRecord,
    EpistemicExposure,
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
    ReceivedClaimRecord,
    SensoryObservation,
    SpokenEvent,
    WorldAuditLog,
    WorldFactEvent,
    audit_epistemic_leakage,
    audit_roster_and_objects,
    build_epistemic_matrix,
    commitment_stages_at,
    evidence_at,
    format_epistemic_table,
    knowledge_at,
)
from horizon import (  # noqa: E402
    BoatRecord,
    CausalSource,
    HorizonCoverageCertificate,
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


def _full_cert(
    entities: tuple[str, ...] = ("e_a", "e_b", "e_c"),
    *,
    zero_pending: bool = False,
) -> HorizonCoverageCertificate:
    roster = frozenset(entities)
    return HorizonCoverageCertificate(
        world_roster=roster,
        covered_entities=roster,
        environment_clocks_covered=True,
        in_flight_channels_covered=True,
        zero_pending_sources_attested=zero_pending,
    )


class TestEpistemicMatrixD1(unittest.TestCase):
    """Tests for Problem 3 epistemic exposure ledger and D1 6-stage provenance."""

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
            exp = evidence_at(events, "e1", 1, key)
            self.assertEqual(exp.exposure_status, "direct_uncontested")
            self.assertEqual(exp.consensus_value, expected)
            self.assertEqual(exp.latest_direct_value, expected)
            self.assertIsNot(exp.consensus_value, UNKNOWN)

        unseen = evidence_at(events, "e1", 1, "unseen_roof_leak")
        self.assertEqual(unseen.exposure_status, "no_exposure")
        self.assertIs(unseen.consensus_value, UNKNOWN)
        self.assertIs(unseen.latest_direct_value, UNKNOWN)
        self.assertEqual(unseen.direct_observations, ())
        self.assertEqual(unseen.received_claims, ())

    def test_problem3_concurrent_contradictory_claims_event_id_swap_invariant(self) -> None:
        """Problem 3 mandatory counterexample 1: swapping event_ids of contradictory
        same-tick read messages MUST NEVER pick a winner or reverse output."""
        def _build_events(id_a: str, id_c: str) -> tuple:
            return (
                SpokenEvent(f"sp_{id_a}", 1, "e_a", "e_b", "m1", "msg_a", claims=(("wood", 1),), origin_provenance="src_a"),
                SpokenEvent(f"sp_{id_c}", 1, "e_c", "e_b", "m1", "msg_c", claims=(("wood", 0),), origin_provenance="src_c"),
                MessageDelivered(f"dl_{id_a}", 2, "msg_a", "e_b"),
                MessageDelivered(f"dl_{id_c}", 2, "msg_c", "e_b"),
                MessageRead(id_a, 3, "msg_a", "e_b"),
                MessageRead(id_c, 3, "msg_c", "e_b"),
            )

        exp_1 = evidence_at(_build_events("rd_01", "rd_99"), "e_b", 3, "wood")
        exp_2 = evidence_at(_build_events("rd_99", "rd_01"), "e_b", 3, "wood")

        for exp in (exp_1, exp_2):
            self.assertEqual(exp.exposure_status, "conflicting_evidence")
            self.assertIs(exp.consensus_value, UNKNOWN)
            self.assertIs(exp.latest_direct_value, UNKNOWN)
            self.assertEqual(len(exp.received_claims), 2)

        def _semantic_claims(e: EpistemicExposure) -> tuple:
            return tuple(
                (c.speaker, c.msg_id, c.sent_tick, c.delivered_tick, c.read_tick, c.claim_value, c.origin_provenance)
                for c in e.received_claims
            )

        # Swapping event_ids yields identical status, consensus, and canonical claim sequence!
        self.assertEqual(exp_1.exposure_status, exp_2.exposure_status)
        self.assertEqual(_semantic_claims(exp_1), _semantic_claims(exp_2))
        self.assertEqual(
            {(c.speaker, c.claim_value) for c in exp_1.received_claims},
            {("e_a", 1), ("e_c", 0)},
        )

    def test_problem3_direct_observation_never_overwritten_by_later_hearsay_claim(self) -> None:
        """Problem 3 mandatory counterexample 2: direct sight wood=0 followed by
        message claiming wood=10 MUST NOT overwrite sight; marks conflicting_evidence."""
        events = (
            SensoryObservation("obs_1", 1, "e_b", "wood", 0, origin_provenance="direct_yard_check"),
            SpokenEvent("sp_1", 2, "e_a", "e_b", "m1", "msg_claim", claims=(("wood", 10),)),
            MessageDelivered("dl_1", 2, "msg_claim", "e_b"),
            MessageRead("rd_1", 3, "msg_claim", "e_b"),
        )
        # Before reading message: direct_uncontested = 0
        e_t2 = evidence_at(events, "e_b", 2, "wood")
        self.assertEqual(e_t2.exposure_status, "direct_uncontested")
        self.assertEqual(e_t2.consensus_value, 0)
        self.assertEqual(e_t2.latest_direct_value, 0)

        # After reading contradictory claim: direct sight preserved, status=conflicting_evidence, consensus=UNKNOWN!
        e_t3 = evidence_at(events, "e_b", 3, "wood")
        self.assertEqual(e_t3.exposure_status, "conflicting_evidence")
        self.assertIs(e_t3.consensus_value, UNKNOWN)
        self.assertEqual(e_t3.latest_direct_value, 0)
        self.assertEqual(len(e_t3.direct_observations), 1)
        self.assertEqual(e_t3.direct_observations[0].value, 0)
        self.assertEqual(len(e_t3.received_claims), 1)
        self.assertEqual(e_t3.received_claims[0].claim_value, 10)
        self.assertEqual(e_t3.received_claims[0].speaker, "e_a")

    def test_problem3_claims_only_never_promoted_to_verified_truth(self) -> None:
        """Even multiple agreeing messages remain claims_only_unverified with UNKNOWN consensus."""
        events = (
            SpokenEvent("sp1", 1, "e_a", "e_b", "m1", "m_1", claims=(("roof_leak", True),), origin_provenance="rumor_x"),
            SpokenEvent("sp2", 1, "e_c", "e_b", "m1", "m_2", claims=(("roof_leak", True),), origin_provenance="rumor_x"),
            MessageDelivered("dl1", 2, "m_1", "e_b"),
            MessageDelivered("dl2", 2, "m_2", "e_b"),
            MessageRead("rd1", 3, "m_1", "e_b"),
            MessageRead("rd2", 3, "m_2", "e_b"),
        )
        exp = knowledge_at(events, "e_b", 3, "roof_leak")
        self.assertEqual(exp.exposure_status, "claims_only_unverified")
        self.assertIs(exp.consensus_value, UNKNOWN)
        self.assertIs(exp.latest_direct_value, UNKNOWN)
        self.assertEqual(len(exp.received_claims), 2)
        # Duplicate identical MessageRead objects in events must NOT be recorded twice (P2)!
        dup_read_ev = MessageRead("rd1", 3, "m_1", "e_b")
        dup_events = events + (dup_read_ev,)
        self.assertEqual(len(evidence_at(dup_events, "e_b", 3, "roof_leak").received_claims), 2)

    def test_w4_delayed_notice_preserves_prior_basis_and_withholds_identity(self) -> None:
        base_events = (
            WorldFactEvent("wf_boat", 2, "boat_in_arch", True),
            WorldFactEvent("wf_owner", 2, "boat_owner", "e_c"),
            SpokenEvent("sp_notice", 2, "watch", "e_a", "m_arch", "msg_arch", claims=(("boat_in_arch", True),)),
        )
        early = base_events + (
            MessageDelivered("dl_e", 3, "msg_arch", "e_a"),
            MessageRead("rd_e", 3, "msg_arch", "e_a"),
        )
        delayed = base_events + (
            MessageDelivered("dl_d", 8, "msg_arch", "e_a"),
            MessageRead("rd_d", 8, "msg_arch", "e_a"),
        )
        self.assertEqual(evidence_at(early, "e_a", 4, "boat_in_arch").exposure_status, "claims_only_unverified")
        self.assertEqual(evidence_at(delayed, "e_a", 4, "boat_in_arch").exposure_status, "no_exposure")
        self.assertEqual(evidence_at(delayed, "e_a", 8, "boat_owner").exposure_status, "no_exposure")
        self.assertEqual(evidence_at(delayed, "e_a", 8, "boat_in_arch").exposure_status, "claims_only_unverified")
        self.assertEqual(evidence_at(delayed, "e_a", 4, "boat_in_arch").exposure_status, "no_exposure")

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

        s1 = commitment_stages_at(events, "m_lumber", "e1", "e2", tick=1)
        self.assertEqual(s1.spoken.status, "recorded")
        self.assertIs(s1.delivered.status, UNKNOWN)
        self.assertIs(s1.read_by_recipient.status, UNKNOWN)
        self.assertIs(s1.matter_stance.status, UNKNOWN)
        self.assertIs(s1.fresh_permit.status, UNKNOWN)
        self.assertIs(s1.physical_transfer.status, UNKNOWN)

        s2 = commitment_stages_at(events, "m_lumber", "e1", "e2", tick=2)
        self.assertEqual(s2.delivered.status, "delivered")
        self.assertIs(s2.read_by_recipient.status, UNKNOWN)

        s3 = commitment_stages_at(events, "m_lumber", "e1", "e2", tick=3)
        self.assertEqual(s3.read_by_recipient.status, "read")
        self.assertIs(s3.matter_stance.status, UNKNOWN)

        s4 = commitment_stages_at(events, "m_lumber", "e1", "e2", tick=4)
        self.assertEqual(s4.matter_stance.status, "willing")
        self.assertIs(s4.fresh_permit.status, UNKNOWN)
        self.assertIs(s4.physical_transfer.status, UNKNOWN)

        s5 = commitment_stages_at(events, "m_lumber", "e1", "e2", tick=5)
        self.assertEqual(s5.fresh_permit.status, "active")
        self.assertIs(s5.physical_transfer.status, UNKNOWN)

        s6 = commitment_stages_at(events, "m_lumber", "e1", "e2", tick=6)
        self.assertEqual(s6.fresh_permit.status, "active")
        self.assertEqual(s6.physical_transfer.status, "partial")
        self.assertEqual(s6.physical_transfer.detail["committed_qty"], 4)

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

        self.assertEqual(evidence_at(events, "e1", 1, "roof_leak").consensus_value, False)
        self.assertEqual(evidence_at(events, "e2", 1, "roof_leak").exposure_status, "no_exposure")
        self.assertEqual(evidence_at(events, "e3", 1, "roof_leak").exposure_status, "no_exposure")
        self.assertEqual(evidence_at(events, "e1", 1, "boat_owner").exposure_status, "no_exposure")

        # At t=4 (message delivered to e1 inbox, UNREAD!): e1 only has direct sight False!
        exp_e1_t4 = evidence_at(events, "e1", 4, "roof_leak")
        self.assertEqual(exp_e1_t4.exposure_status, "direct_uncontested")
        self.assertEqual(exp_e1_t4.consensus_value, False)
        self.assertEqual(exp_e1_t4.received_claims, ())

        # At t=5: e1 observed personal receipt delivered_qty=4
        self.assertEqual(evidence_at(events, "e1", 5, "delivered_qty").consensus_value, 4)

        # At t=6: e1 read msg_leak claiming True while direct sight at t=1 was False -> conflicting_evidence!
        exp_e1_t6 = evidence_at(events, "e1", 6, "roof_leak")
        self.assertEqual(exp_e1_t6.exposure_status, "conflicting_evidence")
        self.assertEqual(exp_e1_t6.latest_direct_value, False)
        self.assertIs(exp_e1_t6.consensus_value, UNKNOWN)
        self.assertEqual(len(exp_e1_t6.received_claims), 1)
        self.assertEqual(exp_e1_t6.received_claims[0].claim_value, True)

        # Forged read for e3 never leaks
        self.assertEqual(evidence_at(events, "e3", 6, "roof_leak").exposure_status, "no_exposure")

        leaks = audit_epistemic_leakage(
            events, "e1", tick=4, cited_facts={"roof_leak": True, "boat_owner": "e3"}
        )
        self.assertEqual(len(leaks), 2)
        self.assertTrue(any("ungrounded_fact:e1@t4:boat_owner" in v for v in leaks))
        self.assertTrue(any("backfilled_or_mismatched_fact:e1@t4:roof_leak" in v for v in leaks))

        mat = build_epistemic_matrix(events, ("e1", "e2", "e3"), (1, 4, 6), ("roof_leak",))
        table = format_epistemic_table(mat, ("e1", "e2", "e3"), (1, 4, 6), "roof_leak")
        self.assertIn("| e3 |  |  |  |", table)
        self.assertIn("CONFLICT(direct=False, claims=1)", table)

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

    def test_p0_1_backdated_permit_and_pre_issuance_revocation_rejected(self) -> None:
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
        dup_events = (
            PermitIssuedEvent("pm_1", 1, "p_dup", "e2", "e1", "m1", "lumber", 5, 1, 10),
            PermitIssuedEvent("pm_2", 2, "p_dup", "e2", "e1", "m1", "lumber", 50, 1, 10),
            PhysicalTransferEvent("tr_1", 3, "op1", "p_dup", "m1", "lumber", "b1", "e2", "e1", 5, "committed"),
        )
        st_dup = commitment_stages_at(dup_events, "m1", "e1", "e2", tick=3)
        self.assertEqual(st_dup.fresh_permit.status, "quarantined_duplicate")
        self.assertEqual(st_dup.physical_transfer.status, "unauthorized_rejected")
        self.assertEqual(st_dup.physical_transfer.detail["committed_qty"], 0)

        res_events = (
            PermitIssuedEvent("pm_ok", 1, "p_stone", "e2", "e1", "m1", "stone", 10, 1, 10),
            PhysicalTransferEvent("tr_wrong", 2, "op2", "p_stone", "m1", "lumber", "b1", "e2", "e1", 4, "committed"),
        )
        st_res = commitment_stages_at(res_events, "m1", "e1", "e2", tick=2)
        self.assertEqual(st_res.physical_transfer.status, "unauthorized_rejected")
        self.assertTrue(any("transfer_resource_mismatch:op2" in a for a in st_res.provenance_anomalies))

    def test_p1_1_matter_stance_ranked_by_revision_stale_flagged_and_enum_validated(self) -> None:
        with self.assertRaises(ValueError):
            MatterStanceEvent("bad", 1, "e2", "m1", "maybe_later", revision=1, continuity_proven=True)

        events = (
            MatterStanceEvent("st_rev2", 3, "e2", "m1", "refused", revision=2, continuity_proven=True),
            MatterStanceEvent("st_rev1_late", 5, "e2", "m1", "willing", revision=1, continuity_proven=True),
        )
        stages = commitment_stages_at(events, "m1", "e1", "e2", tick=6)
        self.assertEqual(stages.matter_stance.status, "refused")
        self.assertEqual(stages.matter_stance.evidence_id, "st_rev2")
        self.assertTrue(any("stale_stance_revision:st_rev1_late" in a for a in stages.provenance_anomalies))

        # Fail-closed continuity default on MatterStanceEvent
        stance_def = MatterStanceEvent("st_def", 1, "e2", "m1", "willing")
        self.assertEqual(
            commitment_stages_at((stance_def,), "m1", "e1", "e2", tick=1).matter_stance.status,
            "continuity_unproven",
        )

    def test_p1_2_duplicate_msg_id_quarantined_unknown_event_rejected_and_strict_bool_leakage(self) -> None:
        with self.assertRaises(ValueError):
            SensoryObservation("s_bad", 1, "e1", "k", UNKNOWN)
        with self.assertRaises(ValueError):
            SpokenEvent("sp_bad", 1, "e2", "e1", "m1", "msg_bad", claims=(("k", UNKNOWN),))

        dup_msg_events = (
            SpokenEvent("sp1", 1, "e2", "e1", "m1", "msg_ambig", claims=(("roof_leak", False),)),
            SpokenEvent("sp2", 2, "e2", "e1", "m1", "msg_ambig", claims=(("roof_leak", True),)),
            MessageDelivered("dl1", 3, "msg_ambig", "e1"),
            MessageRead("rd1", 4, "msg_ambig", "e1"),
        )
        self.assertEqual(evidence_at(dup_msg_events, "e1", 5, "roof_leak").exposure_status, "no_exposure")

        bool_events = (
            SensoryObservation("s1", 1, "e1", "flag_a", True),
            SensoryObservation("s2", 1, "e1", "count_b", 0),
        )
        leaks = audit_epistemic_leakage(bool_events, "e1", 1, {"flag_a": 1, "count_b": False})
        self.assertEqual(len(leaks), 2)
        self.assertEqual(audit_epistemic_leakage(bool_events, "e1", 1, {"flag_a": True, "count_b": 0}), ())

    def test_p1_3_pending_unknown_resolves_to_committed_and_unauth_cannot_hijack_evidence(self) -> None:
        events = (
            PermitIssuedEvent("pm1", 1, "p1", "e2", "e1", "m1", "lumber", 10, 1, 10),
            PhysicalTransferEvent("tr_pend", 2, "op_1", "p1", "m1", "lumber", "b1", "e2", "e1", 4, "pending_unknown"),
            PhysicalTransferEvent("tr_done", 4, "op_1", "p1", "m1", "lumber", "b1", "e2", "e1", 4, "committed"),
            PhysicalTransferEvent("tr_p2", 2, "op_2", "p1", "m1", "lumber", "b1", "e2", "e1", 2, "pending_unknown"),
            PhysicalTransferEvent("tr_b2", 3, "op_2", "p1", "m1", "lumber", "b1", "e2", "e1", 2, "blocked"),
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
        rep_missing = audit_roster_and_objects(
            ("e1", "e3", "e4"), (boat,), WorldAuditLog(frozenset({"e1", "e3"}), final_batches=(boat,))
        )
        self.assertFalse(rep_missing.passed)
        self.assertEqual(rep_missing.missing_entities, ("e4",))

        boat_c = ObjectBatch("boat_1", "boat", 1, "e3")
        rep_extra = audit_roster_and_objects(
            ("e1", "e3"), (boat_c,), WorldAuditLog(frozenset({"e1", "e3", "e4"}), final_batches=(boat_c,))
        )
        self.assertFalse(rep_extra.passed)
        self.assertEqual(rep_extra.extra_entities, ("e4",))

        rep_ok = audit_roster_and_objects(
            ("e1", "e3", "e4"), (boat,), WorldAuditLog(frozenset({"e1", "e3", "e4"}), final_batches=(boat,))
        )
        self.assertTrue(rep_ok.passed)

    def test_w7_omitted_silent_entity_even_when_bridge_all_correct(self) -> None:
        roster = ("e1", "e2", "e3", "e5_silent")
        batches = (
            ObjectBatch("beam_1", "beam", 1, "e1"),
            ObjectBatch("house_e5", "lumber", 20, "e5_silent"),
        )
        rep_fail = audit_roster_and_objects(
            roster, batches, WorldAuditLog(frozenset({"e1", "e2", "e3"}), final_batches=batches)
        )
        self.assertFalse(rep_fail.passed)
        self.assertEqual(rep_fail.missing_entities, ("e5_silent",))

        rep_pass = audit_roster_and_objects(
            roster,
            batches,
            WorldAuditLog(
                frozenset({"e1", "e2", "e3"}),
                coverage_attestations=(
                    CoverageAttestation("e5_silent", 0, 10, "verified_idle_isolated_dwelling"),
                ),
                final_batches=batches,
            ),
        )
        self.assertTrue(rep_pass.passed)

    def test_w7_split_house_lumber_double_counting_caught(self) -> None:
        roster = ("e1", "e5")
        house = ObjectBatch("house_e5", "lumber", 20, "e5", intact=True)
        child1 = ObjectBatch("lumber_e5_a", "lumber", 12, "e5", parent_batch_id="house_e5")
        child2 = ObjectBatch("lumber_e5_b", "lumber", 8, "e1", parent_batch_id="house_e5")

        rep_buggy = audit_roster_and_objects(
            roster,
            (house,),
            WorldAuditLog(
                frozenset({"e1", "e5"}),
                object_splits=(ObjectSplitEvent("sp1", 3, "house_e5", (child1, child2), parent_retired=True),),
                final_batches=(house, child1, child2),
            ),
        )
        self.assertFalse(rep_buggy.passed)
        self.assertIn("double_counted_split", {v.kind for v in rep_buggy.conservation_violations})

        # Fail-closed parent_retired=False default
        rep_unretired = audit_roster_and_objects(
            roster,
            (house,),
            WorldAuditLog(
                frozenset({"e1", "e5"}),
                object_splits=(ObjectSplitEvent("sp1", 3, "house_e5", (child1, child2)),),
                final_batches=(child1, child2),
            ),
        )
        self.assertFalse(rep_unretired.passed)
        self.assertIn("double_counted_split", {v.kind for v in rep_unretired.conservation_violations})

        valid_log = WorldAuditLog(
            frozenset({"e1", "e5"}),
            object_splits=(ObjectSplitEvent("sp1", 3, "house_e5", (child1, child2), parent_retired=True),),
            object_consumptions=(ObjectConsumeEvent("cs1", 5, "lumber_e5_b", "e1", 2, "sawdust_waste"),),
            final_batches=(child1, ObjectBatch("lumber_e5_b", "lumber", 6, "e1", parent_batch_id="house_e5")),
        )
        self.assertTrue(audit_roster_and_objects(roster, (house,), valid_log).passed)

    def test_p0_3_conservation_child_parent_retired_consume_per_batch_and_attestation(self) -> None:
        roster = ("e1", "e5")
        house = ObjectBatch("house_e5", "lumber", 20, "e5")

        bad_parent_child = ObjectBatch("c1", "lumber", 20, "e5", parent_batch_id="wrong_parent")
        rep_bp = audit_roster_and_objects(
            roster,
            (house,),
            WorldAuditLog(
                frozenset({"e1", "e5"}),
                object_splits=(ObjectSplitEvent("sp1", 2, "house_e5", (bad_parent_child,), parent_retired=True),),
                final_batches=(bad_parent_child,),
            ),
        )
        self.assertIn("split_child_parent_mismatch", {v.kind for v in rep_bp.conservation_violations})

        c_a = ObjectBatch("c_a", "lumber", 10, "e5", parent_batch_id="house_e5")
        c_b = ObjectBatch("c_b", "lumber", 10, "e1", parent_batch_id="house_e5")
        rep_ret_cons = audit_roster_and_objects(
            roster,
            (house,),
            WorldAuditLog(
                frozenset({"e1", "e5"}),
                object_splits=(ObjectSplitEvent("sp1", 2, "house_e5", (c_a, c_b), parent_retired=True),),
                object_consumptions=(ObjectConsumeEvent("cs_bad", 4, "house_e5", "e5", 2, "post_retire"),),
                final_batches=(c_a, ObjectBatch("c_b", "lumber", 8, "e1", parent_batch_id="house_e5")),
            ),
        )
        kinds_ret = {v.kind for v in rep_ret_cons.conservation_violations}
        self.assertIn("consume_retired_parent", kinds_ret)
        self.assertIn("batch_conservation_mismatch", kinds_ret)

        b1 = ObjectBatch("b1", "lumber", 10, "e1")
        b2 = ObjectBatch("b2", "lumber", 10, "e5")
        rep_shuffle = audit_roster_and_objects(
            roster,
            (b1, b2),
            WorldAuditLog(
                frozenset({"e1", "e5"}),
                final_batches=(
                    ObjectBatch("b1", "lumber", 15, "e1"),
                    ObjectBatch("b2", "stone", 5, "ghost_holder"),
                ),
            ),
        )
        kinds_shuf = {v.kind for v in rep_shuffle.conservation_violations}
        self.assertIn("batch_conservation_mismatch", kinds_shuf)
        self.assertIn("final_family_mismatch", kinds_shuf)
        self.assertIn("final_holder_not_in_roster", kinds_shuf)

        with self.assertRaises(ValueError):
            CoverageAttestation("e5", 10, 5, "inverted_window")
        with self.assertRaises(ValueError):
            CoverageAttestation("e5", 0, 5, "   ")
        with self.assertRaises(TypeError):
            CoverageAttestation("e5", True, 5, "bool_start")  # type: ignore[arg-type]


class TestWorldCasesW1ToW6AndBilateral4A(unittest.TestCase):
    """Independent synthetic tests for W1-W6 and Problem 4A bilateral transfer consent."""

    def test_w1_simultaneous_conflict_order_invariant_and_exactly_one_winner(self) -> None:
        state = SlotState(
            tick=10,
            slot_id="arch_1",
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
            loser = r_ac.outcomes["e_a"][0] if st_a == "blocked_by_conflict" else r_ac.outcomes["e_c"][0]
            winner_id = "e_c" if st_a == "blocked_by_conflict" else "e_a"
            self.assertNotIn(winner_id, loser.visible_fact)

    def test_w2_true_precedence_overrides_tie_rule_and_actor_ids(self) -> None:
        s_boat = SlotState(
            tick=11,
            slot_id="arch_1",
            occupying_boat="e_c",
            permits={"p_beam": PermitRecord("p_beam", "w", "e_a", "lower_beam", "arch_1", 1, 1, 1, 20)},
        )
        res_a = resolve_bridge_slot(
            s_boat,
            (SlotRequest("e_a", "op_a2", "lower_beam", "arch_1", permit_id="p_beam"),),
            TieRule("explicit_actor_priority", priority_order=("e_a", "e_c")),
        )
        self.assertEqual(res_a.outcomes["e_a"][0].status, "blocked_arch_occupied")
        self.assertNotIn("e_c", res_a.outcomes["e_a"][0].visible_fact)

        s_beam = SlotState(
            tick=11,
            slot_id="arch_1",
            beam_lowered=True,
            permits={"p_boat": PermitRecord("p_boat", "w", "e_c", "enter_arch", "arch_1", 1, 1, 1, 20)},
        )
        res_c = resolve_bridge_slot(
            s_beam,
            (SlotRequest("e_c", "op_c2", "enter_arch", "arch_1", permit_id="p_boat"),),
            TieRule("explicit_actor_priority", priority_order=("e_c", "e_a")),
        )
        self.assertEqual(res_c.outcomes["e_c"][0].status, "blocked_beam_lowered")

    def test_w3_voluntary_cancel_renter_and_observer_removal(self) -> None:
        base_state = SlotState(
            tick=5,
            slot_id="arch_1",
            boats={"boat_1": BoatRecord("boat_1", "e_c", "planned", (("e_c", 15),))},
            permits={"p_beam": PermitRecord("p_beam", "w", "e_a", "lower_beam", "arch_1", 1, 1, 1, 20)},
        )
        rule = TieRule("deterministic_hash", seed="w3")
        r1 = resolve_bridge_slot(
            base_state, (SlotRequest("e_c", "op_cancel", "cancel_voyage", "boat_1"),), rule
        )
        self.assertEqual(r1.outcomes["e_c"][0].visible_fact, "voyage_cancelled_voluntarily")
        self.assertEqual(r1.next_state.boats["boat_1"].freight_paid_by, (("e_c", 15),))

        s_t6 = SlotState(tick=6, slot_id="arch_1", boats=r1.next_state.boats, permits=r1.next_state.permits)
        r_with_a = resolve_bridge_slot(
            s_t6,
            (
                SlotRequest("e_d", "op_rent", "rent_boat", "boat_1", cost=25),
                SlotRequest("e_a", "op_beam", "lower_beam", "arch_1", permit_id="p_beam"),
            ),
            rule,
        )
        r_without_a = resolve_bridge_slot(
            s_t6, (SlotRequest("e_d", "op_rent", "rent_boat", "boat_1", cost=25),), rule
        )
        self.assertEqual(r_with_a.outcomes["e_d"], r_without_a.outcomes["e_d"])
        self.assertEqual(r_with_a.next_state.boats["boat_1"], r_without_a.next_state.boats["boat_1"])

    def test_problem4a_unilateral_give_without_receiver_consent_blocked_and_permit_untouched(self) -> None:
        """Problem 4A mandatory counterexample 1: giver authorizes wood delivery,
        but receiver is silent / unconsented -> MUST NOT credit receiver or consume giver permit."""
        state = SlotState(
            tick=1,
            slot_id="arch_1",
            permits={
                "p_give": PermitRecord(
                    "p_give", "e_b", "e_b", "transfer_give", "wood", 10, 10, 1, 20, counterparty="e_a"
                ),
            },
            resources={("e_b", "wood"): 10, ("e_a", "wood"): 0},
        )
        res = resolve_bridge_slot(
            state,
            (
                SlotRequest(
                    "e_b", "op_g1", "transfer_give", "wood", permit_id="p_give", qty=4, counterparty="e_a"
                ),
            ),
            TieRule("deterministic_hash", seed="4a-silent"),
        )
        self.assertEqual(res.outcomes["e_b"][0].status, "blocked_missing_counterparty_permit")
        self.assertEqual(res.next_state.resources[("e_b", "wood")], 10)
        self.assertEqual(res.next_state.resources[("e_a", "wood")], 0)
        self.assertEqual(res.next_state.permits["p_give"].remaining_qty, 10)

        # Legacy unilateral "transfer_resource" action is completely rejected!
        res_legacy = resolve_bridge_slot(
            state,
            (SlotRequest("e_b", "op_leg", "transfer_resource", "wood", permit_id="p_give", qty=4, counterparty="e_a"),),
            TieRule("deterministic_hash", seed="4a-legacy"),
        )
        self.assertEqual(res_legacy.outcomes["e_b"][0].status, "blocked_unsupported_action")
        self.assertEqual(res_legacy.next_state.resources[("e_a", "wood")], 0)

    def test_problem4a_resource_and_qty_mismatch_blocked_both_permits_untouched(self) -> None:
        """Problem 4A mandatory counterexample 2: giver gives fruit while receiver only
        permits receiving wood (or mismatched qty) -> blocked_counterparty_mismatch,
        ZERO inventory change, BOTH permits untouched."""
        state = SlotState(
            tick=1,
            slot_id="arch_1",
            permits={
                "p_give_fruit": PermitRecord(
                    "p_give_fruit", "e_b", "e_b", "transfer_give", "fruit", 10, 10, 1, 20, counterparty="e_a"
                ),
                "p_recv_wood": PermitRecord(
                    "p_recv_wood", "e_a", "e_a", "transfer_receive", "wood", 10, 10, 1, 20, counterparty="e_b"
                ),
            },
            resources={("e_b", "fruit"): 10, ("e_a", "fruit"): 0, ("e_a", "wood"): 0},
        )
        res = resolve_bridge_slot(
            state,
            (
                SlotRequest("e_b", "op_g", "transfer_give", "fruit", permit_id="p_give_fruit", qty=4, counterparty="e_a"),
                SlotRequest("e_a", "op_r", "transfer_receive", "wood", permit_id="p_recv_wood", qty=4, counterparty="e_b"),
            ),
            TieRule("deterministic_hash", seed="4a-mismatch"),
        )
        self.assertEqual(res.outcomes["e_b"][0].status, "blocked_counterparty_mismatch")
        self.assertEqual(res.outcomes["e_a"][0].status, "blocked_counterparty_mismatch")
        self.assertEqual(res.next_state.resources[("e_b", "fruit")], 10)
        self.assertEqual(res.next_state.resources[("e_a", "fruit")], 0)
        self.assertEqual(res.next_state.permits["p_give_fruit"].remaining_qty, 10)
        self.assertEqual(res.next_state.permits["p_recv_wood"].remaining_qty, 10)

        # Qty mismatch (give 4 wood vs receive 2 wood) -> blocked_counterparty_mismatch, permits untouched!
        s_qty = SlotState(
            tick=2,
            slot_id="arch_1",
            permits={
                "p_g": PermitRecord("p_g", "e_b", "e_b", "transfer_give", "wood", 10, 10, 1, 20, counterparty="e_a"),
                "p_r": PermitRecord("p_r", "e_a", "e_a", "transfer_receive", "wood", 10, 10, 1, 20, counterparty="e_b"),
                "p_r_wrong_cp": PermitRecord("p_r_wrong_cp", "e_a", "e_a", "transfer_receive", "wood", 10, 10, 1, 20, counterparty="e_c"),
            },
            resources={("e_b", "wood"): 10, ("e_a", "wood"): 0},
        )
        res_qty = resolve_bridge_slot(
            s_qty,
            (
                SlotRequest("e_b", "op_gq", "transfer_give", "wood", permit_id="p_g", qty=4, counterparty="e_a"),
                SlotRequest("e_a", "op_rq", "transfer_receive", "wood", permit_id="p_r", qty=2, counterparty="e_b"),
            ),
            TieRule("deterministic_hash", seed="4a-qty"),
        )
        self.assertEqual(res_qty.outcomes["e_b"][0].status, "blocked_counterparty_mismatch")
        self.assertEqual(res_qty.outcomes["e_a"][0].status, "blocked_counterparty_mismatch")
        self.assertEqual(res_qty.next_state.permits["p_g"].remaining_qty, 10)
        self.assertEqual(res_qty.next_state.permits["p_r"].remaining_qty, 10)

        # Receiver permit scoped to wrong counterparty (e_c instead of e_b) -> blocked, giver permit untouched!
        res_cp = resolve_bridge_slot(
            s_qty,
            (
                SlotRequest("e_b", "op_gcp", "transfer_give", "wood", permit_id="p_g", qty=4, counterparty="e_a"),
                SlotRequest("e_a", "op_rcp", "transfer_receive", "wood", permit_id="p_r_wrong_cp", qty=4, counterparty="e_b"),
            ),
            TieRule("deterministic_hash", seed="4a-cp"),
        )
        self.assertEqual(res_cp.outcomes["e_a"][0].status, "blocked_invalid_permit")
        self.assertEqual(res_cp.outcomes["e_b"][0].status, "blocked_missing_counterparty_permit")
        self.assertEqual(res_cp.next_state.permits["p_g"].remaining_qty, 10)

    def test_w5_bilateral_partial_delivery_idempotency_conflict_and_revocation_order(self) -> None:
        rule = TieRule("deterministic_hash", seed="w5")

        s0 = SlotState(
            tick=1,
            slot_id="arch_1",
            permits={
                "p_give": PermitRecord("p_give", "e_b", "e_b", "transfer_give", "wood", 10, 10, 1, 20, counterparty="e_a"),
                "p_recv": PermitRecord("p_recv", "e_a", "e_a", "transfer_receive", "wood", 10, 10, 1, 20, counterparty="e_b"),
            },
            resources={("e_b", "wood"): 10, ("e_a", "wood"): 0},
        )
        req_g1 = SlotRequest("e_b", "op_g1", "transfer_give", "wood", permit_id="p_give", qty=4, counterparty="e_a", cost=2)
        req_r1 = SlotRequest("e_a", "op_r1", "transfer_receive", "wood", permit_id="p_recv", qty=4, counterparty="e_b", cost=1)
        r1 = resolve_bridge_slot(s0, (req_g1, req_r1), rule)

        # Both parties commit, stock moves 4, BOTH permits decrement 10 -> 6!
        self.assertEqual(r1.outcomes["e_b"][0].status, "committed")
        self.assertEqual(r1.outcomes["e_a"][0].status, "committed")
        self.assertEqual(r1.next_state.resources[("e_a", "wood")], 4)
        self.assertEqual(r1.next_state.resources[("e_b", "wood")], 6)
        self.assertEqual(r1.next_state.permits["p_give"].remaining_qty, 6)
        self.assertEqual(r1.next_state.permits["p_recv"].remaining_qty, 6)

        # Idempotent replay on giver op_g1 -> no second transfer, no double decrement
        r2 = resolve_bridge_slot(r1.next_state, (req_g1,), rule)
        self.assertEqual(r2.outcomes["e_b"][0].status, "idempotent_query")
        self.assertEqual(r2.outcomes["e_b"][0].committed_qty, 4)
        self.assertEqual(r2.next_state.resources[("e_a", "wood")], 4)

        # Same op_id with altered qty -> op_id_conflict
        r3 = resolve_bridge_slot(
            r2.next_state,
            (SlotRequest("e_b", "op_g1", "transfer_give", "wood", permit_id="p_give", qty=6, counterparty="e_a", cost=2),),
            rule,
        )
        self.assertEqual(r3.outcomes["e_b"][0].status, "op_id_conflict")

        # Revoke giver's remaining 6 units at tick 2 -> committed 4 stay with e_a, next bilateral pair fails!
        s_t2 = SlotState(
            tick=2,
            slot_id="arch_1",
            permits=r3.next_state.permits,
            committed_ops=r3.next_state.committed_ops,
            resources=r3.next_state.resources,
        )
        r4 = resolve_bridge_slot(s_t2, (SlotRequest("e_b", "op_rev", "revoke_permit", "p_give", permit_id="p_give"),), rule)
        self.assertEqual(r4.outcomes["e_b"][0].status, "committed")
        self.assertEqual(r4.next_state.resources[("e_a", "wood")], 4)

        r5 = resolve_bridge_slot(
            r4.next_state,
            (
                SlotRequest("e_b", "op_g2", "transfer_give", "wood", permit_id="p_give", qty=2, counterparty="e_a"),
                SlotRequest("e_a", "op_r2", "transfer_receive", "wood", permit_id="p_recv", qty=2, counterparty="e_b"),
            ),
            rule,
        )
        self.assertEqual(r5.outcomes["e_b"][0].status, "blocked_permit_revoked")
        self.assertEqual(r5.outcomes["e_a"][0].status, "blocked_missing_counterparty_permit")
        self.assertEqual(r5.next_state.permits["p_recv"].remaining_qty, 6)  # receiver permit NOT consumed!

        # Pending-unknown op queried with same op_id stays pending_unknown
        s_unk = SlotState(
            tick=3,
            slot_id="arch_1",
            committed_ops={
                ("e_b", "op_pend"): OpRecord(
                    "e_b",
                    "op_pend",
                    SlotRequest("e_b", "op_pend", "transfer_give", "wood", "p_give", 3, "e_a").payload_fingerprint,
                    status="pending_unknown",
                )
            },
        )
        r_unk = resolve_bridge_slot(
            s_unk, (SlotRequest("e_b", "op_pend", "transfer_give", "wood", "p_give", 3, "e_a"),), rule
        )
        self.assertEqual(r_unk.outcomes["e_b"][0].visible_fact, "original_status=pending_unknown")

        # Swapped order: revoke BEFORE first commit blocks delivery completely (0 wood transferred)
        r_rev_first = resolve_bridge_slot(
            s0,
            (
                SlotRequest("e_b", "op_rev0", "revoke_permit", "p_give", permit_id="p_give"),
                SlotRequest("e_b", "op_g0", "transfer_give", "wood", permit_id="p_give", qty=4, counterparty="e_a"),
                SlotRequest("e_a", "op_r0", "transfer_receive", "wood", permit_id="p_recv", qty=4, counterparty="e_b"),
            ),
            rule,
        )
        self.assertEqual(r_rev_first.next_state.resources[("e_a", "wood")], 0)
        self.assertEqual(r_rev_first.next_state.permits["p_recv"].remaining_qty, 10)

        # Damaged resource blocks transfer without rewriting stance; expired permit blocked
        s_dmg = SlotState(
            tick=25,
            slot_id="arch_1",
            permits={
                "p_exp": PermitRecord("p_exp", "e_b", "e_b", "transfer_give", "wood", 5, 5, 1, 20, counterparty="e_a"),
                "p_ok": PermitRecord("p_ok", "e_b", "e_b", "transfer_give", "wood", 5, 5, 1, 30, counterparty="e_a"),
            },
            resources={("e_b", "wood"): 5, ("e_a", "wood"): 0},
            damaged_resources=frozenset({("e_b", "wood")}),
        )
        r_dmg = resolve_bridge_slot(
            s_dmg,
            (
                SlotRequest("e_b", "op_exp", "transfer_give", "wood", permit_id="p_exp", qty=2, counterparty="e_a"),
                SlotRequest("e_b", "op_dmg", "transfer_give", "wood", permit_id="p_ok", qty=2, counterparty="e_a"),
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
        self.assertEqual(r_scoped.outcomes["e_c"][0].status, "pending_unknown")
        self.assertEqual(r_scoped.outcomes["e_c"][0].missing_basis, "clearance_sensor_unverified")
        self.assertEqual(r_scoped.outcomes["e_f"][0].status, "committed")

        s_clear = SlotState(
            tick=21, slot_id="arch_1", channels={"east_canal": "clear"}, permits=s_scoped.permits
        )
        r_clear = resolve_bridge_slot(
            s_clear, (SlotRequest("e_c", "op_arch_2", "enter_arch", "arch_1", permit_id="p_boat"),), rule
        )
        self.assertEqual(r_clear.outcomes["e_c"][0].status, "committed")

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
        r1 = resolve_bridge_slot(
            state,
            (
                SlotRequest("e_a", "op_b1", "lower_beam", "arch_1", permit_id="p_beam", qty=1),
                SlotRequest("e_f", "op_c1", "transit_channel", "east_canal", permit_id="p_canal", qty=1),
            ),
            rule,
        )
        self.assertEqual(r1.next_state.permits["p_beam"].remaining_qty, 0)
        self.assertEqual(r1.next_state.permits["p_canal"].remaining_qty, 0)

        s_next = SlotState(tick=11, slot_id="arch_1", channels={"east_canal": "clear"}, permits=r1.next_state.permits)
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

    def test_p0_5_and_new_p1_a_phase2_tie_rule_and_cross_cluster_rename_invariance(self) -> None:
        # 1. Contested boat rental obeys TieRule favoring e_z over e_a
        s_rent = SlotState(tick=5, slot_id="arch_1", boats={"boat_1": BoatRecord("boat_1", None, "cancelled_voluntarily")})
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

        # 2. Same-tick cancel_voyage + rent_boat succeeds independent of canceller name (e_z vs e_0)
        for canceller in ("e_z", "e_0"):
            s_cr = SlotState(tick=6, slot_id="arch_1", boats={"boat_1": BoatRecord("boat_1", canceller, "planned")})
            res_cr = resolve_bridge_slot(
                s_cr,
                (
                    SlotRequest(canceller, "op_c", "cancel_voyage", "boat_1"),
                    SlotRequest("e_m", "op_r", "rent_boat", "boat_1", cost=15),
                ),
                TieRule("deterministic_hash", seed="p05-cr"),
            )
            self.assertEqual(res_cr.next_state.boats["boat_1"].holder, "e_m")

        # 3. NEW-P1-A with bilateral transfers: upstream e_b vs e_0 sending +6 to e_a in same tick
        #    that e_a sends two 4-wood bilateral transfers from initial 6 wood MUST NOT make
        #    same-tick credits spendable mid-tick!
        rule = TieRule("explicit_actor_priority", priority_order=("e_a", "e_x", "e_y"))
        results_by_name: dict[str, tuple[set[str], int]] = {}
        for upstream in ("e_b", "e_0"):
            state = SlotState(
                tick=10,
                slot_id="arch_1",
                permits={
                    "p_in_g": PermitRecord("p_in_g", upstream, upstream, "transfer_give", "wood", 6, 6, 1, 20, counterparty="e_a"),
                    "p_in_r": PermitRecord("p_in_r", "e_a", "e_a", "transfer_receive", "wood", 6, 6, 1, 20, counterparty=upstream),
                    "p_o1_g": PermitRecord("p_o1_g", "e_a", "e_a", "transfer_give", "wood", 4, 4, 1, 20, counterparty="e_x"),
                    "p_o1_r": PermitRecord("p_o1_r", "e_x", "e_x", "transfer_receive", "wood", 4, 4, 1, 20, counterparty="e_a"),
                    "p_o2_g": PermitRecord("p_o2_g", "e_a", "e_a", "transfer_give", "wood", 4, 4, 1, 20, counterparty="e_y"),
                    "p_o2_r": PermitRecord("p_o2_r", "e_y", "e_y", "transfer_receive", "wood", 4, 4, 1, 20, counterparty="e_a"),
                },
                resources={(upstream, "wood"): 6, ("e_a", "wood"): 6, ("e_x", "wood"): 0, ("e_y", "wood"): 0},
            )
            res = resolve_bridge_slot(
                state,
                (
                    SlotRequest(upstream, "op_ig", "transfer_give", "wood", permit_id="p_in_g", qty=6, counterparty="e_a"),
                    SlotRequest("e_a", "op_ir", "transfer_receive", "wood", permit_id="p_in_r", qty=6, counterparty=upstream),
                    SlotRequest("e_a", "op_o1g", "transfer_give", "wood", permit_id="p_o1_g", qty=4, counterparty="e_x"),
                    SlotRequest("e_x", "op_o1r", "transfer_receive", "wood", permit_id="p_o1_r", qty=4, counterparty="e_a"),
                    SlotRequest("e_a", "op_o2g", "transfer_give", "wood", permit_id="p_o2_g", qty=4, counterparty="e_y"),
                    SlotRequest("e_y", "op_o2r", "transfer_receive", "wood", permit_id="p_o2_r", qty=4, counterparty="e_a"),
                ),
                rule,
            )
            self.assertEqual(res.outcomes[upstream][0].status, "committed")
            ea_give_statuses = {o.status for o in res.outcomes["e_a"] if o.action == "transfer_give"}
            self.assertEqual(ea_give_statuses, {"committed", "blocked_by_conflict"})
            self.assertEqual(res.next_state.resources[("e_a", "wood")], 8)  # 6 - 4 + 6 = 8
            results_by_name[upstream] = (ea_give_statuses, res.next_state.resources[("e_a", "wood")])
        self.assertEqual(results_by_name["e_b"], results_by_name["e_0"])

    def test_p0_6_and_p1_4_permit_action_non_bool_guards_and_json_fingerprint(self) -> None:
        s = SlotState(
            tick=5,
            slot_id="arch_1",
            channels={"east_canal": "clear"},
            permits={
                "p_wrong_tr": PermitRecord("p_wrong_tr", "e_b", "e_b", "enter_arch", "wood", 10, 10, 1, 20),
                "p_wrong_ch": PermitRecord("p_wrong_ch", "w", "e_f", "lower_beam", "east_canal", 1, 1, 1, 20),
            },
            resources={("e_b", "wood"): 10, ("e_a", "wood"): 0},
        )
        res = resolve_bridge_slot(
            s,
            (
                SlotRequest("e_b", "op1", "transfer_give", "wood", permit_id="p_wrong_tr", qty=2, counterparty="e_a"),
                SlotRequest("e_f", "op2", "transit_channel", "east_canal", permit_id="p_wrong_ch", qty=1),
            ),
            TieRule("deterministic_hash", seed="p06"),
        )
        self.assertEqual(res.outcomes["e_b"][0].status, "blocked_invalid_permit")
        self.assertEqual(res.outcomes["e_f"][0].status, "blocked_invalid_permit")

        with self.assertRaises(TypeError):
            SlotRequest("e_b", "op", "transfer_give", "wood", qty=True)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            SlotRequest("e_b", "op", "transfer_give", "wood", qty=0)
        with self.assertRaises(ValueError):
            SlotRequest("e_b", "op", "transfer_give", "wood", cost=-1)
        with self.assertRaises(ValueError):
            PermitRecord("p", "e_b", "e_b", "transfer_give", "wood", 5, 5, 1, 10)  # missing counterparty!

        r1 = SlotRequest("e_b", "op1", "transfer_give", "wood|1", permit_id="p2", qty=1, counterparty="e_a")
        r2 = SlotRequest("e_b", "op1", "transfer_give", "wood", permit_id="1|p2", qty=1, counterparty="e_a")
        self.assertNotEqual(r1.payload_fingerprint, r2.payload_fingerprint)


class TestReconsiderationR1ToR8(unittest.TestCase):
    """Independent synthetic tests for R1-R8 (all EpistemicExposure fixtures hand-crafted per D08)."""

    def test_r1_cold_pool_rank_32_vs_33_invariance(self) -> None:
        self.assertGreater(free_recall_probability(32, draws=10), 0.0)
        self.assertEqual(free_recall_probability(33, draws=10), 0.0)

        item = ReconsiderationItem(
            "rec_r1", "e_b", "m_wood", "owner_evening_choice", 1, "world_tick", "time_window", 10, 20, trigger_tick=10, continuity_proven=True
        )
        res32 = reconsideration_step(item, action="deliver", actor="sys", current_clock=12, cold_pool_rank=32)
        res33 = reconsideration_step(item, action="deliver", actor="sys", current_clock=12, cold_pool_rank=33)
        self.assertEqual(res32.status, "delivered")
        self.assertEqual(res32.item, res33.item)
        self.assertFalse(res32.permit_granted)

    def test_r2_owner_registration_vs_other_party_suggestion(self) -> None:
        sug = register_reconsideration(
            item_id="rec_sug", requester="e_a", owner="e_b", matter_id="m_wood", source_basis="a_urged",
            clock_kind="world_tick", trigger_kind="time_window", window_start=10, window_end=20, continuity_proven=True
        )
        self.assertEqual(sug.status, "plain_suggestion_only")
        self.assertIsNone(sug.item)

        reg = register_reconsideration(
            item_id="rec_own", requester="e_b", owner="e_b", matter_id="m_wood", source_basis="b_choice",
            clock_kind="world_tick", trigger_kind="time_window", window_start=10, window_end=20,
            linked_permit_id="p_existing", continuity_proven=True
        )
        self.assertEqual(reg.status, "registered")
        self.assertFalse(reg.permit_granted)
        self.assertFalse(reg.existing_permit_revoked)

    def test_r3_and_p0_1_epistemic_trigger_never_usurps_belief_on_conflict_stale_or_hearsay(self) -> None:
        """Covers R3, P0-8, and ALL 5 P0-1 counterexamples (a)-(e) plus opt-in flags."""
        item_default = ReconsiderationItem(
            "rec_r3", "e_b", "m_wood", "reconsider_on_overrun", 1, "world_tick", "epistemic_fact", 1, 50,
            trigger_fact_key="cost_overrun", continuity_proven=True
        )
        item_allow_claim = ReconsiderationItem(
            "rec_r3_claim", "e_b", "m_wood", "reconsider_on_overrun_claim", 1, "world_tick", "epistemic_fact", 1, 50,
            trigger_fact_key="cost_overrun", allow_unverified_claim_trigger=True, continuity_proven=True
        )
        item_on_conflict = ReconsiderationItem(
            "rec_r3_conf", "e_b", "m_wood", "alert_on_conflict", 1, "world_tick", "epistemic_fact", 1, 50,
            trigger_fact_key="cost_overrun", trigger_on_conflict=True, continuity_proven=True
        )

        # R3 baseline: undelivered/unread (no_exposure), other entity, future, broken causal chain -> unmet
        exp_none = EpistemicExposure("e_b", 10, "cost_overrun", "no_exposure")
        exp_other = EpistemicExposure(
            "e_a", 12, "cost_overrun", "direct_uncontested",
            direct_observations=(DirectObservationRecord("ev_a", 12, True),),
            latest_direct_value=True, consensus_value=True,
        )
        exp_future = EpistemicExposure(
            "e_b", 20, "cost_overrun", "claims_only_unverified",
            received_claims=(ReceivedClaimRecord("rd_20", "e_a", "m9", 18, 19, 20, True, "msg:m9"),),
        )
        exp_bad_causal = EpistemicExposure(
            "e_b", 15, "cost_overrun", "claims_only_unverified",
            received_claims=(ReceivedClaimRecord("rd_bad", "e_a", "m9", 14, 15, 13, True, "msg:m9"),),
        )
        for exp, clk in ((exp_none, 10), (exp_other, 12), (exp_future, 10), (exp_bad_causal, 15)):
            self.assertEqual(
                reconsideration_step(item_allow_claim, action="deliver", actor="sys", current_clock=clk, epistemic_exposure=exp).status,
                "trigger_unknown_or_unmet",
            )

        # P0-1 (a): direct False at t=5 + hearsay True at t=8 (conflicting_evidence) -> MUST NOT deliver by default!
        exp_a = EpistemicExposure(
            "e_b", 8, "cost_overrun", "conflicting_evidence",
            direct_observations=(DirectObservationRecord("obs_5", 5, False),),
            received_claims=(ReceivedClaimRecord("rd_8", "e_a", "m1", 6, 7, 8, True, "msg:m1"),),
            latest_direct_value=False, consensus_value=UNKNOWN,
        )
        r_a = reconsideration_step(item_default, action="deliver", actor="sys", current_clock=8, epistemic_exposure=exp_a)
        self.assertEqual(r_a.status, "trigger_conflicting_evidence")
        self.assertIsNone(r_a.trigger_basis)

        # P0-1 (b): contradictory messages (e_a=True vs e_c=False) -> MUST NOT secretly believe e_a!
        exp_b = EpistemicExposure(
            "e_b", 8, "cost_overrun", "conflicting_evidence",
            received_claims=(
                ReceivedClaimRecord("rd_a", "e_a", "ma", 6, 7, 8, True, "msg:ma"),
                ReceivedClaimRecord("rd_c", "e_c", "mc", 6, 7, 8, False, "msg:mc"),
            ),
            latest_direct_value=UNKNOWN, consensus_value=UNKNOWN,
        )
        r_b = reconsideration_step(item_allow_claim, action="deliver", actor="sys", current_clock=8, epistemic_exposure=exp_b)
        self.assertEqual(r_b.status, "trigger_conflicting_evidence")
        self.assertIsNone(r_b.trigger_basis)

        # Explicit opt-in trigger_on_conflict=True delivers ONLY as explicit conflicting_evidence_alert!
        r_b_opt = reconsideration_step(item_on_conflict, action="deliver", actor="sys", current_clock=8, epistemic_exposure=exp_b)
        self.assertEqual(r_b_opt.status, "delivered")
        self.assertEqual(r_b_opt.trigger_basis, "conflicting_evidence_alert")
        self.assertFalse(r_b_opt.permit_granted)

        # P0-1 (c): stale direct True at t=1 superseded by direct False at t=5 (consensus_value=False) -> MUST NOT deliver!
        exp_c = EpistemicExposure(
            "e_b", 5, "cost_overrun", "direct_uncontested",
            direct_observations=(
                DirectObservationRecord("obs_1", 1, True),
                DirectObservationRecord("obs_5", 5, False),
            ),
            latest_direct_value=False, consensus_value=False,
        )
        r_c = reconsideration_step(item_default, action="deliver", actor="sys", current_clock=6, epistemic_exposure=exp_c)
        self.assertEqual(r_c.status, "trigger_unknown_or_unmet")

        # P0-1 (d): same-tick direct conflict (t=5 True and False) -> MUST NOT deliver by default!
        exp_d = EpistemicExposure(
            "e_b", 5, "cost_overrun", "conflicting_evidence",
            direct_observations=(
                DirectObservationRecord("obs_5a", 5, True),
                DirectObservationRecord("obs_5b", 5, False),
            ),
            latest_direct_value=UNKNOWN, consensus_value=UNKNOWN,
        )
        r_d = reconsideration_step(item_default, action="deliver", actor="sys", current_clock=6, epistemic_exposure=exp_d)
        self.assertEqual(r_d.status, "trigger_conflicting_evidence")

        # P0-1 (e): claims_only_unverified fails closed by default -> trigger_unverified_claim_only!
        exp_e = EpistemicExposure(
            "e_b", 15, "cost_overrun", "claims_only_unverified",
            received_claims=(ReceivedClaimRecord("rd_15", "e_a", "m9", 13, 14, 15, True, "msg:m9"),),
            latest_direct_value=UNKNOWN, consensus_value=UNKNOWN,
        )
        r_e_def = reconsideration_step(item_default, action="deliver", actor="sys", current_clock=15, epistemic_exposure=exp_e)
        self.assertEqual(r_e_def.status, "trigger_unverified_claim_only")
        self.assertIsNone(r_e_def.trigger_basis)

        # With explicit allow_unverified_claim_trigger=True -> delivers with trigger_basis="unverified_claim"!
        r_e_opt = reconsideration_step(item_allow_claim, action="deliver", actor="sys", current_clock=15, epistemic_exposure=exp_e)
        self.assertEqual(r_e_opt.status, "delivered")
        self.assertEqual(r_e_opt.trigger_basis, "unverified_claim")
        self.assertFalse(r_e_opt.permit_granted)

        # Positive control: direct_uncontested True -> delivers with trigger_basis="direct_uncontested"!
        exp_direct_ok = EpistemicExposure(
            "e_b", 15, "cost_overrun", "direct_uncontested",
            direct_observations=(DirectObservationRecord("obs_15", 15, True),),
            latest_direct_value=True, consensus_value=True,
        )
        r_dir = reconsideration_step(item_default, action="deliver", actor="sys", current_clock=15, epistemic_exposure=exp_direct_ok)
        self.assertEqual(r_dir.status, "delivered")
        self.assertEqual(r_dir.trigger_basis, "direct_uncontested")

        # P2: rescheduling an epistemic_fact item keeps trigger_tick=None!
        rs_epi = reconsideration_step(item_default, action="reschedule", actor="e_b", current_clock=16, new_window=(20, 40))
        assert rs_epi.item is not None
        self.assertIsNone(rs_epi.item.trigger_tick)

    def test_r4_duplicate_cancelled_stale_and_rescheduled_before_notice(self) -> None:
        item = ReconsiderationItem(
            "rec_r4", "e_b", "m_wood", "owner", 1, "world_tick", "time_window", 10, 20, trigger_tick=10, continuity_proven=True
        )
        d1 = reconsideration_step(item, action="deliver", actor="sys", current_clock=10, incoming_revision=1)
        assert d1.item is not None
        self.assertEqual(
            reconsideration_step(d1.item, action="deliver", actor="sys", current_clock=11, incoming_revision=1).status,
            "duplicate_ignored",
        )

        c1 = reconsideration_step(d1.item, action="cancel", actor="e_b", current_clock=12)
        assert c1.item is not None
        self.assertEqual(c1.item.delivered_at, 10)
        self.assertEqual(
            reconsideration_step(c1.item, action="deliver", actor="sys", current_clock=13, incoming_revision=1).status,
            "stale_or_cancelled_rejected",
        )

        rs = reconsideration_step(d1.item, action="reschedule", actor="e_b", current_clock=12, new_window=(30, 40))
        assert rs.item is not None
        self.assertEqual(rs.item.revision, 2)
        self.assertEqual(
            reconsideration_step(rs.item, action="notice", actor="e_b", current_clock=13, incoming_revision=1).status,
            "stale_or_cancelled_rejected",
        )
        self.assertEqual(
            reconsideration_step(rs.item, action="deliver", actor="sys", current_clock=25, incoming_revision=2).status,
            "not_yet_in_window",
        )
        self.assertEqual(
            reconsideration_step(rs.item, action="deliver", actor="sys", current_clock=35, incoming_revision=2).status,
            "delivered",
        )

    def test_r5_safety_priority_missed_window_capacity_clocks_and_positive_control(self) -> None:
        cap = register_reconsideration(
            item_id="rec_cap", requester="e_b", owner="e_b", matter_id="m_wood", source_basis="owner",
            clock_kind="world_tick", trigger_kind="time_window", window_start=10, window_end=20,
            capacity_available=False, continuity_proven=True
        )
        self.assertEqual(cap.status, "rejected_capacity")

        base_item = ReconsiderationItem(
            "rec_r5", "e_b", "m_wood", "owner", 1, "world_tick", "time_window", 10, 20, trigger_tick=10, continuity_proven=True
        )
        self.assertEqual(
            reconsideration_step(base_item, action="deliver", actor="sys", current_clock=12, safety_priority_active=True).status,
            "deferred_safety",
        )
        self.assertEqual(
            reconsideration_step(base_item, action="deliver", actor="sys", current_clock=25).status,
            "missed_window",
        )

        deliv = reconsideration_step(base_item, action="deliver", actor="sys", current_clock=14)
        assert deliv.item is not None
        noti = reconsideration_step(deliv.item, action="notice", actor="e_b", current_clock=15)
        self.assertEqual(noti.status, "noticed")
        self.assertTrue(noti.focus_acquired)

        awake_item = ReconsiderationItem(
            "rec_awake", "e_b", "m_wood", "owner", 1, "owner_awake_tick", "time_window", 10, 20, trigger_tick=10, continuity_proven=True
        )
        clocks = {"world_tick": 25, "owner_awake_tick": 15}
        self.assertEqual(reconsideration_step(base_item, action="deliver", actor="sys", clock_readings=clocks).status, "missed_window")
        self.assertEqual(reconsideration_step(awake_item, action="deliver", actor="sys", clock_readings=clocks).status, "delivered")
        self.assertEqual(
            reconsideration_step(awake_item, action="deliver", actor="sys", clock_readings={"world_tick": 15}).status,
            "clock_reading_unknown",
        )

    def test_r6_audit_detects_lost_registered_reminders(self) -> None:
        recorded = (
            ReconsiderationItem("rec_1", "e_b", "m1", "owner", 1, "world_tick", "time_window", 1, 10, continuity_proven=True),
        )
        self.assertEqual(audit_reconsideration_coverage(("rec_1", "rec_2_lost"), recorded), ("rec_2_lost",))

    def test_r7_owner_choices_damaged_wood_and_never_mints_permits(self) -> None:
        noticed_item = ReconsiderationItem(
            "rec_r7", "e_b", "m_wood", "owner", 1, "world_tick", "time_window", 10, 20,
            state="noticed", delivered_at=10, noticed_at=11, delivered_revisions=frozenset({1}), continuity_proven=True
        )
        u = reconsideration_step(noticed_item, action="decide_undecided", actor="e_b", current_clock=12)
        self.assertEqual(u.status, "kept_undecided")
        self.assertFalse(u.permit_granted)
        self.assertFalse(u.execution_eligible)

        ref = reconsideration_step(noticed_item, action="decide_refuse", actor="e_b", current_clock=12)
        self.assertEqual(ref.status, "refused")
        self.assertFalse(ref.permit_granted)

        dmg = reconsideration_step(
            noticed_item, action="decide_re_agree", actor="e_b", current_clock=12, fresh_permit_active=True, resource_damaged=True
        )
        assert dmg.item is not None
        self.assertEqual(dmg.status, "blocked_resource_damaged")
        self.assertEqual(dmg.item.decision_outcome, "re_agreed")
        self.assertFalse(dmg.permit_granted)
        self.assertFalse(dmg.execution_eligible)

        ok = reconsideration_step(
            noticed_item, action="decide_re_agree", actor="e_b", current_clock=12, fresh_permit_active=True, resource_damaged=False
        )
        self.assertEqual(ok.status, "re_agreed_and_eligible")
        self.assertFalse(ok.permit_granted)
        self.assertTrue(ok.execution_eligible)

    def test_r8_p0_7_and_p0_9_continuity_fail_closed_and_state_machine_guards(self) -> None:
        # Fail-closed defaults
        reg_def = register_reconsideration(
            item_id="rec_def", requester="e_b", owner="e_b", matter_id="m1", source_basis="owner",
            clock_kind="world_tick", trigger_kind="time_window", window_start=10, window_end=20
        )
        self.assertEqual(reg_def.status, "continuity_unproven")

        # Explicit continuity_proven=None overrides item.continuity_proven=True!
        item = ReconsiderationItem(
            "r_sm", "e_b", "m", "b", 1, "world_tick", "time_window", 10, 20, continuity_proven=True
        )
        d = reconsideration_step(item, action="deliver", actor="sys", current_clock=12)
        assert d.item is not None
        self.assertEqual(
            reconsideration_step(d.item, action="notice", actor="e_b", current_clock=11).status,
            "notice_before_delivery_rejected",
        )
        n = reconsideration_step(d.item, action="notice", actor="e_b", current_clock=12)
        assert n.item is not None
        self.assertEqual(
            reconsideration_step(n.item, action="decide_re_agree", actor="e_b", current_clock=12, continuity_proven=None, fresh_permit_active=True).status,
            "continuity_unproven",
        )
        # Decide before noticed_at rejected!
        self.assertEqual(
            reconsideration_step(n.item, action="decide_re_agree", actor="e_b", current_clock=11, fresh_permit_active=True).status,
            "decide_before_notice_rejected",
        )
        # After decided, forbid re-notice, re-decide, cancel, reschedule, deliver!
        dec = reconsideration_step(n.item, action="decide_refuse", actor="e_b", current_clock=13)
        assert dec.item is not None
        for act, extra in (
            ("notice", {}),
            ("decide_re_agree", {}),
            ("cancel", {}),
            ("reschedule", {"new_window": (30, 40)}),
            ("deliver", {}),
        ):
            self.assertEqual(
                reconsideration_step(dec.item, action=act, actor="e_b", current_clock=14, **extra).status,
                "already_decided_rejected",
            )


class TestConservativeEventHorizon4B(unittest.TestCase):
    """Tests for Problem 4B fail-closed HorizonCoverageCertificate and sleep.md counterexamples."""

    def test_problem4b_missing_cert_uncovered_boatman_and_unattested_empty_sources_refuse_skip(self) -> None:
        """Problem 4B mandatory counterexamples:
        1. Omitting coverage certificate refuses skip (no fail-open default!).
        2. Omitting distant silent boatman e_c_boatman from covered_entities refuses skip.
        3. Passing empty sources=() without zero_pending_sources_attested=True refuses skip.
        """
        late_src = CausalSource("permit_exp", "permit_expiry", "wood_1", 60)

        # 1. Missing certificate -> fallback_tick_by_tick
        v_no_cert = safe_skip_until(10, 50, (late_src,))
        self.assertFalse(v_no_cert.can_skip_to_target)
        self.assertEqual(v_no_cert.mode, "fallback_tick_by_tick")
        self.assertEqual(v_no_cert.safe_next_tick, 11)
        self.assertEqual(v_no_cert.reason, "missing_coverage_certificate")

        # 2. Distant silent boatman e_c_boatman omitted from covered_entities -> MUST refuse skip!
        cert_missing_c = HorizonCoverageCertificate(
            world_roster=frozenset({"e_a", "e_b", "e_c_boatman"}),
            covered_entities=frozenset({"e_a", "e_b"}),
            environment_clocks_covered=True,
            in_flight_channels_covered=True,
            zero_pending_sources_attested=False,
        )
        v_uncov = safe_skip_until(10, 50, (late_src,), coverage=cert_missing_c)
        self.assertFalse(v_uncov.can_skip_to_target)
        self.assertEqual(v_uncov.mode, "fallback_tick_by_tick")
        self.assertEqual(v_uncov.reason, "uncovered_world_entities")
        self.assertEqual(v_uncov.uncovered_entities, ("e_c_boatman",))

        # 3. Empty sources=() without zero_pending_sources_attested=True -> MUST refuse skip!
        v_unatt = safe_skip_until(10, 50, (), coverage=_full_cert(zero_pending=False))
        self.assertFalse(v_unatt.can_skip_to_target)
        self.assertEqual(v_unatt.mode, "fallback_tick_by_tick")
        self.assertEqual(v_unatt.reason, "unattested_empty_sources")

        # Positive control: empty sources=() WITH explicit zero_pending_sources_attested=True skips!
        v_att = safe_skip_until(10, 50, (), coverage=_full_cert(zero_pending=True))
        self.assertTrue(v_att.can_skip_to_target)
        self.assertEqual(v_att.safe_next_tick, 50)

        # 4. Uncovered environment clocks, channels, or empty roster all fail closed!
        for bad_cert, expected_reason in (
            (HorizonCoverageCertificate(frozenset(), frozenset(), True, True, True), "empty_world_roster"),
            (HorizonCoverageCertificate(frozenset({"e_a"}), frozenset({"e_a"}), False, True, True), "uncovered_environment_clocks"),
            (HorizonCoverageCertificate(frozenset({"e_a"}), frozenset({"e_a"}), True, False, True), "uncovered_in_flight_channels"),
        ):
            v_bad = safe_skip_until(10, 50, (late_src,), coverage=bad_cert)
            self.assertEqual(v_bad.mode, "fallback_tick_by_tick")
            self.assertEqual(v_bad.reason, expected_reason)

    def test_p0_10_overdue_unknown_scope_and_unknown_bound_controls(self) -> None:
        cert = _full_cert()
        s_overdue = CausalSource("overdue_evt", "pending_revocation", "p1", 8)
        s_unk_bound = CausalSource("unk_bound", "body_internal", "b1", None)
        s_blank_scope = CausalSource("blank_scope", "region_env", "   ", 30)
        s_msg = CausalSource("msg_in_flight", "in_flight_message", "e1", 35)
        s_dev = CausalSource("downstream_sluice", "downstream_device", "river_2", 22)
        s_later = CausalSource("permit_exp", "permit_expiry", "wood_1", 60)

        # Overdue source ALWAYS stops at now_tick=10 even with coverage=None, unknown bound, or zero span!
        for cov, srcs in (
            (None, (s_overdue,)),
            (cert, (s_overdue, s_unk_bound)),
            (cert, (s_overdue, s_blank_scope)),
        ):
            v = safe_skip_until(10, 50, srcs, coverage=cov)
            self.assertEqual(v.mode, "stop_at_horizon")
            self.assertEqual(v.safe_next_tick, 10)
            self.assertEqual(v.reason, "overdue_causal_source")

        v_zero = safe_skip_until(10, 10, (s_overdue,), coverage=cert)
        self.assertFalse(v_zero.can_skip_to_target)
        self.assertEqual(v_zero.reason, "overdue_causal_source")

        # Unknown scope & unknown bound fall back globally
        self.assertEqual(safe_skip_until(10, 50, (s_blank_scope,), coverage=cert).mode, "fallback_tick_by_tick")
        self.assertEqual(safe_skip_until(10, 50, (s_later, s_unk_bound), coverage=cert).mode, "fallback_tick_by_tick")

        # Earlier blocking sources stop at earliest (22)
        v_stop = safe_skip_until(10, 50, (s_msg, s_later, s_dev), coverage=cert)
        self.assertEqual(v_stop.mode, "stop_at_horizon")
        self.assertEqual(v_stop.safe_next_tick, 22)
        self.assertEqual(v_stop.blocking_sources, (s_dev, s_msg))

        # Bounded >= target skips cleanly
        v_ok = safe_skip_until(10, 50, (s_later,), coverage=cert)
        self.assertTrue(v_ok.can_skip_to_target)
        self.assertEqual(v_ok.safe_next_tick, 50)

        with self.assertRaises(TypeError):
            safe_skip_until(True, 10, (), coverage=cert)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            safe_skip_until(-1, 10, (), coverage=cert)

    def test_p1_2_safe_skip_until_rejects_spoofed_source_and_new_bypass_certificate(self) -> None:
        cert = _full_cert()

        # 1. Duck-typed SimpleNamespace with bool earliest_tick MUST be rejected!
        fake_ns = types.SimpleNamespace(
            source_id="fake", category="region_env", scope_id="r1", earliest_tick=True, requires_observer=False
        )
        with self.assertRaises(TypeError):
            safe_skip_until(0, 50, (fake_ns,), coverage=cert)  # type: ignore[arg-type]

        # 2. object.__new__(CausalSource) bypassing __post_init__ with bool earliest_tick MUST be rejected!
        forged_src = object.__new__(CausalSource)
        object.__setattr__(forged_src, "source_id", "forged")
        object.__setattr__(forged_src, "category", "region_env")
        object.__setattr__(forged_src, "scope_id", "r1")
        object.__setattr__(forged_src, "earliest_tick", True)
        object.__setattr__(forged_src, "requires_observer", False)
        with self.assertRaises(TypeError):
            safe_skip_until(0, 50, (forged_src,), coverage=cert)

        # 3. object.__new__(HorizonCoverageCertificate) bypassing __post_init__ with "yes" flags MUST fail closed!
        forged_cert = object.__new__(HorizonCoverageCertificate)
        object.__setattr__(forged_cert, "world_roster", frozenset({"e_a"}))
        object.__setattr__(forged_cert, "covered_entities", frozenset({"e_a"}))
        object.__setattr__(forged_cert, "environment_clocks_covered", "yes")
        object.__setattr__(forged_cert, "in_flight_channels_covered", "yes")
        object.__setattr__(forged_cert, "zero_pending_sources_attested", "yes")
        v_forged = safe_skip_until(10, 50, (), coverage=forged_cert)
        self.assertFalse(v_forged.can_skip_to_target)
        self.assertEqual(v_forged.mode, "fallback_tick_by_tick")
        self.assertEqual(v_forged.reason, "invalid_coverage_certificate")
        self.assertEqual(v_forged.safe_next_tick, 11)

        # Uninitialized object.__new__(HorizonCoverageCertificate) also fails closed without crashing!
        bare_cert = object.__new__(HorizonCoverageCertificate)
        v_bare = safe_skip_until(10, 50, (), coverage=bare_cert)
        self.assertEqual(v_bare.mode, "fallback_tick_by_tick")
        self.assertEqual(v_bare.reason, "invalid_coverage_certificate")

    def test_sleep_overnight_basin_and_uncovered_downstream_fallback(self) -> None:
        ref_before = evaluate_overnight_basin(
            start_tick=0, overflow_tick=30, inspection_tick=50, dawn_tick=80, mode="tick_by_tick"
        )
        hor_before = evaluate_overnight_basin(
            start_tick=0, overflow_tick=30, inspection_tick=50, dawn_tick=80, mode="conservative_horizon"
        )
        self.assertEqual(ref_before.checks_performed, 81)
        self.assertEqual(hor_before.wood_wet_at_inspection, True)
        self.assertEqual(hor_before.visited_ticks, (0, 30, 50, 80))
        self.assertEqual(hor_before.checks_performed, 3)

        hor_after = evaluate_overnight_basin(
            start_tick=0, overflow_tick=65, inspection_tick=50, dawn_tick=80, mode="conservative_horizon"
        )
        naive_after = evaluate_overnight_basin(
            start_tick=0, overflow_tick=65, inspection_tick=50, dawn_tick=80, mode="naive_dawn_lazy"
        )
        self.assertEqual(hor_after.wood_wet_at_inspection, False)
        self.assertEqual(hor_after.wood_wet_at_dawn, True)
        self.assertEqual(hor_after.visited_ticks, (0, 50, 65, 80))
        self.assertTrue(naive_after.wood_wet_at_inspection)

        # Unobserved independent drain device
        hor_drain = evaluate_overnight_basin(
            start_tick=0, overflow_tick=42, inspection_tick=None, dawn_tick=80, drain_device_enabled=True, mode="conservative_horizon"
        )
        self.assertEqual(hor_drain.drain_triggered_at, 42)
        self.assertEqual(hor_drain.visited_ticks, (0, 42, 80))
        self.assertEqual(hor_drain.checks_performed, 2)

        # Problem 4B: omitting downstream e_c_downstream forces full tick-by-tick fallback (81 visits)!
        hor_uncov = evaluate_overnight_basin(
            start_tick=0,
            overflow_tick=30,
            inspection_tick=50,
            dawn_tick=80,
            mode="conservative_horizon",
            world_roster=frozenset({"e_a", "e_b", "e_c_downstream"}),
            covered_entities=frozenset({"e_a", "e_b"}),
        )
        self.assertEqual(len(hor_uncov.visited_ticks), 81)
        self.assertEqual(hor_uncov.checks_performed, 80)

    def test_sleep_s3_warming_gear_depletion_controls(self) -> None:
        g1 = evaluate_warming_gear(sleep_start_tick=0, deplete_tick=40, backup_heat_end_tick=60, dawn_tick=100)
        self.assertEqual((g1.stopped_tick, g1.avoided_freeze), (40, True))
        self.assertIs(g1.delivery_decision, UNKNOWN)

        g2 = evaluate_warming_gear(sleep_start_tick=0, deplete_tick=75, backup_heat_end_tick=60, dawn_tick=100)
        self.assertEqual((g2.stopped_tick, g2.avoided_freeze), (75, False))

        g3 = evaluate_warming_gear(sleep_start_tick=0, deplete_tick=120, backup_heat_end_tick=60, dawn_tick=100)
        self.assertEqual((g3.stopped_tick, g3.protection_triggered), (100, False))

        g4 = evaluate_warming_gear(sleep_start_tick=0, deplete_tick=None, backup_heat_end_tick=60, dawn_tick=100)
        self.assertEqual((g4.verdict_mode, g4.stopped_tick), ("fallback_tick_by_tick", 1))

    def test_horizon_cost_model_and_exact_doc_table_reproduction(self) -> None:
        cert_exh = _full_cert(zero_pending=True)
        cert_non_exh = _full_cert(zero_pending=False)

        # 1. Sparse100: 1 step, 1 check -> saves_work=True
        sparse = compare_horizon_vs_tick_by_tick(
            0, 100, (CausalSource("late_evt", "region_env", "r1", 120),), coverage=cert_non_exh
        )
        self.assertTrue(sparse.saves_work)
        self.assertEqual((sparse.horizon_steps, sparse.horizon_source_checks), (1, 1))

        # 2. Mid2of80 with exhaustive certificate (zero_pending=True): 3 steps, 3 checks -> saves_work=True
        mid = compare_horizon_vs_tick_by_tick(
            0,
            80,
            (
                CausalSource("overflow", "region_env", "r1", 30),
                CausalSource("inspect", "observer_schedule", "r1", 50),
            ),
            coverage=cert_exh,
        )
        self.assertTrue(mid.saves_work)
        self.assertEqual((mid.horizon_steps, mid.horizon_source_checks), (3, 3))

        # 3. Mid2of80 WITHOUT zero_pending attestation: falls back to tick-by-tick after t=50!
        mid_unatt = compare_horizon_vs_tick_by_tick(
            0,
            80,
            (
                CausalSource("overflow", "region_env", "r1", 30),
                CausalSource("inspect", "observer_schedule", "r1", 50),
            ),
            coverage=cert_non_exh,
        )
        self.assertTrue(mid_unatt.fell_back_to_tick_by_tick)
        self.assertFalse(mid_unatt.saves_work)
        self.assertEqual((mid_unatt.horizon_steps, mid_unatt.horizon_source_checks), (32, 3))

        # 4. Dense10: 10 steps, 55 checks -> saves_work=False
        dense = compare_horizon_vs_tick_by_tick(
            0, 10, tuple(CausalSource(f"s_{t}", "object_timer", "r1", t) for t in range(1, 11)), coverage=cert_exh
        )
        self.assertFalse(dense.saves_work)
        self.assertEqual((dense.horizon_steps, dense.horizon_source_checks), (10, 55))

        # 5. Unk20: 20 steps, 36 checks, fell_back=True -> saves_work=False
        unk2 = compare_horizon_vs_tick_by_tick(
            0,
            20,
            (CausalSource("u", "body_internal", "b1", None), CausalSource("e", "permit_expiry", "w1", 15)),
            coverage=cert_exh,
        )
        self.assertTrue(unk2.fell_back_to_tick_by_tick)
        self.assertFalse(unk2.saves_work)
        self.assertEqual((unk2.horizon_steps, unk2.horizon_source_checks), (20, 36))

        # 6. Heavy12: 2 stops, 23 checks >= 10 -> saves_work=False
        heavy = compare_horizon_vs_tick_by_tick(
            0,
            10,
            tuple(CausalSource(f"m_{i}", "region_env", "r1", 5 if i == 0 else 50) for i in range(12)),
            coverage=cert_exh,
        )
        self.assertEqual((heavy.horizon_steps, heavy.horizon_source_checks), (2, 23))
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
                self.assertNotIsInstance(node, ast.While, f"Unexpected while-loop in {filename}.")
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertNotIn(top, forbidden_modules)
                        self.assertTrue(top in sys.stdlib_module_names or top in allowed_local)
                elif isinstance(node, ast.ImportFrom):
                    if node.level > 0 and node.module in allowed_local:
                        continue
                    mod = (node.module or "").split(".")[0]
                    self.assertNotIn(mod, forbidden_modules)
                    self.assertTrue(mod in sys.stdlib_module_names or mod in allowed_local)
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotIn(node.func.id, {"eval", "exec", "__import__"})

    def test_d08_independent_inputs_no_cross_component_chaining(self) -> None:
        """Class-level AST symbol isolation enforcing strict D08 non-chaining across components."""
        epistemic_funcs = {
            "evidence_at",
            "knowledge_at",
            "build_epistemic_matrix",
            "format_epistemic_table",
            "audit_epistemic_leakage",
            "commitment_stages_at",
            "audit_roster_and_objects",
        }
        adjudicator_funcs = {"resolve_bridge_slot"}
        reconsideration_funcs = {
            "register_reconsideration",
            "reconsideration_step",
            "audit_reconsideration_coverage",
            "free_recall_probability",
        }
        horizon_funcs = {
            "safe_skip_until",
            "evaluate_overnight_basin",
            "evaluate_warming_gear",
            "compare_horizon_vs_tick_by_tick",
        }

        forbidden_by_class = {
            "TestEpistemicMatrixD1": adjudicator_funcs | reconsideration_funcs | horizon_funcs,
            "TestRosterAndObjectConservationW3W7": adjudicator_funcs | reconsideration_funcs | horizon_funcs,
            "TestWorldCasesW1ToW6AndBilateral4A": epistemic_funcs | reconsideration_funcs | horizon_funcs,
            "TestReconsiderationR1ToR8": epistemic_funcs | adjudicator_funcs | horizon_funcs,
            "TestConservativeEventHorizon4B": epistemic_funcs | adjudicator_funcs | reconsideration_funcs,
        }

        tree = ast.parse((_THIS_DIR / "test_world_epistemics.py").read_text(encoding="utf-8"))
        seen_classes: set[str] = set()
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name in forbidden_by_class:
                seen_classes.add(node.name)
                forbidden = forbidden_by_class[node.name]
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name):
                        self.assertNotIn(
                            sub.func.id,
                            forbidden,
                            f"D08 cross-component call {sub.func.id}() found in {node.name}",
                        )
        self.assertEqual(seen_classes, set(forbidden_by_class))


if __name__ == "__main__":
    unittest.main()
