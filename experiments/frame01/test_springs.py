"""Independent, handwritten inputs only. Never replay a person or feed stages forward."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agenda import Question
from association import retrieve
from control import Program
from experience import Archive, Episode, incline
from frame import Body, Choice, Mind, View
from planning import Decision, Influence, Thought, Work, deliberate


A, HERE, B = (0, 0), (1, 0), (2, 0)
BODY = Body('Q', HERE, 1, 0, thirst=3)
VIEW = View(12, HERE, ((A, '~'), (HERE, '.'), (B, '~')), ())
LEFT = Choice('drink', A, reason='drank')
RIGHT = Choice('drink', B, reason='drank')
MISSED = Episode(10, 'drink', A, '~', 'blocked', -1, 'drank', context=(False, False, False, True),
                 goal='probe', changes=(0, 0, -1, 0))
REST = Episode(11, 'rest', HERE, '.', 'rested', -1, 'rested', context=(False, True, False, True),
               goal='rest', changes=(-1, -1, 1, 0))
IDLE = Program('Q', 12, 'idle', (), '')
WATER = Question('water', (), '')


class Springs(unittest.TestCase):
    def test_comparison_records_which_direct_option_lost_its_place(self):
        for clues, first, bypassed in (
                (('drink:blocked@0,0',), RIGHT, A),
                ((), LEFT, None),
                (('drink:blocked@2,0',), LEFT, None),
                (('drink:blocked@0,0', 'drink:drank@0,0'), LEFT, None),
                (('drink:blocked@0,0', 'drink:blocked@2,0'), LEFT, None),
                (('drink:blocked@0,1',), LEFT, None)):
            with self.subTest(clues=clues):
                t = deliberate(BODY, Mind(), VIEW, 'water', None, clues)
                self.assertEqual(t.plan, (first,))
                self.assertIsNone(t.decision)
                self.assertEqual(t.bypassed, bypassed)

    def test_a_resumed_option_or_another_topic_is_not_a_fresh_comparison(self):
        from agenda import Puzzle
        prior = Work('Q', 11, 'water', HERE, ((RIGHT,),), (), VIEW.tiles)
        question = Puzzle('Q', 1, 8, Choice('drink', B), '~', (('near', False),))
        for body, topic, saved, probe in ((BODY, 'water', prior, None), (BODY, 'probe', None, question),
                                           (replace(BODY, thirst=0), 'water', None, None)):
            t = deliberate(body, Mind(), VIEW, topic, saved, ('drink:blocked@0,0',), probe=probe)
            self.assertEqual((t.plan, t.bypassed), ((RIGHT,), None))

    def test_the_source_is_not_a_precedent_for_the_winning_spring(self):
        for purpose in ('probe', 'water'):
            idea = Thought('Q', 12, None, (RIGHT,), (), '', topic='water', bypassed=A)
            archive = Archive('Q', (replace(MISSED, goal=purpose), REST))
            d = idea.weigh(BODY, VIEW, archive, IDLE, WATER).decision
            self.assertEqual((d.mode, d.precedent), ('adopt', None))
            self.assertIsNotNone(d.influence)
            self.assertEqual((d.influence.tick, d.influence.purpose), (10, purpose))

    def test_a_shared_sentence_cannot_name_one_of_two_attempts(self):
        for purpose in ('probe', 'water'):
            older = replace(MISSED, tick=9, goal=purpose)
            idea = Thought('Q', 12, None, (RIGHT,), (), '', topic='water', bypassed=A)
            d = idea.weigh(BODY, VIEW, Archive('Q', (older, MISSED, REST)), IDLE, WATER).decision
            self.assertIsNone(d.influence)

    def test_a_comparison_needs_a_personal_attempt_at_the_displaced_site(self):
        from experience import Gist
        idea = Thought('Q', 12, None, (RIGHT,), (), '', topic='water', bypassed=A)
        for bad in (Archive('Q', (REST,), (Gist('drink', '~', '', (-2,)),)),
                    Archive('Q', (replace(MISSED, at=B),)), Archive('Q', (replace(MISSED, outcome='drank'),)),
                    Archive('Q', (replace(MISSED, tick=10.0),)), Archive('Q', (replace(MISSED, verb='wait'),)),
                    Archive('other', (MISSED,))):
            with self.subTest(archive=bad), self.assertRaises(ValueError):
                idea.weigh(BODY, VIEW, bad, IDLE, WATER)

    def test_ordinary_and_dedicated_attempts_can_prompt_the_same_proposal(self):
        for prior, target in (((), A), ((MISSED,), B), ((replace(MISSED, goal='water'),), B),
                              ((replace(MISSED, at=B),), A)):
            urge = incline(Archive('Q', (*prior, REST)), BODY, Mind(), VIEW)
            self.assertEqual((urge.goal, urge.proposal.target), ('water', target))

    def test_matching_sentences_lose_multiplicity_and_oldest_may_not_be_selected(self):
        self.assertEqual(retrieve('water', ('drink:blocked@0,0', 'drink:blocked@0,0')),
                         ('drink:blocked@0,0',))
        self.assertEqual(retrieve('water', ('drink:blocked@0,0', 'drink:blocked@2,0',
                                            'wait:still@1,0', 'drink:drank@2,0')),
                         ('drink:drank@2,0', 'drink:blocked@2,0', 'wait:still@1,0'))

    def test_the_proposal_can_favour_b_even_with_a_counterbalancing_success(self):
        hit = replace(MISSED, tick=9, goal='water', outcome='drank', relief=1, changes=(0, 2, -1, 0))
        urge = incline(Archive('Q', (hit, MISSED, REST)), BODY, Mind(), VIEW)
        self.assertEqual(urge.proposal.target, B)
        self.assertEqual(urge.lessons, ('rest:rested@1,0', 'drink:blocked@0,0', 'drink:drank@0,0'))

    def test_a_different_candidate_can_lose_to_a_commitment(self):
        ongoing = Program('Q', 12, 'ongoing', (Choice('eat', reason='ate'),), 'food')
        picked = Episode(11, 'pick', HERE, '*', 'picked', 2, 'picked', goal='food')
        idea = Thought('Q', 12, None, (RIGHT,), (), '', topic='water', bypassed=A)
        b = replace(BODY, bag=('fruit',))
        v = replace(VIEW, tiles=((A, '~'), (HERE, '+'), (B, '~')))
        d = idea.weigh(b, v, Archive('Q', (MISSED, picked)), ongoing, WATER).decision
        self.assertEqual((d.mode, d.progress, d.influence), ('keep', 11, Influence(10, 'probe')))

    def test_a_dated_source_is_not_authority_to_drink(self):
        old = Program('Q', 12, 'ongoing', (Choice('eat', reason='ate'),), 'food')
        for mode, draft, allowed in (('keep', old, old), ('adopt', IDLE, Program('Q', 12, 'thought', (RIGHT,), 'water'))):
            d = Decision(mode, 'water', (RIGHT,), draft, progress=11 if mode == 'keep' else None,
                         influence=Influence(10, 'probe'))
            idea = Thought('Q', 12, None, (RIGHT,), (), '', topic='water', decision=d, bypassed=A)
            self.assertEqual(idea.amend(draft, WATER), allowed)


class TwoSpringsOnPaper(unittest.TestCase):
    """Separate checkpoints of the .~.~ argument, not a sequence of calls."""
    at, left, right = (2, 0), (1, 0), (3, 0)
    view = View(6, at, (((0, 0), '.'), (left, '~'), (at, '.'), (right, '~')), ('A',), ((0, 0),))
    body = Body('B', at, 1, 0, thirst=1)
    idle = Program('B', 6, 'idle', (), '')

    def test_a_one_point_difference_changes_the_neighbours_proposal(self):
        view = View(3, (0, 0), (((0, 0), '.'), (self.left, '~'), (self.at, '.')), ('B',), (self.at,))
        ctx = (True, True, False, True)
        events = (Episode(0, 'drink', self.left, '~', 'drank', 7, 'drank', context=ctx, goal='water',
                          changes=(0, 8, -1, 0)),
                  Episode(1, 'drink', self.left, '~', 'drank', 0, 'drank', context=ctx, goal='water',
                          changes=(0, 1, -1, 0)),
                  Episode(2, 'rest', (0, 0), '.', 'rested', 3, 'rested', context=(True, True, False, False),
                          goal='rest', changes=(0, -1, 4, 0)))
        for tired, goal in ((2, 'rest'), (1, 'water')):
            urge = incline(Archive('A', events), Body('A', (0, 0), 0, tired, thirst=1), Mind(), view)
            self.assertEqual((urge.goal, urge.proposal.score), (goal, 5))

    def test_a_tie_between_two_puzzles_favours_the_earlier_question(self):
        from agenda import Puzzle, consider
        from experience import Impulse
        left = Puzzle('B', 0, 0, Choice('drink', self.left), '~',
                      (('near', False), ('tired', True), ('hunger', True), ('thirst', False)))
        right = Puzzle('B', 2, 2, Choice('drink', self.right), '~',
                       (('near', True), ('tired', False), ('hunger', False), ('thirst', True)))
        urge = Impulse('B', 4, 'explore', Choice('wait'), (), (), '', '期待')
        for puzzles in ((left, right), (right, left)):
            question = consider(replace(self.body, thirst=0), Mind(), replace(self.view, tick=4),
                                urge, (), '', None, puzzles=puzzles)
            self.assertEqual((question.goal, question.probe), ('probe', left))

    def _evidence(self, outcome):
        from experience import Gist
        early = (True, False, False, True)
        events = (Episode(2, 'drink', self.right, '~', 'drank', 1, 'blocked', context=early,
                          goal='water', changes=(0, 2, -1, 0)),
                  Episode(3, 'rest', self.at, '.', 'rested', 0, 'rested', context=(True, True, False, False),
                          goal='rest', changes=(-1, 0, 1, 0)),
                  Episode(4, 'drink', self.left, '~', outcome, -1, 'blocked', context=(True, False, True, False),
                          goal='probe', changes=(0, 0, -1, 0)),
                  Episode(5, 'rest', self.at, '.', 'rested', 0, 'rested', context=(True, True, True, False),
                          goal='rest', changes=(0, -1, 1, 0)))
        groups = (Gist('drink', '~', '', (-2,), (early,), (('water', (0, 0, -1, 0)),)),
                  Gist('rest', '.', '', (1,), ((True, True, False, True),), (('rest', (0, 0, 1, 0)),)))
        return Archive('B', events, groups)

    def test_the_proposal_is_opposite_to_the_planned_site_in_both_cases(self):
        for result, proposal in (('blocked', self.left), ('drank', self.right)):
            urge = incline(self._evidence(result), self.body, Mind(), self.view)
            self.assertEqual((urge.goal, urge.proposal.target, urge.proposal.score), ('water', proposal, 1))
            self.assertEqual(urge.lessons, ('rest:rested@2,0', f'drink:{result}@1,0',
                                            'rest:rested@2,0', 'drink:drank@3,0'))

    def test_only_one_of_the_two_outcomes_displaces_the_first_candidate(self):
        for result, target, first in (('blocked', self.right, self.left), ('drank', self.left, None)):
            cues = (f'drink:{result}@1,0', 'rest:rested@2,0', 'drink:drank@3,0')
            idea = deliberate(self.body, Mind(), self.view, 'water', None, cues)
            self.assertEqual((idea.plan, idea.bypassed), ((Choice('drink', target, reason='drank'),), first))

    def test_ordinary_and_probe_dates_refer_to_different_springs(self):
        for result, target, first, prior, source in (
                ('blocked', self.right, self.left, 2, Influence(4, 'probe')),
                ('drank', self.left, None, None, None)):
            path = (Choice('drink', target, reason='drank'),)
            idea = Thought('B', 6, None, path, (), '', topic='water', bypassed=first)
            d = idea.weigh(self.body, self.view, self._evidence(result), self.idle, WATER).decision
            self.assertEqual((d.mode, d.precedent, d.influence), ('adopt', prior, source))

    def test_the_grant_names_the_adopted_site_not_the_old_source(self):
        for target, first, prior, source in ((self.right, self.left, 2, Influence(4, 'probe')),
                                            (self.left, None, None, None)):
            path = (Choice('drink', target, reason='drank'),)
            decision = Decision('adopt', 'water', path, self.idle, precedent=prior, influence=source)
            idea = Thought('B', 6, None, path, (), '', topic='water', decision=decision, bypassed=first)
            self.assertEqual(idea.amend(self.idle, WATER), Program('B', 6, 'thought', path, 'water'))


class SavedComparison(unittest.TestCase):
    def _inspect(self, *, source=Influence(10, 'probe'), first=A, events=(MISSED, REST), groups=(),
                 lessons=('rest:rested@1,0', 'drink:blocked@0,0'),
                 cues=('drink:blocked@0,0', 'rest:rested@1,0'), chosen=RIGHT, expected='blocked', tasks=(),
                 precedent=None, proposal=B, view=VIEW, saved_date=None):
        from continuity import Record, Thread, check_record
        from effects import Effect
        from experience import Attempt, Impulse
        from frame import Person, Scene, Trace
        from motor import Motion, Skill
        # Handwritten before/after records; the previous comparison is not run.
        rest = Choice('rest', reason='rested')
        blank = replace(IDLE, tick=11)
        previous = Record(replace(VIEW, tick=11), Impulse('Q', 11, 'rest', rest, (), (), '', ''), 'rest', (),
                          Thought('Q', 11, None, (rest,), (), '', topic='rest',
                                  decision=Decision('adopt', 'rest', (rest,), blank)),
                          Program('Q', 11, 'thought', (rest,), 'rest'),
                          Motion('Q', 11, rest, Skill('Q', (rest,), rest, 11, 11), 'approved'), 'rested',
                          Question('rest', (), ''), blank)
        attempts = (Attempt(10, LEFT, (0, 2, 0, 6), ''), Attempt(11, rest, (0, 2, 1, 6), ''))
        prior = Thread(Archive('Q', events, groups, attempts), Skill('Q', last_tick=11), previous, tasks)
        past = tuple(Trace(e.tick, HERE, e.verb, e.outcome, expected=e.expected) for e in events)
        person = Person(BODY, Mind(past=past), prior)
        archive = Archive('Q', (*events, Episode(12, 'drink', chosen.target, '~', 'drank', 2, expected,
                                                context=(False, False, True, True), goal='water', changes=(0, 3, -1, 0))),
                          groups, (*attempts, Attempt(12, chosen, (1, 3, 0, 6), '')))
        if saved_date is not None:
            # Only the proposed archive changes, not its source or the decision.
            archive = replace(archive, episodes=tuple(replace(e, tick=saved_date) if e.tick == saved_date else e
                                                      for e in archive.episodes))
        d = Decision('adopt', 'water', (chosen,), IDLE, precedent=precedent, influence=source)
        idea = Thought('Q', 12, None, (chosen,), (), '', topic='water', decision=d, bypassed=first)
        urge = Impulse('Q', 12, 'water', Choice('drink', proposal), (), lessons, '', '', alternatives=('water',))
        grant = Program('Q', 12, 'thought', (chosen,), 'water')
        motion = Motion('Q', 12, chosen, Skill('Q', (chosen,), chosen, 12, 12), 'approved')
        record = Record(view, urge, 'water', cues, idea, grant, motion, expected, WATER, IDLE)
        mind = Mind(past=(*past, Trace(12, HERE, 'drink', 'drank', expected=expected)))
        after = replace(BODY, thirst=0, tired=1)
        following = Person(after, mind, Thread(archive, Skill('Q', last_tick=12), record))
        check_record(Scene(12, ('~.~',), (person,)), person, following, Effect(after, 'drank', 12, chosen))

    def test_old_purpose_time_and_competing_site_are_not_interchangeable(self):
        self._inspect()
        self._inspect(source=Influence(10, 'water'), events=(replace(MISSED, goal='water'), REST))
        for change in (dict(source=Influence(10, 'water')), dict(source=Influence(9, 'probe')),
                       dict(source=Influence(10.0, 'probe')), dict(source=None), dict(first=B),
                       dict(first=(False, 0)), dict(first=None), dict(first=None, source=None),
                       dict(chosen=LEFT, first=None, source=None), dict(cues=('rest:rested@1,0',)),
                       dict(cues=('drink:blocked@0,0', 'drink:blocked@0,0'))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self._inspect(**change)

    def test_saved_dates_must_still_be_usable_as_evidence(self):
        self._inspect()
        for date in (10.0, 11.0, 12.0):
            with self.subTest(saved_date=date), self.assertRaises(ValueError):
                self._inspect(saved_date=date)

    def test_equal_numeric_cells_cannot_erase_or_invent_a_displacement(self):
        self._inspect()
        both = dict(events=(replace(MISSED, tick=9, at=B, goal='water'), MISSED, REST),
                    lessons=('rest:rested@1,0', 'drink:blocked@0,0', 'drink:blocked@2,0'),
                    cues=('drink:blocked@0,0', 'rest:rested@1,0', 'drink:blocked@2,0'))
        self._inspect(**both, chosen=LEFT, first=None, source=None)
        for left, right, other in (((False, 0), B, dict(chosen=LEFT, first=None, source=None)),
                                   (A, (2.0, 0), dict(both, precedent=9))):
            view = replace(VIEW, tiles=((left, '~'), (HERE, '.'), (right, '~')))
            self.assertEqual(view, VIEW)
            with self.subTest(tiles=view.tiles), self.assertRaises(ValueError):
                self._inspect(view=view, **other)

    def test_duplicate_failure_can_change_the_site_but_not_identify_one_source(self):
        history = (replace(MISSED, tick=9, goal='water'), MISSED, REST)
        lessons = ('rest:rested@1,0', 'drink:blocked@0,0', 'drink:blocked@0,0')
        self._inspect(events=history, lessons=lessons, source=None)
        with self.assertRaises(ValueError):
            self._inspect(events=history, lessons=lessons)

    def test_cannot_hide_a_counterbalancing_success_to_claim_a_change(self):
        earlier = replace(MISSED, tick=9, goal='water', outcome='drank', relief=1, changes=(0, 2, -1, 0))
        history = (earlier, MISSED, REST)
        lessons = ('rest:rested@1,0', 'drink:blocked@0,0', 'drink:drank@0,0')
        cues = ('drink:blocked@0,0', 'rest:rested@1,0', 'drink:drank@0,0')
        self._inspect(events=history, cues=cues, lessons=lessons, chosen=LEFT, first=None, source=None, precedent=9)
        for bad in (dict(), dict(lessons=lessons), dict(lessons=lessons, cues=cues)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self._inspect(events=history, **bad)

    def test_filtered_outcome_is_real_but_not_a_planning_cue(self):
        from experience import Gist
        groups = (Gist('drink', '~', '', (2,), ((False, False, True, True),)),)
        self._inspect(groups=groups, lessons=('rest:rested@1,0',), cues=('rest:rested@1,0',),
                      chosen=LEFT, first=None, source=None, proposal=A)
        with self.assertRaises(ValueError):
            self._inspect(groups=groups)
        for cues in ((), ('rest:rested@1,0',) * 2):
            with self.subTest(cues=cues), self.assertRaises(ValueError):
                self._inspect(groups=groups, lessons=('rest:rested@1,0',), cues=cues,
                              chosen=LEFT, first=None, source=None, proposal=A)

    def test_non_drink_cues_still_have_a_theme_and_a_reserved_failure(self):
        eat = Episode(9, 'eat', HERE, '.', 'ate', 0, 'ate', goal='food')
        build = Episode(10, 'build', A, '~', 'blocked', -1, 'built', goal='explore')
        history = dict(events=(eat, build, REST), lessons=('rest:rested@1,0', 'build:blocked@0,0', 'eat:ate@1,0'),
                       first=None, source=None, chosen=LEFT, proposal=A, expected='drank')
        self._inspect(**history, cues=('eat:ate@1,0', 'build:blocked@0,0', 'rest:rested@1,0'))
        for wrong in (('eat:ate@1,0', 'rest:rested@1,0', 'build:blocked@0,0'), history['lessons']):
            with self.subTest(cues=wrong), self.assertRaises(ValueError):
                self._inspect(**history, cues=wrong)

    def test_a_resumed_path_must_not_claim_a_new_comparison(self):
        tasks = (Work('Q', 11, 'water', HERE, ((RIGHT,),), (), VIEW.tiles),)
        self._inspect(tasks=tasks, first=None, source=None)
        with self.assertRaises(ValueError):
            self._inspect(tasks=tasks)

    def test_observation_keeps_the_original_site_without_lending_it_to_a_neighbour(self):
        import json
        from boundary import observe
        wait, eat, drink = {'verb': 'wait'}, {'verb': 'eat'}, {'verb': 'drink', 'target': [2, 0]}
        thought = dict(plan=[drink], bypassed=[0, 0], rejected=[], veto=[], held=dict(goal='water'),
                       decision=dict(mode='keep', influence=dict(tick=10, purpose='probe')))
        def row(owner, action, idea):
            record = dict(impulse=dict(proposal=drink if owner == 'Q' else wait, routine=None, flinch=None),
                          prepared=dict(source='ongoing' if owner == 'Q' else 'idle'), review=dict(goal='water'),
                          thought=idea, permission=dict(grant=[eat] if owner == 'Q' else []),
                          expected='ate' if owner == 'Q' else 'still',
                          motion=dict(owner=owner, tick=12, order=action, reason='approved' if owner == 'Q' else 'idle'))
            return dict(body=dict(key=owner, health=6), thread=dict(record=record, resistance=None, tasks=[]))
        quiet = dict(plan=[], rejected=[], veto=[], decision=None, held=None)
        people = [row('Q', eat, thought), row('N', wait, quiet), dict(body=dict(key='D', health=0), thread=None)]
        effects = {k: dict(tick=12, body=dict(key=k, health=6), order=action, outcome=outcome, heard=[])
                   for k, action, outcome in (('Q', eat, 'ate'), ('N', wait, 'still'))}
        report = observe(json.dumps(dict(tick=13, people=people)), json.dumps(dict(effects=effects)))
        self.assertEqual(report['Q'].get('bypassed'), [0, 0])
        self.assertEqual((report['Q']['plan'], report['Q']['action']), ([drink], eat))
        self.assertEqual(report['Q']['decision']['influence'], dict(tick=10, purpose='probe'))
        self.assertIsNone(report['N'].get('bypassed'))
        self.assertEqual(report['D'], dict(active=False))
