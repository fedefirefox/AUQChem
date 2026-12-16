---
name: qc-workflow
description: The staged workflow and scientific gates for simulating ultrafast experiments (UV/X-ray pump-probe, attosecond transient absorption, photoionization) with quantum chemistry and quantum/nonadiabatic dynamics, using OpenMolcas, SHARC, MCTDH, UKRmol+ and PySCF on S3DF. Use it whenever planning a new simulation, choosing methods, designing benchmarks and smoke tests, gating production runs, analysing ensembles against measured data, or writing up results. It gives the observable spec, the method decision tree (incl. solvated systems, embedding and the electron-binding gate for multiply charged anions), the benchmark and smoke-test protocol (cost tests, SA-stability, measured-reference rule), the agent-conduct checklist (gate tables, status claims with evidence, launch requests, cost-to-finish, bounded waits, batched user actions, cancelling dropped models, audits), the blind-prediction protocol, UED notes (IAM forward model), project accounting (AI tokens/$/agent hours and polling cache-rewrite cost with ai_session_cost.py), the cross-project lessons learnt and the reporting checklist. To pick the right per-code skill for a task, the auqchem router comes first.
---
# Quantum chemistry and dynamics for ultrafast experiments: the workflow

This is the root of **AUQChem** (Agentic Ultrafast Quantum Chemistry), a skill tree that grew out of real production projects on S3DF, described as worked examples (A and E anonymized; B, C and D built on published cases; methods and lessons only, no unpublished results):
- **Example A:** core–valence transition dipoles of an aromatic molecule.
- **Example B:** a published core-hole-coherence + TR-XPS case reproduced with open codes (exact grid, Renormalizer, Dyson + Coulomb-wave dipoles).
- **Example C:** a retrospectively blinded prediction of a published community challenge (UV photochemistry probed by ultrafast electron diffraction; XMS-CASPT2 surface hopping).
- **Example D:** a published N2 KLL normal-Auger spectrum reproduced with OpenMolcas + AugerOca ([auger](../auger/SKILL.md)).
- **Example E:** inner-shell photoionization dipoles (UKRmol+; in [ukrmolplus](../ukrmolplus/references/case_saturated_hydrocarbon_C1s.md)).

Later projects (a hydrated transition-metal anion at the metal L-edge, a thio-nucleobase at the S L-edges) contributed lessons, cited generically.

The method is generic: **define the observable, choose and benchmark the method, smoke-test one trajectory, gate, run the ensemble, analyse against the measurement exactly as it was processed, report.**

## Skill tree
| Skill | Use it for |
|---|---|
| [auqchem](../auqchem/SKILL.md) | Router: picks the skill(s) and their order for a task |
| **qc-workflow** (this one) | Planning, gates, benchmarks, smoke tests, lessons, reporting, literature |
| [openmolcas](../openmolcas/SKILL.md) | CASSCF/(X)MS-CASPT2, RASSI spin–orbit, core-hole RASSCF/HEXS, convergence remedies |
| [sharc](../sharc/SKILL.md) | Surface-hopping dynamics: coherent broadband launch, keywords, SHARC 4.1 bugs, ensembles |
| [mctdh](../mctdh/SKILL.md) | Wavepacket dynamics in vibronic-coupling models, incl. core-excited states and core-hole coherence (validated on one published case with open codes, Example B) |
| [xray-spectroscopy](../xray-spectroscopy/SKILL.md) | K- and L-edge spectra along trajectories, RIXS/PFY, line assignment, orientation/polarization, density/ELF analysis |
| [ukrmolplus](../ukrmolplus/SKILL.md) | R-matrix photoionization/scattering, continuum dipoles for TDSE |
| [pyscf](../pyscf/SKILL.md) | Fast prototyping, integrals/orbitals, cross-checks; compiled-package pitfalls on AMD |
| [hpc-s3df](../hpc-s3df/SKILL.md) | Slurm on S3DF: launch/status design, accounts and pools, core guard, storage |
| [case-studies](../case-studies/SKILL.md) | Anonymized worked examples: pipelines, decisions, what failed and how it was fixed |
| [hostility-review](../hostility-review/SKILL.md) | The critical check: an independent read-only review before a launch request, a "done" claim, a delivery or a release |

