"""Independent unit tests for protocol.py (EntityProtocol boundary contracts)."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from protocol import (
    Act,
    Body,
    DecisionCap,
    Delivery,
    GENESIS_HASH,
    HostFault,
    Observation,
    OptionEnvelope,
    Permit,
    Program,
    ProtocolError,
    Receipt,
    TurnCommit,
    _mint_cap,
    _mint_envelope,
    legal_actions,
    next_state_hash,
    view_digest,
)


def _sample_obs(tick=0, bag=('fruit',), neighbor='P', arrivals=()):
    b = Body('A', (1, 0), 2, 1, 2, 6, bag)
    cells = (((0, 0), '.', ''), ((1, 0), '.', 'A'), ((2, 0), '*', neighbor))
    if tick % 12 < 8:
        cells += (((3, 0), '~', ''),)
    return Observation(tick, b, cells, arrivals, (3 if tick % 12 < 8 else 2, 0))


class ProtocolTests(unittest.TestCase):
    def test_delivery_msg_id_deduplication_and_timing(self):
        d1 = Delivery('m1', 'P', 'A', 'offer:fruit', 0, 1, 'before')
        d2 = Delivery('m2', 'P', 'A', 'offer:fruit', 0, 1, 'before')
        obs = _sample_obs(tick=1, arrivals=(d1, d2))
        self.assertEqual(obs.heard, (('P', 'offer:fruit'), ('P', 'offer:fruit')))

        # Duplicate msg_id in same observation is rejected (W4/W5/R4 idempotency).
        with self.assertRaisesRegex(ProtocolError, 'duplicate'):
            _sample_obs(tick=1, arrivals=(d1, d1))

        # Invalid timing, speaker==recipient, or misdirected recipient rejected.
        for bad in (
            dict(msg_id=''),
            dict(speaker='A'),
            dict(sent=2, arrived=1),
            dict(sent=1, arrived=1, phase='before'),
            dict(phase='during'),
        ):
            with self.subTest(bad=bad), self.assertRaises(ProtocolError):
                replace(d1, **bad)
        with self.assertRaises(ProtocolError):
            _sample_obs(tick=1, arrivals=(replace(d1, recipient='B'),))
        with self.assertRaises(ProtocolError):
            _sample_obs(tick=1, arrivals=(replace(d1, arrived=2),))

    def test_legal_actions_complete_and_preserves_abstention(self):
        obs = _sample_obs(tick=0, bag=('fruit',), neighbor='P')
        opts = legal_actions(obs)
        self.assertIn(None, opts)
        self.assertIn(Act('wait'), opts)
        self.assertIn(Act('rest'), opts)
        self.assertIn(Act('eat'), opts)
        self.assertIn(Act('pick', (2, 0)), opts)
        self.assertIn(Act('move', (0, 0)), opts)
        self.assertIn(Act('offer', peer='P'), opts)
        self.assertIn(Act('give', peer='P'), opts)
        self.assertIn(Act('take', peer='P'), opts)
        # Occupied tile (2,0) cannot be moved into, but ground fruit can still be picked.
        self.assertNotIn(Act('move', (2, 0)), opts)

        # Inactive body has empty legal action set.
        dead = replace(obs, body=replace(obs.body, health=0))
        self.assertEqual(legal_actions(dead), frozenset())

    def test_linear_decision_cap_anti_forgery_and_fault_isolation(self):
        obs = _sample_obs(tick=0)
        env = _mint_envelope(obs)
        cap = _mint_cap(env, GENESIS_HASH)

        # External code cannot forge sealed objects.
        with self.assertRaises(ProtocolError):
            OptionEnvelope('A', 0, view_digest(obs), frozenset({None}))
        with self.assertRaises(ProtocolError):
            Permit('A', 0, Act('rest'), 'adopt')
        with self.assertRaises(ProtocolError):
            DecisionCap(env, GENESIS_HASH)
        with self.assertRaises(ProtocolError):
            TurnCommit('A', 0, 'abstain', env, None, GENESIS_HASH,
                       next_state_hash(GENESIS_HASH, env.view_hash, b''), b'')

        # HostFault cannot be coerced into TurnCommit.
        fault = HostFault('A', 0, 'timeout', 'exceeded wall clock')
        with self.assertRaises(ProtocolError):
            cap.commit('adopt', fault)
        with self.assertRaises(ProtocolError):
            cap.commit('refuse', refused=fault)

        # Social exchange cannot use 'retain'.
        with self.assertRaisesRegex(ProtocolError, 'fresh adopt'):
            cap.commit('retain', Act('give', peer='P'))

        # Valid commit consumes cap linearly; second commit fails.
        blob = b'{"concerns":["check roof"]}'
        commit = cap.commit('defer', private_blob=blob)
        self.assertTrue(cap.spent)
        self.assertIsNone(commit.permit)
        self.assertEqual(commit.private_blob, blob)
        self.assertEqual(commit.state_hash, next_state_hash(GENESIS_HASH, env.view_hash, blob))
        with self.assertRaisesRegex(ProtocolError, 'spent'):
            cap.commit('abstain')

    def test_program_rejects_social_verbs_and_receipt_distinguishes_none_from_wait(self):
        self.assertEqual(Program('A', (Act('move', (0, 0)),)).owner, 'A')
        with self.assertRaises(ProtocolError):
            Program('A', (Act('give', peer='P'),))

        b = Body('A', (0, 0), 1, 1, 0, 6, ())
        r_none = Receipt(0, 'A', None, 'still', b)
        r_wait = Receipt(0, 'A', Act('wait'), 'still', b)
        self.assertNotEqual(r_none, r_wait)

        # Exact-type enforcement rejects booleans masquerading as ints.
        with self.assertRaises(ProtocolError):
            Body('A', (0, 0), 0, 0, 0, False, ())


if __name__ == '__main__':
    unittest.main()
