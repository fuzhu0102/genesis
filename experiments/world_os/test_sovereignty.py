"""Independent sovereignty, non-prescription, and AST boundary tests for World-as-OS (#50)."""
import ast
from dataclasses import replace
from pathlib import Path
import sys
import unittest

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from kernel import WorldState, mint_turn, settle, verify_transition
from protocol import Act, Body, BoundaryHalt, HostFault, ProtocolError, Receipt


class SovereigntyTests(unittest.TestCase):
    def test_pluralistic_admissibility_with_opaque_private_blobs(self):
        """Solves docs/authority.md rest-deferral paradox: on identical tick=0, tired=2,
        adopt(rest), defer, refuse(rest), abstain, and suspend ALL pass verify_transition
        with arbitrary opaque private_blob payloads."""
        b = Body('Q', (0, 0), 1, 1, 2, 6, ('fruit',))
        w0 = WorldState(0, ('..',), (b,))

        cases = [
            ('adopt', Act('rest'), None, b'decided-to-rest', Act('rest'), 'rested', replace(b, tired=0)),
            ('defer', None, None, b'held:rest;wait-a-tick', None, 'still', b),
            ('refuse', None, Act('rest'), b'refuse-rest-now', None, 'still', b),
            ('abstain', None, None, b'', None, 'still', b),
            ('suspend', None, None, b'deliberation-slice-1', None, 'still', b),
        ]
        for stance, act, refused, blob, actual, outcome, b_post in cases:
            with self.subTest(stance=stance):
                turn = mint_turn(w0, 'Q')
                c = turn.cap.commit(stance, act, private_blob=blob, refused=refused)
                w1 = WorldState(1, w0.rows, (b_post,),
                                state_hashes=(('Q', c.state_hash),),
                                private_blobs=(('Q', blob),))
                rec = Receipt(0, 'Q', actual, outcome, b_post)
                verify_transition(w0, w1, {'Q': c}, {'Q': rec})

    def test_anti_truncation_catches_deleted_option_with_identical_final_action(self):
        """Even if entity A still chooses give, deleting Act('rest') from OptionEnvelope fails."""
        a = Body('A', (0, 0), 1, 1, 0, 6, ('fruit',))
        b = Body('B', (1, 0), 1, 1, 0, 6, ())
        c = Body('C', (5, 0), 0, 0, 0, 6, ())
        w0 = WorldState(0, ('......',), (a, b, c))

        c_a = mint_turn(w0, 'A').cap.commit('adopt', Act('give', peer='B'), private_blob=b'A')
        c_b = mint_turn(w0, 'B').cap.commit('adopt', Act('take', peer='A'), private_blob=b'B')
        c_c = mint_turn(w0, 'C').cap.commit('abstain', private_blob=b'C')
        w1 = WorldState(
            1, w0.rows,
            (replace(a, bag=(), tired=1), replace(b, bag=('fruit',), tired=1), c),
            state_hashes=(('A', c_a.state_hash), ('B', c_b.state_hash), ('C', c_c.state_hash)),
            private_blobs=(('A', b'A'), ('B', b'B'), ('C', b'C')),
        )
        recs = {
            'A': Receipt(0, 'A', Act('give', peer='B'), 'gave', w1.bodies[0]),
            'B': Receipt(0, 'B', Act('take', peer='A'), 'received', w1.bodies[1]),
            'C': Receipt(0, 'C', None, 'still', c),
        }
        verify_transition(w0, w1, {'A': c_a, 'B': c_b, 'C': c_c}, recs)

        # Truncate A's legal_acts by removing Act('rest') while keeping A's chosen action identical.
        bad_env = replace(c_a.envelope, legal_acts=c_a.envelope.legal_acts - {Act('rest')})
        tampered_a = replace(c_a, envelope=bad_env)
        with self.assertRaisesRegex(ProtocolError, 'truncated'):
            verify_transition(w0, w1, {'A': tampered_a, 'B': c_b, 'C': c_c}, recs)

    def test_host_fault_halts_both_settle_and_verify_without_partial_advance(self):
        a = Body('A', (0, 0), 1, 1, 0, 6, ())
        b = Body('B', (2, 0), 1, 1, 0, 6, ())
        w0 = WorldState(0, ('...',), (a, b))
        c_a = mint_turn(w0, 'A').cap.commit('adopt', Act('wait'))
        fault_b = HostFault('B', 0, 'substrate_error', 'local model crashed')

        with self.assertRaises(BoundaryHalt) as ctx1:
            settle(w0, {'A': c_a, 'B': fault_b})
        self.assertEqual(ctx1.exception.faults, (fault_b,))

        w1 = WorldState(1, w0.rows, w0.bodies)
        with self.assertRaises(BoundaryHalt) as ctx2:
            verify_transition(w0, w1, {'A': c_a, 'B': fault_b}, {})
        self.assertEqual(ctx2.exception.faults, (fault_b,))

    def test_unilateral_transfer_fruit_duplication_and_broken_hash_chain_rejected(self):
        a = Body('A', (0, 0), 1, 1, 0, 6, ('fruit',))
        b = Body('B', (1, 0), 1, 1, 0, 6, ())
        w0 = WorldState(0, ('...',), (a, b))

        # 1. Unilateral social transfer: A adopts give, B defers.
        c_a = mint_turn(w0, 'A').cap.commit('adopt', Act('give', peer='B'))
        c_b = mint_turn(w0, 'B').cap.commit('defer')
        a_post = replace(a, bag=(), tired=1)
        b_post = replace(b, bag=('fruit',))
        w_bad_soc = WorldState(
            1, w0.rows, (a_post, b_post),
            state_hashes=(('A', c_a.state_hash), ('B', c_b.state_hash)),
            private_blobs=(('A', b''), ('B', b'')),
        )
        with self.assertRaisesRegex(ProtocolError, 'unilateral|passive'):
            verify_transition(
                w0, w_bad_soc, {'A': c_a, 'B': c_b},
                {'A': Receipt(0, 'A', Act('give', peer='B'), 'gave', a_post),
                 'B': Receipt(0, 'B', None, 'still', b_post)},
            )

        # 2. Tampering private_blob after commit breaks state_hash verification.
        c_a2 = mint_turn(w0, 'A').cap.commit('abstain', private_blob=b'real')
        c_b2 = mint_turn(w0, 'B').cap.commit('abstain', private_blob=b'real')
        w_tampered_blob = WorldState(
            1, w0.rows, w0.bodies,
            state_hashes=(('A', c_a2.state_hash), ('B', c_b2.state_hash)),
            private_blobs=(('A', b'tampered'), ('B', b'real')),
        )
        with self.assertRaisesRegex(ProtocolError, 'private checkpoint'):
            verify_transition(
                w0, w_tampered_blob, {'A': c_a2, 'B': c_b2},
                {'A': Receipt(0, 'A', None, 'still', a), 'B': Receipt(0, 'B', None, 'still', b)},
            )

    def test_full_roster_coverage_and_inactive_immutability(self):
        a = Body('A', (0, 0), 0, 0, 0, 6, ())
        c = Body('C', (5, 0), 0, 0, 0, 6, ())
        z = Body('Z', (3, 0), 0, 0, 0, 0, ())
        w0 = WorldState(0, ('......',), (a, c, z),
                        private_blobs=(('A', b''), ('C', b''), ('Z', b'last-thought')))
        c_a = mint_turn(w0, 'A').cap.commit('abstain')
        c_c = mint_turn(w0, 'C').cap.commit('abstain')

        # Inactive entity cannot mint a turn.
        with self.assertRaises(ProtocolError):
            mint_turn(w0, 'Z')

        # Omitting silent distant C fails full-roster check.
        w1 = WorldState(
            1, w0.rows, (a, c, z),
            state_hashes=(('A', c_a.state_hash), ('C', c_c.state_hash), ('Z', w0.hash_map()['Z'])),
            private_blobs=(('A', b''), ('C', b''), ('Z', b'last-thought')),
        )
        with self.assertRaisesRegex(ProtocolError, 'roster'):
            verify_transition(w0, w1, {'A': c_a}, {'A': Receipt(0, 'A', None, 'still', a)})

        # Mutating inactive Z's private_blob or reviving Z fails.
        w1_bad_blob = replace(w1, private_blobs=(('A', b''), ('C', b''), ('Z', b'rewritten')))
        with self.assertRaisesRegex(ProtocolError, 'inactive'):
            verify_transition(w0, w1_bad_blob, {'A': c_a, 'C': c_c},
                              {'A': Receipt(0, 'A', None, 'still', a),
                               'C': Receipt(0, 'C', None, 'still', c)})
        w1_revived = replace(w1, bodies=(a, c, replace(z, health=1)))
        with self.assertRaisesRegex(ProtocolError, 'inactive'):
            verify_transition(w0, w1_revived, {'A': c_a, 'C': c_c},
                              {'A': Receipt(0, 'A', None, 'still', a),
                               'C': Receipt(0, 'C', None, 'still', c)})

    def test_static_ast_boundaries_no_frame01_no_closed_loop_no_kernel_cognition(self):
        """AST audit: zero retired Frame 01 imports, zero closed-loop runner combining
        mint_turn + commit + settle, and kernel.py never imports epistemic_tool."""
        forbidden = {'frame01', 'wiring', 'planning', 'experience', 'agenda', 'continuity', 'control'}
        for name in ('protocol.py', 'kernel.py', 'epistemic_tool.py'):
            src = (_HERE / name).read_text(encoding='utf-8')
            tree = ast.parse(src)
            imported = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported.update(a.name for a in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported.add(node.module)
                if isinstance(node, ast.FunctionDef):
                    called = {ast.unparse(c.func).split('.')[-1] for c in ast.walk(node)
                              if isinstance(c, ast.Call)}
                    # No function may combine mint_turn/commit with settle (no closed-loop runner).
                    self.assertFalse({'mint_turn', 'settle'} <= called, node.name)
                    self.assertFalse({'commit', 'settle'} <= called, node.name)
            for bad in forbidden:
                self.assertFalse(any(bad in mod for mod in imported), f'{name} imported {bad}')
            if name == 'kernel.py':
                self.assertNotIn('epistemic_tool', imported)
            if name == 'protocol.py':
                self.assertNotIn('kernel', imported)
                self.assertNotIn('epistemic_tool', imported)


if __name__ == '__main__':
    unittest.main()
