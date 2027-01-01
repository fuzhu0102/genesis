"""Hand-authored one-part probes. No decision is ever submitted for execution."""
import sys
import unittest
from dataclasses import replace
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frame import Body, Mind, Scene, Person, Choice, View, Trace, choose, sense


class Effects(unittest.TestCase):
    def setUp(self):
        self.assertTrue(Path(__file__).with_name('effects.py').is_file(), 'missing resolution')
        self.left = Body('L', (0, 0), 1, 1)
        self.right = Body('R', (2, 0), 2, 1)

    def test_ground_fruit_is_shared_but_the_occupants_bag_is_not(self):
        from effects import settle
        occupant = replace(self.right, bag=('wood',))
        people = (Person(replace(self.left, at=(1, 0)), Mind()), Person(occupant, Mind()))
        scene = Scene(2, ('..*.',), people)
        orders = {'L': Choice('pick', (2, 0)), 'R': Choice('wait')}
        result = settle(scene, orders)
        self.assertEqual(result.rows, ('..+.',))
        self.assertEqual(result.effects['L'].body.bag, ('fruit',))
        self.assertEqual(result.effects['R'].body.bag, ('wood',))
        self.assertEqual(result.effects['R'].body.at, (2, 0))
        contest = settle(scene, {k: Choice('pick', (2, 0)) for k in 'LR'})
        self.assertCountEqual([r.outcome for r in contest.effects.values()], ['picked', 'blocked'])

    def test_conflict(self):
        from effects import settle
        people = (Person(self.left, Mind()), Person(self.right, Mind()))
        orders = {k: Choice('pick', (1, 0)) for k in 'LR'}
        for tick, expected in [(0, 'L'), (1, 'R')]:
            s = Scene(tick, ('.*.',), people[::-1])
            result = settle(s, orders)
            self.assertEqual(result, settle(s, dict(reversed(tuple(orders.items())))))
            self.assertEqual(result.rows, ('.+.',))
            self.assertEqual(result.effects[expected].body.bag, ('fruit',))
            self.assertCountEqual([r.outcome for r in result.effects.values()], ['picked', 'blocked'])
            self.assertEqual(s.rows, ('.*.',))

    def test_distant_season_and_cost(self):
        from effects import settle
        s = Scene(3, ('.!...+',), (Person(self.left, Mind()),))
        result = settle(s, {'L': Choice('move', (1, 0))})
        self.assertEqual(result.rows, ('.!...*',))
        body = result.effects['L'].body
        self.assertEqual(body.at, (1, 0))
        self.assertLess(body.health, self.left.health)
        self.assertGreater(body.tired, self.left.tired)
        self.assertGreater(body.hunger, self.left.hunger)

    def test_illegal_orders(self):
        from effects import settle
        s = Scene(0, ('..*',), (Person(self.left, Mind()),))
        for order in ({}, {'X': Choice('wait')}, {'L': Choice('revive')}):
            with self.assertRaises(ValueError):
                settle(s, order)
        self.assertEqual(settle(s, {'L': Choice('pick', (2, 0))}).effects['L'].outcome, 'blocked')

    def test_tiles_and_needs(self):
        from effects import settle
        for tile, action, bag, end, carry in [
            ('~', 'build', ('wood',), '=', ()), ('T', 'cut', (), '.', ('wood',)),
            ('~', 'drink', (), '~', ()), ('.', 'build', ('wood',), '.', ('wood',))]:
            b = replace(self.left, bag=bag, thirst=8)
            s = Scene(0, ('.'+tile,), (Person(b, Mind()),))
            result = settle(s, {'L': Choice(action, (1, 0))})
            self.assertEqual(result.rows[0][1], end)
            self.assertEqual(result.effects['L'].body.bag, carry)
            if action == 'drink':
                self.assertLess(result.effects['L'].body.thirst, b.thirst)

    def test_social_consent(self):
        from effects import settle
        donor = replace(self.left, bag=('fruit',))
        s = Scene(2, ('...',), (Person(donor, Mind()), Person(self.right, Mind())))
        for a, b in [('offer', 'take'), ('give', 'wait'), ('wait', 'take'), ('give', 'take')]:
            result = settle(s, {'L': Choice(a, peer='R'), 'R': Choice(b, peer='L')})
            moved = (a, b) == ('give', 'take')
            self.assertEqual(result.effects['L'].body.bag, () if moved else ('fruit',))
            self.assertEqual(result.effects['R'].body.bag, ('fruit',) if moved else ())
            self.assertEqual(result.effects['R'].heard, ('L',) if a == 'offer' else ())

    def test_death_is_internal(self):
        from effects import settle
        b = replace(self.left, health=1, thirst=12)
        s = Scene(0, ('.',), (Person(b, Mind()),))
        self.assertEqual(settle(s, {'L': Choice('wait')}).effects['L'].body.health, 0)
        dead = Scene(9, ('.',), (Person(replace(b, health=0), Mind()),))
        with self.assertRaises(ValueError):
            settle(dead, {'L': Choice('rest')})


