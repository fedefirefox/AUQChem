---
name: case-studies
description: Worked examples A–E from S3DF projects, with pipelines, decisions, failures and fixes (methods and lessons only, no unpublished results). Anonymized production example A here, Example B, a published N2O core-hole-coherence + TR-XPS case reproduced with open codes (exact grid, Renormalizer, Dyson + Coulomb-wave dipoles; script order, bias audit, band-shape validation and theory ladder), Example C, built on a published community challenge, and Example D, a published N2 KLL normal-Auger spectrum reproduced with OpenMolcas + AugerOca (localized core hole, assignment by character, spectrum vs the measured curve, an integral-table defect found); Example E (UKRmol+ photoionization) lives in the ukrmolplus skill. Example A - valence + N 1s + O 1s states of an aromatic molecule at a fixed geometry, with the complete core-valence transition-dipole matrix from one RASSI, benchmarks, audit and orientation analysis. Example C - a retrospectively blinded agentic prediction of a published community challenge (UV photochemistry, ultrafast electron diffraction; XMS-CASPT2 surface hopping), with sealing, freeze-before-opening, frozen vs final versions and a pre-registered score. Use them as templates when starting a similar project, to reuse stage layouts, thresholds and timings, or to check whether a failure was already seen and how it was fixed.
---
# Case studies: worked examples

All ran on S3DF in November 2026, written up as **methods and lessons only**: no unpublished measured or computed results, and no people or account paths. One list, A–E:
- **Example A** (production, anonymized): valence + two-edge core states and the complete core–valence dipole matrix of an aromatic molecule at one geometry.
- **Example B** (published case, named): core-hole coherence + TR-XPS reproduced with open codes; validation numbers against the published curves only. Its generic scripts sit in the mctdh, openmolcas, ukrmolplus and qc-workflow skills.
- **Example C** (built on a published community challenge, not anonymized): a retrospectively blinded prediction. The challenge papers are cited in [qc-workflow literature.md](../qc-workflow/references/literature.md); only the methods, decisions and lessons are here, none of the prediction's results. The protocol it produced is in qc-workflow.
- **Example D** (published case, named): the N2 KLL normal Auger spectrum vs Cryan et al. 2012 with the [auger](../auger/SKILL.md) skill; validation numbers against the published spectrum and line table. Replicable as [examples/n2_kll_auger](../../examples/n2_kll_auger/README.md).
- **Example E** (production, anonymized): inner-shell photoionization dipoles with UKRmol+. It lives in the ukrmolplus skill: [case_saturated_hydrocarbon_C1s.md](../ukrmolplus/references/case_saturated_hydrocarbon_C1s.md).
- The project trees themselves are not public. The placeholder `<projectA>/` names Example A's root; generic, tested versions of the reusable tools are in the skills' `scripts/` folders.
- Lessons from later projects (a thio-nucleobase at the S L-edges, a hydrated transition-metal anion) are folded into the skills, not written up as examples.

**Status tags:**
- **[validated <date>]**: production.
- **[test-model]**: test model.
- **[sandbox-tested] / [mock]**: fake programs.
- **[pending]**: unconfirmed.

**Acronyms:**
- SO-XMS-CASPT2: spin–orbit extended multistate CASPT2.
- RASSI: RAS state interaction.
- ATAS: attosecond transient absorption.
- FC: Franck–Condon.
- NTO: natural transition orbital.
- IC: initial condition.

## When to use / when not
- **Use:**
  - starting a new pump–probe simulation (dynamics + X-ray observable) or a fixed-geometry core–valence dipole calculation;
  - estimating cost;
  - choosing what to benchmark;
  - checking whether a failure mode is known;
  - showing collaborators what a complete deliverable looks like.
- **Not here:** the generic how-to. Go to [qc-workflow](../qc-workflow/SKILL.md) (plan and gates), [openmolcas](../openmolcas/SKILL.md), [sharc](../sharc/SKILL.md), [xray-spectroscopy](../xray-spectroscopy/SKILL.md), [hpc-s3df](../hpc-s3df/SKILL.md).

