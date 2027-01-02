"""Independent unit tests for handoff.py (4-channel orthogonal handoff & W->M non-leaking receipt)."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from handoff import (
    Act,
    Body,
    BoundaryHalt,
    DeliberationStatus,
    Delivery,
    HandoffError,
    HostFault,
    MatterDecision,
    MotorTrace,
    OptionEnvelope,
    OrthogonalCommit,
    PersonalReceipt,
    WorldOutcomeEntry,
    WorldSettlement,
    WorldSnapshot,
    is_minted_envelope,
    mint_cap,
    project_obs,
    project_receipt,
    verify_orthogonal_frame,
)


class OrthogonalHandoffTests(unittest.TestCase):
    def test_four_cell_orthogonality_refuse_or_defer_wood_times_blocked_step_or_idle(self):
        """Directly solves docs/architecture.md & Issue #50 & PR #47 counterexample:
        All 4 combinations of {refuse lending wood, defer lending wood} x
        {prior walking permit blocked by fatigue, no walking permit} are losslessly
        distinguishable and all pass verify_orthogonal_frame, even though externally
        entity B stands still in all 4 cases."""
        a = Body('A', (0, 0), 1, 1, 0, 6, ())
        b = Body('B', (1, 0), 1, 1, 10, 6, ('fruit',))
        c = Body('C', (5, 0), 0, 0, 0, 6, ())  # distant silent boatman
        w0 = WorldSnapshot(0, ('......',), (a, b, c))

        give_act = Act('give', peer='A')
        walk_act = Act('move', (2, 0))
        motor_blocked = MotorTrace(
            origin='ongoing_program', permit_id='p-walk-0', revoked_this_tick=False,
            intended_act=walk_act, body_gate='fatigue_blocked', dispatched_act=None,
        )
        motor_idle = MotorTrace(
            origin='none', permit_id='', revoked_this_tick=False,
            intended_act=None, body_gate='no_permit', dispatched_act=None,
        )

        observed_records = []
        for stance in ('refuse', 'defer'):
            for motor in (motor_blocked, motor_idle):
                with self.subTest(stance=stance, gate=motor.body_gate):
                    c_a = mint_cap(w0, 'A').commit(private_blob=b'A-wait')
                    m_b = MatterDecision(
                        matter_id='lend_wood:A', revision=1, prev_revision=0,
                        stance=stance, subject_act=give_act if stance == 'refuse' else None,
                        basis_refs=('obs:roof_leak',),
                    )
                    c_b = mint_cap(w0, 'B').commit(
                        matter_decisions=(m_b,),
                        deliberation=DeliberationStatus('in_progress', 's-roof', 1, 0),
                        motor=motor,
                        private_blob=f'{stance}:{motor.body_gate}'.encode(),
                    )
                    c_c = mint_cap(w0, 'C').commit(private_blob=b'C-downstream')

                    w1 = WorldSnapshot(
                        1, w0.rows, (a, b, c),
                        state_hashes=(('A', c_a.state_hash), ('B', c_b.state_hash), ('C', c_c.state_hash)),
                        private_blobs=(('A', c_a.private_blob), ('B', c_b.private_blob), ('C', c_c.private_blob)),
                        matter_revisions=(('A', ()), ('B', (('lend_wood:A', 1),)), ('C', ())),
                    )
                    recs = {
                        'A': PersonalReceipt(0, 'A', None, 'no_permit', 'still', (0, 0, 0, 0), (), (0, 0), a),
                        'B': PersonalReceipt(0, 'B', None, motor.body_gate, 'still', (0, 0, 0, 0), (), (0, 0), b),
                        'C': PersonalReceipt(0, 'C', None, 'no_permit', 'still', (0, 0, 0, 0), (), (0, 0), c),
                    }
                    verify_orthogonal_frame(w0, w1, {'A': c_a, 'B': c_b, 'C': c_c}, recs)
                    observed_records.append((c_b.matter_decisions, c_b.motor, recs['B'].body_gate))

        # All 4 cells are strictly distinct despite identical external stillness (dispatched=None).
        self.assertEqual(len({repr(r) for r in observed_records}), 4)

    def test_stale_and_conflicting_same_tick_matter_revisions_rejected(self):
        """Directly answers PR #47 open question: late/stale revision for the same matter
        or two conflicting revisions in the same tick are deterministically rejected."""
        b = Body('B', (1, 0), 1, 1, 1, 6, ('fruit',))
        a = Body('A', (0, 0), 1, 1, 1, 6, ())
        w0 = WorldSnapshot(1, ('...',), (a, b),
                           matter_revisions=(('A', ()), ('B', (('lend_wood:A', 2),))))
        cap = mint_cap(w0, 'B')

        stale = MatterDecision('lend_wood:A', revision=1, prev_revision=0, stance='defer')
        with self.assertRaisesRegex(HandoffError, 'stale'):
            cap.commit(matter_decisions=(stale,))

        r3a = MatterDecision('lend_wood:A', revision=3, prev_revision=2, stance='defer')
        r3b = MatterDecision('lend_wood:A', revision=3, prev_revision=2, stance='refuse',
                             subject_act=Act('give', peer='A'))
        with self.assertRaisesRegex(HandoffError, 'conflicting same-tick'):
            cap.commit(matter_decisions=(r3a, r3b))

        r_roof = MatterDecision('roof_repair', revision=1, prev_revision=0, stance='keep_open')
        commit = cap.commit(matter_decisions=(r3a, r_roof))
        self.assertEqual(len(commit.matter_decisions), 2)

    def test_w_to_m_project_receipt_non_leaking_and_silent_entity_delivery(self):
        """Directly closes docs/README.md W -> M handoff gap:
        WorldSettlement holds global contention_winner and peer_private_reason, yet
        project_receipt strips them completely so loser B and silent distant C receive
        identical PersonalReceipts when hidden causes vary."""
        a = Body('A', (0, 0), 1, 1, 0, 6, ())
        b = Body('B', (2, 0), 1, 1, 0, 6, ())
        c = Body('C', (5, 0), 1, 1, 0, 6, ())
        w0 = WorldSnapshot(0, ('.*....',), (a, b, c))
        pick = Act('pick', (1, 0))
        motor_b = MotorTrace('fresh_adopt', 'p-b-0', False, pick, 'passed', pick)
        motor_c = MotorTrace('none', '', False, None, 'no_permit', None)

        b_post = replace(b, tired=1)
        c_post = replace(c, hunger=2)
        note_c = Delivery('m-c-0', 'A', 'C', 'bridge_low', 0, 0, 'after')

        s1 = WorldSettlement(
            0, ('.+....',),
            (
                WorldOutcomeEntry('A', pick, 'picked', replace(a, bag=('fruit',), tired=1)),
                WorldOutcomeEntry('B', pick, 'blocked', b_post,
                                  contention_winner='A', peer_private_reason='A_was_hungry'),
                WorldOutcomeEntry('C', None, 'still', c_post, peer_private_reason='A_built_low_bridge'),
            ),
            after_deliveries=(note_c,),
        )
        s2 = WorldSettlement(
            0, ('.+....',),
            (
                WorldOutcomeEntry('A', None, 'still', a),
                WorldOutcomeEntry('B', pick, 'blocked', b_post,
                                  contention_winner='Z_unseen', peer_private_reason='secret_motive'),
                WorldOutcomeEntry('C', None, 'still', c_post, peer_private_reason='flood_shifted_beam'),
            ),
            after_deliveries=(note_c,),
        )
        rb1 = project_receipt(w0, s1, motor_b, 'B')
        rb2 = project_receipt(w0, s2, motor_b, 'B')
        self.assertEqual(rb1, rb2)
        self.assertEqual(rb1.outcome, 'blocked')
        self.assertEqual(rb1.delta, (0, 0, 1, 0))
        self.assertNotIn('A_was_hungry', repr(rb1))

        rc1 = project_receipt(w0, s1, motor_c, 'C')
        rc2 = project_receipt(w0, s2, motor_c, 'C')
        self.assertEqual(rc1, rc2)
        self.assertIsNone(rc1.dispatched)
        self.assertEqual(rc1.delta, (1, 0, 0, 0))
        self.assertEqual(rc1.arrivals, (note_c,))

    def test_motor_rules_social_fresh_adopt_anti_truncation_and_fault_halt(self):
        for bad_origin in ('habit_prepared', 'ongoing_program'):
            with self.subTest(origin=bad_origin), self.assertRaisesRegex(HandoffError, 'fresh_adopt'):
                MotorTrace(bad_origin, 'p1', False, Act('give', peer='A'), 'passed', Act('give', peer='A'))
            with self.subTest(peer_only=bad_origin), self.assertRaisesRegex(HandoffError, 'fresh_adopt'):
                MotorTrace(bad_origin, 'p1', False, Act('wave', peer='A'), 'passed', Act('wave', peer='A'))

        with self.assertRaisesRegex(HandoffError, 'blocked body gate'):
            MotorTrace('ongoing_program', 'p1', False, Act('move', (1, 0)),
                       'fatigue_blocked', Act('rest'))

        # P0-2: Malformed MotorTrace gate/revocation combinations rejected.
        with self.assertRaises(HandoffError):
            MotorTrace('none', '', True, None, 'no_permit', None)
        with self.assertRaises(HandoffError):
            MotorTrace('ongoing_program', 'p1', False, Act('wait'), 'revoked', None)
        with self.assertRaises(HandoffError):
            MotorTrace('ongoing_program', 'p1', False, Act('wait'), 'no_permit', None)

        # HostFault halts the entire frame cleanly via BoundaryHalt.
        a = Body('A', (0, 0), 0, 0, 0, 6, ())
        b = Body('B', (2, 0), 0, 0, 0, 6, ())
        w0 = WorldSnapshot(0, ('...',), (a, b))
        c_a = mint_cap(w0, 'A').commit()
        fault_b = HostFault('B', 0, 'timeout', 'deliberator timed out')
        with self.assertRaises(BoundaryHalt) as ctx:
            verify_orthogonal_frame(w0, WorldSnapshot(1, w0.rows, (a, b)),
                                    {'A': c_a, 'B': fault_b}, {})
        self.assertEqual(ctx.exception.faults, (fault_b,))

        # P2-1: dataclasses.replace cannot forge OptionEnvelope or OrthogonalCommit!
        c_b = mint_cap(w0, 'B').commit()
        self.assertTrue(is_minted_envelope(c_b.envelope))
        with self.assertRaisesRegex(HandoffError, 'forged'):
            replace(c_b.envelope, legal_acts=c_b.envelope.legal_acts - {Act('rest')})
        with self.assertRaisesRegex(HandoffError, 'forged'):
            replace(c_b, private_blob=b'tampered')

        # Even if someone bypasses __init__ via object.__new__, verifier rejects unminted commit.
        fake_c = object.__new__(OrthogonalCommit)
        for field_name in ('owner', 'tick', 'envelope', 'matter_decisions', 'deliberation',
                           'motor', 'prev_state_hash', 'state_hash', 'private_blob'):
            object.__setattr__(fake_c, field_name, getattr(c_b, field_name))
        object.__setattr__(fake_c, 'private_blob', b'bypass')
        w1 = WorldSnapshot(1, w0.rows, (a, b),
                           state_hashes=(('A', c_a.state_hash), ('B', c_b.state_hash)))
        recs = {
            'A': PersonalReceipt(0, 'A', None, 'no_permit', 'still', (0, 0, 0, 0), (), (0, 0), a),
            'B': PersonalReceipt(0, 'B', None, 'no_permit', 'still', (0, 0, 0, 0), (), (0, 0), b),
        }
        verify_orthogonal_frame(w0, w1, {'A': c_a, 'B': c_b}, recs)
        with self.assertRaisesRegex(HandoffError, 'unsealed'):
            verify_orthogonal_frame(w0, w1, {'A': c_a, 'B': fake_c}, recs)

    def test_p0_1_verifier_blocks_terrain_replay_physio_and_sneaky_transfer_bypasses(self):
        """Regression tests for Cross-Auditor A P0-1 counterexamples."""
        a = Body('A', (0, 0), 1, 1, 0, 6, ())
        b = Body('B', (1, 0), 1, 1, 0, 6, ('fruit',))
        z = Body('Z', (2, 0), 0, 0, 0, 0, ())  # inactive
        w0 = WorldSnapshot(0, ('...',), (a, b, z), delivered_ids=('m-old',))

        c_a = mint_cap(w0, 'A').commit()
        c_b = mint_cap(w0, 'B').commit()
        base_hashes = (('A', c_a.state_hash), ('B', c_b.state_hash), ('Z', w0.hash_map()['Z']))
        ok_recs = {
            'A': PersonalReceipt(0, 'A', None, 'no_permit', 'still', (0, 0, 0, 0), (), (0, 0), a),
            'B': PersonalReceipt(0, 'B', None, 'no_permit', 'still', (0, 0, 0, 0), (), (0, 0), b),
        }
        w1_ok = WorldSnapshot(1, ('...',), (a, b, z), delivered_ids=('m-old',), state_hashes=base_hashes)
        verify_orthogonal_frame(w0, w1_ok, {'A': c_a, 'B': c_b}, ok_recs)

        # 1. Map dimension change or unauthorized terrain wall mutation rejected.
        w1_dim = WorldSnapshot(1, ('...', '...'), (a, b, z), delivered_ids=('m-old',), state_hashes=base_hashes)
        with self.assertRaisesRegex(HandoffError, 'dimensions'):
            verify_orthogonal_frame(w0, w1_dim, {'A': c_a, 'B': c_b}, ok_recs)
        w1_wall = WorldSnapshot(1, ('..!',), (a, b, z), delivered_ids=('m-old',), state_hashes=base_hashes)
        with self.assertRaisesRegex(HandoffError, 'terrain'):
            verify_orthogonal_frame(w0, w1_wall, {'A': c_a, 'B': c_b}, ok_recs)

        # 2. Erasing delivered_ids history rejected.
        w1_erase = WorldSnapshot(1, ('...',), (a, b, z), delivered_ids=(), state_hashes=base_hashes)
        with self.assertRaisesRegex(HandoffError, 'delivered_ids'):
            verify_orthogonal_frame(w0, w1_erase, {'A': c_a, 'B': c_b}, ok_recs)

        # 3. External admin health jump (6 -> 999) or kill (6 -> 0) on healthy entity rejected.
        a_healed = replace(a, health=999)
        w1_heal = WorldSnapshot(1, ('...',), (a_healed, b, z), delivered_ids=('m-old',), state_hashes=base_hashes)
        rec_heal = {**ok_recs, 'A': PersonalReceipt(0, 'A', None, 'no_permit', 'still', (0, 0, 0, 993), (), (0, 0), a_healed)}
        with self.assertRaisesRegex(HandoffError, 'health'):
            verify_orthogonal_frame(w0, w1_heal, {'A': c_a, 'B': c_b}, rec_heal)

        a_killed = replace(a, health=5)
        w1_kill = WorldSnapshot(1, ('...',), (a_killed, b, z), delivered_ids=('m-old',), state_hashes=base_hashes)
        rec_kill = {**ok_recs, 'A': PersonalReceipt(0, 'A', None, 'no_permit', 'still', (0, 0, 0, -1), (), (0, 0), a_killed)}
        with self.assertRaisesRegex(HandoffError, 'health loss'):
            verify_orthogonal_frame(w0, w1_kill, {'A': c_a, 'B': c_b}, rec_kill)

        # 4. Fabricated receipt diff (delta/stock/shift) rejected.
        bad_rec = PersonalReceipt(0, 'A', None, 'no_permit', 'still', (9, 9, 9, 9), (('gold', 50),), (42, -7), a)
        with self.assertRaisesRegex(HandoffError, 'receipt diff'):
            verify_orthogonal_frame(w0, w1_ok, {'A': c_a, 'B': c_b}, {**ok_recs, 'A': bad_rec})

        # 5. Unilateral sneaky_transfer outcome rejected at PersonalReceipt construction & verifier.
        with self.assertRaisesRegex(HandoffError, 'personal receipt'):
            PersonalReceipt(0, 'B', Act('give', peer='A'), 'passed', 'sneaky_transfer',
                            (0, 0, 0, 0), (('fruit', -1),), (0, 0), replace(b, bag=()))

        # 6. Legitimate bilateral social transfer with fresh_adopt + adopt MatterDecision PASSES,
        #    while violating conservation (item duplication) FAILS.
        give_act = Act('give', peer='A')
        take_act = Act('take', peer='B')
        c_a2 = mint_cap(w0, 'A').commit(
            matter_decisions=(MatterDecision('m-take', 1, 0, 'adopt', take_act),),
            motor=MotorTrace('fresh_adopt', 'p-a', False, take_act, 'passed', take_act),
        )
        c_b2 = mint_cap(w0, 'B').commit(
            matter_decisions=(MatterDecision('m-give', 1, 0, 'adopt', give_act),),
            motor=MotorTrace('fresh_adopt', 'p-b', False, give_act, 'passed', give_act),
        )
        a_got = replace(a, bag=('fruit',))
        b_gave = replace(b, bag=())
        hashes2 = (('A', c_a2.state_hash), ('B', c_b2.state_hash), ('Z', w0.hash_map()['Z']))
        revs2 = (('A', (('m-take', 1),)), ('B', (('m-give', 1),)), ('Z', ()))
        w1_xfer = WorldSnapshot(1, ('...',), (a_got, b_gave, z), delivered_ids=('m-old',),
                                state_hashes=hashes2, matter_revisions=revs2)
        recs_xfer = {
            'A': PersonalReceipt(0, 'A', take_act, 'passed', 'received', (0, 0, 0, 0), (('fruit', 1),), (0, 0), a_got),
            'B': PersonalReceipt(0, 'B', give_act, 'passed', 'gave', (0, 0, 0, 0), (('fruit', -1),), (0, 0), b_gave),
        }
        verify_orthogonal_frame(w0, w1_xfer, {'A': c_a2, 'B': c_b2}, recs_xfer)

        # Item duplication in bilateral transfer rejected!
        a_dup = replace(a, bag=('fruit', 'fruit'))
        w1_dup = WorldSnapshot(1, ('...',), (a_dup, b_gave, z), delivered_ids=('m-old',),
                               state_hashes=hashes2, matter_revisions=revs2)
        recs_dup = {
            'A': PersonalReceipt(0, 'A', take_act, 'passed', 'received', (0, 0, 0, 0), (('fruit', 2),), (0, 0), a_dup),
            'B': recs_xfer['B'],
        }
        with self.assertRaisesRegex(HandoffError, 'conservation'):
            verify_orthogonal_frame(w0, w1_dup, {'A': c_a2, 'B': c_b2}, recs_dup)

    def test_p0_2_commit_rejects_refuse_fresh_adopt_contradictions_and_unbacked_social_adopt(self):
        """Regression tests for Cross-Auditor A P0-2 counterexamples."""
        a = Body('A', (0, 0), 1, 1, 0, 6, ())
        b = Body('B', (1, 0), 1, 1, 0, 6, ('fruit',))
        w0 = WorldSnapshot(0, ('...',), (a, b))
        give_act = Act('give', peer='A')
        move_act = Act('move', (2, 0))

        # 1. Social fresh_adopt without matching MatterDecision(stance='adopt') rejected.
        with self.assertRaisesRegex(HandoffError, 'matching adopt'):
            mint_cap(w0, 'B').commit(
                matter_decisions=(),
                motor=MotorTrace('fresh_adopt', 'p1', False, give_act, 'passed', give_act),
            )

        # 2. Same-tick refuse + fresh_adopt on identical act rejected.
        with self.assertRaisesRegex(HandoffError, 'contradicts'):
            mint_cap(w0, 'B').commit(
                matter_decisions=(MatterDecision('m1', 1, 0, 'refuse', give_act),),
                motor=MotorTrace('fresh_adopt', 'p1', False, give_act, 'passed', give_act),
            )

        # 3. Same-tick defer + fresh_adopt on identical act rejected.
        with self.assertRaisesRegex(HandoffError, 'contradicts'):
            mint_cap(w0, 'B').commit(
                matter_decisions=(MatterDecision('m1', 1, 0, 'defer', move_act),),
                motor=MotorTrace('fresh_adopt', 'p1', False, move_act, 'passed', move_act),
            )

        # 4. fresh_adopt with illegal intended_act rejected even when blocked by body_gate.
        illegal_move = Act('move', (9, 9))
        with self.assertRaisesRegex(HandoffError, 'outside legal_acts'):
            mint_cap(w0, 'B').commit(
                motor=MotorTrace('fresh_adopt', 'p1', False, illegal_move, 'fatigue_blocked', None),
            )

        # 5. Refusing an ongoing_program act without revoking its permit rejected.
        with self.assertRaisesRegex(HandoffError, 'without revoking'):
            mint_cap(w0, 'B').commit(
                matter_decisions=(MatterDecision('m-walk', 1, 0, 'refuse', move_act),),
                motor=MotorTrace('ongoing_program', 'p-walk', False, move_act, 'fatigue_blocked', None),
            )

        # 6. Future deliberation.premise_tick rejected (P2-1).
        with self.assertRaisesRegex(HandoffError, 'forged or inconsistent'):
            mint_cap(w0, 'B').commit(
                deliberation=DeliberationStatus('in_progress', 's1', 1, premise_tick=999),
            )

    def test_p0_3_world_snapshot_validates_bounds_impassable_inbox_and_exact_types(self):
        """Regression tests for Cross-Auditor A P0-3 and P2-2 counterexamples."""
        a = Body('A', (0, 0), 1, 1, 0, 6, ())
        b = Body('B', (1, 0), 1, 1, 0, 6, ())

        # Impassable terrain or out-of-bounds body rejected.
        with self.assertRaisesRegex(HandoffError, 'impassable'):
            WorldSnapshot(0, ('#..',), (a, b))
        with self.assertRaisesRegex(HandoffError, 'impassable'):
            WorldSnapshot(0, ('...',), (Body('A', (99, 0), 1, 1, 0, 6), b))

        # Replayed, duplicate, or phase='after' inbox msg_id rejected.
        dup = Delivery('dup', 'A', 'B', 'hi', sent=0, arrived=1, phase='before')
        with self.assertRaisesRegex(HandoffError, 'inbox'):
            WorldSnapshot(1, ('...',), (a, b), inbox=(dup, dup))
        with self.assertRaisesRegex(HandoffError, 'inbox'):
            WorldSnapshot(1, ('...',), (a, b), inbox=(dup,), delivered_ids=('dup',))
        after_in_inbox = Delivery('m-after', 'A', 'B', 'hi', sent=1, arrived=1, phase='after')
        with self.assertRaisesRegex(HandoffError, 'inbox'):
            WorldSnapshot(1, ('...',), (a, b), inbox=(after_in_inbox,))

        # Bool in matter_revisions (False == 0 loophole) and bytearray in private_blobs rejected.
        with self.assertRaisesRegex(HandoffError, 'matter revision'):
            WorldSnapshot(0, ('...',), (a, b),
                          matter_revisions=(('A', (('m0', False),)), ('B', ())))
        with self.assertRaisesRegex(HandoffError, 'private_blobs'):
            WorldSnapshot(0, ('...',), (a, b),
                          private_blobs=(('A', bytearray(b'')), ('B', b'')))

        # P2-2: Whitespace-only labels rejected across types.
        with self.assertRaises(HandoffError):
            Body('   ', (0, 0), 0, 0, 0, 6)
        with self.assertRaises(HandoffError):
            MatterDecision(' \t ', 1, 0, 'defer')
        with self.assertRaises(HandoffError):
            Delivery('m1', 'A', 'B', '   ', 0, 1, 'before')

        # P2-1: WorldSettlement rejects duplicate owners and mistimed after_deliveries.
        e1 = WorldOutcomeEntry('A', None, 'still', a)
        with self.assertRaisesRegex(HandoffError, 'duplicate owner'):
            WorldSettlement(0, ('...',), (e1, e1))
        bad_after = Delivery('m-bad', 'A', 'B', 'hi', 0, 1, 'before')
        with self.assertRaisesRegex(HandoffError, 'after delivery'):
            WorldSettlement(0, ('...',), (e1,), after_deliveries=(bad_after,))


if __name__ == '__main__':
    unittest.main()
