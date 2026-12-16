# AUQChem: Agentic Ultrafast Quantum Chemistry — 1.5

*Developed by Federico Vismarra, SLAC National Accelerator Laboratory, 2026. Copyright (c) 2026, The Board of Trustees
of the Leland Stanford Junior University, through SLAC National Accelerator Laboratory (subject to receipt of any
required approvals from the U.S. Dept. of Energy). All rights reserved. Apache-2.0 (see `LICENSE`, `NOTICE`; cite
with `CITATION.cff`).*

A skill tree for simulating ultrafast experiments with quantum chemistry and dynamics, written as
[Claude Code](https://claude.com/claude-code) *skills* (an AI assistant loads the relevant part on demand) and as plain
Markdown that people can read directly:
- UV/X-ray transient absorption, K- and L-edge spectroscopy, RIXS/PFY, photoionization and (TR-)XPS, UED;
- **OpenMolcas**, **SHARC**, MCTDH-type wavepacket engines, **UKRmol+** and **PySCF**;
- a tested **job layer** (`auqjob`) for running and supervising campaigns on a Slurm cluster (S3DF examples);
- about 90 generic, self-tested tools that complement these codes (X-ray snapshot bridges, Dyson/Coulomb-wave dipoles,
  TR-XPS signals, energy guards, core-hole gates, a RASSI `.h5` reader, an AI-session cost tool, …).

The content comes from production projects (Nov–Dec 2026). The skills describe them through worked examples that hold
methods and lessons; `examples/` adds the replication of the AUQChem paper's four challenges, with prompt series, final
plots and final CSVs ([examples/README.md](examples/README.md)). The worked examples:
- **Example B:** core–valence transition dipoles at a fixed geometry;
- **Example C:** inner-shell photoionization dipoles with UKRmol+ (in `skills/ukrmolplus/references/`);
- **Example D:** a published core-hole-coherence + TR-XPS case reproduced with open codes;
- **Example E:** a retrospectively blinded prediction built on a published community challenge;
- **Example F:** a published N2 KLL normal-Auger spectrum reproduced with OpenMolcas + AugerOca;

plus the community best-practice literature (`skills/qc-workflow/references/literature.md`).

## Principles
1. **Free by default.** Every pipeline runs on free software. Restricted or commercial codes are optional and never needed for a step.
2. **Guidance, not a cage.** The skills hold validated defaults and lessons, not a fence. The assistant may go beyond the
   request when that serves the goal (a better method, an extra check, a wider analysis); it says so, keeps the original
   deliverable, and asks first only for costly, irreversible or shared-resource steps or when a project rule applies.
3. **Gates are evidence requirements, not permission walls.** A gate passes with evidence or is waived with a written
   reason (`--force "<reason>"` in the tools), which goes into the report.
4. **Lessons carry their evidence** ([validated <date, case>], [literature], [general guidance]); when your case differs, test the rule rather than obey it.
5. **Deviations are reported, not hidden.**
6. **Hard limits:** never route around a safety or permission block; never delete or overwrite user data; never shift
   theory to fit the measurement; never let a published answer steer a blind prediction; never claim "done" without the gate evidence.

## Requirements (all free)
- Required for the full pipelines: OpenMolcas (LGPL-2.1), SHARC 4.1 (GPL-3.0, with the patches in `patches/sharc/`),
  PySCF (Apache-2.0), UKRmol+ (GPL-3.0), Renormalizer (Apache-2.0), Python ≥ 3.8 with numpy/scipy/h5py (BSD).
- BLAS: Intel MKL (free of charge, ISSL) or OpenBLAS built with ILP64. Environments: conda-forge (Miniforge/micromamba),
  not the Anaconda defaults channel.
- The job layer and most tools need only the Python standard library and bash.
- **Optional, licence-restricted:** Heidelberg MCTDH and Quantics (on request), ePolyScat (benchmarks), ELSEPA (UED
  amplitudes). **Optional, commercial:** Gaussian, Molpro, Q-Chem, ORCA. No step requires them; the free route comes first.

## The tree
```
skills/
├── auqchem/              START HERE: the router (task → skills, chains) + principles; maintainer guide
├── qc-workflow/          staged workflow and gates, method choice, benchmarks + smoke tests, lessons, agent-conduct
│                         checklist, environment/embedding, blind-prediction protocol, reporting; AI session cost tool
├── openmolcas/           CASSCF/XMS-CASPT2, RASSI spin–orbit, core holes (K and L), remedies; run wrapper, core-hole gate
├── sharc/                surface hopping: launch, keywords, SHARC 4.1 bugs, energy guard, step-0/1 checks, runner template
├── mctdh/                wavepacket dynamics with open engines; core-hole coherence + TR-XPS (detection layer)
├── xray-spectroscopy/    K/L-edge along trajectories, RIXS/PFY, assignment, polarization; snapshot XAS bridge
├── auger/                normal Auger spectra after 1s ionization (OpenMolcas + AugerOca): KEs, OCA widths, assignment, spectrum
├── ukrmolplus/           R-matrix photoionization; Dyson + Coulomb-wave dipoles; ukrphase library
├── pyscf/                prototyping and cross-checks; compiled-package pitfalls
├── hpc-s3df/             cluster practice and the auqjob job layer (submit, guard, job wrapper, status/audit, commandNOW)
├── case-studies/         worked projects (Examples B, D, E, F) with numbers, decisions and failures
└── hostility-review/     the critical check: independent read-only review before a launch request, "done", a
                          delivery or a release; QC checks, failure-pattern ledger, CLEAN / FINDINGS REMAIN / INCONCLUSIVE
lib/auqlib/               shared Python: RASSI/RASSCF .h5 reader, orbital files, SHARC I/O, GTOs, XAS math
patches/                  SHARC 4.1 (GPL-3.0) and OpenMolcas (LGPL-2.1) fixes as patch files, with build notes
tests/                    run_all.sh + registry.d/ (every tool's self-test), integration tests
docs/                     release notes (RELEASE_x.y.md: what changed, tests, regressions, known limits)
reported-bugs/            bugs found in the open-source codes AUQChem uses: one folder per program, one file per bug, upstream status
examples/                 replication of the AUQChem paper's challenges: prompt series, final plots and CSVs, checker
```
Each skill has a short `SKILL.md` (when to use, golden rules, procedure with gates, pitfalls, scripts, references);
details live in `references/`; tools live in `scripts/` with a header docstring and a `selftest`.
**Taking over the tree (AI or person):** read `skills/auqchem/references/maintainer_guide.md` first.

## The job layer in one paragraph
`skills/hpc-s3df/scripts/auqjob/` is one component with clear parts, so failures can be located and fixed: a site file
(`site.conf`, the only place for site facts), a per-project stage manifest (`config/stages.ini`: wall-time estimate,
restartability, gate, version), a JSONL job ledger, a scheduler shim that works with local Slurm, over ssh to a login
node, or in relay mode (blocked actions are written into a `commandNOW.sh` for the user, never routed around), `submit`
(always held, duplicate- and array-limit-safe, wall-time budgeted), the core-sharing `guard` service
(restartability-aware), a job wrapper (heartbeat, progress-based stall handling, never SIGSTOP), `status`/`audit`
("done" only with a gate PASS), and a versioned, run-once `commandNOW` generator. `references/auqjob.md` has the
fix-it map (symptom → log → component). Run `auqjob selftest` (mock Slurm, 87 regression tests).

## Install
**From a shared path** (no copy; everyone sees updates after `plugin update`):
```bash
claude plugin marketplace add <shared-path>/AUQChem
claude plugin install auqchem@auqchem
claude plugin marketplace update auqchem && claude plugin update auqchem@auqchem    # later, to update
```
**From GitHub:** `claude plugin marketplace add fedefirefox/AUQChem`, then install as above.
The skills appear as `auqchem:qc-workflow`, `auqchem:openmolcas`, … (type `/auqchem:` to list them).
**Without the plugin system:** `ln -s <shared-path>/AUQChem/skills/qc-workflow ~/.claude/skills/qc-workflow`.
Use one route, not both: skill links next to the plugin load the same skills twice, and a link set made once does not
pick up skills added later.
Restart Claude Code after installing or updating.

## Using it
Ask naturally, e.g. "plan a SHARC simulation of a core-level transient absorption experiment after a UV pump", "which
benchmarks before production?", "check my smoke-test trajectory", "why are my jobs pending?", "what did this project
cost?", "hostile-review this before I ask for production". The router (`auqchem`) picks the skills and their order; you can also call any skill by name. Without an
assistant, start at `skills/auqchem/SKILL.md`, then `skills/qc-workflow/SKILL.md`.

Check a checkout: `AUQ_PY=<python with numpy/scipy/h5py> tests/run_all.sh` (tests that need OpenMolcas, SHARC or
UKRmol+ binaries are skipped by default; ENV = the installed compiled package cannot run on this CPU).

## Citing AUQChem
If you use AUQChem, please cite the paper:

> F. Vismarra et al., "Agentic ultrafast quantum chemistry on high-performance computing clusters",
> [arXiv:XXXX.XXXXX](https://arxiv.org/abs/XXXX.XXXXX) (2026). *(Placeholder: the arXiv identifier is added when the
> preprint is posted.)*

The software itself can be cited from [CITATION.cff](CITATION.cff) ("Cite this repository" on GitHub).

## Contributing
Everyone can download and use AUQChem. New skills, tools, lessons and fixes come in as pull requests, which the
maintainer reviews; the automatic checks run on every pull request. How to propose a change, the conventions for
skills and tools, and the privacy rules are in [CONTRIBUTING.md](CONTRIBUTING.md).

## Status (1.5.1, 15 Dec 2026)
| Part | Status |
|---|---|
| router, qc-workflow, openmolcas, sharc, xray-spectroscopy, case-studies | production-validated |
| hpc-s3df / auqjob | design from production failures; 87 mock-Slurm regression tests; live canaries and the guard cut-over are pending (references/auqjob.md) |
| mctdh | validated on two published cases with open codes: the N2O core-hole coherence (exact grid + Renormalizer) and, new in 1.5.0, the 4-mode pyrazine benchmark (exact, an MCTDH of our own, Renormalizer MPS and tree tensor networks), with 24-mode pyrazine runs against the published ML-MCTDH reference and their convergence status; Heidelberg package optional, not run |
| ukrmolplus | validated on one system (Example C) + the Dyson/Coulomb-wave route (Example D) |
| pyscf | partly validated |
| auger | new in 1.3.0: validated on one published case (N2 KLL vs Cryan 2012, Example F); 7 self-tested tools; K-shell only |
| hostility-review | new in 1.2.0, adapted from the author's draft; validated on two reviews (the 1.2.0 release, CLEAN after three rounds; a project's handoff package, bounded stop with two P1 disclosure failures caught); ledger of 50 confirmed patterns (rows 42–46 added with the auger skill, 47–50 with the 1.4.0 public release) ([docs/RELEASE_1.2.md](docs/RELEASE_1.2.md)) |
| paper examples | new in 1.4.1: the AUQChem paper's five cases in `examples/` (prompts per part, final plots and CSVs, `compare_results.py`), each checked against itself |
| release checks | new in 1.4.0, the first public release: `licence_check.py` (licence texts, NOTICE, SPDX tags, data sources) and `privacy_grep.sh --history`; publication from a fresh-root `public` branch ([docs/RELEASE_1.4.md](docs/RELEASE_1.4.md)) |
| tools | every shipped tool has a self-test; regressions against the production tools on real data are listed in `docs/RELEASE_1.0.md`; the 1.1 verification is in `docs/RELEASE_1.1.md` |
