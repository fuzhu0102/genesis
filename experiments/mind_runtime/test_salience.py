"""Independent anonymous synthetic tests for salience.py (C4 / M).

Strict D08 independent inputs: every test constructs standalone handwritten anonymous synthetic
inputs directly, NEVER importing or chaining WorldSnapshot, project_obs, project_receipt,
let_session, or audit_gate. Verifies:
1. Exact "move sensory cue + matter finished" tri-pathway dissociation (docs/architecture.md & #50).
2. Domain-generality under opaque abstract symbols (Pitfall 8).
3. PR #59 (research/goal_formation.md) exact 4-tick XOR conjunctive counterexample:
   - Single-cue marginal SalienceStore honestly yields identical traces for Record 1 & Record 2.
   - On-demand O(E) query_conjunctive_cooccurrence & AttentionReport.conjunctive_recalls
     losslessly separate Record 1 ('x') vs Record 2 ('y') without O(2^k) tables or valuation.
   - Declarative forgetting eliminates conjunctive separation honestly (never fabricated) while
     single-cue marginal traces persist (Squire 2004).
4. Comparative non-social HabitReadinessReport (Liang Xiaoyu review boundary):
   - Lists ALL context-matched habits (including weaker below-threshold & blocked/suppressed)
     with deterministic `habit_ref` provenance, never crowns a single-winner command, never
     masks non-habitual legal acts, and enforces `is_permit == False`.
5. Epistemic surprise / habituation (Gottlieb & Oudeyer 2018), ambivalent multi-channel cues
   without scalar collapse (Pitfall 1 & D12), Squire forgetting + reverse dissociation,
   Bouton extinction & persistence, Lubow-Moore latent inhibition, prospective triggers,
   P0-4 15,000-step bounded quantization, P1-5 temporal & anti-truncation guards, P1-6 strict
   JSON deserialization, P1-7 package import, P2-3 invariants, and D11/D12 AST audits.
"""
import ast
from fractions import Fraction
import importlib
from pathlib import Path
import sys
import unittest

_HERE = Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parent.parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from handoff import Act, HandoffError, SOCIAL_VERBS
from salience import (
    AttentionReport,
    ChannelShift,
    ChannelSignal,
    CommitmentTrigger,
    ConjunctiveRecall,
    CueCapture,
    Episode,
    EpisodicArchive,
    HabitCandidate,
    HabitEntry,
    HabitReadinessReport,
    HabitStore,
    PerceivedCue,
    ProspectiveCommitment,
    ProspectiveStore,
    QUANTUM_DENOMINATOR,
    SalienceStore,
    SalienceTrace,
    decode_episodic_archive,
    decode_habit_store,
    decode_prospective_store,
    decode_salience_store,
    encode_episodic_archive,
    encode_habit_store,
    encode_prospective_store,
    encode_salience_store,
    forget_episodes,
    habit_basis_ref,
    prepare_habit,
    quantize_unit,
    query_conjunctive_cooccurrence,
    surface_attention,
)


def _run_tri_pathway_protocol(
    *,
    owner: str,
    cue_sensory: str,
    cue_old_path: str,
    cue_alt_path: str,
    context_key: str,
    channel: str,
    locus_old: str,
    locus_alt: str,
    locus_here: str,
    act_old: Act,
    act_alt: Act,
    matter_id: str,
    matter_summary: str,
    done_ref: str,
):
    """Run the 4-way tri-pathway dissociation protocol for an arbitrary symbol alphabet."""
    legal_acts = frozenset({None, Act('wait'), Act('rest'), act_old, act_alt})

    # 0. Blank-history negative control: ZERO author-seeded preference for cue_sensory or act_old!
    blank_salience = SalienceStore(owner)
    blank_habits = HabitStore(owner)
    blank_prospective = ProspectiveStore(owner)
    original_cues = (
        PerceivedCue(context_key, locus_here),
        PerceivedCue(cue_old_path, locus_old),
        PerceivedCue(cue_sensory, locus_old),
        PerceivedCue(cue_alt_path, locus_alt),
    )
    blank_report = surface_attention(
        owner, 20, original_cues, legal_acts, blank_salience, blank_prospective
    )
    blank_habit = prepare_habit(blank_habits, context_key, legal_acts)

    # 1. Build endogenous history purely from personal embodied experience (NO seeded preference).
    salience = blank_salience
    for _ in range(3):
        salience = salience.observe_experience(
            (cue_sensory, cue_old_path),
            channel_shifts=(ChannelShift(channel, 'relief', Fraction(3)),),
        )
    for _ in range(5):
        salience = salience.observe_experience((cue_old_path,))

    habits = blank_habits
    for _ in range(4):
        habits = habits.record_execution(context_key, act_old)

    prospective_open = blank_prospective.add_commitment(
        ProspectiveCommitment(
            matter_id=matter_id,
            summary=matter_summary,
            created_tick=2,
            trigger_cues=(context_key, cue_old_path),
        )
    )
    prospective_done = prospective_open.record_completion_belief(
        matter_id, tick=19, basis_ref=done_ref
    )

    # Probe A: Original layout (cue_sensory at locus_old, matter still open).
    probe_a_att = surface_attention(
        owner, 20, original_cues, legal_acts, salience, prospective_open
    )
    probe_a_hab = prepare_habit(habits, context_key, legal_acts)

    # Probe B: Relocate cue_sensory to locus_alt, matter still open.
    relocated_cues = (
        PerceivedCue(context_key, locus_here),
        PerceivedCue(cue_old_path, locus_old),
        PerceivedCue(cue_alt_path, locus_alt),
        PerceivedCue(cue_sensory, locus_alt),
    )
    probe_b_att = surface_attention(
        owner, 20, relocated_cues, legal_acts, salience, prospective_open
    )
    probe_b_hab = prepare_habit(habits, context_key, legal_acts)

    # Probe C: Relocate cue_sensory to locus_alt AND receive completion belief for matter_id.
    probe_c_att = surface_attention(
        owner, 20, relocated_cues, legal_acts, salience, prospective_done
    )
    probe_c_hab = prepare_habit(habits, context_key, legal_acts)

    # Probe D: Same as Probe C, plus single-tick explicit suppression of act_old.
    probe_d_hab = prepare_habit(
        habits, context_key, legal_acts, suppressed_acts=frozenset({act_old})
    )

    return {
        'legal_acts': legal_acts,
        'blank_report': blank_report,
        'blank_habit': blank_habit,
        'probe_a': (probe_a_att, probe_a_hab),
        'probe_b': (probe_b_att, probe_b_hab),
        'probe_c': (probe_c_att, probe_c_hab),
        'probe_d_hab': probe_d_hab,
    }