class Private(unittest.TestCase):
    def test_wait_is_abstention(self):
        with self.assertRaises(ValueError):
            Mind(veto=('wait',))

    def test_old_offer(self):
        b = Body('L', (0, 0), 0, 0, ('fruit',))
        m = Mind(past=(Trace(0, b.at, 'offer', 'offered', 'R'),), interest=6)
        self.assertNotEqual(choose(b, m, View(3, b.at, (), ('R',))).verb, 'give')

    def test_wrong_transaction(self):
        from effects import Effect
        from growth import revise
        b = Body('L', (0, 0), 0, 0)
        self.assertIn('order', Effect.__annotations__)
        receipt = Effect(replace(b, bag=('fruit',)), 'received', 2, Choice('take', peer='R'))
        for tick, peer in [(3, 'R'), (2, 'S')]:
            with self.assertRaises(ValueError):
                revise(tick, Person(b, Mind()), Choice('take', peer=peer), receipt)

    def test_materials_and_avoiding_danger(self):
        b = Body('L', (0, 0), 0, 0)
        m = Mind(curiosity=5)
        for kind, bag, verb in [('T', (), 'cut'), ('~', ('wood',), 'build'), ('!', (), 'wait')]:
            v = View(1, b.at, (((1, 0), kind),), ())
            self.assertEqual(choose(replace(b, bag=bag), m, v).verb, verb)

    def test_full_bag_is_not_a_reason_to_seek_more_fruit(self):
        b = Body('L', (0, 0), 8, 0, ('fruit',))
        v = View(1, b.at, (((1, 0), '.'), ((2, 0), '*')), ())
        self.assertEqual(choose(b, Mind(veto=('eat',)), v).verb, 'wait')

    def test_positive_update(self):
        from effects import Effect
        from growth import revise
        b = Body('L', (0, 0), 7, 0)
        m = revise(1, Person(b, Mind()), Choice('take', peer='R'),
                   Effect(replace(b, bag=('fruit',)), 'received', 1, Choice('take', peer='R')))
        self.assertGreater(dict(m.affinity)['R'], 0)

    def test_recall_is_not_an_order(self):
        b = Body('L', (0, 0), 0, 0, ('fruit',))
        v = View(1, b.at, (), ('R',))
        self.assertTrue(hasattr(Mind(), 'affinity'))
        m = Mind(affinity=(('R', 6),))
        self.assertEqual(choose(b, m, v).verb, 'offer')
        promise = Trace(0, b.at, 'offer', 'offered', 'R')
        self.assertEqual(choose(b, replace(m, past=(promise,)), v).verb, 'give')
        self.assertNotEqual(choose(b, replace(m, past=(promise,), veto=('give',)), v).verb, 'give')
        self.assertNotEqual(choose(replace(b, hunger=10), replace(m, past=(promise,)), v).verb, 'give')
        self.assertEqual(choose(Body('L', b.at, 6, 0), Mind(inbox=('R',)), v).verb, 'take')

    def test_growth_without_feedback(self):
        self.assertTrue(Path(__file__).with_name('growth.py').is_file())
        from effects import Effect
        from growth import revise
        hand = Body('Q', (1, 1), 3, 2)
        old = Mind(past=tuple(Trace(i, (1, 1), 'wait', 'still') for i in range(5)))
        loss = Effect(hand, 'blocked', 6, Choice('move', (2, 1)), ('R',))
        changed = revise(6, Person(hand, old), Choice('move', (2, 1)), loss)
        self.assertLess(dict(changed.places)[2, 1], 0)
        self.assertEqual(changed.inbox, ('R',))
        self.assertNotIn(old.past[0], changed.past)
        self.assertEqual(old.places, ())
        with self.assertRaises(ValueError):
            revise(6, Person(hand, old), Choice('wait'), Effect(replace(hand, key='R'), 'still', 6, Choice('wait')))

    def test_darkness(self):
        s = Scene(9, ('..*',), (Person(Body('A', (0, 0), 1, 0), Mind()),))
        self.assertNotIn((2, 0), dict(sense(s, 'A').tiles))


if __name__ == '__main__':
    unittest.main()