## Golden rules (validated across the projects)
1. **Start from the measured observable**, not from the code. Write down the pump spectrum, polarization geometry, probe windows, instrument response, the experiment's time-zero convention and how the data were processed. Every comparison must use exactly that processing. [validated]
2. **Benchmark only what can change a decision; gate the launch only on what protects the ensemble.** Measurements come first.
   - Before any benchmark, write down three things: the decision it can change, the pass criterion, the action on FAIL. If no decision depends on it, don't let it delay the launch: run it next to production as a report item when it adds understanding at small cost.
   - **Minimum launch gate** (usually ≤ 1 day):
     - FC energetics of the pumped and lower states vs measurement or a high-level reference;
     - the UV band from a Wigner ensemble → pump shift (plus the atomic SOC splitting if SOC drives the physics);
     - the smoke test (rule 3).
   - **Everything else runs alongside production** (or not at all):
     - a second electronic-structure level;
     - a new node type (production's step 0 = the initial condition's single point checks it for free);
     - methods needed only later in a trajectory (e.g. a ground-state continuation);
     - the observable's own benchmarks (needed before analysis, not before launch);
     - diagnosing a problem that is already solved.
   - A check that would delay the launch by more than a few hours goes to the user with its cost, not into the queue silently.
   - **Time one real item before any array or estimate** (the smallest real snapshot, incl. the full-SO variant of a probe; every phase of a long job, incl. the last one): budget = per-item cost × items ≤ the limit with a 3× margin. Unmeasured probe arrays and an unbudgeted final XMS coupling phase each lost ≈ 1–3k core-h. [general guidance, Nov 2026]
   - **Every benchmark states what it is compared with, and shows it.**
     - For a measurement: the sample and phase, the technique and detection, resolution and calibration, the units, and raw vs digitized data.
     - For earlier theory: the method, basis, active space and any applied shifts.
     - The reference curve goes on the same axis as the result. Reference *energies* drawn as lines are not a benchmark.
     - The same species and charge state as the experiment (a neutral model is not a cation transient), and the same observable (detection mode).
     - **Enforce it in code:** benchmark and figure scripts take the reference as a required input and refuse, or stamp "NO MEASURED REFERENCE"; the rule alone was broken three more times. [user rule, 21 Nov 2026; enforcement: general guidance]
     - Checklist: [benchmarking_and_smoke_tests.md](references/benchmarking_and_smoke_tests.md) §B.
   - Tiers and examples: [benchmarking_and_smoke_tests.md](references/benchmarking_and_smoke_tests.md). [validated; lesson: a blind-prediction project lost most of a day to post-decision checks that changed nothing]
3. **Smoke tests before any ensemble**: one fully checked trajectory plus 3–4 short ones (30–60 fs) from different initial conditions, chosen to cover the regions where the electronic structure may change character. Add more when these fail or when the chemistry has more regions of concern (community guide: up to about 10). The fully checked one must pass all of:
   - step 0 equals the prepared state;
   - the step 0→1 overlaps are consistent;
   - energy is conserved;
   - no state leaves the manifold;
   - the observable mapping is OK at every delay.

   A gate in the launcher enforces this. [validated: caught a scrambled first step in 21 trajectories] **Dynamics gate vs probe gate:** when the geometry and the wavefunction file (JobMix) are kept at every observable step, a probe-mapping failure can be fixed later in the analysis, so it blocks the analysis, not the dynamics launch; the first four checks block the launch. [validated 22 Nov 2026, a thio-nucleobase project]
4. **Never shift theory in time to match the experiment.** Computed t = 0 is the pump centre. Only the measured axis carries the experiment's own convention. Alignment, if shown at all, is opt-in and labelled. [validated, user rule]
   - If the experimentalist asks to recalibrate the *measured* time zero against the theory:
     - fit one shift of the measured delays (χ² of the rises with one free factor per probe window, sweep bootstrap);
     - apply it to every measured product;
     - report how it depends on the fit range. When the computed rises are faster than the measured ones, a shift aligns the half-rises, not the onsets.
   - Per-window amplitude factors on the window traces are fine when they are fitted and printed in the legend; maps use one factor. [validated]
   - **Energy shifts in figures:** at most one global, labelled shift, fitted on named bands; always show the unshifted curve; never use a shifted model to set the pump or the dynamics. [validated 21 Nov 2026, a hydrated transition-metal anion project; user rule]
5. **Ensembles are averaged per time step over the trajectories that exist**, always shown with N(t). Watch for survivorship jumps, and compare with a fixed-set average. [validated]
6. **Validate every decomposition**: the parts must add back up to the total (< 2 %). Label spectral lines by physics you can compute, e.g. the transition-dipole direction, not by a fragile orbital picture. [validated]
7. **Report uncertainty honestly:**
   - bootstrap over trajectories, and over sweeps for the measurement;
   - add systematic bands (broadening, energy shift, pump shift);
   - fit measured and computed traces in the same window with the same model. [validated]
