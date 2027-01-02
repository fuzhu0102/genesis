"""Independent anonymous synthetic tests for salience.py (C4 / M).

Each test builds independent handwritten synthetic inputs without chaining outputs across
components or running any closed loop. Verifies:
1. Exact "move sensory cue + matter finished" tri-pathway dissociation (docs/architecture.md & #50).
2. Domain-generality under opaque abstract symbols (Pitfall 8).
3. Epistemic surprise / habituation (Gottlieb & Oudeyer 2018) and multi-channel relief/shock
   without developer scalar reward collapse (Pitfall 1 & D12).
4. Declarative forgetting vs non-declarative retention without date fabrication (Squire 2004),
   plus the reverse dissociation (retained declarative text with extinguished/lost influence,
   docs/continuity/subject.md).
5. Non-destructive inhibitory extinction (Bouton 2004), persistence across unexposed time
   (Anderson & Yantis 2013), explicit habit override vs single-tick suppression, and tie abstention
   (Daw et al. 2005).
6. Prospective memory cue/tick triggers without fixed-date silent deletion (Einstein & McDaniel 2005).
7. Latent inhibition against ubiquitous background cues (Lubow & Moore 1959).
8. Strict D11/D12 negative controls, cross-owner isolation, exact-rational serialization (D06),
   and AST + raw-source audit of salience.py.
9. Adversarial audit regressions:
   - P0-4: 15,000-step bounded quantization stress tests (zero denominator explosion / D06).
   - P1-5: Future commitment rejection, closed-commitment reopen monotonicity, prepare_habit
     future-episode rejection, and non-empty legal_acts anti-truncation (`None in legal_acts`).
   - P1-6: Strict JSON deserialization across all 4 decode_* functions (NaN/Infinity, duplicate
     keys, `"entries": {}`, schema mismatch -> HandoffError).
   - P1-7: Package-path import compatibility (`experiments.mind_runtime.salience`).
   - P2-3: ChannelSignal formula invariant, recall-status cross-checks, and canonical ordering
     of trigger_cues and all_perceived_cues.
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
    CueCapture,
    Episode,
    EpisodicArchive,
    HabitEntry,
    HabitStore,
    PerceivedCue,
    PreparedHabit,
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
    prepare_habit,
    quantize_unit,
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
    # 3 paired exposures where cue_sensory & cue_old_path co-occur with channel relief.
    for _ in range(3):
        salience = salience.observe_experience(
            (cue_sensory, cue_old_path),
            channel_shifts=(ChannelShift(channel, 'relief', Fraction(3)),),
        )
    # 5 neutral exposures on cue_old_path alone extinguish cue_old_path while leaving
    # unexposed cue_sensory intact.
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
        capture north, motor habit still prepares east, and receiving bridge_finished resolves
        only the explicit prospective commitment — while legal_acts stays completely unpruned."""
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

        # Blank history produces zero capture, zero commitment, zero habit!
        self.assertEqual(res['blank_report'].captured_cues, ())
        self.assertEqual(res['blank_report'].triggered_commitments, ())
        self.assertEqual(res['blank_report'].legal_acts, res['legal_acts'])
        self.assertIsNone(res['blank_habit'])

        # Probe A: All 3 pathways point east when sound:water is east and bridge is open.
        att_a, hab_a = res['probe_a']
        self.assertEqual(len(att_a.captured_cues), 1)
        self.assertEqual((att_a.captured_cues[0].cue, att_a.captured_cues[0].locus),
                         ('sound:water', 'east'))
        self.assertEqual(att_a.captured_cues[0].signals[0].provenance, 'interoceptive_relief_cue')
        self.assertEqual(att_a.captured_cues[0].signals[0].channel, 'thirst')
        # Quantized 3-step dyadic fixed-point value (within 2^-33 of ideal 19/36).
        self.assertEqual(att_a.captured_cues[0].peak_strength,
                         Fraction(2266788295, 4294967296))
        self.assertLess(abs(att_a.captured_cues[0].peak_strength - Fraction(19, 36)),
                        Fraction(1, 1 << 31))
        self.assertEqual([t.matter_id for t in att_a.triggered_commitments], ['bridge_work'])
        self.assertEqual(att_a.triggered_commitments[0].provenance, 'prospective_commitment')
        self.assertIsNotNone(hab_a)
        self.assertEqual(hab_a.act, act_east)
        self.assertEqual(hab_a.origin, 'habit_prepared')
        self.assertFalse(hab_a.is_explicit_intention)
        self.assertIsNone(hab_a.purpose_matter_id)
        self.assertEqual(att_a.legal_acts, res['legal_acts'])

        # Probe B: Moving sound:water north shifts attentional capture north, while habit stays east!
        att_b, hab_b = res['probe_b']
        self.assertEqual(len(att_b.captured_cues), 1)
        self.assertEqual((att_b.captured_cues[0].cue, att_b.captured_cues[0].locus),
                         ('sound:water', 'north'))
        self.assertEqual(hab_b.act, act_east)
        self.assertEqual([t.matter_id for t in att_b.triggered_commitments], ['bridge_work'])
        self.assertEqual(att_b.legal_acts, res['legal_acts'])

        # Probe C: Receiving bridge_finished resolves ONLY the prospective commitment;
        # attentional capture remains north and motor habit remains east.
        att_c, hab_c = res['probe_c']
        self.assertEqual((att_c.captured_cues[0].cue, att_c.captured_cues[0].locus),
                         ('sound:water', 'north'))
        self.assertEqual(att_c.triggered_commitments, ())
        self.assertEqual(hab_c.act, act_east)
        self.assertEqual(att_c.legal_acts, res['legal_acts'])

        # Probe D: Single-tick explicit suppression stops habit preparation without pruning legal_acts.
        self.assertIsNone(res['probe_d_hab'])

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

        # Exact structural & rational isomorphism across all probes.
        for key in ('probe_a', 'probe_b', 'probe_c'):
            att_n, hab_n = res_named[key]
            att_o, hab_o = res_opaque[key]
            self.assertEqual(len(att_n.captured_cues), len(att_o.captured_cues))
            self.assertEqual(att_n.captured_cues[0].peak_strength,
                             att_o.captured_cues[0].peak_strength)
            self.assertEqual(att_n.captured_cues[0].signals[0].provenance,
                             att_o.captured_cues[0].signals[0].provenance)
            self.assertEqual(len(att_n.triggered_commitments), len(att_o.triggered_commitments))
            self.assertEqual(hab_n.strength, hab_o.strength)
            self.assertEqual(hab_n.repetitions, hab_o.repetitions)
            self.assertEqual(hab_o.act, act_1)

        self.assertEqual(res_opaque['probe_a'][0].captured_cues[0].locus, 'loc:x1')
        self.assertEqual(res_opaque['probe_b'][0].captured_cues[0].locus, 'loc:x2')
        self.assertEqual(res_opaque['probe_c'][0].triggered_commitments, ())
        self.assertIsNone(res_opaque['probe_d_hab'])

    def test_epistemic_surprise_habituation_and_multichannel_non_scalar_preservation(self):
        """Verifies Gottlieb & Oudeyer (2018) epistemic surprise capture + habituation,
        interoceptive shock capture, and ambivalent multi-channel cues without scalar collapse."""
        legal = frozenset({None, Act('wait')})
        store = SalienceStore('E1')
        prosp = ProspectiveStore('E1')

        # 1. Pure epistemic surprise with ZERO interoceptive relief or shock.
        for _ in range(2):
            store = store.observe_experience(('cue:novel',), epistemic_surprise=Fraction(4, 5))
        rep1 = surface_attention(
            'E1', 5, (PerceivedCue('cue:novel', 'loc:1'),), legal, store, prosp
        )
        self.assertEqual(len(rep1.captured_cues), 1)
        sig1 = rep1.captured_cues[0].signals[0]
        self.assertEqual(sig1.provenance, 'epistemic_surprise_cue')
        self.assertEqual(sig1.channel, 'epistemic')
        # Exact quantized 2-step dyadic value (within 2^-33 of ideal 4/9).
        self.assertEqual(sig1.strength, Fraction(954437177, 2147483648))
        self.assertLess(abs(sig1.strength - Fraction(4, 9)), Fraction(1, 1 << 31))

        # Repeated predictable neutral exposures habituate epistemic salience below 1/4,
        # while retaining excitatory > 0 (non-destructive inhibitory extinction, Bouton 2004).
        ext_store = store
        for _ in range(3):
            ext_store = ext_store.observe_experience(('cue:novel',), epistemic_surprise=Fraction(0))
        rep2 = surface_attention(
            'E1', 9, (PerceivedCue('cue:novel', 'loc:1'),), legal, ext_store, prosp
        )
        self.assertEqual(rep2.captured_cues, ())
        trace = ext_store.traces_for_cue('cue:novel')[0]
        self.assertEqual(trace.excitatory, Fraction(954437177, 2147483648))
        self.assertEqual(trace.inhibitory, 1 - Fraction(3, 4) ** 3)
        self.assertLess(trace.effective_salience, ext_store.capture_threshold)

        # 2. Ambivalent cue: BOTH ch:a relief AND ch:b shock stay separate (NO scalar formula!).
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
        self.assertEqual(len(rep_mix.captured_cues), 1)
        sigs = rep_mix.captured_cues[0].signals
        self.assertEqual(len(sigs), 2)
        by_prov = {s.provenance: s for s in sigs}
        self.assertEqual(set(by_prov), {'interoceptive_relief_cue', 'interoceptive_shock_cue'})
        # Equal magnitudes on separate channels yield identical dimensionless strengths
        # (proving zero hidden multiplier like 8 * health + ...).
        self.assertEqual(by_prov['interoceptive_relief_cue'].strength,
                         by_prov['interoceptive_shock_cue'].strength)
        self.assertTrue(by_prov['interoceptive_relief_cue'].channel_currently_active)
        self.assertFalse(by_prov['interoceptive_shock_cue'].channel_currently_active)

    def test_declarative_forgetting_vs_nondeclarative_retention_and_reverse_dissociation(self):
        """Squire (2004) & docs/continuity/subject.md:
        (A) Forgetting declarative episodes eliminates recalled ticks/notes without fabricating
            dates, while non-declarative salience capture and motor habit preparation survive.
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
        # Tick 12: later neutral encounter with cue:hum (NO relief!).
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

        # Before forgetting: declarative ticks (1, 2, 3) are recalled accurately.
        rep_before = surface_attention(
            'E3', 15, (PerceivedCue('cue:hum', 'loc:n'),), legal, salience, prosp,
            episodic_archive=archive_with_neutral,
        )
        hab_before = prepare_habit(
            habits, 'ctx:lane', legal, tick=15, episodic_archive=archive_with_neutral
        )
        self.assertEqual(rep_before.captured_cues[0].declarative_recall, 'recalled')
        self.assertEqual(rep_before.captured_cues[0].recalled_ticks, (1, 2, 3))
        self.assertEqual(rep_before.captured_cues[0].recalled_episode_ids, ('ep-1', 'ep-2', 'ep-3'))
        self.assertEqual(hab_before.declarative_recall, 'recalled')
        self.assertEqual(hab_before.recalled_episode_ids, ('ep-1', 'ep-2', 'ep-3'))

        # (A) Forget all paired episodes (< tick 10), keeping ONLY neutral ep-12.
        forgotten = forget_episodes(archive_with_neutral, before_tick=10)
        self.assertEqual(forgotten.forgotten_count, 3)
        self.assertEqual([ep.episode_id for ep in forgotten.episodes], ['ep-12'])
        self.assertEqual(forgotten.recall_by_context_act('ctx:lane', step), ())

        rep_after = surface_attention(
            'E3', 15, (PerceivedCue('cue:hum', 'loc:n'),), legal, salience, prosp,
            episodic_archive=forgotten,
        )
        hab_after = prepare_habit(habits, 'ctx:lane', legal, tick=15, episodic_archive=forgotten)

        # Non-declarative salience & habit STILL fire with exact same rational strengths!
        self.assertEqual(len(rep_after.captured_cues), 1)
        self.assertEqual(rep_after.captured_cues[0].peak_strength,
                         rep_before.captured_cues[0].peak_strength)
        # (B) NEVER fabricates forgotten ticks (1, 2, 3) and NEVER misattributes neutral ep-12!
        self.assertEqual(rep_after.captured_cues[0].recalled_ticks, ())
        self.assertEqual(rep_after.captured_cues[0].recalled_episode_ids, ())
        self.assertEqual(rep_after.captured_cues[0].declarative_recall,
                         'unrecalled_nondeclarative_trace')
        self.assertIsNotNone(hab_after)
        self.assertEqual(hab_after.strength, hab_before.strength)
        self.assertEqual(hab_after.recalled_episode_ids, ())
        self.assertEqual(hab_after.declarative_recall, 'unrecalled_nondeclarative_trace')

        # (C) Reverse dissociation (docs/continuity/subject.md): intact declarative archive
        # still recites ep-1..ep-3 verbatim, yet extinguished salience + overridden habit
        # (or buggy declarative-only restore) produces zero capture and zero habit preparation.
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
        self.assertEqual(rep_ext.captured_cues, ())
        self.assertIsNone(hab_ext)

        # Buggy declarative-only checkpoint restore (keeping archive, losing salience/habits)
        # is immediately exposed compared to full restore.
        buggy_rep = surface_attention(
            'E3', 15, (PerceivedCue('cue:hum', 'loc:n'),), legal, SalienceStore('E3'), prosp,
            episodic_archive=archive,
        )
        self.assertEqual(buggy_rep.captured_cues, ())
        self.assertNotEqual(buggy_rep.captured_cues, rep_before.captured_cues)

    def test_unexposed_persistence_reinstatement_entrenched_override_and_habit_tie(self):
        """Verifies Anderson & Yantis (2013) persistence, Bouton (2004) extinction & faster
        re-acquisition, Verhoeven et al. (2018) new vs entrenched habit override, and Daw et al.
        (2005) tie abstention between competing habits."""
        # 1. Unexposed cue persists while another cue undergoes neutral exposures.
        sal = SalienceStore('E4')
        for _ in range(3):
            sal = sal.observe_experience(
                ('cue:stay',), channel_shifts=(ChannelShift('c0', 'relief', Fraction(3)),)
            )
        before_eff = sal.traces_for_cue('cue:stay')[0].effective_salience
        for _ in range(10):
            sal = sal.observe_experience(('cue:other',))
        self.assertEqual(sal.traces_for_cue('cue:stay')[0].effective_salience, before_eff)

        # 2. Extinction weakens cue:stay below threshold, yet re-pairing once reinstates it
        # stronger than a single fresh exposure (because excitatory was never erased).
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

        # 3. Entrenched (5-rep) vs fresh (2-rep) habit override, plus immediate single-tick block.
        a1 = Act('step', (1, 0))
        a2 = Act('step', (0, 1))
        legal = frozenset({None, a1, a2})

        h_fresh = HabitStore('E4')
        for _ in range(2):
            h_fresh = h_fresh.record_execution('ctx:x', a1)
        self.assertIsNotNone(prepare_habit(h_fresh, 'ctx:x', legal))
        h_fresh_ovr = h_fresh.record_override('ctx:x', a1)
        self.assertIsNone(prepare_habit(h_fresh_ovr, 'ctx:x', legal))

        h_deep = HabitStore('E4')
        for _ in range(5):
            h_deep = h_deep.record_execution('ctx:x', a1)
        # Exact quantized 5-rep dyadic value (within 2^-31 of ideal 211/243).
        self.assertEqual(h_deep.entry_map()[('ctx:x', a1)].strength,
                         Fraction(3729374895, 4294967296))
        # Single-tick suppression blocks even an entrenched 5-rep habit immediately.
        self.assertIsNone(prepare_habit(h_deep, 'ctx:x', legal, explicit_override_all=True))
        # 1 recorded override strictly weakens it (~422/729, still > 1/2);
        # 2nd override drops it below threshold (~844/2187 < 1/2).
        h_deep_1 = h_deep.record_override('ctx:x', a1)
        self.assertEqual(h_deep_1.entry_map()[('ctx:x', a1)].strength,
                         Fraction(1243124965, 2147483648))
        self.assertIsNotNone(prepare_habit(h_deep_1, 'ctx:x', legal))
        h_deep_2 = h_deep_1.record_override('ctx:x', a1)
        self.assertEqual(h_deep_2.entry_map()[('ctx:x', a1)].strength,
                         Fraction(1657499953, 4294967296))
        self.assertIsNone(prepare_habit(h_deep_2, 'ctx:x', legal))

        # 4. Exact strength tie between two legal competing habits abstains (returns None).
        h_tie = HabitStore('E4')
        for _ in range(3):
            h_tie = h_tie.record_execution('ctx:fork', a1)
            h_tie = h_tie.record_execution('ctx:fork', a2)
        self.assertIsNone(prepare_habit(h_tie, 'ctx:fork', legal))
        # Suppressing one competitor resolves the tie cleanly to the other.
        resolved = prepare_habit(h_tie, 'ctx:fork', legal, suppressed_acts=frozenset({a1}))
        self.assertIsNotNone(resolved)
        self.assertEqual(resolved.act, a2)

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

        # Tick 9 with no matching cues -> nothing triggers.
        rep9 = surface_attention('E5', 9, (), legal, sal, store)
        self.assertEqual(rep9.triggered_commitments, ())

        # Tick 10 with empty perceived_cues -> logical-tick trigger still fires!
        rep10 = surface_attention('E5', 10, (), legal, sal, store)
        self.assertEqual([t.matter_id for t in rep10.triggered_commitments], ['m:tick_only'])
        self.assertEqual(rep10.triggered_commitments[0].trigger_reasons, ('tick_due',))

        # Tick 9999 -> NO fixed-date silent deletion! Both open commitments still fire!
        rep_far = surface_attention(
            'E5', 9999, (PerceivedCue('cue:sign', 'loc:post'),), legal, sal, store
        )
        self.assertEqual([t.matter_id for t in rep_far.triggered_commitments],
                         ['m:tick_only', 'm:cue_and_tick'])
        self.assertEqual(rep_far.triggered_commitments[1].trigger_reasons,
                         ('cue_match', 'tick_due'))
        self.assertEqual(rep_far.triggered_commitments[1].matched_loci, ('loc:post',))

        # Explicit withdrawal closes m:tick_only with audit trail; reopen restores it.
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
        # Backward transition tick after reopen is rejected.
        with self.assertRaisesRegex(HandoffError, 'precedes'):
            reopened.record_completion_belief('m:tick_only', tick=29, basis_ref='ref:stale')

    def test_latent_inhibition_prevents_background_coincidence_capture(self):
        """Lubow & Moore (1959): a pre-exposed neutral background cue does NOT spuriously
        capture attention on a single coincidental relief, yet still learns genuine repeated
        contingencies."""
        legal = frozenset({None, Act('wait')})
        prosp = ProspectiveStore('E7')
        sal = SalienceStore('E7')

        # 10 neutral pre-exposures of ubiquitous cue:ambient.
        for _ in range(10):
            sal = sal.observe_experience(('cue:ambient',))

        # 1 coincidental pairing with strong relief: novel cue captures, pre-exposed ambient does not!
        sal_one = sal.observe_experience(
            ('cue:ambient', 'cue:fresh'),
            channel_shifts=(ChannelShift('c0', 'relief', Fraction(3)),),
        )
        rep_one = surface_attention(
            'E7', 12,
            (PerceivedCue('cue:ambient', 'loc:sky'), PerceivedCue('cue:fresh', 'loc:spot')),
            legal, sal_one, prosp,
        )
        self.assertEqual([c.cue for c in rep_one.captured_cues], ['cue:fresh'])
        self.assertLess(
            sal_one.traces_for_cue('cue:ambient')[0].effective_salience,
            sal_one.capture_threshold,
        )

        # 2 more genuine pairings (3 total) allow cue:ambient to overcome baseline familiarity.
        sal_three = sal_one
        for _ in range(2):
            sal_three = sal_three.observe_experience(
                ('cue:ambient',),
                channel_shifts=(ChannelShift('c0', 'relief', Fraction(3)),),
            )
        rep_three = surface_attention(
            'E7', 15, (PerceivedCue('cue:ambient', 'loc:sky'),), legal, sal_three, prosp,
        )
        self.assertEqual([c.cue for c in rep_three.captured_cues], ['cue:ambient'])

    def test_d11_d12_negative_controls_isolation_and_exact_serialization(self):
        """Strict D11/D12 controls:
        - HabitStore rejects ALL SOCIAL_VERBS, any peer-directed Act, and custom social_verbs.
        - PreparedHabit cannot be marked as explicit intention or given a retrospective purpose.
        - Cross-owner store mixing, future-dated archives, and float contamination are rejected.
        - Canonical JSON roundtrip preserves exact quantized Fractions for D06 pause invariance."""
        # 1. Social verbs & peer-directed acts rejected unconditionally by HabitStore.
        h = HabitStore('E6', social_verbs=frozenset({'pledge'}))
        for verb in sorted(SOCIAL_VERBS):
            with self.subTest(social_verb=verb):
                with self.assertRaisesRegex(HandoffError, 'social'):
                    h.record_execution('ctx:s', Act(verb, peer='P'))
                with self.assertRaisesRegex(HandoffError, 'social'):
                    h.record_execution('ctx:s', Act(verb))
        with self.assertRaisesRegex(HandoffError, 'social'):
            h.record_execution('ctx:s', Act('wave', peer='P'))
        with self.assertRaisesRegex(HandoffError, 'social'):
            h.record_execution('ctx:s', Act('pledge'))
        with self.assertRaisesRegex(HandoffError, 'social'):
            h.record_override('ctx:s', Act('give', peer='P'))

        # 2. PreparedHabit invariants prevent forging explicit intention or purpose.
        with self.assertRaises(HandoffError):
            PreparedHabit('E6', 'ctx:s', Act('step', (1, 0)), Fraction(2, 3), 3, 0,
                          origin='fresh_adopt')
        with self.assertRaises(HandoffError):
            PreparedHabit('E6', 'ctx:s', Act('step', (1, 0)), Fraction(2, 3), 3, 0,
                          is_explicit_intention=True)
        with self.assertRaises(HandoffError):
            PreparedHabit('E6', 'ctx:s', Act('step', (1, 0)), Fraction(2, 3), 3, 0,
                          purpose_matter_id='m:fake')

        # 3. Cross-owner mixing, future-dated archives, floats, and duplicate channels rejected.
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

        # 4. Exact-rational serialization roundtrip across all 4 stores (D06).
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
                Episode('e1', 'E6', 1, 'ctx:0', ('cue:a',), Act('step', (2, 1)),
                        (ChannelShift('ch:0', 'relief', Fraction(5, 2)),), Fraction(3, 7), 'm:1', 'n1')
            ).record_episode(
                Episode('e2', 'E6', 2, 'ctx:0', ('cue:a',), None, (), Fraction(0), '', 'n2')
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
        # 1. Exact round-half-even behavior on quantize_unit.
        half_step = Fraction(1, 2 * QUANTUM_DENOMINATOR)
        self.assertEqual(quantize_unit(half_step), Fraction(0))  # 0.5 -> even 0
        self.assertEqual(quantize_unit(Fraction(3, 2 * QUANTUM_DENOMINATOR)),
                         Fraction(2, QUANTUM_DENOMINATOR))       # 1.5 -> even 2
        self.assertEqual(quantize_unit(Fraction(5, 2 * QUANTUM_DENOMINATOR)),
                         Fraction(2, QUANTUM_DENOMINATOR))       # 2.5 -> even 2
        self.assertEqual(quantize_unit(Fraction(-1, 5)), Fraction(0))
        self.assertEqual(quantize_unit(Fraction(6, 5)), Fraction(1))

        # Oversized unquantized denominator rejected by stored trace / habit entry invariants.
        huge = Fraction(1, QUANTUM_DENOMINATOR + 1)
        with self.assertRaises(HandoffError):
            SalienceTrace('cue:x', 'interoceptive_relief_cue', 'c0', huge, Fraction(0), 1, 0)
        with self.assertRaises(HandoffError):
            HabitEntry('ctx:x', Act('step', (1, 0)), 1, 0, huge)

        # 2. 15,000 varying-magnitude observe_experience updates (previously crashed at N=4,727).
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
        enc_var = encode_salience_store(sal_var)
        self.assertEqual(decode_salience_store(enc_var), sal_var)

        # 3. 15,000 neutral extinctions (previously crashed at N=7,143).
        sal_ext = SalienceStore('S2').observe_experience(
            ('cue:ext',), channel_shifts=(ChannelShift('c0', 'relief', Fraction(3)),)
        )
        for _ in range(15_000):
            sal_ext = sal_ext.observe_experience(('cue:ext',))
        tr_ext = sal_ext.traces_for_cue('cue:ext')[0]
        self.assertLessEqual(tr_ext.inhibitory.denominator, QUANTUM_DENOMINATOR)
        self.assertLess(tr_ext.effective_salience, sal_ext.capture_threshold)
        self.assertEqual(decode_salience_store(encode_salience_store(sal_ext)), sal_ext)

        # 4. 15,000 habit executions + overrides (previously crashed at N=9,013).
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
        """P1-5 regressions:
        (a) Future ProspectiveCommitment rejected in surface_attention.
        (b) Closed commitment with empty status_history preserves resolution_tick and blocks
            backward-in-time reopen_commitment.
        (c) prepare_habit(..., tick=...) rejects future episodes in episodic_archive.
        (d) Non-empty legal_acts missing None rejected in AttentionReport, surface_attention,
            and prepare_habit."""
        legal = frozenset({None, Act('wait'), Act('step', (1, 0))})
        sal = SalienceStore('T1')

        # (a) Future commitment (created_tick=100) rejected at query tick=5.
        future_open = ProspectiveStore('T1').add_commitment(
            ProspectiveCommitment('m:fut', 'later', created_tick=100, trigger_cues=('cue:a',))
        )
        with self.assertRaisesRegex(HandoffError, 'future'):
            surface_attention('T1', 5, (PerceivedCue('cue:a', 'loc:1'),), legal, sal, future_open)

        # Closed commitment resolved at tick=10 rejected at query tick=5.
        closed_future_res = ProspectiveStore('T1').add_commitment(
            ProspectiveCommitment(
                'm:done', 'finished', created_tick=2, trigger_cues=('cue:a',),
                status='withdrawn', resolution_tick=10, resolution_basis_ref='self:drop',
            )
        )
        with self.assertRaisesRegex(HandoffError, 'future'):
            surface_attention('T1', 5, (), legal, sal, closed_future_res)

        # (b) Adding a closed commitment with status_history=() synthesizes full history
        # including resolution_tick=10 and blocks backward reopen at tick=3!
        comm_stored = closed_future_res.commitment_map()['m:done']
        self.assertEqual(comm_stored.status_history[-1], (10, 'withdrawn', 'self:drop'))
        with self.assertRaisesRegex(HandoffError, 'precedes'):
            closed_future_res.reopen_commitment('m:done', tick=3, basis_ref='self:backwards')
        # Even if ProspectiveStore was constructed directly bypassing add_commitment!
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

        # (c) prepare_habit rejects future episodes when tick is supplied (even if suppressed).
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
        # Valid when tick >= last episode tick.
        ok_hab = prepare_habit(hab, 'ctx:0', legal, tick=10, episodic_archive=arc_10)
        self.assertIsNotNone(ok_hab)
        self.assertEqual(ok_hab.recalled_episode_ids, ('ep-10',))

        # (d) Non-empty legal_acts without None rejected across all entrypoints; empty allowed.
        truncated = frozenset({Act('wait')})
        with self.assertRaisesRegex(HandoffError, 'include None'):
            AttentionReport('T1', 5, (), (), (), truncated)
        with self.assertRaisesRegex(HandoffError, 'include None'):
            surface_attention('T1', 5, (), truncated, sal, ProspectiveStore('T1'))
        with self.assertRaisesRegex(HandoffError, 'include None'):
            prepare_habit(hab, 'ctx:0', truncated)
        # Empty legal_acts (inactive entity) is allowed cleanly.
        empty_rep = surface_attention('T1', 5, (), frozenset(), sal, ProspectiveStore('T1'))
        self.assertEqual(empty_rep.legal_acts, frozenset())
        self.assertIsNone(prepare_habit(hab, 'ctx:0', frozenset()))

    def test_p1_6_strict_deserialization_contract(self):
        """P1-6 regression: all 4 decode_* functions reject non-str, malformed JSON, NaN/Infinity,
        duplicate keys, missing/extra keys, and wrong container types (e.g. "entries": {})
        with HandoffError."""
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

        # Specific regression: "entries": {} previously returned empty entries=() silently!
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
        # Extra unexpected key rejected.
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
            self.assertEqual(rep.captured_cues, ())
        finally:
            if added:
                sys.path.remove(str(_REPO_ROOT))

    def test_p2_3_internal_invariants_and_canonical_ordering(self):
        """P2-3 regressions:
        - ChannelSignal rejects strength != excitatory * (1 - inhibitory).
        - CueCapture, CommitmentTrigger, PreparedHabit cross-check declarative_recall vs
          recalled_episode_ids (and strictly ascending recalled_ticks).
        - ProspectiveCommitment.trigger_cues and AttentionReport.all_perceived_cues are
          canonically ordered regardless of input permutation."""
        # 1. ChannelSignal formula invariant.
        with self.assertRaises(HandoffError):
            ChannelSignal(
                'interoceptive_relief_cue', 'c0',
                strength=Fraction(1, 2),
                excitatory=Fraction(1, 2),
                inhibitory=Fraction(1, 2),  # product is 1/4, not 1/2!
                encounters=2,
            )
        valid_sig = ChannelSignal(
            'interoceptive_relief_cue', 'c0',
            strength=Fraction(1, 4),
            excitatory=Fraction(1, 2),
            inhibitory=Fraction(1, 2),
            encounters=2,
        )

        # 2. Cross-checks between declarative_recall and recalled_episode_ids.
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
        with self.assertRaises(HandoffError):
            PreparedHabit(
                'P2', 'ctx:0', Act('step', (1, 0)), Fraction(2, 3), 2, 0,
                recalled_episode_ids=(), declarative_recall='recalled',
            )
        with self.assertRaises(HandoffError):
            PreparedHabit(
                'P2', 'ctx:0', Act('step', (1, 0)), Fraction(2, 3), 2, 0,
                recalled_episode_ids=('ep-1',), declarative_recall='archive_not_queried',
            )

        # 3. Canonical ordering of trigger_cues & all_perceived_cues (input permutation invariant).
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
        # Direct AttentionReport rejects unsorted all_perceived_cues.
        with self.assertRaisesRegex(HandoffError, 'canonically ordered'):
            AttentionReport('P2', 5, (), (), cues_1, legal)
        # Whitespace-only labels rejected consistently with handoff.label(s).
        with self.assertRaises(HandoffError):
            PerceivedCue('   ', 'loc:1')
        with self.assertRaises(HandoffError):
            PerceivedCue('cue:a', '   ')
        with self.assertRaises(HandoffError):
            SalienceStore('   ')

    def test_ast_and_source_audit_zero_domain_nouns_zero_frame01_zero_permit_minting(self):
        """Static AST & source audit of salience.py enforcing D12 & Pitfall 8 boundaries."""
        src_path = _HERE / 'salience.py'
        source = src_path.read_text(encoding='utf-8')
        tree = ast.parse(source, filename=str(src_path))

        # 1. Zero retired Frame 01 imports and zero third-party packages.
        retired_modules = frozenset({
            'frame01', 'planning', 'experience', 'agenda', 'continuity', 'control', 'wiring',
        })
        allowed_roots = frozenset({'dataclasses', 'fractions', 'json', 'handoff'})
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
            'mint_cap', 'DecisionCap', 'OrthogonalCommit', 'MotorTrace', 'MatterDecision',
        })
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                self.assertNotIn(node.id, forbidden_symbols)
            elif isinstance(node, ast.Attribute):
                self.assertNotIn(node.attr, forbidden_symbols)


if __name__ == '__main__':
    unittest.main()
