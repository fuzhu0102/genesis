"""One atomic step, including a possibly stale request. No motor or world.

D is presentation of the request, K the last permission check and indivisible
settlement, T a trusted terminal record, R its arrival. Insert effective
withdrawal W in all five places. Earlier W blocks the step. A stop flag alone
must not determine settlement or make a hidden terminal result visible.
"""
from itertools import permutations
import unittest


def outcomes(precedence):
    # Reference order is external to any claimant. Unordered is not first.
    return {p: 'blocked' if p.index('W') < p.index('K') else 'committed'
            for p in permutations('DKTRW')
            if all(p.index(a) < p.index(b) for a, b in ('DK', 'KT', 'TR', *precedence))}


class StoppingCards(unittest.TestCase):
    def test_exhaustive_orders(self):
        cards = outcomes(())
        self.assertEqual({''.join(p) for p, value in cards.items() if value == 'blocked'},
                         {'WDKTR', 'DWKTR'})
        self.assertEqual({''.join(p) for p, value in cards.items() if value == 'committed'},
                         {'DKWTR', 'DKTWR', 'DKTRW'})

    def test_issued_and_withdrawn_without_a_receipt_is_ambiguous(self):
        # At W, only D and W are visible. R is not a promise of delivery.
        cards = outcomes(('DW', 'WR'))
        self.assertEqual(len(cards), 3)
        seen = {tuple(e for e in p[:p.index('W') + 1] if e in 'DWR') for p in cards}
        self.assertEqual(seen, {('D', 'W')})
        self.assertEqual(set(cards.values()), {'blocked', 'committed'})

    def test_same_tick_needs_an_order_or_a_rule(self):
        self.assertEqual(set(outcomes(('WK',)).values()), {'blocked'})
        self.assertEqual(set(outcomes(('KW',)).values()), {'committed'})
        self.assertEqual(outcomes(('KW', 'WK')), {})

    def test_request_and_early_check_are_both_insufficient(self):
        # V: permission checked early, S: request to withdraw. K: settlement.
        # The check passes and the request precedes K on both cards.
        cards = ('DVSWKTR', 'DVSKWTR')
        self.assertTrue(all(p.index('V') < p.index('W') and p.index('S') < p.index('K')
                            for p in cards))
        self.assertEqual([p.index('W') < p.index('K') for p in cards], [True, False])

    def test_withdrawal_cannot_erase_a_part_already_paid(self):
        # Two indivisible parts settle at 1 and 3. Only pending parts are revocable.
        parts = ((1, 2), (3, 5))
        self.assertEqual([sum(cost for k, cost in parts if k < w) for w in (0, 2, 4)], [0, 2, 7])

    def test_late_receipt_does_not_belong_to_a_new_request(self):
        # Owner, permission version, step. Equal verbs or local step numbers
        # cannot uniquely identify the outstanding result.
        pending = {('P', 1, 0): 'committed', ('P', 2, 0): 'unknown',
                   ('Q', 1, 0): 'blocked'}
        self.assertEqual({v for (_, _, n), v in pending.items() if n == 0},
                         {'committed', 'blocked', 'unknown'})
        self.assertEqual({v for (owner, _, _), v in pending.items() if owner == 'P'},
                         {'committed', 'unknown'})
        self.assertEqual(pending['P', 1, 0], 'committed')
        self.assertEqual(pending['P', 2, 0], 'unknown')