8. **Run it as automated, restartable stages.**
   - Each stage has a **scientific gate** (this skill).
   - The **cluster gates** are in [hpc-s3df](../hpc-s3df/SKILL.md): launch/status design, accounts and core caps, duplicate and stale-job checks, completeness audit, archiving.
   [validated]
9. **Fix the flagged item first and deliver it; explain the physics; never delete user data.** If you see a wider problem or a better analysis, say so in one line and do it too when it clearly serves the goal and is cheap and reversible (keep the original version; never change measured-data processing without its owner); put multi-step shell actions for the user in one `commandNOW.sh`. [validated: working with users]
10. **Every figure must be fast to recreate.**
    - Cache the expensive intermediates a figure is built from (per-trajectory observable maps, ensemble means) under `analysis/figures/data/`, keyed on their inputs, so that only new data are recomputed.
    - Save the plotted arrays next to every figure (`<figure>_data.npz`).
    - A display change (normalization, colours, layout) must never trigger a recompute from raw QC output. [user rule; validated: a normalization tweak had rebuilt a 50-trajectory ensemble from scratch three times]
11. **Blind predictions: freeze before you look, and never steer by the answer.**
    - Seal the published result; disclose that an LLM's training data may contain it.
    - Preregister decision rules, including the trajectory stop policy for solution switches.
    - When the user lifts the blinding, freeze first (tag + rules for every open decision), then open.
    - Report the blind and the post-unblinding version from one dataset.
    - Fix any ranking score before the data are complete; never stop or extend trajectories because the comparison looks good.
    → [blind_prediction_protocol.md](references/blind_prediction_protocol.md) [validated, Example C]
12. **Report against the gates, ask with evidence, wait cheaply.** Every stage report is a gate table (skill, gate, PASS/FAIL/OPEN/WAIVED, evidence file); "done" counts only outputs that passed their gate; no production request while the launch gate is open, and every request carries a cost-to-finish sheet; cancel the jobs of a dropped model in the same commandNOW; no single wait longer than ~5 min (prompt-cache lifetime); batch the user's actions. → [agent_conduct_checklist.md](references/agent_conduct_checklist.md) [general guidance from measured losses, Nov 2026]
    - With the job layer (hpc-s3df `auqjob`): the cost test ends in `est_h`/`phases` (incl. the last phase) in `config/stages.ini`; "done" = `auqjob status` gate PASS; a model decision = `auqjob retire` + the guarded cancels in the same commandNOW; `auqjob audit --all-projects` at each milestone; waits via `auqjob wait --max 270` or a background `auqjob watch`.

