"""Independent anonymous unit tests for sovereignty_kernel.py.

Verifies D06, D07, D11, D12 structural guarantees:
1. Pluralistic Admissibility: identical pre-tick state admits adopt, defer, refuse, abstain.
2. Anti-Truncation: removing a legal option fails verification even when chosen act is identical.
3. Capability Lineage: unforgeable, single-use DecisionCap; advisors cannot mint permits;
   social exchange requires fresh mutual adopt permits (never retain or unilateral transfer).
4. Fault-as-Halt: SystemFault cannot be coerced into wait/abstain and halts the whole frame.
5. Epistemic Non-Interference: out-of-view changes do not alter view_digest; leaked views fail.
6. Full-Roster & Inactive Immutability + Static AST boundary check (no closed loop / frame01 import).
"""
import ast
from dataclasses import replace
from pathlib import Path
import sys
import unittest

_HERE = Path(__file__).resolve().parent
_FRAME02 = _HERE.parent / 'frame02'
for _p in (_HERE, _FRAME02):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from perception import Body, Delivery
from personal import Act
from sovereignty_kernel import (
    BoundaryHalt,
    Decision,
    DecisionCap,
    KernelBoundary,
    KernelLedger,
    OptionEnvelope,
    Permit,
    SettlementOutcome,
    SovereigntyError,
    SystemFault,
    WorldFrame,
    legal_options,
    view_digest,
)


def _single_person_frame(tick=0, tired=2):
    b = Body('Q', (0, 0), 1, 1, tired, 6, ('fruit',))
    return WorldFrame(tick, ('..',), (b,))


def _two_person_frame(tick=0):
    a = Body('A', (0, 0), 1, 1, 1, 6, ('fruit',))
    b = Body('B', (1, 0), 1, 1, 1, 6, ())
    c = Body('C', (5, 0), 1, 1, 1, 6, ())  # distant unvisited third party
    return WorldFrame(tick, ('......',), (a, b, c))