## Golden rules (what transferred across AUQChem's projects)
1. **Benchmark the electronic structure against measurements and literature before any production.**
   - An old ECP setup had ~100× too small SOC.
   - A maximum-based pump shift picked the wrong band. [validated 12 Nov 2026]
2. **Do the FC analysis first:** state characters, the observable for every state, and line assignments. It tells you which measured features need nuclear motion, so the trajectories become a test. [validated 12 Nov 2026]
3. **One smoke-test unit (trajectory or 3+3+3-root feasibility run), checked step by step, before scaling up.** Gate the launcher on it. [validated 13–15 Nov 2026]
4. **Check every step that maps one representation onto another:** SHARC ctrl fields, step 0, step 1, sign recovery, mapping_ok, RASSI integrity and origin tests.
   - Every serious bug was a silent mapping or initialization error, not a crash. [validated 13–16 Nov 2026]
   - The per-step checks (ctrl fields, step 0, step 1, energy guard, overlap continuity, mapping) caught every serious bug before it reached a figure, except the step 0 → 1 trap, which led to the step-1 guard ([sharc step0_step1_checks.md](../sharc/references/step0_step1_checks.md)). [validated 13–16 Nov 2026]
5. **Define states by character, never by energy rank.** That explained a cross-group "discrepancy" without either result being wrong. [validated 16 Nov 2026]
6. **Prefer established, cited methods** (NTOs, importance sampling, EDC, Becke cells, TDELF, the Head-Gordon index, per-time ensembles), and validate every decomposition against its total. A new or better method is welcome when it is validated against an established one on the same data and reported as such. [validated]
7. **The primary comparison reproduces the experimentalists' processing and display exactly.** Their slides are the reference; labelled extra views are fine; theory is never shifted in time. [validated 14 Nov 2026]
8. **Automate and make everything restartable and cumulative.** Two commands + status, idempotent stages, interim analysis, finalize/archive per unit, `commandNOW.sh` for multi-step human actions. [validated] Earlier projects used project `launch.sh`/`status.sh` scripts and a project core guard; the shipped job layer replaces them (`config/stages.ini` + `auqjob submit | status | resume | finalize`, `auqjob guard`; [hpc-s3df](../hpc-s3df/SKILL.md)).
9. **When a bug is found, rerun the same inputs** (paired comparison) and keep a short incident table (what happened → fix → where documented). [validated 13–14 Nov 2026]
10. **Audit before extending:** classify results as trustworthy vs to-recalculate from existing files, with evidence and the cost of the fix. [validated 16 Nov 2026]

## Standard procedure (starting a new system from these templates)
1. **Copy the skeleton** of the closest example ([qc-workflow project_layout.md](../qc-workflow/references/project_layout.md)): `config/` (`stages.ini` from hpc-s3df `templates/stages.ini.example`), `slurm/` (templates: hpc-s3df `stage_array.slurm`, openmolcas `molcas_array.slurm`, sharc `run_trajectory.slurm`), `tools/`, `analysis/`, `tests/`. Adapt basis, active space, roots, windows, experiment product paths, polarization geometry, time-axis convention.
   - Gate: mock tests pass in a sandbox *copy*.
2. **Run the benchmark chain** (`auqjob submit <benchmark stage>`; earlier projects used `./launch.sh benchmarks`) and compare each benchmark with experiment/literature.
   - Gate: the pass criteria of [qc-workflow](../qc-workflow/SKILL.md), written down before running.
