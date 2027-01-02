"""Independent unit tests for handoff.py (5-layer orthogonal handoff & W->M receipt).

Strictly D08-compliant: every test uses independent handwritten anonymous inputs for handoff.py
only; no cross-module chaining.
"""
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
    HabitBasisRecord,
    HandoffError,
    HostFault,
    MatterStance,
    MatterSubject,
    MotorTrace,
    OrthogonalCommit,
    PersonalReceipt,
    PriorPermitRecord,
    WorldOutcomeEntry,
    WorldSettlement,
    WorldSnapshot,
    Observation,
    is_minted_envelope,
    legal_actions,
    mint_cap,
    project_receipt,
    verify_orthogonal_frame,
)


class OrthogonalHandoffTests(unittest.TestCase):
    def test_legal_actions_enumerates_distinct_resources_without_leaking_peer_bag(self):
        """Standalone unit test on handwritten Observation (no WorldSnapshot/project_obs):
        Enumerates specific (resource, qty=1) transfers without leaking peer hidden inventory."""
        b = Body('B', (1, 0), 1, 1, 0, 6, ('wood', 'fruit'))
        cells = (((0, 0), '.', 'A'), ((1, 0), '.', 'B'), ((2, 0), '.', ''))
        obs = Observation(0, b, cells, (), (2, 0))
        opts = legal_actions(obs)
        self.assertIn(Act('give', peer='A', resource='wood', qty=1), opts)
        self.assertIn(Act('give', peer='A', resource='fruit', qty=1), opts)
        self.assertIn(Act('take', peer='A', resource='wood', qty=1), opts)
        self.assertIn(Act('take', peer='A', resource='fruit', qty=1), opts)
        self.assertIn(None, opts)

    def test_stance_independent_of_peer_presence_or_inventory_and_resource_distinct(self):
        """Directly solves Review Finding 1:
        1. Entity B can record 'refuse' (or 'defer'/'undecided'/'adopt_intent') for lending wood
           to A regardless of whether A is in view, A left vision, or B has 0 wood in bag.
        2. Refusing to lend wood to A while adopting giving fruit to A in the same tick NEVER
           triggers a false contradiction because MatterSubject & Act distinguish resources."""
        wood_subj = MatterSubject('transfer', 'lend_wood_bridge', verb='give', peer='A', resource='wood', qty=1)
        fruit_subj = MatterSubject('transfer', 'share_fruit', verb='give', peer='A', resource='fruit', qty=1)

        scenarios = [
            ('peer_present_with_wood', (0, 0), ('wood', 'fruit')),
            ('peer_left_vision', (5, 0), ('wood',)),
            ('no_wood_in_bag', (0, 0), ('fruit',)),
            ('peer_left_and_empty_bag', (5, 0), ()),
        ]
        for name, a_pos, b_bag in scenarios:
            with self.subTest(scenario=name):
                a = Body('A', a_pos, 1, 1, 0, 6, ())
                b = Body('B', (1, 0), 1, 1, 1, 6, b_bag)
                w0 = WorldSnapshot(0, ('......',), (a, b))
                cap_a = mint_cap(w0, 'A')
                cap_b = mint_cap(w0, 'B')
                for stance in ('refuse', 'defer', 'undecided', 'adopt_intent'):
                    cap_i = mint_cap(w0, 'B')
                    m_b = MatterStance(
                        'lend_wood:A', 1, 0, stance,
                        subject=wood_subj, basis_refs=('mem:roof',),
                        source_view_hash=cap_i.envelope.view_hash,
                    )
                    c_b = cap_i.commit(matter_stances=(m_b,), private_blob=stance.encode())
                    self.assertEqual(c_b.matter_stances[0].stance, stance)
                # Full frame verification passes even when A left vision and B has empty bag!
                c_a = cap_a.commit()
                c_b = cap_b.commit(
                    matter_stances=(MatterStance(
                        'lend_wood:A', 1, 0, 'refuse', subject=wood_subj,
                        basis_refs=('mem:roof',), source_view_hash=cap_b.envelope.view_hash,
                    ),),
                )
                w1 = WorldSnapshot(
                    1, w0.rows, (a, b),
                    state_hashes=(('A', c_a.state_hash), ('B', c_b.state_hash)),
                    matter_revisions=(('A', ()), ('B', (('lend_wood:A', 1),))),
                )
                recs = {
                    'A': PersonalReceipt(0, 'A', None, 'no_permit', 'still', (0, 0, 0, 0), (), (0, 0), a),
                    'B': PersonalReceipt(0, 'B', None, 'no_permit', 'still', (0, 0, 0, 0), (), (0, 0), b),
                }
                verify_orthogonal_frame(w0, w1, {'A': c_a, 'B': c_b}, recs)

        # Same tick: B refuses lending wood to A AND adopts giving fruit to A -> NO false conflict!
        a = Body('A', (0, 0), 1, 1, 0, 6, ())
        b = Body('B', (1, 0), 1, 1, 0, 6, ('fruit', 'wood'))
        w0 = WorldSnapshot(0, ('...',), (a, b))
        cap_a = mint_cap(w0, 'A')
        cap_b = mint_cap(w0, 'B')
        give_fruit = Act('give', peer='A', resource='fruit', qty=1)
        take_fruit = Act('take', peer='B', resource='fruit', qty=1)
        c_a = cap_a.commit(
            matter_stances=(MatterStance(
                'recv_fruit:B', 1, 0, 'adopt_intent',
                subject=MatterSubject('transfer', 'recv_fruit', verb='take', peer='B', resource='fruit', qty=1),
                source_view_hash=cap_a.envelope.view_hash,
            ),),
            motor=MotorTrace('fresh_adopt', 'p-a', False, take_fruit, 'passed', take_fruit,
                             source_view_hash=cap_a.envelope.view_hash),
        )
        c_b = cap_b.commit(
            matter_stances=(
                MatterStance('lend_wood:A', 1, 0, 'refuse', subject=wood_subj,
                             source_view_hash=cap_b.envelope.view_hash),
                MatterStance('share_fruit:A', 1, 0, 'adopt_intent', subject=fruit_subj,
                             source_view_hash=cap_b.envelope.view_hash),
            ),
            motor=MotorTrace('fresh_adopt', 'p-b', False, give_fruit, 'passed', give_fruit,
                             source_view_hash=cap_b.envelope.view_hash),
        )
        a_post = replace(a, bag=('fruit',))
        b_post = replace(b, bag=('wood',))
        w1 = WorldSnapshot(
            1, w0.rows, (a_post, b_post),
            state_hashes=(('A', c_a.state_hash), ('B', c_b.state_hash)),
            matter_revisions=(
                ('A', (('recv_fruit:B', 1),)),
                ('B', (('lend_wood:A', 1), ('share_fruit:A', 1))),
            ),
        )
        recs = {
            'A': PersonalReceipt(0, 'A', take_fruit, 'passed', 'received', (0, 0, 0, 0), (('fruit', 1),), (0, 0), a_post),
            'B': PersonalReceipt(0, 'B', give_fruit, 'passed', 'gave', (0, 0, 0, 0), (('fruit', -1),), (0, 0), b_post),
        }
        verify_orthogonal_frame(w0, w1, {'A': c_a, 'B': c_b}, recs)

    def test_four_cell_orthogonality_with_auditable_prior_permit_provenance(self):
        """All 4 combinations of {refuse wood, defer wood} x {prior walk blocked, idle} are
        losslessly distinguishable, and ongoing_program requires an auditable PriorPermitRecord."""
        a = Body('A', (0, 0), 1, 1, 0, 6, ())
        b = Body('B', (1, 0), 1, 1, 10, 6, ('fruit',))
        c = Body('C', (5, 0), 0, 0, 0, 6, ())
        walk_act = Act('move', (2, 0))
        prior_walk = PriorPermitRecord('p-walk-0', 'B', walk_act, issued_tick=0)
        w0 = WorldSnapshot(0, ('......',), (a, b, c), active_permits=(prior_walk,))

        wood_subj = MatterSubject('transfer', 'lend_wood', verb='give', peer='A', resource='wood', qty=1)
        motor_blocked = MotorTrace('ongoing_program', 'p-walk-0', False, walk_act, 'fatigue_blocked', None)
        motor_idle = MotorTrace('none', '', False, None, 'no_permit', None)

        observed = []
        for stance in ('refuse', 'defer'):
            for motor in (motor_blocked, motor_idle):
                with self.subTest(stance=stance, gate=motor.body_gate):
                    c_a = mint_cap(w0, 'A').commit(private_blob=b'A-wait')
                    cap_b = mint_cap(w0, 'B')
                    m_b = MatterStance(
                        'lend_wood:A', 1, 0, stance,
                        subject=wood_subj if stance == 'refuse' else None,
                        basis_refs=('obs:roof_leak',),
                        source_view_hash=cap_b.envelope.view_hash,
                    )
                    c_b = cap_b.commit(
                        matter_stances=(m_b,),
                        deliberation=DeliberationStatus('paused_budget_exhausted', 's-roof', 3, 0),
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
                    observed.append((c_b.matter_stances, c_b.motor, recs['B'].body_gate))
        self.assertEqual(len({repr(x) for x in observed}), 4)

    def test_finding2_unchecked_body_gate_provenance_and_cross_scene_view_binding(self):
        """Directly solves Review Finding 2 & cross-scene observation substitution:
        1. body_gate='unknown_unchecked' cannot dispatch an action.
        2. Self-asserted ongoing_program or habit_prepared without auditable provenance rejected.
        3. Stance or fresh_adopt bound to Scene-with-message view_hash rejected on Scene-without-message."""
        walk = Act('move', (2, 0))
        # 1. Unchecked body gate forbids dispatch.
        with self.assertRaisesRegex(HandoffError, 'unchecked'):
            MotorTrace('fresh_adopt', 'p1', False, walk, 'unknown_unchecked', walk)
        # Valid unchecked gate has dispatched_act=None and receipt outcome='unverified_gate'.
        m_unverified = MotorTrace('fresh_adopt', 'p1', False, walk, 'unknown_unchecked', None,
                                  source_view_hash='a' * 64)
        self.assertIsNone(m_unverified.dispatched_act)

        a = Body('A', (0, 0), 1, 1, 0, 6, ())
        b = Body('B', (1, 0), 1, 1, 0, 6, ('fruit',))
        w_no_mail = WorldSnapshot(1, ('...',), (a, b))
        msg = Delivery('m1', 'A', 'B', 'need_fruit', sent=0, arrived=1, phase='before')
        w_with_mail = WorldSnapshot(1, ('...',), (a, b), inbox=(msg,))

        # 2. Unbacked ongoing_program & habit_prepared rejected (must have auditable records!).
        with self.assertRaisesRegex(HandoffError, 'PriorPermitRecord'):
            mint_cap(w_no_mail, 'B').commit(
                motor=MotorTrace('ongoing_program', 'p-fake', False, walk, 'passed', walk),
            )
        with self.assertRaisesRegex(HandoffError, 'HabitBasisRecord'):
            mint_cap(w_no_mail, 'B').commit(
                motor=MotorTrace('habit_prepared', 'p-hab', False, walk, 'passed', walk, habit_ref='h-fake'),
            )
        # With an explicit auditable HabitBasisRecord on WorldSnapshot, non-social habit_prepared passes!
        w_with_habit = WorldSnapshot(
            1, ('...',), (a, b),
            habit_refs=(HabitBasisRecord('h-walk', 'B', walk, 'ctx:lane'),),
        )
        cap_hab = mint_cap(w_with_habit, 'B')
        c_hab = cap_hab.commit(
            motor=MotorTrace('habit_prepared', 'p-hab', False, walk, 'passed', walk,
                             habit_ref='h-walk', source_view_hash=cap_hab.envelope.view_hash),
        )
        self.assertEqual(c_hab.motor.habit_ref, 'h-walk')

        # 3. Cross-scene view substitution rejected on stances AND on ongoing_program/habit_prepared/revoked!
        view_hash_mail = mint_cap(w_with_mail, 'B').envelope.view_hash
        cap_no_mail = mint_cap(w_no_mail, 'B')
        self.assertNotEqual(view_hash_mail, cap_no_mail.envelope.view_hash)
        foreign_stance = MatterStance(
            'm:fruit', 1, 0, 'defer', source_view_hash=view_hash_mail,
        )
        with self.assertRaisesRegex(HandoffError, 'view_hash'):
            cap_no_mail.commit(matter_stances=(foreign_stance,))
        with self.assertRaisesRegex(HandoffError, 'view_hash'):
            mint_cap(w_with_habit, 'B').commit(
                motor=MotorTrace('habit_prepared', 'p-hab', False, walk, 'passed', walk,
                                 habit_ref='h-walk', source_view_hash=view_hash_mail),
            )

        # 4. P0-3 & P1-3: Wildcard MatterSubject('action', verb='give'), differing-summary
        #    cross-matter contradiction, and undecided+fresh_adopt all rejected!
        give_fruit = Act('give', peer='A', resource='fruit', qty=1)
        cap_w = mint_cap(w_no_mail, 'B')
        vh_nm = cap_w.envelope.view_hash
        with self.assertRaisesRegex(HandoffError, 'exact adopt_intent'):
            cap_w.commit(
                matter_stances=(MatterStance(
                    'm:wild', 1, 0, 'adopt_intent',
                    subject=MatterSubject('action', 'generic give', verb='give'),
                    source_view_hash=vh_nm,
                ),),
                motor=MotorTrace('fresh_adopt', 'p-g', False, give_fruit, 'passed', give_fruit,
                                 source_view_hash=vh_nm),
            )
        with self.assertRaisesRegex(HandoffError, 'cross-matter'):
            cap_w.commit(
                matter_stances=(
                    MatterStance(
                        'm:a', 1, 0, 'adopt_intent',
                        subject=MatterSubject('transfer', 'share fruit', verb='give', peer='A', resource='fruit', qty=1),
                        source_view_hash=vh_nm,
                    ),
                    MatterStance(
                        'm:b', 1, 0, 'refuse',
                        subject=MatterSubject('transfer', 'refuse fruit', verb='give', peer='A', resource='fruit', qty=1),
                        source_view_hash=vh_nm,
                    ),
                ),
            )
        with self.assertRaisesRegex(HandoffError, 'contradicts'):
            cap_w.commit(
                matter_stances=(MatterStance(
                    'm:u', 1, 0, 'undecided',
                    subject=MatterSubject('action', 'walk', verb='move', target=(2, 0)),
                    source_view_hash=vh_nm,
                ),),
                motor=MotorTrace('fresh_adopt', 'p-u', False, walk, 'passed', walk,
                                 source_view_hash=vh_nm),
            )

        # 5. P0-2 & P1-2: verify_orthogonal_frame checks before/after active_permits continuity
        #    AND rejects advancing world time with body_gate='unknown_unchecked'!
        prior_w = PriorPermitRecord('p-walk', 'B', walk, issued_tick=0)
        w_with_perm = WorldSnapshot(1, ('...',), (a, b), active_permits=(prior_w,))
        c_a_nm = mint_cap(w_no_mail, 'A').commit()
        c_b_perm = mint_cap(w_with_perm, 'B').commit(
            motor=MotorTrace('ongoing_program', 'p-walk', False, walk, 'fatigue_blocked', None),
        )
        w2_nm = WorldSnapshot(2, ('...',), (a, b),
                              state_hashes=(('A', c_a_nm.state_hash), ('B', c_b_perm.state_hash)))
        recs_nm = {
            'A': PersonalReceipt(1, 'A', None, 'no_permit', 'still', (0, 0, 0, 0), (), (0, 0), a),
            'B': PersonalReceipt(1, 'B', None, 'fatigue_blocked', 'still', (0, 0, 0, 0), (), (0, 0), b),
        }
        with self.assertRaisesRegex(HandoffError, 'before PriorPermitRecord'):
            verify_orthogonal_frame(w_no_mail, w2_nm, {'A': c_a_nm, 'B': c_b_perm}, recs_nm)

        # Injecting forged PriorPermitRecord into after.active_permits rejected!
        c_b_idle = mint_cap(w_no_mail, 'B').commit()
        forged_after = WorldSnapshot(
            2, ('...',), (a, b),
            state_hashes=(('A', c_a_nm.state_hash), ('B', c_b_idle.state_hash)),
            active_permits=(PriorPermitRecord('p-forged', 'A', Act('rest'), issued_tick=1),),
        )
        recs_idle = {
            'A': recs_nm['A'],
            'B': PersonalReceipt(1, 'B', None, 'no_permit', 'still', (0, 0, 0, 0), (), (0, 0), b),
        }
        with self.assertRaisesRegex(HandoffError, 'unbacked PriorPermitRecord'):
            verify_orthogonal_frame(w_no_mail, forged_after, {'A': c_a_nm, 'B': c_b_idle}, recs_idle)

        # Settling a frame with body_gate='unknown_unchecked' rejected!
        cap_unch = mint_cap(w_no_mail, 'B')
        c_b_unch = cap_unch.commit(
            motor=MotorTrace('fresh_adopt', 'p-u2', False, walk, 'unknown_unchecked', None,
                             source_view_hash=cap_unch.envelope.view_hash),
        )
        w2_unch = WorldSnapshot(2, ('...',), (a, b),
                                state_hashes=(('A', c_a_nm.state_hash), ('B', c_b_unch.state_hash)))
        recs_unch = {
            'A': recs_nm['A'],
            'B': PersonalReceipt(1, 'B', None, 'unknown_unchecked', 'unverified_gate',
                                 (0, 0, 0, 0), (), (0, 0), b),
        }
        with self.assertRaisesRegex(HandoffError, 'unknown_unchecked'):
            verify_orthogonal_frame(w_no_mail, w2_unch, {'A': c_a_nm, 'B': c_b_unch}, recs_unch)

    def test_bilateral_transfer_requires_matching_resource_and_counterparty_permit(self):
        """Review Finding 4A on handoff side: silent recipient or mismatched resource rejected."""
        a = Body('A', (0, 0), 1, 1, 0, 6, ())
        b = Body('B', (1, 0), 1, 1, 0, 6, ('wood',))
        w0 = WorldSnapshot(0, ('...',), (a, b))
        give_wood = Act('give', peer='A', resource='wood', qty=1)
        take_fruit = Act('take', peer='B', resource='fruit', qty=1)
        wood_subj = MatterSubject('transfer', 'give_wood', verb='give', peer='A', resource='wood', qty=1)
        fruit_take = MatterSubject('transfer', 'take_fruit', verb='take', peer='B', resource='fruit', qty=1)

        cap_b = mint_cap(w0, 'B')
        c_b = cap_b.commit(
            matter_stances=(MatterStance('m-g', 1, 0, 'adopt_intent', subject=wood_subj,
                                         source_view_hash=cap_b.envelope.view_hash),),
            motor=MotorTrace('fresh_adopt', 'p-b', False, give_wood, 'passed', give_wood,
                             source_view_hash=cap_b.envelope.view_hash),
        )
        # Case 1: Recipient A was silent (no permit) -> crediting A rejected!
        c_a_silent = mint_cap(w0, 'A').commit()
        w1 = WorldSnapshot(
            1, w0.rows, (replace(a, bag=('wood',)), replace(b, bag=())),
            state_hashes=(('A', c_a_silent.state_hash), ('B', c_b.state_hash)),
            matter_revisions=(('A', ()), ('B', (('m-g', 1),))),
        )
        recs = {
            'A': PersonalReceipt(0, 'A', None, 'no_permit', 'still', (0, 0, 0, 0), (('wood', 1),), (0, 0), replace(a, bag=('wood',))),
            'B': PersonalReceipt(0, 'B', give_wood, 'passed', 'gave', (0, 0, 0, 0), (('wood', -1),), (0, 0), replace(b, bag=())),
        }
        with self.assertRaises(HandoffError):
            verify_orthogonal_frame(w0, w1, {'A': c_a_silent, 'B': c_b}, recs)

        # Case 2: Recipient A only permitted receiving FRUIT while B gave WOOD -> rejected!
        cap_a = mint_cap(w0, 'A')
        c_a_fruit = cap_a.commit(
            matter_stances=(MatterStance('m-t', 1, 0, 'adopt_intent', subject=fruit_take,
                                         source_view_hash=cap_a.envelope.view_hash),),
            motor=MotorTrace('fresh_adopt', 'p-a', False, take_fruit, 'passed', take_fruit,
                             source_view_hash=cap_a.envelope.view_hash),
        )
        w1_mis = WorldSnapshot(
            1, w0.rows, (replace(a, bag=('wood',)), replace(b, bag=())),
            state_hashes=(('A', c_a_fruit.state_hash), ('B', c_b.state_hash)),
            matter_revisions=(('A', (('m-t', 1),)), ('B', (('m-g', 1),))),
        )
        recs_mis = {
            'A': PersonalReceipt(0, 'A', take_fruit, 'passed', 'received', (0, 0, 0, 0), (('wood', 1),), (0, 0), replace(a, bag=('wood',))),
            'B': recs['B'],
        }
        with self.assertRaisesRegex(HandoffError, 'mismatched bilateral'):
            verify_orthogonal_frame(w0, w1_mis, {'A': c_a_fruit, 'B': c_b}, recs_mis)

    def test_w_to_m_project_receipt_non_leaking_and_silent_entity_delivery(self):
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
        self.assertEqual(project_receipt(w0, s1, motor_b, 'B'), project_receipt(w0, s2, motor_b, 'B'))
        rc = project_receipt(w0, s1, motor_c, 'C')
        self.assertEqual(rc, project_receipt(w0, s2, motor_c, 'C'))
        self.assertEqual(rc.arrivals, (note_c,))

    def test_stale_revisions_forged_seal_fault_halt_and_physio_terrain_guards(self):
        a = Body('A', (0, 0), 1, 1, 0, 6, ())
        b = Body('B', (1, 0), 1, 1, 0, 6, ('fruit',))
        z = Body('Z', (2, 0), 0, 0, 0, 0, ())
        w0 = WorldSnapshot(0, ('...',), (a, b, z), delivered_ids=('m-old',),
                           matter_revisions=(('A', ()), ('B', (('m1', 2),)), ('Z', ())))

        # Stale revision & conflicting same-tick revisions rejected.
        cap_b = mint_cap(w0, 'B')
        vh = cap_b.envelope.view_hash
        with self.assertRaisesRegex(HandoffError, 'stale'):
            cap_b.commit(matter_stances=(MatterStance('m1', 1, 0, 'defer', source_view_hash=vh),))
        with self.assertRaisesRegex(HandoffError, 'conflicting same-tick'):
            cap_b.commit(matter_stances=(
                MatterStance('m1', 3, 2, 'defer', source_view_hash=vh),
                MatterStance('m1', 3, 2, 'undecided', source_view_hash=vh),
            ))

        # Forgery via dataclasses.replace or object.__new__ rejected.
        c_a = mint_cap(w0, 'A').commit()
        c_b = cap_b.commit()
        self.assertTrue(is_minted_envelope(c_b.envelope))
        with self.assertRaisesRegex(HandoffError, 'forged'):
            replace(c_b.envelope, legal_acts=c_b.envelope.legal_acts - {Act('rest')})
        with self.assertRaisesRegex(HandoffError, 'forged'):
            replace(c_b, private_blob=b'forged')

        # BoundaryHalt on HostFault.
        fault = HostFault('B', 0, 'timeout', 'deliberator timed out')
        with self.assertRaises(BoundaryHalt) as ctx:
            verify_orthogonal_frame(w0, WorldSnapshot(1, w0.rows, (a, b, z), delivered_ids=('m-old',)),
                                    {'A': c_a, 'B': fault}, {})
        self.assertEqual(ctx.exception.faults, (fault,))

        # Unauthorized terrain/health/delivered_ids/inbox phase='after' rejected.
        hashes = (('A', c_a.state_hash), ('B', c_b.state_hash), ('Z', w0.hash_map()['Z']))
        recs = {
            'A': PersonalReceipt(0, 'A', None, 'no_permit', 'still', (0, 0, 0, 0), (), (0, 0), a),
            'B': PersonalReceipt(0, 'B', None, 'no_permit', 'still', (0, 0, 0, 0), (), (0, 0), b),
        }
        w1_bad_terrain = WorldSnapshot(1, ('..!',), (a, b, z), delivered_ids=('m-old',),
                                       state_hashes=hashes, matter_revisions=w0.matter_revisions)
        with self.assertRaisesRegex(HandoffError, 'terrain'):
            verify_orthogonal_frame(w0, w1_bad_terrain, {'A': c_a, 'B': c_b}, recs)

        with self.assertRaisesRegex(HandoffError, 'inbox'):
            WorldSnapshot(1, ('...',), (a, b), inbox=(Delivery('m-a', 'A', 'B', 'hi', 1, 1, 'after'),))

        # Social Act requires peer, resource, positive qty; habit_prepared rejects social/peer acts.
        with self.assertRaisesRegex(HandoffError, 'resource'):
            Act('give', peer='A')
        with self.assertRaisesRegex(HandoffError, 'fresh_adopt'):
            MotorTrace('habit_prepared', 'p1', False, Act('give', peer='A', resource='wood', qty=1),
                       'passed', Act('give', peer='A', resource='wood', qty=1), habit_ref='h1')


if __name__ == '__main__':
    unittest.main()