class SovereigntyKernelTests(unittest.TestCase):
    def test_pluralistic_admissibility_solves_frame01_continuity_paradox(self):
        """Directly resolves docs/authority.md counterexample: on the exact same pre-tick state
        (tick=0, tired=2), adopt(rest), defer(held=(rest,)), refuse(rest), and abstain are ALL
        accepted by the non-prescriptive ledger."""
        before = _single_person_frame(tick=0, tired=2)
        b_pre = before.bodies[0]

        cases = [
            ('adopt', Act('rest'), (), None, Act('rest'), 'rested', replace(b_pre, tired=0)),
            ('defer', None, (Act('rest'),), None, None, 'still', b_pre),
            ('refuse', None, (), Act('rest'), None, 'still', b_pre),
            ('abstain', None, (), None, None, 'still', b_pre),
        ]
        for stance, act, held, refused, actual, outcome_lbl, b_post in cases:
            with self.subTest(stance=stance):
                cap = KernelBoundary.mint_cap(before, 'Q')
                dec = cap.decide(stance, act, held_plan=held, refused=refused)
                after = WorldFrame(1, before.rows, (b_post,))
                receipt = SettlementOutcome('Q', 0, actual, outcome_lbl, b_post)
                KernelLedger.verify_frame(before, after, {'Q': dec}, {'Q': receipt})

    def test_anti_truncation_catches_deleted_refusal_even_with_identical_final_action(self):
        """B02 core question: even if entity A still chooses to give fruit, stripping any legal
        option (e.g., removing 'rest' or abstention) from the OptionEnvelope is rejected."""
        before = _two_person_frame(tick=0)
        cap_a = KernelBoundary.mint_cap(before, 'A')
        cap_b = KernelBoundary.mint_cap(before, 'B')
        cap_c = KernelBoundary.mint_cap(before, 'C')
        dec_a = cap_a.decide('adopt', Act('give', peer='B'))
        dec_b = cap_b.decide('adopt', Act('take', peer='A'))
        dec_c = cap_c.decide('abstain')

        a_post = replace(before.bodies[0], bag=())
        b_post = replace(before.bodies[1], bag=('fruit',))
        c_post = before.bodies[2]
        after = WorldFrame(1, before.rows, (a_post, b_post, c_post))
        outcomes = {
            'A': SettlementOutcome('A', 0, Act('give', peer='B'), 'gave', a_post),
            'B': SettlementOutcome('B', 0, Act('take', peer='A'), 'received', b_post),
            'C': SettlementOutcome('C', 0, None, 'still', c_post),
        }
        # Baseline intact option space passes.
        KernelLedger.verify_frame(before, after, {'A': dec_a, 'B': dec_b, 'C': dec_c}, outcomes)

        # Tamper A's envelope to drop Act('rest') while keeping A's final choice identical!
        truncated_env = replace(dec_a.envelope,
                                legal_acts=dec_a.envelope.legal_acts - {Act('rest')})
        tampered_a = replace(dec_a, envelope=truncated_env)
        with self.assertRaisesRegex(SovereigntyError, 'truncated'):
            KernelLedger.verify_frame(before, after, {'A': tampered_a, 'B': dec_b, 'C': dec_c}, outcomes)

        # Attempting to drop None (abstention) fails immediately at envelope invariant.
        with self.assertRaises(SovereigntyError):
            replace(dec_a.envelope, legal_acts=dec_a.envelope.legal_acts - {None})

    def test_linear_capability_anti_forgery_and_social_consent(self):
        before = _two_person_frame(tick=0)
        cap_a = KernelBoundary.mint_cap(before, 'A')
        dec_a = cap_a.decide('adopt', Act('wait'))
        self.assertTrue(cap_a.spent)
        # Single-use: second call on spent cap is rejected.
        with self.assertRaisesRegex(SovereigntyError, 'spent'):
            cap_a.decide('abstain')

        # External code / advisors cannot forge Permit, OptionEnvelope, Decision, or DecisionCap.
        with self.assertRaises(SovereigntyError):
            Permit('A', 0, Act('wait'), 'adopt')
        with self.assertRaises(SovereigntyError):
            OptionEnvelope('A', 0, '0' * 64, frozenset({None}))
        with self.assertRaises(SovereigntyError):
            DecisionCap(dec_a.envelope)
        with self.assertRaises(SovereigntyError):
            Decision('A', 0, 'abstain', dec_a.envelope)

        # Social exchange cannot use 'retain' (requires fresh contemporaneous 'adopt').
        cap_a2 = KernelBoundary.mint_cap(before, 'A')
        with self.assertRaisesRegex(SovereigntyError, 'fresh adopt'):
            cap_a2.decide('retain', Act('give', peer='B'))

        # Unilateral social transfer (A adopts give, B defers) MUST be rejected.
        cap_a3 = KernelBoundary.mint_cap(before, 'A')
        cap_b3 = KernelBoundary.mint_cap(before, 'B')
        cap_c3 = KernelBoundary.mint_cap(before, 'C')
        d_a = cap_a3.decide('adopt', Act('give', peer='B'))
        d_b = cap_b3.decide('defer', held_plan=(Act('take', peer='A'),))
        d_c = cap_c3.decide('abstain')
        a_post = replace(before.bodies[0], bag=())
        b_post = replace(before.bodies[1], bag=('fruit',))
        c_post = before.bodies[2]
        after = WorldFrame(1, before.rows, (a_post, b_post, c_post))
        with self.assertRaisesRegex(SovereigntyError, 'unilateral|unpermitted'):
            KernelLedger.verify_frame(
                before, after, {'A': d_a, 'B': d_b, 'C': d_c},
                {
                    'A': SettlementOutcome('A', 0, Act('give', peer='B'), 'gave', a_post),
                    'B': SettlementOutcome('B', 0, None, 'still', b_post),
                    'C': SettlementOutcome('C', 0, None, 'still', c_post),
                },
            )

    def test_fault_as_halt_cannot_be_coerced_into_wait_or_partial_advance(self):
        before = _two_person_frame(tick=0)
        cap_a = KernelBoundary.mint_cap(before, 'A')
        cap_b = KernelBoundary.mint_cap(before, 'B')
        cap_c = KernelBoundary.mint_cap(before, 'C')

        # Coercing a SystemFault into cap.decide() is structurally impossible.
        fault_b = SystemFault('B', 0, 'timeout', 'deliberator exceeded wall clock')
        with self.assertRaises(SovereigntyError):
            cap_b.decide('adopt', fault_b)
        with self.assertRaises(SovereigntyError):
            cap_b.decide('refuse', refused=fault_b)

        # Submitting SystemFault halts the entire frame via BoundaryHalt (no partial commit).
        dec_a = cap_a.decide('adopt', Act('wait'))
        dec_c = cap_c.decide('abstain')
        after = WorldFrame(1, before.rows, before.bodies)
        with self.assertRaises(BoundaryHalt) as ctx:
            KernelLedger.verify_frame(before, after, {'A': dec_a, 'B': fault_b, 'C': dec_c}, {})
        self.assertEqual(ctx.exception.faults, (fault_b,))

    def test_epistemic_non_interference_out_of_view_changes(self):
        """Changing terrain or entities outside A's vision radius must not change A's view_digest."""
        b_a = Body('A', (0, 0), 1, 1, 1, 6, ())
        f1 = WorldFrame(0, ('...*.',), (b_a, Body('C', (4, 0), 9, 9, 9, 1, ('fruit',))))
        f2 = WorldFrame(0, ('...++',), (b_a, Body('C', (4, 0), 0, 0, 0, 6, ())))
        v1 = KernelBoundary.project_view(f1, 'A')
        v2 = KernelBoundary.project_view(f2, 'A')
        self.assertEqual(view_digest(v1), view_digest(v2))
        self.assertEqual(legal_options(v1), legal_options(v2))

        # A decision bound to a mismatched view_digest is rejected.
        f_visible_diff = WorldFrame(0, ('.*.*.',), (b_a, Body('C', (4, 0), 9, 9, 9, 1, ('fruit',))))
        cap_wrong = KernelBoundary.mint_cap(f_visible_diff, 'A')
        dec_wrong = cap_wrong.decide('abstain')
        cap_c = KernelBoundary.mint_cap(f1, 'C')
        dec_c = cap_c.decide('abstain')
        after = WorldFrame(1, f1.rows, f1.bodies)
        with self.assertRaisesRegex(SovereigntyError, 'sensory boundary mismatch'):
            KernelLedger.verify_frame(
                f1, after, {'A': dec_wrong, 'C': dec_c},
                {
                    'A': SettlementOutcome('A', 0, None, 'still', b_a),
                    'C': SettlementOutcome('C', 0, None, 'still', f1.bodies[1]),
                },
            )

    def test_physical_conservation_and_duplicate_spatial_claim_rejected(self):
        """Fruit duplication in social exchange and double-claim of one tile are both rejected."""
        before = _two_person_frame(tick=0)
        cap_a = KernelBoundary.mint_cap(before, 'A')
        cap_b = KernelBoundary.mint_cap(before, 'B')
        cap_c = KernelBoundary.mint_cap(before, 'C')
        dec_a = cap_a.decide('adopt', Act('give', peer='B'))
        dec_b = cap_b.decide('adopt', Act('take', peer='A'))
        dec_c = cap_c.decide('abstain')

        # Fraudulent fruit duplication: A claims 'gave' yet keeps 'fruit' in bag.
        a_keep = before.bodies[0]
        b_gain = replace(before.bodies[1], bag=('fruit',))
        c_same = before.bodies[2]
        with self.assertRaisesRegex(SovereigntyError, 'conservation'):
            KernelLedger.verify_frame(
                before, WorldFrame(1, before.rows, (a_keep, b_gain, c_same)),
                {'A': dec_a, 'B': dec_b, 'C': dec_c},
                {
                    'A': SettlementOutcome('A', 0, Act('give', peer='B'), 'gave', a_keep),
                    'B': SettlementOutcome('B', 0, Act('take', peer='A'), 'received', b_gain),
                    'C': SettlementOutcome('C', 0, None, 'still', c_same),
                },
            )

        # Duplicate spatial claim: L and R both claim 'picked' on the exact same fruit tile.
        l_body = Body('L', (0, 0), 1, 1, 0, 6, ())
        r_body = Body('R', (2, 0), 1, 1, 0, 6, ())
        contest = WorldFrame(0, ('.*.',), (l_body, r_body))
        d_l = KernelBoundary.mint_cap(contest, 'L').decide('adopt', Act('pick', (1, 0)))
        d_r = KernelBoundary.mint_cap(contest, 'R').decide('adopt', Act('pick', (1, 0)))
        l_post = replace(l_body, bag=('fruit',))
        r_post = replace(r_body, bag=('fruit',))
        with self.assertRaisesRegex(SovereigntyError, 'duplicate'):
            KernelLedger.verify_frame(
                contest, WorldFrame(1, ('.+.',), (l_post, r_post)),
                {'L': d_l, 'R': d_r},
                {
                    'L': SettlementOutcome('L', 0, Act('pick', (1, 0)), 'picked', l_post),
                    'R': SettlementOutcome('R', 0, Act('pick', (1, 0)), 'picked', r_post),
                },
            )

    def test_full_roster_coverage_and_inactive_exact_type_immutability(self):
        """Omitting silent distant entity C or changing inactive Z's health 0 -> False fails."""
        a = Body('A', (0, 0), 1, 1, 1, 6, ())
        c = Body('C', (5, 0), 1, 1, 1, 6, ())
        z = Body('Z', (3, 0), 0, 0, 0, 0, ())
        before = WorldFrame(0, ('......',), (a, c, z))
        cap_a = KernelBoundary.mint_cap(before, 'A')
        cap_c = KernelBoundary.mint_cap(before, 'C')
        dec_a = cap_a.decide('abstain')
        dec_c = cap_c.decide('abstain')

        # Inactive entity cannot receive a DecisionCap.
        with self.assertRaises(SovereigntyError):
            KernelBoundary.mint_cap(before, 'Z')

        # Omitting distant silent entity C fails full-roster check.
        after_ok = WorldFrame(1, before.rows, (a, c, z))
        with self.assertRaisesRegex(SovereigntyError, 'roster'):
            KernelLedger.verify_frame(
                before, after_ok, {'A': dec_a},
                {'A': SettlementOutcome('A', 0, None, 'still', a)},
            )

        # Valid full-roster frame passes.
        KernelLedger.verify_frame(
            before, after_ok, {'A': dec_a, 'C': dec_c},
            {
                'A': SettlementOutcome('A', 0, None, 'still', a),
                'C': SettlementOutcome('C', 0, None, 'still', c),
            },
        )

        # Mutating inactive entity (even reviving or swapping int 0 -> bool False) fails.
        z_revived = replace(z, health=1)
        with self.assertRaisesRegex(SovereigntyError, 'inactive'):
            KernelLedger.verify_frame(
                before, WorldFrame(1, before.rows, (a, c, z_revived)),
                {'A': dec_a, 'C': dec_c},
                {
                    'A': SettlementOutcome('A', 0, None, 'still', a),
                    'C': SettlementOutcome('C', 0, None, 'still', c),
                },
            )

    def test_static_boundary_no_frame01_import_and_no_closed_loop(self):
        """AST audit: modules in experiments/csm_proto never import retired Frame 01 code
        and never chain credal_forecast into sovereignty_kernel."""
        forbidden = {'frame01', 'wiring', 'planning', 'experience', 'agenda', 'continuity', 'control'}
        for name in ('credal_forecast.py', 'sovereignty_kernel.py'):
            src = (_HERE / name).read_text(encoding='utf-8')
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    text = ast.unparse(node)
                    for bad in forbidden:
                        self.assertNotIn(bad, text, f'{name} imported forbidden module {bad}')
            if name == 'sovereignty_kernel.py':
                self.assertNotIn('credal_forecast', src)
            if name == 'credal_forecast.py':
                self.assertNotIn('sovereignty_kernel', src)


if __name__ == '__main__':
    unittest.main()