3. **FC analysis** (an earlier project's `fc_states.py` and `kedge_lines.py` are pattern, not shipped; the building blocks are `lib/auqlib/molcas_h5.py` `nto()` / `state_table(character=...)` and `xas_bridge.py`). Write the expected physics into TO_LAUNCH.md.
   - Gate: every measured feature is explained or flagged as "needs motion".
4. **Smoke test:** one trajectory to the observable window, or a small-root feasibility RASSI.
   - Gate: step 0/1, energy, overlaps, mapping (sharc `check_step0.py`, `check_step1.py`, `traj_guard.py`; xray `xas_bridge.py analyze`) or the integrity checks (openmolcas `core_hole_gate.py`); `auqjob status` shows the stage gate.
5. **Scale up behind the cluster gates** of [hpc-s3df](../hpc-s3df/SKILL.md). Within the first hour, check the step-1 lines and the t = 0⁺ populations.
   - Report the scientific and cluster gates as one table (gate, PASS/FAIL/open, evidence file) and ask for production only when the launch gate has passed: [qc-workflow agent_conduct_checklist.md](../qc-workflow/references/agent_conduct_checklist.md).
6. **Analyse with the notebook template** (an earlier project's `analysis/build_notebook.py`: pattern, not shipped; figure style `xray-spectroscopy/scripts/figstyle.py`), on mock data first. Extend panels in place.
7. **Write METHOD.md** (level of theory, every shift and approximation), physics.md and an incident table. Add newly validated lessons to the matching skill.

## Pitfalls (seen in AUQChem's projects)
- **Trusting a check that passes at step 0** while the basis of step 1 is inconsistent (21 trajectories).
- **Using the unpatched SHARC 4.1 gfortran binary:** no hops, hangs, stale dipoles after restarts.
- **`gradcorrect tdm` with near-degenerate SO states:** force spikes.
- **Analysis chained `afterok` on multi-day dynamics:** biased interim figures.
- **Changing the display of measured data**, or losing a time-axis convention, when switching data sources.
- **Energy-ranked labels across bases, root windows or active spaces.**
- **Changing basis, relativity and integral approximation in one sensitivity variant.**
- **Environments built on the agent's sandbox interpreter;** WorkDirs in the 30 GB home.
- **Deleting a failed log on rerun;** retrying deterministic failures.

## References in this skill
- [references/example_A_core_valence_dipoles.md](references/example_A_core_valence_dipoles.md): Example A. Problem, gates G1–G5, deliverable schema, decisions, 21-item failure/fix table, validation/audit method, cost, references.
- [references/example_B_core_hole_coherence_open_codes.md](references/example_B_core_hole_coherence_open_codes.md): Example B. A published case reproduced with open codes: core-hole coherence + nuclear motion + TR-XPS.
  - Contents: the 10-step pipeline with the tool and why for each step, the script order, decisions, a failure/fix table, the bias-audit checklist for reproductions, the methods of the follow-up validation (measured band shapes, theory ladder, reference-equivalent surfaces), cost.
- [references/example_C_retrospective_blind_prediction.md](references/example_C_retrospective_blind_prediction.md): Example C. A retrospectively blinded agentic prediction of a published community challenge: a 13-stage pipeline with gates, a 14-item failure/fix table (solution switches, QM-remedy wrapper, colour-map digitisation, optional stopping, a dropped home-made score), what worked, cost. Protocol: [qc-workflow/references/blind_prediction_protocol.md](../qc-workflow/references/blind_prediction_protocol.md).
- [references/example_D_n2_kll_auger.md](references/example_D_n2_kll_auger.md): Example D. N2 KLL normal Auger vs a published measurement: pipeline with gates and costs, line and spectrum results, the decisions that mattered (localized hole, virtuals by character, robust lines, the integral table), failure/fix table.
- Example E (UKRmol+ C 1s photoionization dipoles): [ukrmolplus/references/case_saturated_hydrocarbon_C1s.md](../ukrmolplus/references/case_saturated_hydrocarbon_C1s.md).

## Related skills
- [qc-workflow](../qc-workflow/SKILL.md): the generic staged workflow, benchmarks, smoke tests, lessons.
- [openmolcas](../openmolcas/SKILL.md): electronic structure, core holes, RASSI, convergence remedies.
- [sharc](../sharc/SKILL.md): dynamics, bugs, launch checks, ensembles.
- [xray-spectroscopy](../xray-spectroscopy/SKILL.md): K-edge observables, assignment, orientation, ELF, figures.
- [hpc-s3df](../hpc-s3df/SKILL.md): Slurm, cluster gates, the auqjob job layer and core guard, storage.
- [pyscf](../pyscf/SKILL.md): DFT geometry and CVS-TDA benchmarks (Example A).
- [ukrmolplus](../ukrmolplus/SKILL.md): photoionization dipoles for related projects.
