"""Single-call counterexamples: no downstream input comes from any other component."""
from pathlib import Path
import sys
import unittest
from dataclasses import replace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from frame import Body, Choice, Mind, View
from experience import Archive, Episode, Impulse
from planning import Work


class AgendaTests(unittest.TestCase):
    def test_an_aversive_association_cannot_remove_a_personal_option(self):
        from agenda import consider
        b = Body('K', (0, 0), 5, 1)
        v = View(6, b.at, ((b.at, '.'),), ('C',))
        take = Choice('take', peer='C')
        urge = Impulse('K', 6, 'rest', Choice('rest'), ('take',), (), 'rest', '戒备',
                       alternatives=('rest', 'social'), exchanges=(take,))
        rest = Episode(1, 'rest', b.at, '.', 'rested', -2, goal='rest', changes=(0, 0, 1, -1))
        event = Episode(2, 'take', b.at, '.', 'received', 0, peer='C', goal='social')
        q = consider(b, Mind(inbox=('C',)), v, urge, (), '', None, Archive('K', (rest, event)))
        self.assertEqual(q.exchange, take)

    def test_motor_hypothesis_is_induced_and_retracted_by_counterevidence(self):
        from agenda import consider, Resistance
        import experience
        self.assertTrue(hasattr(experience, 'Attempt'))
        eat = Choice('eat')
        b = Body('K', (0, 0), 11, 10, ('fruit',))
        v = View(6, b.at, ((b.at, '.'),), ())
        urge = Impulse('K', 6, 'food', eat, (), (), 'food', '平静')
        hit = experience.Attempt(1, eat, (11, 0, 7, 6), '')
        miss = experience.Attempt(5, eat, (11, 0, 10, 6), 'limit')
        refused = Resistance('K', 5, eat, 'limit')
        for records, expected in (((miss,), ()), ((hit, miss), ('tired',)),
                                  ((hit, replace(miss, tick=3, barrier=''), miss), ())):
            q = consider(b, Mind(), v, urge, (), '', refused, Archive('K', attempts=records))
            self.assertEqual(q.inquiry.axes, expected)
            self.assertEqual(q.inquiry.attempted, eat)
            self.assertEqual(q.objections, (eat,) if expected else ())
        other = replace(hit, readings=(7, 0, 10, 6))
        q = consider(b, Mind(), v, urge, (), '', refused, Archive('K', attempts=(other, miss)))
        self.assertEqual(q.inquiry.axes, ('hunger',))
        self.assertFalse(consider(replace(b, tired=5), Mind(), v, urge, (), '', None,
                                  Archive('K', attempts=(hit, miss))).objections)

    def test_personal_reappraisal_can_raise_a_specific_exchange_against_self_use(self):
        from agenda import consider
        self.assertIn('exchanges', Impulse.__dataclass_fields__)
        b = Body('K', (0, 0), 5, 1, ('fruit',))
        v = View(6, b.at, ((b.at, '.'),), ('B', 'C'))
        offer = Choice('offer', peer='C')
        urge = Impulse('K', 6, 'food', Choice('eat'), (), (), 'food', '平静',
                       alternatives=('food', 'social'), exchanges=(Choice('offer', peer='B'), offer))
        adverse = Episode(1, 'eat', b.at, '.', 'ate', -2, goal='food', changes=(7, 0, -1, -1))
        opened = Episode(2, 'offer', b.at, '.', 'offered', 0, peer='C', goal='social')
        decision = consider(b, Mind(), v, urge, (), '', None, Archive('K', (adverse, opened)))
        self.assertEqual((decision.goal, decision.exchange), ('social', offer))
        unseen = consider(b, Mind(), replace(v, near=('B',)), urge, (), '', None, Archive('K', (adverse, opened)))
        self.assertEqual((unseen.goal, unseen.exchange), ('food', None))

    def test_forgotten_event_can_support_or_undermine_a_hypothesis(self):
        from agenda import consider, Resistance
        from experience import Gist
        self.assertIn('effects', Gist.__dataclass_fields__)
        b = Body('K', (0, 0), 11, 10, ('fruit',))
        v = View(9, b.at, ((b.at, '.'),), ())
        urge = Impulse('K', 9, 'food', Choice('eat'), (), (), 'food', '平静', alternatives=('food', 'rest'))
        refusal = Resistance('K', 8, Choice('eat'), 'fatigue protection')
        for change, aim in (((0, 0, 4, 0), 'rest'), ((0, 0, 0, -1), 'food')):
            group = Gist('rest', '.', '', (1,), effects=(('rest', change),))
            q = consider(b, Mind(), v, urge, (), '', refusal, Archive('K', (), (group,)))
            self.assertEqual(q.goal, aim)
            if aim == 'rest':
                self.assertIn('概括', q.reason)

    def test_no_privileged_damage_schedule_and_resume_old_search(self):
        from agenda import consider
        b = Body('K', (0, 0), 0, 9, thirst=8)
        v = View(5, b.at, ((b.at, '.'), ((1, 0), '~')), ())
        rest = Impulse('K', 5, 'rest', Choice('rest', score=9), (), (), 'rest', '平静')
        decision = consider(b, Mind(), v, rest, (), '', None)
        self.assertEqual(decision.goal, 'rest')
        self.assertNotIn('rest', decision.objections)
        self.assertEqual(consider(b, Mind(veto=('drink',)), v, rest, (), '', None).goal, 'rest')
        old = Work('K', 2, 'water', b.at, ((),))
        other = Work('K', 3, 'explore', b.at, ((),))
        curious = replace(rest, goal='explore', proposal=Choice('move', (0, 1)))
        resume = consider(replace(b, tired=0, thirst=2), Mind(), v, curious, (old, other), '', None)
        self.assertEqual(resume.goal, 'water')
        self.assertIn('未决', resume.reason)
        with self.assertRaises(ValueError):
            consider(b, Mind(), v, rest, (replace(old, owner='L'),), '', None)

    def test_recent_alert_prioritizes_a_check_over_repeating_an_attempt(self):
        from agenda import consider
        b = Body('K', (0, 0), 1, 1)
        v = View(4, b.at, ((b.at, '.'), ((1, 0), '*')), ())
        urge = Impulse('K', 4, 'rest', Choice('rest'), (), (), 'rest', '戒备')
        work = Work('K', 2, 'food', b.at, ((),))
        alert = consider(b, Mind(), v, urge, (work,), '', None)
        calm = consider(b, Mind(), v, replace(urge, emotion='平静'), (work,), '', None)
        self.assertEqual((alert.goal, calm.goal), ('food', 'rest'))

    def test_interruption_keeps_each_distinct_problem_until_reviewed(self):
        import agenda
        self.assertTrue(hasattr(agenda, 'retain'))
        water = Work('A', 2, 'water', (0, 0), ((),))
        food = Work('A', 3, 'food', (0, 0), ((),))
        other = Work('A', 4, 'explore', (0, 0), ((),))
        self.assertEqual(agenda.retain((water, food), 'rest', None), (water, food))
        self.assertEqual(agenda.retain((water, food), 'explore', other), (water, food, other))
        self.assertEqual(agenda.retain((water, food), 'water', None), (food,))
        with self.assertRaises(ValueError):
            agenda.retain((water,), 'food', other)

    def test_body_reports_a_limit_not_the_answer(self):
        self.assertTrue((HERE / 'agenda.py').is_file(), 'no personal agenda')
        from agenda import consider, Resistance
        hungry = Body('K', (0, 0), 12, 10, ('fruit',))
        view = View(4, hungry.at, ((hungry.at, '.'),), ())
        urge = Impulse('K', 4, 'food', Choice('eat'), (), (), 'food', '平静')
        refused = Resistance('K', 3, Choice('eat'), 'fatigue protection')
        review = consider(hungry, Mind(), view, urge, (), '', refused)
        self.assertEqual(review.goal, 'food')
        self.assertFalse(review.objections)
        self.assertIn('fatigue protection', review.reason)
        self.assertNotIn('eat', consider(replace(hungry, tired=6), Mind(), view, urge, (), '', refused).objections)
        with self.assertRaises(ValueError):
            consider(hungry, Mind(), view, urge, (), '', replace(refused, owner='X'))

    def test_same_resistance_retrieves_different_personal_hypotheses(self):
        from agenda import consider, Resistance
        self.assertIn('changes', Episode.__dataclass_fields__)
        b = Body('K', (0, 0), 12, 10, ('fruit',), thirst=8)
        v = View(4, b.at, ((b.at, '.'), ((1, 0), '~')), ())
        urge = Impulse('K', 4, 'food', Choice('eat'), (), (), 'food', '平静',
                       alternatives=('food', 'rest', 'water'))
        refusal = Resistance('K', 3, Choice('eat'), 'fatigue protection')
        rest = Episode(1, 'rest', b.at, '.', 'rested', 4, goal='rest', changes=(0, 0, 4, 0))
        water = Episode(1, 'drink', (1, 0), '~', 'drank', 7, goal='water', changes=(0, 8, -1, 0))
        for event, expected in ((rest, 'rest'), (water, 'water'), (replace(rest, changes=(0, 0, 1, -1)), 'food')):
            result = consider(b, Mind(), v, urge, (), '', refusal, Archive('K', (event,)))
            self.assertEqual(result.goal, expected)
            self.assertIn('fatigue protection', result.reason)
        with self.assertRaises(ValueError):
            consider(b, Mind(), v, urge, (), '', refusal, Archive('other', (water,)))
