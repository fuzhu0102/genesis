"""匿名的单次调用；未决树、视野和回忆全部手写，不传递调用结果。"""
import json
from dataclasses import asdict, replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frame import Body, Choice, Mind, Trace, View


HERE, EAST, FAR = (0, 0), (1, 0), (2, 0)
BODY = Body('Q', HERE, 6, 0)
LINE = ((HERE, '.'), (EAST, '.'), (FAR, '*'))
GO = Choice('move', EAST, reason='moved')
PICK = Choice('pick', FAR, reason='picked')
EAT = Choice('eat', reason='ate')


class Planning(unittest.TestCase):
    def test_investigation_can_only_propose_the_exact_locally_possible_experiment(self):
        import inspect
        from planning import deliberate
        self.assertIn('probe', inspect.signature(deliberate).parameters)
        from agenda import Puzzle
        clue = Puzzle('Q', 0, 1, Choice('drink', EAST), '~', (('near', False), ('hunger', True)))
        v = View(4, HERE, ((HERE, '.'), (EAST, '~'), (FAR, '~')), ())
        for case, view, mind, route in ((clue, v, Mind(), (Choice('drink', EAST, reason='drank'),)),
                                        (clue, v, Mind(veto=('drink',)), ()),
                                        (clue, replace(v, tiles=((HERE, '.'), (EAST, '='))), Mind(), ()),
                                        (replace(clue, action=Choice('drink', FAR)), v, Mind(), ()),
                                        (replace(clue, action=Choice('move', EAST)), v, Mind(), ())):
            result = deliberate(BODY, mind, view, 'probe', None, (), probe=case)
            self.assertEqual(result.plan, route)
            self.assertFalse(result.decision or result.work)
        for wrong in (None, replace(clue, owner='A'), replace(clue, latest=4)):
            with self.assertRaises(ValueError):
                deliberate(BODY, Mind(), v, 'probe', None, (), probe=wrong)
        with self.assertRaises(ValueError):
            deliberate(BODY, Mind(), v, 'water', None, (), probe=clue)

    def test_ground_fruit_is_in_reach_without_entering_an_occupied_square(self):
        from planning import deliberate
        b = Body('A', EAST, 6, 1)
        v = View(2, EAST, LINE + (((3, 0), '.'),), ('B',), (FAR,))
        thought = deliberate(b, Mind(), v, 'food', None, ())
        self.assertEqual(thought.plan, (PICK, EAT))
        no_exit = View(2, EAST, ((EAST, '.'), (FAR, '*')), ('B',), (FAR,))
        self.assertFalse(deliberate(b, Mind(), no_exit, 'explore', None, ()).plan)
        gone = replace(v, tiles=((HERE, '.'), (EAST, '.'), (FAR, '+')))
        self.assertFalse(deliberate(b, Mind(), gone, 'food', None, ()).plan)

    def test_slice_yields_a_search_boundary_not_an_order(self):
        self.assertTrue(Path(__file__).with_name('planning.py').is_file(), '缺少规划部件')
        from planning import deliberate
        t = deliberate(BODY, Mind(), View(2, HERE, LINE, ()), 'food', None, ())
        self.assertEqual((t.owner, t.tick, t.plan), ('Q', 2, ()))
        self.assertEqual((t.work.owner, t.work.tick, t.work.goal), ('Q', 2, 'food'))
        self.assertEqual(t.work.expanded, ((), (GO,)))
        self.assertIn((GO, PICK), t.work.frontier)
        json.dumps(asdict(t), allow_nan=False)

    def test_a_neighbors_harvest_does_not_spend_my_water_search_slice(self):
        from planning import Work, deliberate
        west, at, south, east, pond = (0, 0), (1, 0), (1, 1), (2, 0), (3, 0)
        tiles = ((west, '*'), ((0, 1), '#'), (at, '.'), (south, 'T'),
                 (east, 'T'), ((2, 1), '#'), (pond, '~'))
        b = Body('A', at, 0, 0, thirst=6)
        cut = Choice('cut', south, reason='cut')
        fell = Choice('cut', east, reason='cut')
        move = Choice('move', east, reason='moved')
        drink = Choice('drink', pond, reason='drank')
        # Specify both boundaries independently. No result becomes the next input.
        prior = Work('A', 0, 'water', at, ((fell,), (cut, Choice('move', south, reason='moved'))),
                     ((), (cut,)), tiles, (west,))
        first = deliberate(b, Mind(), View(0, at, tiles, ('B',), (west,)), 'water', None, ())
        self.assertEqual((first.plan, first.work), ((), prior))
        past = Mind(past=(Trace(0, at, 'wait', 'still', expected='still'),))
        for ground in ('*', '+'):
            with self.subTest(ground=ground):
                v = View(1, at, ((west, ground),) + tiles[1:], ('B',), (west,))
                result = deliberate(b, past, v, 'water', prior, ())
                self.assertEqual((result.plan, result.work), ((fell, move, drink), None))
        open_tiles = tuple((p, '.' if p == east else tile) for p, tile in tiles)
        opened = View(1, at, open_tiles, ('B',), (west,))
        self.assertEqual(deliberate(b, past, opened, 'water', prior, ()).plan, (move, drink))
        for v, m in ((replace(opened, occupied=(east,)), past),
                     (replace(opened, tiles=tiles), replace(past, veto=('cut',))),
                     (replace(opened, tiles=tiles[:-1]), past)):
            with self.subTest(view=v, veto=m.veto):
                self.assertFalse(deliberate(b, m, v, 'water', prior, ()).plan)

    def test_resume_preserves_depth_across_time_and_irrelevant_changes(self):
        from planning import Work, deliberate
        prior = Work('Q', 1, 'food', HERE, ((GO, PICK), (GO, Choice('move', FAR, reason='moved'))),
                     ((), (GO,)), LINE)
        # 只改变时刻、身体读数和旁观者；新开一片到不了 eat。
        t = deliberate(replace(BODY, hunger=7), Mind(), View(4, HERE, LINE, ('Z',)),
                       'food', prior, ())
        self.assertIsNone(t.work)
        self.assertEqual(t.plan, (GO, PICK, EAT))

    def test_a_held_complete_solution_must_be_rechecked_and_is_still_not_a_decision(self):
        from planning import Work, deliberate
        # Supplied as a fact, not taken from the output of another component.
        held = Work('Q', 1, 'food', HERE, ((GO, PICK, EAT),), (), LINE)
        v = View(2, HERE, LINE, ())
        for view, mind, expected in ((v, Mind(), (GO, PICK, EAT)),
                                     (replace(v, occupied=(EAST,)), Mind(), ()),
                                     (replace(v, tiles=LINE[:-1]), Mind(), ()),
                                     (v, Mind(veto=('eat',)), ())):
            result = deliberate(BODY, mind, view, 'food', held, ())
            self.assertEqual(result.plan, expected)
            self.assertIsNone(result.decision)

    def test_cannot_resume_for_someone_else_or_use_a_future(self):
        from planning import Work, deliberate
        v = View(3, HERE, LINE, ())
        for owner, tick in [('R', 2), ('Q', 4), ('Q', 3)]:
            with self.subTest(owner=owner, tick=tick), self.assertRaises(ValueError):
                deliberate(BODY, Mind(), v, 'food', Work(owner, tick, 'food', HERE, ((),), ()), ())
        for b, view, goal in [(replace(BODY, health=0), v, 'food'), (BODY, v, 'pay'),
                              (BODY, replace(v, at=EAST), 'food')]:
            with self.assertRaises(ValueError):
                deliberate(b, Mind(), view, goal, None, ())

    def test_never_trust_a_saved_instruction(self):
        from planning import Work, deliberate
        for path in [(Choice('give', peer='R'),), (EAT,), (PICK, EAT),
                     (Choice('move', FAR), PICK, EAT), (GO, PICK, Choice('eat', peer='R'))]:
            prior = Work('Q', 0, 'food', HERE, (path,), ((),), LINE)
            t = deliberate(BODY, Mind(), View(1, HERE, LINE, ()), 'food', prior, ())
            self.assertFalse(t.plan)

    def test_recheck_stale_resource_occupancy_and_late_veto(self):
        from planning import Work, deliberate
        prior = Work('Q', 1, 'food', HERE, ((GO, PICK),), ((), (GO,)), LINE)
        v = View(2, HERE, LINE, ())
        for view, mind in [(replace(v, occupied=(EAST,)), Mind()),
                           (replace(v, tiles=LINE[:-1]), Mind()), (v, Mind(veto=('eat',)))]:
            t = deliberate(BODY, mind, view, 'food', prior, ())
            self.assertFalse(t.plan)
            self.assertIsNone(t.work)
            self.assertEqual(t.veto, mind.veto)
        # 身上已经有果子，不要为了接续旧事再跑一趟。
        t = deliberate(replace(BODY, bag=('fruit',)), Mind(), v, 'food', prior, ())
        self.assertEqual(t.plan, (EAT,))

    def test_new_goal_is_not_an_old_commitment(self):
        from planning import Work, deliberate
        prior = Work('Q', 0, 'food', HERE, ((GO, PICK),), ((), (GO,)), LINE)
        v = View(1, HERE, LINE[:-1] + ((FAR, '~'),), ())
        t = deliberate(replace(BODY, thirst=7, bag=('fruit',)), Mind(), v, 'water', prior, ())
        self.assertEqual(t.plan, (GO, Choice('drink', FAR, reason='drank')))

    def test_danger_does_not_replace_the_question(self):
        from planning import deliberate
        tiles = ((HERE, '!'), ((0, 1), '!'), (EAST, '='))
        for goal, expected in [('shelter', (GO,)), ('rest', (Choice('rest', reason='rested'),))]:
            t = deliberate(BODY, Mind(), View(6, HERE, tiles, ()), goal, None, ())
            self.assertEqual(t.plan, expected)
        t = deliberate(BODY, Mind(), View(6, HERE, tiles, (), (EAST,)), 'shelter', None, ())
        self.assertFalse(t.plan)

    def test_exploration_can_look_beyond_a_familiar_step(self):
        from planning import deliberate
        m = Mind(past=(Trace(0, EAST, 'move', 'moved'), Trace(1, HERE, 'move', 'moved')))
        t = deliberate(BODY, m, View(2, HERE, LINE, ()), 'explore', None, ())
        self.assertEqual(t.plan, (GO, Choice('move', FAR, reason='moved')))

    def test_bridge_requires_material_and_is_not_the_only_route(self):
        from planning import Work, deliberate
        tree = (0, 1)
        tiles = ((HERE, '.'), (tree, 'T'), (EAST, '~'), (FAR, '*'))
        cut = Choice('cut', tree, reason='cut')
        build = Choice('build', EAST, reason='built')
        # 手写四次展开后待比较的路径；能从另一侧取木，再检验桥和果子。
        front = ((cut, build, GO, PICK), (cut, build, GO, Choice('move', FAR, reason='moved')),
                 (cut, Choice('move', tree, reason='moved')))
        old = Work('Q', 1, 'food', HERE, front, ((), (cut,), (cut, build), (cut, build, GO)), tiles)
        t = deliberate(BODY, Mind(), View(2, HERE, tiles, ()), 'food', old, ())
        self.assertEqual(t.plan, (cut, build, GO, PICK, EAT))
        # 桥已铺好，不会照搬旧的砍树、铺桥前缀。
        easier = ((HERE, '.'), (tree, 'T'), (EAST, '='), (FAR, '*'))
        t = deliberate(BODY, Mind(), View(2, HERE, easier, ()), 'food', old, ())
        self.assertIn((GO, PICK), t.work.frontier)
        # 无木无树不能过水。
        t = deliberate(BODY, Mind(), View(2, HERE, tiles[2:], ()), 'food', None, ())
        self.assertFalse(t.work or t.plan)

    def test_new_opening_does_not_erase_unaffected_work(self):
        from planning import Work, deliberate
        p = (0, 1)
        step = Choice('move', p, reason='moved')
        tree = ((HERE, '.'), (p, '.'), (EAST, '.'), (FAR, '*'))
        prior = Work('Q', 1, 'food', HERE, ((GO, PICK), (step,)), ((), (GO,)), tree)
        # 新果子就在身旁，不能把旧计划当作唯一可选项。
        v = View(2, HERE, ((p, '*'),) + LINE, ())
        t = deliberate(BODY, Mind(), v, 'food', prior, ())
        self.assertEqual(t.plan, (Choice('pick', p, reason='picked'), EAT))

    def test_counterexample_changes_target_not_the_fact_of_visibility(self):
        from planning import deliberate
        p = (0, 1)
        v = View(3, HERE, ((EAST, '*'), (p, '*')), ())
        for lessons, target in [((), p), (('pick:blocked@0,1',), EAST),
                                (('pick:blocked@9,9', 'move:blocked@0,1'), p),
                                (('pick:blocked@0,1', 'pick:picked@0,1'), p)]:
            t = deliberate(BODY, Mind(), v, 'food', None, lessons)
            self.assertEqual(t.plan, (Choice('pick', target, reason='picked'), EAT))

    def test_counterexample_can_reorder_unfinished_paths(self):
        from planning import Work, deliberate
        p = (0, 1)
        q = (0, 2)
        north = Choice('move', p, reason='moved')
        tiles = ((HERE, '.'), (p, '.'), (q, '*'), (EAST, '.'), (FAR, '*'))
        old = Work('Q', 2, 'food', HERE, ((GO, PICK), (north,)), ((), (GO,)), tiles)
        t = deliberate(BODY, Mind(), View(3, HERE, tiles, ()), 'food', old, ('pick:blocked@2,0',))
        self.assertEqual(t.plan, (north, Choice('pick', q, reason='picked'), EAT))

    def test_forecast_is_not_the_same_as_success(self):
        from planning import deliberate
        self.assertIn('expected', Trace.__dataclass_fields__)
        past = (Trace(2, HERE, 'drink', 'blocked', expected='drank'),
                Trace(3, HERE, 'drink', 'blocked', expected='blocked'))
        v = View(4, HERE, ((HERE, '.'), (EAST, '~')), ())
        thought = deliberate(BODY, Mind(past=past), v, 'water', None, ())
        self.assertIn('预料之内', thought.reason)
        self.assertNotIn('预计 drank', thought.reason)
        self.assertIn('drink', thought.veto)
        good = replace(past[-1], outcome='drank')
        other = deliberate(BODY, Mind(past=(good,)), v, 'water', None, ())
        self.assertIn('预计 blocked，实得 drank', other.reason)
        self.assertNotIn('drink', other.veto)

    def test_compare_own_prediction_to_trace_not_a_guessed_target(self):
        from planning import deliberate
        m = Mind(past=(Trace(2, HERE, 'pick', 'blocked'), Trace(3, HERE, 'pick', 'blocked')))
        t = deliberate(BODY, m, View(4, HERE, ((EAST, '*'),), ()), 'food', None, ())
        self.assertIn('picked', t.reason)
        self.assertIn('blocked', t.reason)
        self.assertIn('pick', t.veto)
        self.assertFalse(t.plan)
        # 迟到的失败不将所有地点一律封死。
        t = deliberate(BODY, m, View(6, HERE, ((EAST, '*'),), ()), 'food', None, ())
        self.assertEqual(t.plan, (Choice('pick', EAST, reason='picked'), EAT))

    def test_failed_handover_can_be_opposed_without_banning_another_peer(self):
        from planning import deliberate, Thought
        self.assertIn('rejected', Thought.__dataclass_fields__)
        b = replace(BODY, bag=('fruit',))
        v = View(4, HERE, ((HERE, '.'),), ('B', 'C'))
        miss = Trace(2, HERE, 'give', 'blocked', 'C')
        for peer in ('C', 'B'):
            m = Mind(past=(miss, Trace(3, HERE, 'offer', 'offered', peer)))
            candidate = Choice('give', peer=peer)
            t = deliberate(b, m, v, 'social', None, ('give:blocked@0,0',), candidate)
            if peer == 'C':
                self.assertFalse(t.plan)
                self.assertEqual(t.rejected, (candidate,))
            else:
                self.assertEqual(t.plan[0].peer, 'B')
                self.assertFalse(t.rejected)
        self.assertFalse(deliberate(b, Mind(), v, 'social', None, (), Choice('give', peer='C')).plan)
        self.assertEqual(deliberate(b, Mind(), v, 'social', None, (), Choice('offer', peer='C')).plan[0].peer, 'C')

    def test_offer_is_not_transfer_and_can_be_reconsidered(self):
        from planning import deliberate
        b = replace(BODY, bag=('fruit',), hunger=1)
        v = View(4, HERE, (), ('Z',))
        offer = Trace(3, HERE, 'offer', 'offered', 'Z')
        for past, verb in [((), 'offer'), ((replace(offer, tick=1),), 'offer'), ((offer,), 'give')]:
            t = deliberate(b, Mind(past=past), v, 'social', None, ())
            self.assertEqual(tuple((c.verb, c.peer) for c in t.plan), ((verb, 'Z'),))
        hungry = replace(b, hunger=10)
        willing = deliberate(hungry, Mind(past=(offer,)), v, 'social', None, ())
        self.assertEqual(getattr(willing, 'topic', None), 'social')
        self.assertEqual(willing.plan, (Choice('give', peer='Z', reason='gave'),))
        t = deliberate(hungry, Mind(past=(offer,), veto=('give',)), v, 'social', None, ())
        self.assertFalse(t.plan)
        self.assertIn('give', t.veto)
        t = deliberate(b, Mind(past=(offer,)), v, 'food', None, ())
        self.assertEqual(t.plan, (EAT,))
        self.assertNotIn('give', t.veto)
        self.assertIn('未续授权', t.reason)
        self.assertNotIn('撤回', t.reason)
        lost = deliberate(b, Mind(past=(offer,)), replace(v, near=()), 'social', None, ())
        self.assertFalse(lost.plan or lost.rejected or lost.veto)
        self.assertIn('不在视野', lost.reason)
        self.assertNotIn('撤回', lost.reason)
        other = deliberate(b, Mind(past=(offer,)), replace(v, near=('Z', 'D')), 'social', None, (),
                           Choice('offer', peer='D'))
        self.assertIn('未续授权', other.reason)
        self.assertFalse(other.veto or other.rejected)

    def test_acceptance_only_visible_inbox_now_never_as_a_future_step(self):
        from planning import deliberate
        for near, inbox, expected in [(('Z',), ('Z',), (Choice('take', peer='Z', reason='received'),)),
                                      ((), ('Z',), ()), (('Q',), ('Q',), ()), (('Z',), (), ())]:
            t = deliberate(BODY, Mind(inbox=inbox), View(5, HERE, LINE, near), 'social', None, ())
            self.assertEqual(t.plan, expected)
            self.assertIsNone(t.work)
        m = Mind(inbox=('Z',), past=(Trace(4, HERE, 'take', 'blocked', 'Z'),))
        t = deliberate(BODY, m, View(5, HERE, (), ('Z',)), 'social', None, ())
        self.assertIn(Choice('take', peer='Z'), t.rejected)
        self.assertFalse(t.plan)
        self.assertIn('received', t.reason)
        self.assertIn('blocked', t.reason)

    def test_confirmed_move_can_salvage_suffix_not_issue_the_move_twice(self):
        from planning import Work, deliberate
        turn = Choice('move', (1, 1), reason='moved')
        pick = Choice('pick', (0, 1), reason='picked')
        tiles = ((HERE, '.'), ((0, 1), '*'), (EAST, '.'), ((1, 1), '.'))
        prior = Work('Q', 2, 'food', HERE, ((GO, turn, pick), (pick,)),
                     ((), (GO,), (GO, turn)), tiles)
        b = replace(BODY, at=EAST)
        v = View(3, EAST, tiles, ())
        m = Mind(past=(Trace(2, EAST, 'move', 'moved'),))
        t = deliberate(b, m, v, 'food', prior, ())
        self.assertEqual(t.plan, (turn, pick, EAT))
        # 只有新位置，没有相应的动作记录，不把旧前缀视为已完成。
        t = deliberate(b, Mind(), v, 'food', prior, ())
        self.assertIsNotNone(t.work)
        self.assertFalse(t.plan)

    def test_contradictory_evidence_is_not_a_route_or_an_invitation(self):
        from planning import deliberate
        for m, tiles in [(Mind(), ((EAST, '#'), (EAST, '*'))),
                         (Mind(past=(Trace(5, HERE, 'offer', 'offered', 'Z'),)), LINE)]:
            with self.assertRaises(ValueError):
                deliberate(BODY, m, View(4, HERE, tiles, ('Z',)), 'food', None, ())

    def test_material_is_sought_only_as_a_hypothesis(self):
        from planning import deliberate
        tiles = (((0, 1), 'T'), (EAST, '~'), (FAR, '*'))
        t = deliberate(BODY, Mind(), View(5, HERE, tiles, ()), 'food', None, ())
        self.assertFalse(t.plan)
        cut = Choice('cut', (0, 1), reason='cut')
        self.assertIn((cut, Choice('build', EAST, reason='built')), t.work.frontier)
        self.assertEqual(t.work.bag, ())
        self.assertEqual(t.work.tiles, tiles)

    def test_saved_coordinates_must_be_real_grid_points(self):
        from planning import Work, deliberate
        # Python 中 True == 1，但这不是合法的横坐标。
        bad = Choice('move', (True, 0), reason='moved')
        prior = Work('Q', 2, 'food', HERE, ((bad, PICK),), ((), (GO,)), LINE)
        t = deliberate(BODY, Mind(), View(3, HERE, LINE, ()), 'food', prior, ())
        self.assertFalse(t.plan)
        for point in [(-1, 0), (True, 0)]:
            with self.assertRaises(ValueError):
                deliberate(BODY, Mind(), View(3, HERE, ((point, '*'),), ()), 'food', None, ())
