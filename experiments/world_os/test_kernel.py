"""Independent unit tests for kernel.py (WorldKernel, WorldLedger, BoundaryStop)."""
from dataclasses import replace
from pathlib import Path
import sqlite3
import sys
import tempfile
from threading import Event, Thread
import unittest

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from kernel import (
    BoundaryStop,
    WorldLedger,
    WorldState,
    decode_world,
    encode_world,
    living_roster,
    mint_turn,
    project_obs,
    settle,
    verify_transition,
)
from protocol import Act, Body, Delivery, ProtocolError, Receipt, view_digest


class KernelTests(unittest.TestCase):
    def test_project_obs_non_interference_out_of_view_and_private_blobs(self):
        """Changing out-of-view terrain, distant entities, or private_blobs must not alter obs."""
        a = Body('A', (0, 0), 1, 1, 1, 6, ())
        c1 = Body('C', (4, 0), 9, 9, 9, 1, ('fruit',))
        c2 = Body('C', (4, 0), 0, 0, 0, 6, ())
        w1 = WorldState(0, ('...*.',), (a, c1),
                        private_blobs=(('A', b'alpha'), ('C', b'secret-1')))
        w2 = WorldState(0, ('...++',), (a, c2),
                        private_blobs=(('A', b'different-private'), ('C', b'secret-2')))
        o1, o2 = project_obs(w1, 'A'), project_obs(w2, 'A')
        self.assertEqual(o1, o2)
        self.assertEqual(view_digest(o1), view_digest(o2))

    def test_settle_contention_rotation_and_distant_regeneration(self):
        """Tick-rotated contention resolves deterministically; distant '+' matures to '*'."""
        l = Body('L', (0, 0), 1, 1, 0, 6, ())
        r = Body('R', (2, 0), 1, 1, 0, 6, ())
        c = Body('C', (6, 0), 0, 0, 0, 6, ())  # distant silent observer
        # Roster sorted is ('C', 'L', 'R'): tick 0 -> ('C','L','R') L wins; tick 2 -> ('R','C','L') R wins.
        for tick, winner in ((0, 'L'), (2, 'R')):
            w = WorldState(tick, ('.*...+.',), (l, r, c))
            subs = {
                'L': mint_turn(w, 'L').cap.commit('adopt', Act('pick', (1, 0)), private_blob=b'L'),
                'R': mint_turn(w, 'R').cap.commit('adopt', Act('pick', (1, 0)), private_blob=b'R'),
                'C': mint_turn(w, 'C').cap.commit('abstain', private_blob=b'C-quiet'),
            }
            nxt, receipts = settle(w, subs)
            self.assertEqual(receipts[winner].outcome, 'picked')
            loser = 'R' if winner == 'L' else 'L'
            self.assertEqual(receipts[loser].outcome, 'blocked')
            self.assertEqual(nxt.rows, ('.+...+.',))
            self.assertEqual(nxt.blob_map()['C'], b'C-quiet')
            verify_transition(w, nxt, subs, receipts)

        # Tick 3 triggers distant '+' -> '*' regeneration even though nobody sees (5,0).
        w3 = WorldState(3, ('.....+.',), (Body('L', (0, 0), 0, 0, 0, 6, ()),))
        s3 = {'L': mint_turn(w3, 'L').cap.commit('abstain')}
        nxt3, rec3 = settle(w3, s3)
        self.assertEqual(nxt3.rows, ('.....*.',))
        verify_transition(w3, nxt3, s3, rec3)

    def test_social_offer_creates_idempotent_delivery_and_transfer_needs_mutual_consent(self):
        a = Body('A', (0, 0), 1, 1, 0, 6, ('fruit',))
        b = Body('B', (1, 0), 1, 1, 0, 6, ())
        w0 = WorldState(0, ('...',), (a, b))

        # Offer does NOT transfer fruit; it enqueues a Delivery with unique msg_id for tick 1.
        subs_offer = {
            'A': mint_turn(w0, 'A').cap.commit('adopt', Act('offer', peer='B')),
            'B': mint_turn(w0, 'B').cap.commit('abstain'),
        }
        w1, r1 = settle(w0, subs_offer)
        self.assertEqual(r1['A'].outcome, 'offered')
        self.assertEqual(w1.body_map()['A'].bag, ('fruit',))
        self.assertEqual(w1.body_map()['B'].bag, ())
        self.assertEqual(len(w1.inbox), 1)
        self.assertEqual(w1.inbox[0].msg_id, 't0:A->B:offer')
        verify_transition(w0, w1, subs_offer, r1)

        # Independent handwritten tick-1 state with that delivery: mutual give+take succeeds,
        # consuming msg_id into delivered_ids (preventing replay).
        w_hand = WorldState(1, ('...',), (a, b), inbox=w1.inbox)
        self.assertEqual(project_obs(w_hand, 'B').heard, (('A', 'offer:fruit'),))
        subs_swap = {
            'A': mint_turn(w_hand, 'A').cap.commit('adopt', Act('give', peer='B')),
            'B': mint_turn(w_hand, 'B').cap.commit('adopt', Act('take', peer='A')),
        }
        w2, r2 = settle(w_hand, subs_swap)
        self.assertEqual((r2['A'].outcome, r2['B'].outcome), ('gave', 'received'))
        self.assertEqual(w2.body_map()['A'].bag, ())
        self.assertEqual(w2.body_map()['B'].bag, ('fruit',))
        self.assertEqual(w2.inbox, ())
        self.assertEqual(w2.delivered_ids, ('t0:A->B:offer',))
        verify_transition(w_hand, w2, subs_swap, r2)

        # Replaying a delivered msg_id into inbox is rejected by WorldState.
        with self.assertRaisesRegex(ProtocolError, 'replayed'):
            WorldState(2, ('...',), (a, b), inbox=w1.inbox, delivered_ids=w2.delivered_ids)

    def test_encode_decode_world_roundtrip_preserves_opaque_blobs_and_exact_state(self):
        """D06 offline serialization round-trip preserves world, opaque blobs, and silent/dead."""
        d = Delivery('m7', 'A', 'B', 'offer:fruit', 0, 1, 'before')
        w = WorldState(
            1, ('..*.+.',),
            (
                Body('A', (0, 0), 2, 1, 3, 6, ('fruit',)),
                Body('B', (1, 0), 0, 2, 1, 6, ()),
                Body('C', (5, 0), 1, 1, 0, 6, ()),
                Body('Z', (3, 0), 0, 0, 0, 0, ()),
            ),
            inbox=(d,),
            delivered_ids=('m0',),
            private_blobs=(('A', b'\x00raw-bytes-A'), ('B', b'concerns:roof'),
                           ('C', b'quiet-C'), ('Z', b'frozen-Z')),
        )
        raw = encode_world(w)
        restored = decode_world(raw)
        self.assertEqual(restored, w)
        self.assertEqual(living_roster(restored), ('A', 'B', 'C'))
        for owner in ('A', 'B', 'C', 'Z'):
            self.assertEqual(project_obs(restored, owner), project_obs(w, owner))

    def test_ledger_single_transaction_and_fault_rollback(self):
        """SQLite WorldLedger commits atomically and publishes nothing on storage fault."""
        w0 = WorldState(0, ('...',), (Body('A', (0, 0), 1, 1, 2, 6, ()),
                                      Body('C', (2, 0), 0, 0, 0, 6, ())))
        c_a = mint_turn(w0, 'A').cap.commit('defer', private_blob=b'hold-plan')
        c_c = mint_turn(w0, 'C').cap.commit('abstain', private_blob=b'silent')
        w1 = WorldState(
            1, w0.rows, w0.bodies,
            state_hashes=(('A', c_a.state_hash), ('C', c_c.state_hash)),
            private_blobs=(('A', c_a.private_blob), ('C', c_c.private_blob)),
        )
        subs = {'A': c_a, 'C': c_c}
        recs = {
            'A': Receipt(0, 'A', None, 'still', w0.bodies[0]),
            'C': Receipt(0, 'C', None, 'still', w0.bodies[1]),
        }

        with tempfile.TemporaryDirectory(dir=_HERE) as folder:
            db_path = Path(folder) / 'world.sqlite3'
            with WorldLedger(db_path, w0) as ledger:
                with self.assertRaises(FileExistsError):
                    WorldLedger(db_path, w0)

                # Inject SQLite failure trigger: failed commit must leave head untouched.
                ext = sqlite3.connect(db_path)
                try:
                    before_rows = ext.execute('SELECT * FROM history').fetchall()
                    ext.execute("CREATE TRIGGER fail AFTER INSERT ON history BEGIN "
                                "SELECT RAISE(FAIL, 'synthetic disk fault'); END")
                    with self.assertRaisesRegex(sqlite3.IntegrityError, 'synthetic disk fault'):
                        ledger.append(w0, w1, subs, recs)
                    self.assertFalse(ledger._db.in_transaction)
                    self.assertEqual(ext.execute('SELECT * FROM history').fetchall(), before_rows)
                    ext.execute('DROP TRIGGER fail')
                finally:
                    ext.close()

                # Clean append succeeds once; duplicate parent append fails.
                ledger.append(w0, w1, subs, recs)
                with self.assertRaisesRegex(ProtocolError, 'stale or mismatched parent'):
                    ledger.append(w0, w1, subs, recs)

            # Verify opaque private_blobs were stored atomically in tick 1 snapshot.
            chk = sqlite3.connect(db_path)
            try:
                rows = chk.execute('SELECT tick, snapshot FROM history ORDER BY tick').fetchall()
                self.assertEqual([r[0] for r in rows], [0, 1])
                self.assertEqual(decode_world(rows[1][1]), w1)
            finally:
                chk.close()

    def test_boundary_stop_acknowledges_pause_and_latches_stop(self):
        for do_stop in (False, True):
            gate, entered, left = BoundaryStop(), Event(), Event()
            answers = []
            gate.pause()
            self.assertIsNone(gate.paused_at(0))

            def worker():
                entered.set()
                answers.append(gate.checkpoint(4))
                left.set()

            t = Thread(target=worker, daemon=True)
            t.start()
            self.assertTrue(entered.wait(2))
            self.assertEqual(gate.paused_at(2), 4)
            self.assertFalse(left.wait(0.03))
            gate.request() if do_stop else gate.release()
            t.join(2)
            self.assertEqual(answers, [not do_stop])
            self.assertIsNone(gate.paused_at(0))
            gate.release()
            self.assertEqual(gate.checkpoint(), not do_stop)


if __name__ == '__main__':
    unittest.main()
