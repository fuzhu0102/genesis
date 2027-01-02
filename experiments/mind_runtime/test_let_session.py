"""Independent unit tests for let_session.py (LET cross-tick deliberation).

Strictly D08-compliant: constructs standalone handwritten Observations and PersonalReceipts.
"""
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
    QuantumResult,
    ThoughtSession,
    advance_quantum,
    decode_session,
    encode_session,
    extend_budget,
    record_mid_thought_updates,
    start_session,
    to_deliberation_status,
)


def _obs(tick, readings=(1, 1, 1, 6), arrivals=(), peer_at_zero=''):
    b = Body('B', (1, 0), *readings, bag=('wood',))
    cells = (((0, 0), '.', peer_at_zero), ((1, 0), '.', 'B'), ((2, 0), '.', ''))
    return Observation(tick, b, cells, arrivals, (2, 0))


class LETSessionTests(unittest.TestCase):
    def test_budget_exhaustion_is_paused_incomplete_never_completed(self):
        """Directly solves Review Finding 2:
        Exhausting logical compute budget without explicit completed=True MUST record
        'paused_budget_exhausted' (incomplete!), NEVER 'completed', and can resume via
        extend_budget while still receiving informational mid-thought updates."""
        s0 = start_session('B', 'sess-budget', 'lend_wood:A', _obs(0), budget_steps=2)
        s1 = advance_quantum(s0, 0, QuantumResult('still comparing roof vs bridge'))
        self.assertEqual((s1.logical_step, s1.status), (1, 'in_progress'))

        # Step 2 hits budget_steps=2 with completed=False, yielded=False -> paused_budget_exhausted!
        s2 = advance_quantum(s1, 1, QuantumResult('need more thought on rain risk'))
        self.assertEqual((s2.logical_step, s2.status), (2, 'paused_budget_exhausted'))
        self.assertNotEqual(s2.status, 'completed')
        self.assertEqual(
            to_deliberation_status(s2),
            DeliberationStatus('paused_budget_exhausted', 'sess-budget', 2, 0),
        )

        # Cannot advance further until budget is explicitly extended.
        with self.assertRaisesRegex(HandoffError, 'non-active'):
            advance_quantum(s2, 2, QuantumResult('extra'))

        # Mid-thought message arriving while paused is still recorded without deciding for B.
        leak = Delivery('m-leak', 'D', 'B', 'roof_leak', sent=1, arrived=2, phase='before')
        s2_upd = record_mid_thought_updates(s2, _obs(2, arrivals=(leak,)))
        self.assertEqual(s2_upd.status, 'paused_budget_exhausted')
        self.assertEqual(len(s2_upd.incoming_updates), 1)

        # Extending budget resumes 'in_progress'; only explicit completed=True marks 'completed'!
        s2_resumed = extend_budget(s2_upd, additional_steps=2)
        self.assertEqual((s2_resumed.status, s2_resumed.budget_steps), ('in_progress', 4))
        s3 = advance_quantum(s2_resumed, 2, QuantumResult('reached own stance', completed=True))
        self.assertEqual((s3.logical_step, s3.status), (3, 'completed'))
        with self.assertRaisesRegex(HandoffError, 'completed'):
            extend_budget(s3, 1)

    def test_cross_tick_updates_without_auto_cancel_and_serialization_invariance(self):
        obs0 = _obs(0)
        s0 = start_session('B', 'sess-bridge', 'lend_wood:A', obs0, budget_steps=4)
        s1 = advance_quantum(s0, 0, QuantumResult('step-1'))

        leak = Delivery('m-leak-1', 'D', 'B', 'roof_leak', sent=0, arrived=1, phase='before')
        after_note = Delivery('m-after-0', 'A', 'B', 'bridge_done', sent=0, arrived=0, phase='after')
        rec0 = PersonalReceipt(
            0, 'B', None, 'fatigue_blocked', 'still', (0, 1, 0, 0), (), (0, 0),
            Body('B', (1, 0), 1, 2, 1, 6, ('wood',)), arrivals=(after_note,),
        )
        obs1 = _obs(1, readings=(1, 2, 1, 6), arrivals=(leak,), peer_at_zero='A')
        s1_upd = record_mid_thought_updates(
            s1, obs1, prior_body_readings=(1, 1, 1, 6), prior_cells=obs0.cells, receipt=rec0,
        )
        self.assertEqual(s1_upd.status, 'in_progress')
        self.assertEqual(
            [u.kind for u in s1_upd.incoming_updates],
            ['receipt_delivery', 'receipt_delta', 'delivery', 'body_change', 'visible_change'],
        )
        # Idempotent re-recording & D06 JSON serialization roundtrip.
        self.assertEqual(
            record_mid_thought_updates(
                s1_upd, obs1, prior_body_readings=(1, 1, 1, 6), prior_cells=obs0.cells, receipt=rec0,
            ),
            s1_upd,
        )
        restored = decode_session(encode_session(s1_upd))
        self.assertEqual(restored, s1_upd)
        self.assertEqual(
            advance_quantum(restored, 1, QuantumResult('step-2')),
            advance_quantum(s1_upd, 1, QuantumResult('step-2')),
        )

        # Mid-thought HostFault returned unmodified.
        fault = HostFault('B', 1, 'substrate_error', 'inference OOM')
        self.assertEqual(advance_quantum(s1_upd, 1, fault), fault)
        with self.assertRaises(HandoffError):
            advance_quantum(s1_upd, 1, HostFault('A', 1, 'timeout'))

    def test_monotonic_ticks_invariants_and_strict_decode_session(self):
        s0 = start_session('B', 'sess-2', 'matter:y', _obs(2), budget_steps=3)
        s1 = advance_quantum(s0, 5, QuantumResult('advanced at tick 5'))

        with self.assertRaisesRegex(HandoffError, 'backward'):
            advance_quantum(s1, 3, QuantumResult('time travel'))
        with self.assertRaisesRegex(HandoffError, 'backward'):
            record_mid_thought_updates(s1, _obs(4))

        with self.assertRaises(HandoffError):
            ThoughtSession('B', 's', 'm', 0, 0, '0' * 64, 1, 2, 'paused_budget_exhausted')
        with self.assertRaises(HandoffError):
            ThoughtSession('B', 's', 'm', 0, 0, '0' * 64, 2, 2, 'in_progress')
        with self.assertRaises(HandoffError):
            ThoughtSession('B', 's', 'm', 0, 0, '0' * 64, 0, 2, 'completed')

        raw_obj = json.loads(encode_session(s1))
        raw_obj['notes'] = 'abc'
        with self.assertRaisesRegex(HandoffError, 'JSON arrays'):
            decode_session(json.dumps(raw_obj))
        with self.assertRaisesRegex(HandoffError, 'duplicate JSON key'):
            decode_session('{"owner":"B","owner":"C"}')
        with self.assertRaisesRegex(HandoffError, 'non-finite'):
            decode_session('{"owner": NaN}')


if __name__ == '__main__':
    unittest.main()