class SalienceTriPathwayTests(unittest.TestCase):
    def test_move_water_sound_and_bridge_finished_tri_pathway_dissociation(self):
        """Directly implements docs/architecture.md & Issue #50 counterexample:
        With ZERO author-seeded preference text, moving sound:water north shifts attentional
        capture north, comparative habit readiness still lists east as ready (without minting
        a permit), and receiving bridge_finished resolves only the explicit prospective
        commitment — while legal_acts stays completely unpruned."""
        act_east = Act('move', (2, 0))
        act_north = Act('move', (1, 1))
        res = _run_tri_pathway_protocol(
            owner='B',
            cue_sensory='sound:water',
            cue_old_path='path:east',
            cue_alt_path='path:north',
            context_key='crossroads',
            channel='thirst',
            locus_old='east',
            locus_alt='north',
            locus_here='here',
            act_old=act_east,
            act_alt=act_north,
            matter_id='bridge_work',
            matter_summary='unfinished_bridge_span',
            done_ref='msg:bridge_finished',
        )

        # Blank history produces zero capture, zero commitment, zero habit candidates!
        self.assertEqual(res['blank_report'].captures, ())
        self.assertEqual(res['blank_report'].triggered_commitments, ())
        self.assertEqual(res['blank_report'].legal_acts, res['legal_acts'])
        self.assertFalse(res['blank_report'].is_permit)
        self.assertEqual(res['blank_habit'].candidates, ())
        self.assertEqual(res['blank_habit'].ready_candidates, ())
        self.assertFalse(res['blank_habit'].is_permit)

        # Probe A: All 3 pathways point east when sound:water is east and bridge is open.
        att_a, hab_a = res['probe_a']
        self.assertEqual(len(att_a.captures), 1)
        self.assertEqual((att_a.captures[0].cue, att_a.captures[0].locus),
                         ('sound:water', 'east'))
        self.assertEqual(att_a.captures[0].signals[0].provenance, 'interoceptive_relief_cue')
        self.assertEqual(att_a.captures[0].signals[0].channel, 'thirst')
        self.assertEqual(att_a.captures[0].peak_strength,
                         Fraction(2266788295, 4294967296))
        self.assertLess(abs(att_a.captures[0].peak_strength - Fraction(19, 36)),
                        Fraction(1, 1 << 31))
        self.assertEqual([t.matter_id for t in att_a.triggered_commitments], ['bridge_work'])
        self.assertEqual(att_a.triggered_commitments[0].provenance, 'prospective_commitment')
        self.assertEqual(len(hab_a.ready_candidates), 1)
        cand_a = hab_a.ready_candidates[0]
        self.assertEqual(cand_a.act, act_east)
        self.assertEqual(cand_a.origin, 'habit_prepared')
        self.assertFalse(cand_a.is_permit)
        self.assertFalse(cand_a.is_explicit_intention)
        self.assertIsNone(cand_a.purpose_matter_id)
        self.assertEqual(cand_a.habit_ref, habit_basis_ref('B', 'crossroads', act_east))
        self.assertEqual(att_a.legal_acts, res['legal_acts'])
        self.assertEqual(hab_a.legal_acts, res['legal_acts'])

        # Probe B: Moving sound:water north shifts attentional capture north, while habit stays east!
        att_b, hab_b = res['probe_b']
        self.assertEqual(len(att_b.captures), 1)
        self.assertEqual((att_b.captures[0].cue, att_b.captures[0].locus),
                         ('sound:water', 'north'))
        self.assertEqual(hab_b.ready_candidates[0].act, act_east)
        self.assertEqual([t.matter_id for t in att_b.triggered_commitments], ['bridge_work'])
        self.assertEqual(att_b.legal_acts, res['legal_acts'])

        # Probe C: Receiving bridge_finished resolves ONLY the prospective commitment;
        # attentional capture remains north and comparative habit readiness remains east.
        att_c, hab_c = res['probe_c']
        self.assertEqual((att_c.captures[0].cue, att_c.captures[0].locus),
                         ('sound:water', 'north'))
        self.assertEqual(att_c.triggered_commitments, ())
        self.assertEqual(hab_c.ready_candidates[0].act, act_east)
        self.assertEqual(att_c.legal_acts, res['legal_acts'])

        # Probe D: Single-tick explicit suppression removes east from ready_candidates while
        # transparently keeping it visible in candidates (`suppressed_this_tick=True`) and
        # preserving unpruned legal_acts.
        hab_d = res['probe_d_hab']
        self.assertEqual(hab_d.ready_candidates, ())
        self.assertEqual(len(hab_d.candidates), 1)
        self.assertTrue(hab_d.candidates[0].suppressed_this_tick)
        self.assertEqual(hab_d.legal_acts, res['legal_acts'])

    def test_opaque_abstract_symbol_isomorphism_pitfall_8(self):
        """Pitfall 8 domain-generality check: replacing every domain word with opaque symbols
        produces the exact same quantized rational strengths and tri-pathway dissociation."""
        act_1 = Act('glim', (2, 0))
        act_2 = Act('glim', (1, 1))
        res_named = _run_tri_pathway_protocol(
            owner='B',
            cue_sensory='sound:water',
            cue_old_path='path:east',
            cue_alt_path='path:north',
            context_key='crossroads',
            channel='thirst',
            locus_old='east',
            locus_alt='north',
            locus_here='here',
            act_old=Act('move', (2, 0)),
            act_alt=Act('move', (1, 1)),
            matter_id='bridge_work',
            matter_summary='unfinished_span',
            done_ref='msg:bridge_finished',
        )
        res_opaque = _run_tri_pathway_protocol(
            owner='ent_7',
            cue_sensory='cue:alpha',
            cue_old_path='cue:beta',
            cue_alt_path='cue:gamma',
            context_key='ctx:k4',
            channel='ch:0',
            locus_old='loc:x1',
            locus_alt='loc:x2',
            locus_here='loc:x0',
            act_old=act_1,
            act_alt=act_2,
            matter_id='matter:m9',
            matter_summary='open_item_9',
            done_ref='ref:done_9',
        )

        for key in ('probe_a', 'probe_b', 'probe_c'):
            att_n, hab_n = res_named[key]
            att_o, hab_o = res_opaque[key]
            self.assertEqual(len(att_n.captures), len(att_o.captures))
            self.assertEqual(att_n.captures[0].peak_strength,
                             att_o.captures[0].peak_strength)
            self.assertEqual(att_n.captures[0].signals[0].provenance,
                             att_o.captures[0].signals[0].provenance)
            self.assertEqual(len(att_n.triggered_commitments), len(att_o.triggered_commitments))
            self.assertEqual(hab_n.ready_candidates[0].strength,
                             hab_o.ready_candidates[0].strength)
            self.assertEqual(hab_n.ready_candidates[0].repetitions,
                             hab_o.ready_candidates[0].repetitions)
            self.assertEqual(hab_o.ready_candidates[0].act, act_1)

        self.assertEqual(res_opaque['probe_a'][0].captures[0].locus, 'loc:x1')
        self.assertEqual(res_opaque['probe_b'][0].captures[0].locus, 'loc:x2')
        self.assertEqual(res_opaque['probe_c'][0].triggered_commitments, ())
        self.assertEqual(res_opaque['probe_d_hab'].ready_candidates, ())

    def test_pr59_xor_single_cue_blindspot_conjunctive_recall_and_forgetting(self):
        """Directly reproduces PR #59 (research/goal_formation.md) 4-tick XOR counterexample:
        Record 1: (east,bright)->x, (west,dark)->x, (east,dark)->y, (west,bright)->y
        Record 2: (east,dark)->x, (west,bright)->x, (east,bright)->y, (west,dark)->y
        Proves:
        1) Lossy single-cue marginal SalienceStore yields IDENTICAL traces on all 4 cues.
        2) Intact EpisodicArchive + query_conjunctive_cooccurrence / AttentionReport.conjunctive_recalls
           losslessly distinguishes (east, bright) -> x (Record 1) vs y (Record 2) with ZERO
           domain nouns, ZERO O(2^k) persistent tables, and ZERO good/bad valuation of x/y.
        3) After declarative forget_episodes, conjunctive separation honestly disappears (never
           fabricated), while single-cue marginal traces still persist (Squire 2004)."""
        rec1_rows = (
            (1, ('east', 'bright'), 'x'),
            (2, ('west', 'dark'), 'x'),
            (3, ('east', 'dark'), 'y'),
            (4, ('west', 'bright'), 'y'),
        )
        rec2_rows = (
            (1, ('east', 'dark'), 'x'),
            (2, ('west', 'bright'), 'x'),
            (3, ('east', 'bright'), 'y'),
            (4, ('west', 'dark'), 'y'),
        )

        def build_stores(owner: str, rows):
            sal_default = SalienceStore(owner)
            sal_low_thr = SalienceStore(owner, capture_threshold=Fraction(1, 8))
            arc = EpisodicArchive(owner)
            arc_neutral = EpisodicArchive(owner)
            for tick, cues, reading in rows:
                shift = (ChannelShift(f'ch:{reading}', 'relief', Fraction(3)),)
                sal_default = sal_default.observe_experience(cues, channel_shifts=shift)
                sal_low_thr = sal_low_thr.observe_experience(cues, channel_shifts=shift)
                arc = arc.record_episode(
                    Episode(
                        episode_id=f'ep-{tick}',
                        owner=owner,
                        tick=tick,
                        context_key='ctx:xor',
                        cues=cues,
                        channel_shifts=shift,
                        outcome_tags=(reading,),
                    )
                )
                # Value-neutral archive with ZERO relief/shock shifts — pure reading tags only.
                arc_neutral = arc_neutral.record_episode(
                    Episode(
                        episode_id=f'nep-{tick}',
                        owner=owner,
                        tick=tick,
                        context_key='ctx:xor',
                        cues=cues,
                        outcome_tags=(reading,),
                    )
                )
            return sal_default, sal_low_thr, arc, arc_neutral

        sal1_def, sal1, arc1, narc1 = build_stores('E_XOR', rec1_rows)
        sal2_def, sal2, arc2, narc2 = build_stores('E_XOR', rec2_rows)

        # (1) Honest single-cue marginal blind spot: every single cue saw [x, y] in exact same order!
        self.assertEqual(sal1_def, sal2_def)
        self.assertEqual(sal1, sal2)
        for cue in ('east', 'west', 'bright', 'dark'):
            self.assertEqual(sal1_def.traces_for_cue(cue), sal2_def.traces_for_cue(cue))
            self.assertTrue(len(sal1_def.traces_for_cue(cue)) == 2)

        legal = frozenset({None, Act('wait')})
        prosp = ProspectiveStore('E_XOR')
        query_cues = (PerceivedCue('east', 'loc:p'), PerceivedCue('bright', 'loc:l'))

        # (2) Intact EpisodicArchive: AttentionReport surfaces identical single-cue captures
        # alongside OPPOSITE conjunctive_recalls ('x' vs 'y')!
        rep1 = surface_attention('E_XOR', 5, query_cues, legal, sal1, prosp, episodic_archive=arc1)
        rep2 = surface_attention('E_XOR', 5, query_cues, legal, sal2, prosp, episodic_archive=arc2)

        self.assertEqual(
            [(c.cue, c.peak_strength) for c in rep1.captures],
            [(c.cue, c.peak_strength) for c in rep2.captures],
        )
        self.assertEqual(rep1.conjunctive_recall_status, 'recalled')
        self.assertEqual(rep2.conjunctive_recall_status, 'recalled')
        self.assertEqual(len(rep1.conjunctive_recalls), 1)
        self.assertEqual(len(rep2.conjunctive_recalls), 1)
        cr1 = rep1.conjunctive_recalls[0]
        cr2 = rep2.conjunctive_recalls[0]
        self.assertEqual(cr1.matched_cues, ('bright', 'east'))
        self.assertEqual(cr2.matched_cues, ('bright', 'east'))
        self.assertEqual(cr1.observed_outcomes, (('channel:ch:x:relief', 1), ('tag:x', 1)))
        self.assertEqual(cr2.observed_outcomes, (('channel:ch:y:relief', 1), ('tag:y', 1)))
        self.assertEqual(cr1.recalled_episode_ids, ('ep-1',))
        self.assertEqual(cr1.recalled_ticks, (1,))
        self.assertEqual(cr2.recalled_episode_ids, ('ep-3',))
        self.assertEqual(cr2.recalled_ticks, (3,))

        # Pure value-neutral archive (ZERO relief/shock channels) still separates x vs y!
        ncr1 = query_conjunctive_cooccurrence(query_cues, narc1, tick=5)
        ncr2 = query_conjunctive_cooccurrence(query_cues, narc2, tick=5)
        self.assertEqual(ncr1[0].observed_outcomes, (('tag:x', 1),))
        self.assertEqual(ncr2[0].observed_outcomes, (('tag:y', 1),))

        # (3) After declarative forgetting of ticks < 5: conjunctive separation honestly disappears
        # (never fabricated), while single-cue marginal traces still persist in SalienceStore!
        forg1 = forget_episodes(arc1, before_tick=5)
        forg2 = forget_episodes(arc2, before_tick=5)
        rep1_f = surface_attention('E_XOR', 5, query_cues, legal, sal1, prosp, episodic_archive=forg1)
        rep2_f = surface_attention('E_XOR', 5, query_cues, legal, sal2, prosp, episodic_archive=forg2)

        self.assertEqual(rep1_f.conjunctive_recalls, ())
        self.assertEqual(rep2_f.conjunctive_recalls, ())
        self.assertEqual(rep1_f.conjunctive_recall_status, 'unrecalled_after_forgetting')
        self.assertEqual(rep2_f.conjunctive_recall_status, 'unrecalled_after_forgetting')
        # Single-cue marginal traces still survive with exact same strengths!
        self.assertEqual(len(rep1_f.captures), len(rep1.captures))
        self.assertTrue(len(rep1_f.captures) > 0)
        for c in rep1_f.captures:
            self.assertEqual(c.declarative_recall, 'unrecalled_nondeclarative_trace')
            self.assertEqual(c.recalled_ticks, ())

        # Single-cue query with forgotten archive must NOT misattribute to forgetting:
        # fewer than min_conjunctive_arity distinct cues -> 'insufficient_cues'.
        single_cue_rep = surface_attention(
            'E_XOR', 5,
            (PerceivedCue('east', 'loc:p1'), PerceivedCue('east', 'loc:p2')),
            legal, sal1, prosp, episodic_archive=forg1,
        )
        self.assertEqual(single_cue_rep.conjunctive_recalls, ())
        self.assertEqual(single_cue_rep.conjunctive_recall_status, 'insufficient_cues')

        # (4) Mixed outcomes & no O(2^k) explosion with 30 simultaneous cues & future guard.
        many_cues = tuple(PerceivedCue(f'noise:{i}', f'loc:{i}') for i in range(28)) + query_cues
        fast_res = query_conjunctive_cooccurrence(many_cues, narc1, tick=5)
        self.assertEqual(len(fast_res), 1)
        self.assertEqual(fast_res[0].matched_cues, ('bright', 'east'))

        mixed_arc = narc1.record_episode(
            Episode('nep-5', 'E_XOR', 5, 'ctx:xor', ('east', 'bright'), outcome_tags=('y',))
        )
        mixed_res = query_conjunctive_cooccurrence(query_cues, mixed_arc, tick=6)
        self.assertEqual(mixed_res[0].observed_outcomes, (('tag:x', 1), ('tag:y', 1)))
        self.assertEqual(mixed_res[0].recalled_ticks, (1, 5))

        with self.assertRaisesRegex(HandoffError, 'future episode'):
            query_conjunctive_cooccurrence(query_cues, mixed_arc, tick=4)
        with self.assertRaises(HandoffError):
            query_conjunctive_cooccurrence(query_cues, mixed_arc, tick=6, min_cue_arity=1)

    def test_habit_readiness_comparative_candidates_habit_ref_and_non_permit_invariants(self):
        """Liang Xiaoyu review boundary:
        - prepare_habit returns HabitReadinessReport listing ALL context-matched non-social habits
          (strong ready, weaker below-threshold, currently blocked, suppressed) with deterministic
          unique `habit_ref` provenance.
        - NEVER hides weaker habits or non-habitual legal actions in legal_acts.
        - Enforces `is_permit == False`, `is_explicit_intention == False`, `purpose_matter_id is None`.
        - Equal-strength ready habits both appear with `has_top_strength_tie=True`."""
        act_strong = Act('step', (1, 0))
        act_weak = Act('step', (0, 1))
        act_blocked = Act('step', (2, 0))
        act_novel = Act('step', (0, 2))  # legal, NEVER in HabitStore
        legal = frozenset({None, Act('wait'), act_strong, act_weak, act_novel})

        store = HabitStore('H1')
        for _ in range(4):
            store = store.record_execution('ctx:hub', act_strong)
        store = store.record_execution('ctx:hub', act_weak)  # 1 rep, strength=1/3 < 1/2
        for _ in range(3):
            store = store.record_execution('ctx:hub', act_blocked)  # not in legal_acts

        rep = prepare_habit(store, 'ctx:hub', legal)
        self.assertIsInstance(rep, HabitReadinessReport)
        self.assertFalse(rep.is_permit)
        self.assertFalse(rep.has_top_strength_tie)
        self.assertEqual(rep.legal_acts, legal)

        # ALL 3 context-matched habits are visible in candidates (ordered by descending strength).
        self.assertEqual([c.act for c in rep.candidates], [act_strong, act_blocked, act_weak])
        by_act = {c.act: c for c in rep.candidates}
        self.assertTrue(by_act[act_strong].meets_readiness_cue)
        self.assertTrue(by_act[act_strong].legal_this_tick)
        self.assertFalse(by_act[act_strong].suppressed_this_tick)

        self.assertTrue(by_act[act_blocked].meets_readiness_cue)
        self.assertFalse(by_act[act_blocked].legal_this_tick)

        self.assertFalse(by_act[act_weak].meets_readiness_cue)
        self.assertTrue(by_act[act_weak].legal_this_tick)

        # Unique deterministic habit_ref per candidate; non-habitual act_novel stays in legal_acts.
        refs = [c.habit_ref for c in rep.candidates]
        self.assertEqual(len(set(refs)), 3)
        for c in rep.candidates:
            self.assertFalse(c.is_permit)
            self.assertFalse(c.is_explicit_intention)
            self.assertIsNone(c.purpose_matter_id)
            self.assertEqual(c.habit_ref, habit_basis_ref('H1', 'ctx:hub', c.act))
        self.assertIn(act_novel, rep.legal_acts)
        self.assertEqual([c.act for c in rep.ready_candidates], [act_strong])

        # Equal-strength ready habits BOTH remain listed with has_top_strength_tie=True!
        tie_store = HabitStore('H1')
        for _ in range(3):
            tie_store = tie_store.record_execution('ctx:fork', act_strong)
            tie_store = tie_store.record_execution('ctx:fork', act_weak)
        tie_rep = prepare_habit(tie_store, 'ctx:fork', legal)
        self.assertTrue(tie_rep.has_top_strength_tie)
        self.assertEqual({c.act for c in tie_rep.ready_candidates}, {act_strong, act_weak})

        # Suppressing one competitor keeps BOTH in candidates, narrows ready_candidates cleanly.
        res_rep = prepare_habit(tie_store, 'ctx:fork', legal, suppressed_acts=frozenset({act_strong}))
        self.assertFalse(res_rep.has_top_strength_tie)
        self.assertEqual(len(res_rep.candidates), 2)
        self.assertEqual([c.act for c in res_rep.ready_candidates], [act_weak])

        # Hard non-permit & forged habit_ref invariants.
        valid_ref = habit_basis_ref('H1', 'ctx:hub', act_strong)
        with self.assertRaises(HandoffError):
            HabitCandidate(valid_ref, 'H1', 'ctx:hub', act_strong, Fraction(2, 3), 3, 0,
                           True, False, True, is_permit=True)
        with self.assertRaises(HandoffError):
            HabitCandidate('habit:forged0000000000', 'H1', 'ctx:hub', act_strong,
                           Fraction(2, 3), 3, 0, True, False, True)
        with self.assertRaises(HandoffError):
            HabitReadinessReport('H1', 'ctx:hub', (), (), False, legal, is_permit=True)
        with self.assertRaises(HandoffError):
            AttentionReport('H1', 1, (), (), (), legal, is_permit=True)

    def test_epistemic_surprise_habituation_and_multichannel_non_scalar_preservation(self):
        """Verifies Gottlieb & Oudeyer (2018) epistemic surprise capture + habituation,
        interoceptive shock capture, and ambivalent multi-channel cues without scalar collapse."""
        legal = frozenset({None, Act('wait')})
        store = SalienceStore('E1')
        prosp = ProspectiveStore('E1')

        for _ in range(2):
            store = store.observe_experience(('cue:novel',), epistemic_surprise=Fraction(4, 5))
        rep1 = surface_attention(
            'E1', 5, (PerceivedCue('cue:novel', 'loc:1'),), legal, store, prosp
        )
        self.assertEqual(len(rep1.captures), 1)
        sig1 = rep1.captures[0].signals[0]
        self.assertEqual(sig1.provenance, 'epistemic_surprise_cue')
        self.assertEqual(sig1.channel, 'epistemic')
        self.assertEqual(sig1.strength, Fraction(954437177, 2147483648))
        self.assertLess(abs(sig1.strength - Fraction(4, 9)), Fraction(1, 1 << 31))

        ext_store = store
        for _ in range(3):
            ext_store = ext_store.observe_experience(('cue:novel',), epistemic_surprise=Fraction(0))
        rep2 = surface_attention(
            'E1', 9, (PerceivedCue('cue:novel', 'loc:1'),), legal, ext_store, prosp
        )
        self.assertEqual(rep2.captures, ())
        trace = ext_store.traces_for_cue('cue:novel')[0]
        self.assertEqual(trace.excitatory, Fraction(954437177, 2147483648))
        self.assertEqual(trace.inhibitory, 1 - Fraction(3, 4) ** 3)
        self.assertLess(trace.effective_salience, ext_store.capture_threshold)

        mixed = SalienceStore('E2')
        for _ in range(2):
            mixed = mixed.observe_experience(
                ('cue:mixed',),
                channel_shifts=(
                    ChannelShift('ch:a', 'relief', Fraction(3)),
                    ChannelShift('ch:b', 'shock', Fraction(3)),
                ),
            )
        rep_mix = surface_attention(
            'E2', 3, (PerceivedCue('cue:mixed', 'loc:2'),), legal, mixed, ProspectiveStore('E2'),
            active_channels=frozenset({'ch:a'}),
        )
        self.assertEqual(len(rep_mix.captures), 1)
        sigs = rep_mix.captures[0].signals
        self.assertEqual(len(sigs), 2)
        by_prov = {s.provenance: s for s in sigs}
        self.assertEqual(set(by_prov), {'interoceptive_relief_cue', 'interoceptive_shock_cue'})
        self.assertEqual(by_prov['interoceptive_relief_cue'].strength,
                         by_prov['interoceptive_shock_cue'].strength)
        self.assertTrue(by_prov['interoceptive_relief_cue'].channel_currently_active)
        self.assertFalse(by_prov['interoceptive_shock_cue'].channel_currently_active)

    def test_declarative_forgetting_vs_nondeclarative_retention_and_reverse_dissociation(self):
        """Squire (2004) & docs/continuity/subject.md:
        (A) Forgetting declarative episodes eliminates recalled ticks/notes without fabricating
            dates, while non-declarative salience capture and habit readiness survive.
        (B) A later neutral encounter mentioning the cue is NEVER falsely attributed as the
            supporting episode for forgotten relief salience.
        (C) Reverse dissociation: intact declarative archive (full verbatim recitation) with
            extinguished salience / overridden habit OR dropped non-declarative state."""
        step = Act('step', (1, 0))
        legal = frozenset({None, Act('wait'), step})

        salience = SalienceStore('E3')
        habits = HabitStore('E3')
        prosp = ProspectiveStore('E3')
        archive = EpisodicArchive('E3')

        for t in (1, 2, 3):
            shift = (ChannelShift('ch:vital', 'relief', Fraction(3)),)
            salience = salience.observe_experience(('cue:hum',), channel_shifts=shift)
            habits = habits.record_execution('ctx:lane', step)
            archive = archive.record_episode(
                Episode(
                    episode_id=f'ep-{t}',
                    owner='E3',
                    tick=t,
                    context_key='ctx:lane',
                    cues=('cue:hum',),
                    act=step,
                    channel_shifts=shift,
                    note=f'first_relief_at_{t}',
                )
            )
        archive_with_neutral = archive.record_episode(
            Episode(
                episode_id='ep-12',
                owner='E3',
                tick=12,
                context_key='ctx:other',
                cues=('cue:hum',),
                act=None,
                note='neutral_pass_at_12',
            )
        )

        rep_before = surface_attention(
            'E3', 15, (PerceivedCue('cue:hum', 'loc:n'),), legal, salience, prosp,
            episodic_archive=archive_with_neutral,
        )
        hab_before = prepare_habit(
            habits, 'ctx:lane', legal, tick=15, episodic_archive=archive_with_neutral
        )
        self.assertEqual(rep_before.captures[0].declarative_recall, 'recalled')
        self.assertEqual(rep_before.captures[0].recalled_ticks, (1, 2, 3))
        self.assertEqual(rep_before.captures[0].recalled_episode_ids, ('ep-1', 'ep-2', 'ep-3'))
        self.assertEqual(hab_before.ready_candidates[0].declarative_recall, 'recalled')
        self.assertEqual(hab_before.ready_candidates[0].recalled_episode_ids, ('ep-1', 'ep-2', 'ep-3'))

        forgotten = forget_episodes(archive_with_neutral, before_tick=10)
        self.assertEqual(forgotten.forgotten_count, 3)
        self.assertEqual([ep.episode_id for ep in forgotten.episodes], ['ep-12'])
        self.assertEqual(forgotten.recall_by_context_act('ctx:lane', step), ())

        rep_after = surface_attention(
            'E3', 15, (PerceivedCue('cue:hum', 'loc:n'),), legal, salience, prosp,
            episodic_archive=forgotten,
        )
        hab_after = prepare_habit(habits, 'ctx:lane', legal, tick=15, episodic_archive=forgotten)

        self.assertEqual(len(rep_after.captures), 1)
        self.assertEqual(rep_after.captures[0].peak_strength,
                         rep_before.captures[0].peak_strength)
        self.assertEqual(rep_after.captures[0].recalled_ticks, ())
        self.assertEqual(rep_after.captures[0].recalled_episode_ids, ())
        self.assertEqual(rep_after.captures[0].declarative_recall,
                         'unrecalled_nondeclarative_trace')
        self.assertEqual(len(hab_after.ready_candidates), 1)
        self.assertEqual(hab_after.ready_candidates[0].strength,
                         hab_before.ready_candidates[0].strength)
        self.assertEqual(hab_after.ready_candidates[0].recalled_episode_ids, ())
        self.assertEqual(hab_after.ready_candidates[0].declarative_recall,
                         'unrecalled_nondeclarative_trace')

        ext_salience = salience
        for _ in range(4):
            ext_salience = ext_salience.observe_experience(('cue:hum',))
        overridden_habits = habits.record_override('ctx:lane', step)

        self.assertEqual(len(archive.recall_by_cue('cue:hum')), 3)
        rep_ext = surface_attention(
            'E3', 20, (PerceivedCue('cue:hum', 'loc:n'),), legal, ext_salience, prosp,
            episodic_archive=archive,
        )
        hab_ext = prepare_habit(overridden_habits, 'ctx:lane', legal, tick=20,
                                episodic_archive=archive)
        self.assertEqual(rep_ext.captures, ())
        self.assertEqual(hab_ext.ready_candidates, ())
        # Overridden weak habit still remains transparently auditable in candidates!
        self.assertEqual(len(hab_ext.candidates), 1)
        self.assertFalse(hab_ext.candidates[0].meets_readiness_cue)

        buggy_rep = surface_attention(
            'E3', 15, (PerceivedCue('cue:hum', 'loc:n'),), legal, SalienceStore('E3'), prosp,
            episodic_archive=archive,
        )
        self.assertEqual(buggy_rep.captures, ())
        self.assertNotEqual(buggy_rep.captures, rep_before.captures)

    def test_unexposed_persistence_reinstatement_entrenched_override(self):
        """Verifies Anderson & Yantis (2013) persistence, Bouton (2004) extinction & faster
        re-acquisition, and Verhoeven et al. (2018) new vs entrenched habit override."""
        sal = SalienceStore('E4')
        for _ in range(3):
            sal = sal.observe_experience(
                ('cue:stay',), channel_shifts=(ChannelShift('c0', 'relief', Fraction(3)),)
            )
        before_eff = sal.traces_for_cue('cue:stay')[0].effective_salience
        for _ in range(10):
            sal = sal.observe_experience(('cue:other',))
        self.assertEqual(sal.traces_for_cue('cue:stay')[0].effective_salience, before_eff)

        for _ in range(4):
            sal = sal.observe_experience(('cue:stay',))
        ext_trace = sal.traces_for_cue('cue:stay')[0]
        self.assertGreater(ext_trace.excitatory, Fraction(0))
        self.assertLess(ext_trace.effective_salience, sal.capture_threshold)

        reinstated = sal.observe_experience(
            ('cue:stay',), channel_shifts=(ChannelShift('c0', 'relief', Fraction(3)),)
        )
        fresh = SalienceStore('E4').observe_experience(
            ('cue:stay',), channel_shifts=(ChannelShift('c0', 'relief', Fraction(3)),)
        )
        self.assertGreater(
            reinstated.traces_for_cue('cue:stay')[0].effective_salience,
            fresh.traces_for_cue('cue:stay')[0].effective_salience,
        )

        a1 = Act('step', (1, 0))
        legal = frozenset({None, a1})

        h_fresh = HabitStore('E4')
        for _ in range(2):
            h_fresh = h_fresh.record_execution('ctx:x', a1)
        self.assertEqual(len(prepare_habit(h_fresh, 'ctx:x', legal).ready_candidates), 1)
        h_fresh_ovr = h_fresh.record_override('ctx:x', a1)
        self.assertEqual(prepare_habit(h_fresh_ovr, 'ctx:x', legal).ready_candidates, ())

        h_deep = HabitStore('E4')
        for _ in range(5):
            h_deep = h_deep.record_execution('ctx:x', a1)
        self.assertEqual(h_deep.entry_map()[('ctx:x', a1)].strength,
                         Fraction(3729374895, 4294967296))
        sup_rep = prepare_habit(h_deep, 'ctx:x', legal, explicit_override_all=True)
        self.assertEqual(sup_rep.ready_candidates, ())
        self.assertTrue(sup_rep.candidates[0].suppressed_this_tick)

        h_deep_1 = h_deep.record_override('ctx:x', a1)
        self.assertEqual(h_deep_1.entry_map()[('ctx:x', a1)].strength,
                         Fraction(1243124965, 2147483648))
        self.assertEqual(len(prepare_habit(h_deep_1, 'ctx:x', legal).ready_candidates), 1)
        h_deep_2 = h_deep_1.record_override('ctx:x', a1)
        self.assertEqual(h_deep_2.entry_map()[('ctx:x', a1)].strength,
                         Fraction(1657499953, 4294967296))
        self.assertEqual(prepare_habit(h_deep_2, 'ctx:x', legal).ready_candidates, ())

    def test_prospective_triggers_no_fixed_date_expiry_withdrawal_and_reopen(self):
        """Einstein & McDaniel (2005) & docs/concern.md:
        Both cue-based and logical-tick-based triggers work; passing many ticks NEVER silently
        deletes an open commitment; only completion belief or explicit withdrawal closes it."""
        legal = frozenset({None, Act('wait')})
        sal = SalienceStore('E5')
        store = ProspectiveStore('E5').add_commitment(
            ProspectiveCommitment(
                matter_id='m:tick_only',
                summary='check_later',
                created_tick=3,
                trigger_after_tick=10,
            )
        ).add_commitment(
            ProspectiveCommitment(
                matter_id='m:cue_and_tick',
                summary='revisit_item',
                created_tick=4,
                trigger_cues=('cue:sign',),
                trigger_after_tick=15,
            )
        )

        rep9 = surface_attention('E5', 9, (), legal, sal, store)
        self.assertEqual(rep9.triggered_commitments, ())

        rep10 = surface_attention('E5', 10, (), legal, sal, store)
        self.assertEqual([t.matter_id for t in rep10.triggered_commitments], ['m:tick_only'])
        self.assertEqual(rep10.triggered_commitments[0].trigger_reasons, ('tick_due',))

        rep_far = surface_attention(
            'E5', 9999, (PerceivedCue('cue:sign', 'loc:post'),), legal, sal, store
        )
        self.assertEqual([t.matter_id for t in rep_far.triggered_commitments],
                         ['m:tick_only', 'm:cue_and_tick'])
        self.assertEqual(rep_far.triggered_commitments[1].trigger_reasons,
                         ('cue_match', 'tick_due'))
        self.assertEqual(rep_far.triggered_commitments[1].matched_loci, ('loc:post',))

        withdrawn = store.withdraw_commitment('m:tick_only', tick=20, basis_ref='self:dropped')
        self.assertEqual(withdrawn.commitment_map()['m:tick_only'].status, 'withdrawn')
        rep_after_w = surface_attention('E5', 25, (), legal, sal, withdrawn)
        self.assertEqual([t.matter_id for t in rep_after_w.triggered_commitments],
                         ['m:cue_and_tick'])

        reopened = withdrawn.reopen_commitment('m:tick_only', tick=30, basis_ref='self:reconsider')
        self.assertEqual(reopened.commitment_map()['m:tick_only'].status, 'open')
        self.assertEqual(reopened.commitment_map()['m:tick_only'].reopen_count, 1)
        rep_reopen = surface_attention('E5', 31, (), legal, sal, reopened)
        self.assertEqual([t.matter_id for t in rep_reopen.triggered_commitments],
                         ['m:tick_only', 'm:cue_and_tick'])
        with self.assertRaisesRegex(HandoffError, 'precedes'):
            reopened.record_completion_belief('m:tick_only', tick=29, basis_ref='ref:stale')

    def test_latent_inhibition_prevents_background_coincidence_capture(self):
        """Lubow & Moore (1959): a pre-exposed neutral background cue does NOT spuriously
        capture attention on a single coincidental relief, yet still learns genuine repeated
        contingencies."""
        legal = frozenset({None, Act('wait')})
        prosp = ProspectiveStore('E7')
        sal = SalienceStore('E7')

        for _ in range(10):
            sal = sal.observe_experience(('cue:ambient',))

        sal_one = sal.observe_experience(
            ('cue:ambient', 'cue:fresh'),
            channel_shifts=(ChannelShift('c0', 'relief', Fraction(3)),),
        )
        rep_one = surface_attention(
            'E7', 12,
            (PerceivedCue('cue:ambient', 'loc:sky'), PerceivedCue('cue:fresh', 'loc:spot')),
            legal, sal_one, prosp,
        )
        self.assertEqual([c.cue for c in rep_one.captures], ['cue:fresh'])
        self.assertLess(
            sal_one.traces_for_cue('cue:ambient')[0].effective_salience,
            sal_one.capture_threshold,
        )

        sal_three = sal_one
        for _ in range(2):
            sal_three = sal_three.observe_experience(
                ('cue:ambient',),
                channel_shifts=(ChannelShift('c0', 'relief', Fraction(3)),),
            )
        rep_three = surface_attention(
            'E7', 15, (PerceivedCue('cue:ambient', 'loc:sky'),), legal, sal_three, prosp,
        )
        self.assertEqual([c.cue for c in rep_three.captures], ['cue:ambient'])

    def test_d11_d12_negative_controls_isolation_and_exact_serialization(self):
        """Strict D11/D12 controls aligned with updated handoff.Act (peer, resource, qty):
        - HabitStore rejects ALL SOCIAL_VERBS, any peer-directed Act, and custom social_verbs.
        - HabitCandidate cannot be marked as explicit intention, permit, or given a purpose.
        - Cross-owner store mixing, future-dated archives, and float contamination are rejected.
        - Canonical JSON roundtrip preserves exact quantized Fractions and 5-field Act (D06)."""
        h = HabitStore('E6', social_verbs=frozenset({'pledge'}))
        for verb in sorted(SOCIAL_VERBS):
            with self.subTest(social_verb=verb):
                social_act = Act(verb, peer='P', resource='res:item', qty=1)
                with self.assertRaisesRegex(HandoffError, 'social'):
                    h.record_execution('ctx:s', social_act)
                with self.assertRaisesRegex(HandoffError, 'social'):
                    h.record_override('ctx:s', social_act)
        with self.assertRaisesRegex(HandoffError, 'social'):
            h.record_execution('ctx:s', Act('wave', peer='P'))
        with self.assertRaisesRegex(HandoffError, 'social'):
            h.record_execution('ctx:s', Act('pledge'))

        valid_ref = habit_basis_ref('E6', 'ctx:s', Act('step', (1, 0)))
        with self.assertRaises(HandoffError):
            HabitCandidate(valid_ref, 'E6', 'ctx:s', Act('step', (1, 0)), Fraction(2, 3), 3, 0,
                           True, False, True, origin='fresh_adopt')
        with self.assertRaises(HandoffError):
            HabitCandidate(valid_ref, 'E6', 'ctx:s', Act('step', (1, 0)), Fraction(2, 3), 3, 0,
                           True, False, True, is_explicit_intention=True)
        with self.assertRaises(HandoffError):
            HabitCandidate(valid_ref, 'E6', 'ctx:s', Act('step', (1, 0)), Fraction(2, 3), 3, 0,
                           True, False, True, purpose_matter_id='m:fake')

        with self.assertRaisesRegex(HandoffError, 'cross-owner'):
            surface_attention(
                'E6', 1, (), frozenset({None}), SalienceStore('E6'), ProspectiveStore('OTHER')
            )
        with self.assertRaisesRegex(HandoffError, 'cross-owner'):
            prepare_habit(HabitStore('E6'), 'ctx:s', frozenset({None}),
                          episodic_archive=EpisodicArchive('OTHER'))
        future_arc = EpisodicArchive('E6').record_episode(
            Episode('e-fut', 'E6', 10, 'ctx:0', ('cue:a',))
        )
        with self.assertRaisesRegex(HandoffError, 'future episode'):
            surface_attention(
                'E6', 5, (), frozenset({None}), SalienceStore('E6'), ProspectiveStore('E6'),
                episodic_archive=future_arc,
            )
        with self.assertRaisesRegex(HandoffError, 'exact Fraction'):
            ChannelShift('ch:0', 'relief', 0.5)
        with self.assertRaisesRegex(HandoffError, 'exact Fraction'):
            ChannelShift('ch:0', 'relief', True)
        with self.assertRaisesRegex(HandoffError, 'duplicate channel'):
            SalienceStore('E6').observe_experience(
                ('cue:a',),
                channel_shifts=(
                    ChannelShift('ch:0', 'relief', Fraction(1)),
                    ChannelShift('ch:0', 'shock', Fraction(1)),
                ),
            )

        sal = SalienceStore('E6').observe_experience(
            ('cue:a',), channel_shifts=(ChannelShift('ch:0', 'relief', Fraction(5, 2)),),
            epistemic_surprise=Fraction(3, 7),
        ).observe_experience(('cue:a',))
        hab = HabitStore('E6', social_verbs=frozenset({'pledge'})).record_execution(
            'ctx:0', Act('step', (2, 1))
        ).record_execution('ctx:0', Act('step', (2, 1))).record_override('ctx:0', Act('step', (2, 1)))
        pro = ProspectiveStore('E6').add_commitment(
            ProspectiveCommitment('m:1', 'check', 1, trigger_cues=('cue:a',), trigger_after_tick=5)
        ).record_completion_belief('m:1', 6, 'ref:ok')
        arc = forget_episodes(
            EpisodicArchive('E6').record_episode(
                Episode(
                    'e1', 'E6', 1, 'ctx:0', ('cue:a',),
                    Act('give', peer='P', resource='res:item', qty=2),
                    (ChannelShift('ch:0', 'relief', Fraction(5, 2)),),
                    Fraction(3, 7), ('tag:x',), 'm:1', 'n1',
                )
            ).record_episode(
                Episode('e2', 'E6', 2, 'ctx:0', ('cue:a',), None, (), Fraction(0), ('tag:y',), '', 'n2')
            ),
            before_tick=2,
        )

        self.assertEqual(decode_salience_store(encode_salience_store(sal)), sal)
        self.assertEqual(decode_habit_store(encode_habit_store(hab)), hab)
        self.assertEqual(decode_prospective_store(encode_prospective_store(pro)), pro)
        self.assertEqual(decode_episodic_archive(encode_episodic_archive(arc)), arc)

    def test_p0_4_bounded_quantization_15000_updates_no_denominator_explosion(self):
        """P0-4 regression: 15,000 consecutive updates across varying-magnitude salience,
        neutral extinction, and habit execution/override stay strictly O(1) bit-width
        (denominator <= QUANTUM_DENOMINATOR = 2**32) and serialize/deserialize with zero crash."""
        half_step = Fraction(1, 2 * QUANTUM_DENOMINATOR)
        self.assertEqual(quantize_unit(half_step), Fraction(0))
        self.assertEqual(quantize_unit(Fraction(3, 2 * QUANTUM_DENOMINATOR)),
                         Fraction(2, QUANTUM_DENOMINATOR))
        self.assertEqual(quantize_unit(Fraction(5, 2 * QUANTUM_DENOMINATOR)),
                         Fraction(2, QUANTUM_DENOMINATOR))
        self.assertEqual(quantize_unit(Fraction(-1, 5)), Fraction(0))
        self.assertEqual(quantize_unit(Fraction(6, 5)), Fraction(1))

        huge = Fraction(1, QUANTUM_DENOMINATOR + 1)
        with self.assertRaises(HandoffError):
            SalienceTrace('cue:x', 'interoceptive_relief_cue', 'c0', huge, Fraction(0), 1, 0)
        with self.assertRaises(HandoffError):
            HabitEntry('ctx:x', Act('step', (1, 0)), 1, 0, huge)

        sal_var = SalienceStore('S1')
        for i in range(15_000):
            sal_var = sal_var.observe_experience(
                ('cue:var',),
                channel_shifts=(ChannelShift('c0', 'relief', Fraction(1, (i % 97) + 1)),),
                epistemic_surprise=Fraction(1, i + 1),
            )
        for tr in sal_var.traces:
            self.assertLessEqual(tr.excitatory.denominator, QUANTUM_DENOMINATOR)
            self.assertLessEqual(tr.inhibitory.denominator, QUANTUM_DENOMINATOR)
            self.assertTrue(0 <= tr.excitatory <= 1)
            self.assertTrue(0 <= tr.inhibitory <= 1)
        self.assertEqual(decode_salience_store(encode_salience_store(sal_var)), sal_var)

        sal_ext = SalienceStore('S2').observe_experience(
            ('cue:ext',), channel_shifts=(ChannelShift('c0', 'relief', Fraction(3)),)
        )
        for _ in range(15_000):
            sal_ext = sal_ext.observe_experience(('cue:ext',))
        tr_ext = sal_ext.traces_for_cue('cue:ext')[0]
        self.assertLessEqual(tr_ext.inhibitory.denominator, QUANTUM_DENOMINATOR)
        self.assertLess(tr_ext.effective_salience, sal_ext.capture_threshold)
        self.assertEqual(decode_salience_store(encode_salience_store(sal_ext)), sal_ext)

        hab = HabitStore('S3')
        step = Act('step', (1, 0))
        for _ in range(15_000):
            hab = hab.record_execution('ctx:long', step)
        for _ in range(50):
            hab = hab.record_override('ctx:long', step)
        entry = hab.entry_map()[('ctx:long', step)]
        self.assertLessEqual(entry.strength.denominator, QUANTUM_DENOMINATOR)
        self.assertTrue(0 <= entry.strength <= 1)
        self.assertEqual(decode_habit_store(encode_habit_store(hab)), hab)

    def test_p1_5_temporal_leakage_and_legal_acts_anti_truncation(self):
        """P1-5 regressions: future commitments, backward reopen, prepare_habit future episodes,
        and non-empty legal_acts anti-truncation (`None in legal_acts`)."""
        legal = frozenset({None, Act('wait'), Act('step', (1, 0))})
        sal = SalienceStore('T1')

        future_open = ProspectiveStore('T1').add_commitment(
            ProspectiveCommitment('m:fut', 'later', created_tick=100, trigger_cues=('cue:a',))
        )
        with self.assertRaisesRegex(HandoffError, 'future'):
            surface_attention('T1', 5, (PerceivedCue('cue:a', 'loc:1'),), legal, sal, future_open)

        closed_future_res = ProspectiveStore('T1').add_commitment(
            ProspectiveCommitment(
                'm:done', 'finished', created_tick=2, trigger_cues=('cue:a',),
                status='withdrawn', resolution_tick=10, resolution_basis_ref='self:drop',
            )
        )
        with self.assertRaisesRegex(HandoffError, 'future'):
            surface_attention('T1', 5, (), legal, sal, closed_future_res)

        comm_stored = closed_future_res.commitment_map()['m:done']
        self.assertEqual(comm_stored.status_history[-1], (10, 'withdrawn', 'self:drop'))
        with self.assertRaisesRegex(HandoffError, 'precedes'):
            closed_future_res.reopen_commitment('m:done', tick=3, basis_ref='self:backwards')
        direct_closed = ProspectiveStore('T1', commitments=(
            ProspectiveCommitment(
                'm:dir', 'finished', created_tick=2, trigger_cues=('cue:a',),
                status='withdrawn', resolution_tick=10, resolution_basis_ref='self:drop',
            ),
        ))
        with self.assertRaisesRegex(HandoffError, 'precedes'):
            direct_closed.reopen_commitment('m:dir', tick=3, basis_ref='self:backwards')
        reopened_ok = direct_closed.reopen_commitment('m:dir', tick=12, basis_ref='self:ok')
        self.assertEqual(reopened_ok.commitment_map()['m:dir'].status_history[-2],
                         (10, 'withdrawn', 'self:drop'))

        hab = HabitStore('T1').record_execution('ctx:0', Act('step', (1, 0))).record_execution(
            'ctx:0', Act('step', (1, 0))
        )
        arc_10 = EpisodicArchive('T1').record_episode(
            Episode('ep-10', 'T1', 10, 'ctx:0', ('cue:a',), Act('step', (1, 0)))
        )
        with self.assertRaisesRegex(HandoffError, 'future episode'):
            prepare_habit(hab, 'ctx:0', legal, tick=5, episodic_archive=arc_10)
        with self.assertRaisesRegex(HandoffError, 'future episode'):
            prepare_habit(hab, 'ctx:0', legal, tick=5, explicit_override_all=True,
                          episodic_archive=arc_10)
        ok_hab = prepare_habit(hab, 'ctx:0', legal, tick=10, episodic_archive=arc_10)
        self.assertEqual(ok_hab.ready_candidates[0].recalled_episode_ids, ('ep-10',))

        truncated = frozenset({Act('wait')})
        with self.assertRaisesRegex(HandoffError, 'include None'):
            AttentionReport('T1', 5, (), (), (), truncated)
        with self.assertRaisesRegex(HandoffError, 'include None'):
            surface_attention('T1', 5, (), truncated, sal, ProspectiveStore('T1'))
        with self.assertRaisesRegex(HandoffError, 'include None'):
            prepare_habit(hab, 'ctx:0', truncated)
        empty_rep = surface_attention('T1', 5, (), frozenset(), sal, ProspectiveStore('T1'))
        self.assertEqual(empty_rep.legal_acts, frozenset())
        empty_hab = prepare_habit(hab, 'ctx:0', frozenset())
        self.assertEqual(empty_hab.ready_candidates, ())
        self.assertEqual(empty_hab.legal_acts, frozenset())

    def test_p1_6_strict_deserialization_contract(self):
        """P1-6 regression: all 4 decode_* functions reject non-str, malformed JSON, NaN/Infinity,
        duplicate keys, missing/extra keys, and wrong container types with HandoffError."""
        decoders = (
            decode_salience_store,
            decode_habit_store,
            decode_prospective_store,
            decode_episodic_archive,
        )
        for dec in decoders:
            for bad_raw in (
                None,
                123,
                b'{}',
                '[]',
                '{broken',
                '{"owner":"A","owner":"B"}',
                '{"owner":"A","x":NaN}',
                '{"owner":"A","x":Infinity}',
                '{"owner":"A","x":-Infinity}',
                '{}',
            ):
                with self.subTest(decoder=dec.__name__, bad=bad_raw):
                    with self.assertRaises(HandoffError):
                        dec(bad_raw)

        with self.assertRaises(HandoffError):
            decode_habit_store(
                '{"owner":"E6","social_verbs":[],"entries":{},'
                '"practice_rate":[1,3],"override_decay":[1,3],'
                '"preparation_threshold":[1,2],"min_repetitions":2}'
            )
        with self.assertRaises(HandoffError):
            decode_habit_store(
                '{"owner":"E6","social_verbs":"give","entries":[],'
                '"practice_rate":[1,3],"override_decay":[1,3],'
                '"preparation_threshold":[1,2],"min_repetitions":2}'
            )
        with self.assertRaises(HandoffError):
            decode_salience_store(
                '{"owner":"E6","traces":{},"cue_exposures":[],'
                '"acquisition_rate":[1,3],"extinction_rate":[1,4],'
                '"capture_threshold":[1,4]}'
            )
        with self.assertRaises(HandoffError):
            decode_prospective_store('{"owner":"E6","commitments":{}}')
        with self.assertRaises(HandoffError):
            decode_episodic_archive('{"owner":"E6","forgotten_count":0,"episodes":{}}')
        with self.assertRaises(HandoffError):
            decode_prospective_store('{"owner":"E6","commitments":[],"extra":1}')

    def test_p1_7_package_path_import_compatibility(self):
        """P1-7 regression: salience module imports cleanly via package path
        `experiments.mind_runtime.salience`."""
        added = False
        if str(_REPO_ROOT) not in sys.path:
            sys.path.insert(0, str(_REPO_ROOT))
            added = True
        try:
            pkg_mod = importlib.import_module('experiments.mind_runtime.salience')
            self.assertEqual(pkg_mod.QUANTUM_DENOMINATOR, 1 << 32)
            s = pkg_mod.SalienceStore('P1')
            rep = pkg_mod.surface_attention(
                'P1', 0, (), frozenset({None}), s, pkg_mod.ProspectiveStore('P1')
            )
            self.assertEqual(rep.captures, ())
        finally:
            if added:
                sys.path.remove(str(_REPO_ROOT))

    def test_p2_3_internal_invariants_and_canonical_ordering(self):
        """P2-3 regressions: ChannelSignal invariant, recall-status cross-checks, whitespace-only
        label rejection, and canonical ordering of trigger_cues & all_perceived_cues."""
        with self.assertRaises(HandoffError):
            ChannelSignal(
                'interoceptive_relief_cue', 'c0',
                strength=Fraction(1, 2),
                excitatory=Fraction(1, 2),
                inhibitory=Fraction(1, 2),
                encounters=2,
            )
        valid_sig = ChannelSignal(
            'interoceptive_relief_cue', 'c0',
            strength=Fraction(1, 4),
            excitatory=Fraction(1, 2),
            inhibitory=Fraction(1, 2),
            encounters=2,
        )

        with self.assertRaises(HandoffError):
            CueCapture('cue:a', 'loc:1', (valid_sig,), Fraction(1, 4),
                       recalled_episode_ids=(), recalled_ticks=(), declarative_recall='recalled')
        with self.assertRaises(HandoffError):
            CueCapture('cue:a', 'loc:1', (valid_sig,), Fraction(1, 4),
                       recalled_episode_ids=('ep-1',), recalled_ticks=(1,),
                       declarative_recall='unrecalled_nondeclarative_trace')
        with self.assertRaises(HandoffError):
            CueCapture('cue:a', 'loc:1', (valid_sig,), Fraction(1, 4),
                       recalled_episode_ids=('ep-2', 'ep-1'), recalled_ticks=(5, 2),
                       declarative_recall='recalled')
        with self.assertRaises(HandoffError):
            CommitmentTrigger(
                'm:1', 'sum', 'prospective_commitment', ('cue_match',), ('cue:a',), ('loc:1',),
                1, recalled_episode_ids=(), recalled_ticks=(), declarative_recall='recalled',
            )
        with self.assertRaises(HandoffError):
            CommitmentTrigger(
                'm:1', 'sum', 'prospective_commitment', ('cue_match',), ('cue:a',), ('loc:1',),
                1, recalled_episode_ids=('ep-1',), recalled_ticks=(1,),
                declarative_recall='archive_not_queried',
            )
        valid_ref = habit_basis_ref('P2', 'ctx:0', Act('step', (1, 0)))
        with self.assertRaises(HandoffError):
            HabitCandidate(
                valid_ref, 'P2', 'ctx:0', Act('step', (1, 0)), Fraction(2, 3), 2, 0,
                True, False, True, recalled_episode_ids=(), declarative_recall='recalled',
            )
        with self.assertRaises(HandoffError):
            HabitCandidate(
                valid_ref, 'P2', 'ctx:0', Act('step', (1, 0)), Fraction(2, 3), 2, 0,
                True, False, True, recalled_episode_ids=('ep-1',),
                declarative_recall='archive_not_queried',
            )
        with self.assertRaises(HandoffError):
            ConjunctiveRecall(('cue:a',), (('tag:x', 1),), ('ep-1',), (1,))  # arity < 2

        comm = ProspectiveCommitment(
            'm:ord', 'check', created_tick=1, trigger_cues=('cue:z', 'cue:a', 'cue:m')
        )
        self.assertEqual(comm.trigger_cues, ('cue:a', 'cue:m', 'cue:z'))

        sal = SalienceStore('P2').observe_experience(
            ('cue:a', 'cue:z'), channel_shifts=(ChannelShift('c0', 'relief', Fraction(3)),)
        )
        prosp = ProspectiveStore('P2').add_commitment(comm)
        legal = frozenset({None, Act('wait')})
        cues_1 = (PerceivedCue('cue:z', 'loc:2'), PerceivedCue('cue:a', 'loc:1'))
        cues_2 = (PerceivedCue('cue:a', 'loc:1'), PerceivedCue('cue:z', 'loc:2'))
        rep_1 = surface_attention('P2', 5, cues_1, legal, sal, prosp)
        rep_2 = surface_attention('P2', 5, cues_2, legal, sal, prosp)
        self.assertEqual(rep_1, rep_2)
        self.assertEqual(rep_1.all_perceived_cues,
                         (PerceivedCue('cue:a', 'loc:1'), PerceivedCue('cue:z', 'loc:2')))
        with self.assertRaisesRegex(HandoffError, 'canonically ordered'):
            AttentionReport('P2', 5, (), (), cues_1, legal)
        with self.assertRaises(HandoffError):
            PerceivedCue('   ', 'loc:1')
        with self.assertRaises(HandoffError):
            PerceivedCue('cue:a', '   ')
        with self.assertRaises(HandoffError):
            SalienceStore('   ')

    def test_ast_and_source_audit_zero_domain_nouns_zero_frame01_zero_permit_minting(self):
        """Static AST & source audit of salience.py and D08 independence audit of test_salience.py."""
        src_path = _HERE / 'salience.py'
        source = src_path.read_text(encoding='utf-8')
        tree = ast.parse(source, filename=str(src_path))

        # 1. Zero retired Frame 01 imports and zero third-party packages.
        retired_modules = frozenset({
            'frame01', 'planning', 'experience', 'agenda', 'continuity', 'control', 'wiring',
        })
        allowed_roots = frozenset({'collections', 'dataclasses', 'fractions', 'hashlib', 'json', 'handoff'})
        imported_roots: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported_roots.add(alias.name.split('.')[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_roots.add(node.module.split('.')[0])
        self.assertEqual(imported_roots & retired_modules, set())
        self.assertTrue(imported_roots <= allowed_roots, f'unexpected imports: {imported_roots}')

        # 2. Zero forbidden domain nouns anywhere in AST identifiers, string literals, or source.
        forbidden_nouns = ('water', 'bridge', 'roof', 'fruit', 'wood', 'river')
        lower_source = source.lower()
        for word in forbidden_nouns:
            self.assertNotIn(word, lower_source, f'hardcoded domain word {word!r} in salience.py')
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                low = node.value.lower()
                for word in forbidden_nouns:
                    self.assertNotIn(word, low)
            elif isinstance(node, ast.Name):
                low = node.id.lower()
                for word in forbidden_nouns:
                    self.assertNotIn(word, low)

        # 3. salience.py never imports or calls permit/commit/decision constructors.
        forbidden_symbols = frozenset({
            'mint_cap', 'DecisionCap', 'OrthogonalCommit', 'MotorTrace',
            'MatterDecision', 'MatterStance', 'PriorPermitRecord', 'HabitBasisRecord',
        })
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                self.assertNotIn(node.id, forbidden_symbols)
            elif isinstance(node, ast.Attribute):
                self.assertNotIn(node.attr, forbidden_symbols)

        # 4. D08 independent-input audit: test_salience.py imports no external stage harnesses.
        test_tree = ast.parse(Path(__file__).read_text(encoding='utf-8'), filename=__file__)
        forbidden_test_imports = frozenset({
            'WorldSnapshot', 'project_obs', 'project_receipt', 'audit_gate', 'let_session',
        })
        for node in ast.walk(test_tree):
            if isinstance(node, ast.ImportFrom):
                if node.module in forbidden_test_imports:
                    self.fail(f'forbidden cross-stage import in test_salience.py: {node.module}')
                for alias in node.names:
                    self.assertNotIn(alias.name, forbidden_test_imports)


if __name__ == '__main__':
    unittest.main()
