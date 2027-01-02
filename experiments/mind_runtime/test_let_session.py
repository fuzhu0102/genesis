"""Independent unit tests for let_session.py (LET cross-tick deliberation)."""
import json
from pathlib import Path
import sys
import unittest

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from handoff import (
    Body,
    DeliberationStatus,
    Delivery,
    HandoffError,
    HostFault,
    Observation,
    PersonalReceipt,
)
from let_session import (
    PremiseUpdate,
    QuantumResult,
    ThoughtSession,
    advance_quantum,
    decode_session,
    encode_session,
    record_mid_thought_updates,
    start_session,
    to_deliberation_status,
)


def _obs(tick, readings=(1, 1, 1, 6), arrivals=(), peer_at_zero=''):
    b = Body('B', (1, 0), *readings, bag=('wood',))
    cells = (((0, 0), '.', peer_at_zero), ((1, 0), '.', 'B'), ((2, 0), '.', ''))
    return Observation(tick, b, cells, arrivals, (2, 0))


class LETSessionTests(unittest.TestCase):
    def test_cross_tick_deliberation_records_mid_thought_updates_and_bridges_handoff(self):
        """A thought spans ticks 0..2 via deterministic logical quanta.
        Delivery('roof_leak'), visible changes, and PersonalReceipt deltas arriving mid-thought
        are attached to incoming_updates without canceling the session or deciding for B."""
        obs0 = _obs(0)
        s0 = start_session('B', 'sess-bridge', 'lend_wood:A', obs0, budget_steps=3)
        self.assertEqual((s0.logical_step, s0.status, s0.last_tick), (0, 'in_progress', 0))

        # P1-7: Direct seamless bridge to handoff.DeliberationStatus.
        ds0 = to_deliberation_status(s0)
        self.assertEqual(ds0, DeliberationStatus('in_progress', 'sess-bridge', 0, 0))

        # Tick 0 quantum 1: still thinking.
        s1 = advance_quantum(s0, 0, QuantumResult('weighing bridge promise'))
        self.assertEqual((s1.logical_step, s1.status, s1.last_tick), (1, 'in_progress', 0))

        # Tick 1: roof-leak message arrives + thirst increases + peer appears + prior tick receipt!
        leak = Delivery('m-leak-1', 'D', 'B', 'roof_leak', sent=0, arrived=1, phase='before')
        after_note = Delivery('m-after-0', 'A', 'B', 'bridge_done', sent=0, arrived=0, phase='after')
        rec0 = PersonalReceipt(
            0, 'B', None, 'fatigue_blocked', 'still', (0, 1, 0, 0), (), (0, 0),
            Body('B', (1, 0), 1, 2, 1, 6, ('wood',)), arrivals=(after_note,),
        )
        obs1 = _obs(1, readings=(1, 2, 1, 6), arrivals=(leak,), peer_at_zero='A')
        s1_upd = record_mid_thought_updates(
            s1, obs1,
            prior_body_readings=(1, 1, 1, 6),
            prior_cells=obs0.cells,
            receipt=rec0,
        )
        self.assertEqual(s1_upd.status, 'in_progress')  # updates NEVER auto-cancel!
        kinds = [u.kind for u in s1_upd.incoming_updates]
        self.assertEqual(
            kinds,
            ['receipt_delivery', 'receipt_delta', 'delivery', 'body_change', 'visible_change'],
        )
        self.assertEqual(s1_upd.incoming_updates[0].ref_id, 'm-after-0')
        self.assertEqual(s1_upd.incoming_updates[2].ref_id, 'm-leak-1')

        # Idempotent re-recording of same tick update does not duplicate entries.
        self.assertEqual(
            record_mid_thought_updates(
                s1_upd, obs1,
                prior_body_readings=(1, 1, 1, 6),
                prior_cells=obs0.cells,
                receipt=rec0,
            ),
            s1_upd,
        )

        # Tick 1 quantum 2 -> Tick 2 quantum 3 completion.
        s2 = advance_quantum(s1_upd, 1, QuantumResult('noted roof_leak; reconsidering'))
        self.assertEqual((s2.logical_step, s2.status, s2.last_tick), (2, 'in_progress', 1))
        s3 = advance_quantum(s2, 2, QuantumResult('ready to decide', completed=True))
        self.assertEqual((s3.logical_step, s3.status, s3.last_tick), (3, 'completed', 2))
        self.assertEqual(to_deliberation_status(s3).status, 'completed')

        with self.assertRaisesRegex(HandoffError, 'non-active'):
            advance_quantum(s3, 3, QuantumResult('extra'))

    def test_serialization_roundtrip_invariance_and_mid_thought_host_fault(self):
        """D06 pause/speed invariance: serializing & restoring a mid-thought session produces
        byte-identical next quantum; HostFault leaves pre-fault session intact."""
        s0 = start_session('B', 'sess-1', 'matter:x', _obs(4), budget_steps=3)
        s1 = advance_quantum(s0, 4, QuantumResult('step-1'))
        leak = Delivery('m-9', 'A', 'B', 'rain', sent=4, arrived=5, phase='before')
        s1 = record_mid_thought_updates(s1, _obs(5, arrivals=(leak,)))

        restored = decode_session(encode_session(s1))
        self.assertEqual(restored, s1)
        self.assertEqual(
            advance_quantum(restored, 5, QuantumResult('step-2')),
            advance_quantum(s1, 5, QuantumResult('step-2')),
        )

        fault = HostFault('B', 5, 'substrate_error', 'inference OOM')
        self.assertEqual(advance_quantum(s1, 5, fault), fault)
        with self.assertRaises(HandoffError):
            advance_quantum(s1, 5, HostFault('A', 5, 'timeout'))

    def test_p1_6_monotonic_ticks_invariants_and_strict_decode_session(self):
        """Regression tests for Cross-Auditor A P1-6 counterexamples."""
        s0 = start_session('B', 'sess-2', 'matter:y', _obs(2), budget_steps=3)
        s1 = advance_quantum(s0, 5, QuantumResult('advanced at tick 5'))

        # Backward-time advance_quantum and record_mid_thought_updates rejected!
        with self.assertRaisesRegex(HandoffError, 'backward'):
            advance_quantum(s1, 3, QuantumResult('time travel'))
        with self.assertRaisesRegex(HandoffError, 'backward'):
            record_mid_thought_updates(s1, _obs(4))

        # Invalid ThoughtSession invariants rejected (bad hash, completed@0, in_progress@budget, bad readings).
        with self.assertRaises(HandoffError):
            ThoughtSession('B', 's', 'm', 0, 0, 'not-a-sha256', 0, 2, 'in_progress')
        with self.assertRaises(HandoffError):
            ThoughtSession('B', 's', 'm', 0, 0, '0' * 64, 2, 2, 'in_progress')
        with self.assertRaises(HandoffError):
            ThoughtSession('B', 's', 'm', 0, 0, '0' * 64, 0, 2, 'completed')
        with self.assertRaises(HandoffError):
            record_mid_thought_updates(s0, _obs(2), prior_body_readings=(1, 1, True, 6))  # type: ignore[arg-type]

        # Strict decode_session rejects string-as-notes, duplicate keys, NaN, bad JSON -> HandoffError.
        raw_obj = json.loads(encode_session(s1))
        raw_obj['notes'] = 'abc'  # previously silently corrupted into ('a', 'b', 'c')!
        with self.assertRaisesRegex(HandoffError, 'JSON arrays'):
            decode_session(json.dumps(raw_obj))

        with self.assertRaises(HandoffError):
            decode_session('{not valid json')
        with self.assertRaisesRegex(HandoffError, 'duplicate JSON key'):
            decode_session('{"owner":"B","owner":"C"}')
        with self.assertRaisesRegex(HandoffError, 'non-finite'):
            decode_session('{"owner": NaN}')
        with self.assertRaises(HandoffError):
            decode_session(123)  # type: ignore[arg-type]


if __name__ == '__main__':
    unittest.main()