## Standard procedure (gates in **bold**)
1. **Observable spec.** Write a one-page spec: experiment, processing, windows, IRF, polarization, time zero, target quantities with their measured uncertainty. → [best_practice_workflow.md](references/best_practice_workflow.md)
2. **Method choice.** Use the decision tree in [method_selection.md](references/method_selection.md): electronic structure (CAS/RAS, CASPT2, TDDFT/ADC/EOM-CC with CVS), dynamics (surface hopping vs MCTDH vs vMCG), continuum (UKRmol+), environment. **Solution or an anion: the electron-binding gate first** → [environment_embedding_and_anions.md](references/environment_embedding_and_anions.md).
3. **Benchmarks**, tier 1 only before the launch (rule 2), each with its decision and pass criterion. → [benchmarking_and_smoke_tests.md](references/benchmarking_and_smoke_tests.md). Include the SA-size stability of the pump-window states. **Gate: tier 1 PASS, or a documented decision.** Tier 2 runs alongside production.
4. **Smoke test.** One trajectory of about 30 fs with the full observable at every step. **Gate: step-0, step-1, energy and overlap checks PASS** for the dynamics launch; the mapping check gates the analysis (rule 3). The launcher refuses the ensemble otherwise; `--force "<reason>"` overrides and is logged in the report.
5. **Ensemble design.**
   - importance-sampled initial conditions and orientations from the pump spectrum;
   - N from a statistical estimate: σ per trajectory of the target quantity / √N_eff. N_eff comes from the importance weights; a few tens is typical;
   - the state set from the pump-window populations plus a buffer state (not from a handoff's assumption);
   - run to the observable's window first, extend later;
   - a cost-to-finish sheet (measured vs extrapolated) goes with the production request.
6. **Production monitoring.**
   - status page;
   - energy guard (choose the window from the literature range, 0.2–0.5 eV);
   - QM-failure remedies (reruns with looser thresholds);
   - interim observable jobs so running trajectories appear in the figures.
7. **Analysis.**
   - per-time averaging, survivorship checks;
   - orientation scenarios (pump ∥ probe = the experiment);
   - decompositions validated to < 2 %;
   - physical interpretation (densities, ELF basins, unpaired electrons);
   - results in the default folder (or the project's own layout): `analysis/<MOL>_results.ipynb` + numbered `analysis/figures/` (PNG + PDF + CSV), written automatically by each stage. → [project_layout.md](references/project_layout.md)
8. **Report.** Use [reporting_checklist.md](references/reporting_checklist.md), plus the community checklist (§6 of Prlj et al., *LiveCoMS* 7, 4157 (2026), arXiv:2508.05263), plus a "validity and limitations" paragraph. → [theory_notes.md](references/theory_notes.md)

## Pitfalls that cost us days
See [lessons_learnt.md](references/lessons_learnt.md). The top five:
- **SHARC 4.1 builds** had uninitialized control fields (no hopping, a hang) → a patched binary, and keyword tests before use.
- **SHARC's step-0 "samestep" restart** double-applied state phases and scrambled the launched superposition at 0.2 fs.
- **Analysis jobs chained `afterok` on 150 fs dynamics** hid all running trajectories for days → interim observable jobs.
- **Slurm copies batch scripts at submission**, so put logic that must change later in code that is read at run time.
- **Fitting or displaying the measurement differently from the experimentalist's own processing** destroyed trust → the primary comparison reproduces the slides exactly; extra views are labelled.

## Scripts [tested 23 Nov 2026: self-tests]
Usage, outputs and pitfalls: [references/scripts_qc-workflow.md](references/scripts_qc-workflow.md). Each tool has a `selftest` (or `test`) mode.
- [scripts/ai_session_cost.py](scripts/ai_session_cost.py) `report | selftest`: tokens, $, agent-active hours and cache re-writes after idle gaps, from the local agent transcripts, priced from a dated price file you verify (`ai_prices.example.json`). The project accounting method ([project_layout.md](references/project_layout.md)); earlier ad-hoc reports used stale prices (≈ 38 % too high).
- [scripts/ued_iam.py](scripts/ued_iam.py) `static | traj | test`: IAM forward model for UED (ΔsM, ΔPDF, dI/I) from trajectories; scattering amplitudes come from your own tables (none shipped).
- [scripts/pdf_vector_curve.py](scripts/pdf_vector_curve.py) `selftest`: published curves read exactly from the vector paths of a PDF figure (tick calibration, marker lines ignored); for raster figures use digitize_curve.py.
- [scripts/digitize_curve.py](scripts/digitize_curve.py) `frame | trace | selftest`: digitize published curves (frame and ticks, colour tracing, calibration residuals); never compare with a published figure by eye.
- Scripts of the other skills: [auqchem/references/maintainer_guide.md](../auqchem/references/maintainer_guide.md) (index).

## References in this skill
- [references/playbooks/](references/playbooks/README.md): best practice per study type (gas-phase SHARC photodynamics, solvated static spectroscopy, dynamics in solution / QM/MM): decision sequence, gates, defaults, costs, failures
- [best_practice_workflow.md](references/best_practice_workflow.md): the staged workflow in detail
- [project_layout.md](references/project_layout.md): the standard project folder and results folder (figures, notebook, status, commandNOW)
- [method_selection.md](references/method_selection.md): decision trees for electronic structure, dynamics and continuum
- [benchmarking_and_smoke_tests.md](references/benchmarking_and_smoke_tests.md): what to benchmark, pass criteria, smoke-test checks
- [lessons_learnt.md](references/lessons_learnt.md): cross-project lessons (science, HPC, working with experimentalists, measured-data statistics)
- [agent_conduct_checklist.md](references/agent_conduct_checklist.md): status claims with evidence, gate tables, launch requests, cost sheets, figures, dropped models, waits, the user's time, audits
- [environment_embedding_and_anions.md](references/environment_embedding_and_anions.md): solvated systems, embedding ladder, Δ-corrections, the electron-binding gate for multiply charged anions, CT bands
- [reporting_checklist.md](references/reporting_checklist.md): what a paper or collaborator report must state
- [blind_prediction_protocol.md](references/blind_prediction_protocol.md): blind and retrospectively blinded predictions: sealing, amendments, preregistration, freeze, two versions, pre-registered scores, digitising references
- [extensions.md](references/extensions.md): other codes and methods, and how they would plug in (incl. UED settings)
- [theory_notes.md](references/theory_notes.md): what recent perspectives recommend (JCP 165, 040401; arXiv:2508.05263; others)
- [literature.md](references/literature.md): a verified reading list by topic
- [scripts_qc-workflow.md](references/scripts_qc-workflow.md): the bundled tools (cost accounting, UED IAM, digitizing)
