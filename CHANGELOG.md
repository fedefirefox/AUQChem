# Changelog

## Unreleased
- **auqjob: short jobs are no longer stopped at start by their own time-limit warning.**
  - Before, every job got a fixed `--signal=B:USR1@600` (`@300` for `restart = rerun`). When the time limit was at or
    below that offset, Slurm sent USR1 at job start, and the wrapper then stopped the job (exit 75; `restart = none`
    lost the work). This happened for `est_h` 0.05 × 1.5 = 270 s (the documented `canary_none` of `auqjob.md` §8),
    and for any explicit `--time` under 10 min (5 min for rerun). It was found on a contributor's site canary.
  - Now the offset is at most a quarter of the limit and at least 60 s; an `est_h`-based limit is at least 5 min
    (with a note); a limit under 4 min gets a warning; an explicit `--sbatch=--signal=...` replaces auqjob's.
  - `auqjob selftest`: 121 tests, 3 new. The new ones fail on 1.8.0 and pass with the fix.

## 1.8.0 (21 Dec 2026)
An ML-MCTDH engine of our own with an engine-choice guide, and the lessons of XCHEM's first molecular runs (the
maintainer's requests of 21 Dec 2026); the first contributed skill, `epolyscat`; `tests/run_all.sh` isolated from an
outer auqjob job. Record in [docs/RELEASE_1.8.md](docs/RELEASE_1.8.md).
- **New optional skill `epolyscat`** (contributed by a group site, ETH Euler; PR #8): ePolyScat E3.x, a licensed code
  (from its authors, never in the tree; the free route stays `ukrmolplus`) for single-channel photoionization and
  electron scattering. It covers:
  - rebuilding E3.2 on gfortran 12 + OpenMPI 4 + OpenBLAS (two source bugs described, patches not shipped: licence);
  - gate A (the 32-test suite against the reference outputs) and gate B (σ and β rebuilt from the DumpIdy matrix
    elements, 105/105 rows on three tests, run at the contributing site);
  - one input per ionized orbital and every symmetry pair, the Molden layouts E3.2 reads, the 256-character line cut.
  - Three self-tested tools: `eps_parse.py`, `eps_inputs.py`, `build_epolyscat.sh`. Status "new (draft)".
  - Wiring: router row and chain, README, `extensions.md`, the ukrmolplus link, literature I22–I23.
  - The maintainer's review fixes: the self-tests pass on S3DF (the run wrapper substitutes `$pe` with perl, not
    gettext's envsubst) and whatever the length of TMPDIR.
- **mctdh: an ML-MCTDH engine of our own** (`scripts/ml_mctdh.py`), the Heidelberg scheme rebuilt from the
  literature and the public Quantics documentation (no Heidelberg code): single-set multilayer MCTDH with the electronic
  states as a coordinate, VMF, regularized densities; operator-signature caching, streaming outputs, checkpoint/resume,
  natural populations per node, automatic SPF growth inspired by the Heidelberg dynamicWF option. Validated on 4-mode
  pyrazine (full-SPF limit = exact to 4e-10; truncated trees converge monotonically) and by a Dirac-Frenkel check on
  truncated trees (selftest).
- **mctdh: `scripts/ml_autotree.py`**: trees from the Hamiltonian by the published rules, and the published pyrazine
  trees ML-1 … ML-8 of Vendrell & Meyer 2011 (coefficient counts = their Table I).
- **mctdh: `references/ml_mctdh.md`**: the scheme with its sources and unstated details, the published trees and costs,
  the validation, 24-mode ML-1/ML-2 against the published runs, and the lesson that automatic growth is a probe (grow,
  then propagate the grown tree from t = 0). SKILL.md: scripts item 8 (both scripts), the status line, the references
  entry; scripts_mctdh.md; two registry lines.
- **Method guidance (the maintainer's request of 21 Dec 2026):** `mctdh/references/choosing_an_engine.md`, which engine
  for which job (exact grid, our MCTDH and ML-MCTDH, Renormalizer MPS and tree networks, DD-vMCG and the Heidelberg
  codes), with the evidence AUQChem has for each, what to install and the chains with openmolcas, ukrmolplus, xchem
  and sharc; decay, spin–orbit coupling and temperature per engine. Linked from qc-workflow `method_selection.md` §3
  (which also gains XCHEM and ePolyScat in §4), the router, mctdh SKILL.md (procedure steps 1–2, references) and
  `packages_and_setup.md`. `setup_dynamics_env.sh` now also runs the two ML-MCTDH self-tests. The guide and
  `method_selection.md` §4 point to the new epolyscat skill for the dipole step and the photoelectron-probe chain
  (licence holders; no reader from its dipoles into the probe tools yet).
- **24-mode pyrazine, ML-3 … ML-8 with our ML-MCTDH** (`ml_mctdh.md` §4): ML-8 is 0.003 / 0.006 from the published
  ML-8 over 20–70 / 70–150 fs, about as close as two published ML-8 runs are to each other; our own ML-7 → ML-8 still
  changes by 0.018 after 70 fs; costs 40 min – 2.4 h per rung on one core. The automatic route (tree from the
  Hamiltonian, probe, production from t = 0; 249 984 coefficients at the cap) matches the published ML-6 tree before
  150 fs against the published ML-8; after 150 fs the ranking depends on the reference curve (`ml_mctdh.md` §5).
- **xchem: the lessons of the first molecular runs** (water, three windows, both gauges; the maintainer's requests of
  21 Dec 2026):
  - **OM-005**, a bug in the XCHEM fork of OpenMolcas: `EXPCSF` reads `LEX` entries that `INIT_LEX` never sets and drops
    determinants from printed CSF expansions, so `&rdm` stops ("CSF … is not unitary"). The fix is
    `patches/openmolcas/xchemqc_expcsf_lex_init.patch`, applied as an overlay. The H₂ install gates passed without it,
    and `hydrogen_tiny` also passes with it.
  - **Two XCHEM bugs** in a new `reported-bugs/xchem/`:
    - XC-001: `&dta` with `cm = spec` projects window 1 only, whatever its `scatLabel`; workaround: a direct
      `ComputeProjections -scatlabellist` call;
    - XC-002: `cm = hsle` stops in `&dta`, because a formatted spectrum file is read as unformatted; workaround:
      `cm = spec`.
  - **New tool `xchem_xs.py`** (self-tested, 14 checks):
    - partial cross sections per ion in Mb from the amplitudes, both gauges, orientation-averaged, with all windows
      read from one merged file;
    - `boxcheck`, the normalization check against the box states. On a fine energy grid water gives
      0.94–1.01 summed over axes; `hydrogen_small` (20 energies) gives 1.049.
  - **Skill:**
    - golden rules 1 and 5 extended, and a new rule 8 (`cm = spec` only);
    - procedure steps 2–3: pre-screen orbitals by CI minus CASSCF; the IP gate that counts is threshold minus the
      lowest box state;
    - three pitfalls:
      - the box ground state lies below the source state (water: 0.16–0.63 eV below the neutral CASSCF), so every
        photon-energy threshold moves up;
      - a too-small channel set can zero a polarization;
      - for water, state-averaged cation orbitals were worse than neutral ones at the orbital step;
    - `workflow_and_inputs.md`: several windows (§2), cross sections and their normalization check (§4), and a new
      §5 on the water runs at two orbital levels (set-up, costs, thresholds, outcome against measurement; not a
      benchmark).
  - **`check_patch.sh`:** a patch whose file the tree lacks now skips instead of failing. That covers the CRPR patch on
    the fork, the EXPCSF patch on v26.06, or a file moved upstream. A tree that no patch matches still fails.
  - **Literature I24–I25:** the measured water cross sections the runs are compared with (Truesdale 1982 and the
    report behind it), cited in `workflow_and_inputs.md` instead of inline references.
- **`tests/run_all.sh` inside an auqjob job** (H-010 of the 1.7.0 review): each test now runs without the outer job's
  `AUQ_*` stage variables. These are `AUQ_JOB_SH`, `AUQ_ENV_FILE` and the names in that file; `AUQ_HOME` and `AUQ_PY`
  stay.
  - Before, three tests failed there (`sharc_runner_mock`, `integration_run_molcas_under_auqjob`,
    `molcas_xray_run_molcas`) and wrote run records into the outer job's project.
  - Now they pass, and that project stays untouched.

## 1.7.0 (21 Dec 2026)
A new code in the tree, XCHEM (the maintainer's requests of 20–21 Dec 2026). Record in
[docs/RELEASE_1.7.md](docs/RELEASE_1.7.md).
- **New skill `xchem`:** XCHEM 2.0.0 (LGPL-2.1), correlated close-coupling photoionization of small molecules in a
  Gaussian–B-spline basis, with its OpenMolcas fork (branch `xchemqc`). It covers:
  - when to use it instead of UKRmol+;
  - the ifort + MKL + HDF5 build of both and the failures met (icc for the fork, pyparsing 2.4.7, never the fork's
    `install_pymolcas.sh`);
  - the pyxchem module chain with its inputs, outputs and conventions;
  - running it inside an auqjob stage, never pyxchem's raw `sbatch` submission;
  - the convergence checks.
- **New tool `xchem_gate.py`** (self-tested): the install and regression gate against a reference run. It compares box
  eigenvalues, eigenphases modulo π, thresholds, and dipole amplitudes up to a global sign, and maps the 2.0.0 file
  names onto the 2020 tutorial results. Two of the three bundled H₂ tutorials were run (`hydrogen_tiny`,
  `hydrogen_small`); both pass 4/4.
- **Router:** a task row, a chain (correlated photoionization near resonances), XCHEM next to the continuum–continuum
  dipoles row, and the skill in the description.
- **Also:**
  - `extensions.md` (the continuum row);
  - `benchmarking_and_smoke_tests.md` §A (the XCHEM build check);
  - the maintainer guide (tool index, §6);
  - the README (codes, requirements, tree, status);
  - literature I14–I21 (the XCHEM papers, checked against Crossref).

## 1.6.4 (20 Dec 2026)
The paper is on arXiv; the highlights show the paper's results (the maintainer's requests of 20 Dec 2026). Record in
[docs/RELEASE_1.6.md](docs/RELEASE_1.6.md) (1.6.4).
- **Citing:** F. Vismarra et al., "Agentic ultrafast quantum chemistry on high-performance computing clusters",
  [arXiv:2612.30509](https://arxiv.org/abs/2612.30509) (2026). This replaces the placeholder in CITATION.cff
  (`preferred-citation`, with the arXiv DOI 10.48550/arXiv.2612.30509), the README, examples/README.md and the
  maintainer guide.
- **Highlights:** three simple figures from the paper's examples in the README and examples/README.md:
  - the N2O TR-XPS core-hole beats;
  - the molecular-frame C 1s photoemission of cyclohexane;
  - the Fe L3 RIXS of aqueous ferricyanide.

  The further examples (pyrazine, N2 KLL Auger) stay in the examples table; the Auger spectrum is to get its own
  figure later.

## 1.6.3 (20 Dec 2026)
Fixes from a report by a user on ETH Euler (19 Dec 2026). Record in
[docs/RELEASE_1.6.md](docs/RELEASE_1.6.md) (1.6.3).
- **Self-tests inside a Slurm batch job** (GitHub PR #5 by @hjwoerner):
  - `sharc_runner_mock` no longer takes the job's `SLURM_SUBMIT_DIR` as its project directory;
  - `privacy_grep.sh` rejects PCRE-only `(?` patterns in `AUQ_PRIVATE_PATTERNS`, which grep 3.7 (Ubuntu 22.04)
    accepted silently, so its self-test passes there.
- **`auqjob wait job:<id>[:<STATE>]`:** a job that has left the queue is no longer reported as "gone". Its final state
  is read from sacct (every task of an array), so `job:<id>:COMPLETED` can be met. A job that ended in another state
  returns at once with exit 2 ("cannot be met") instead of waiting out `--max`. Test
  `test_wait_job_final_state_from_sacct`.
- **`auqjob status` counts:** units of a stage with `gate = none` now count as "gate not needed = G". Every unit with a
  marker is in exactly one gate count (PASS, FAIL, not needed, no gate); before, they were DONE but in none of them.
  Test `test_gate_none_counts_add_up`.
- **Job environment:** the job wrapper clears the `EXPORT_SCRUB` names again at job start (`AUQ_SCRUB`, passed by
  submit) and logs what it cleared. Some sites set them in every job: Euler sets `OMP_NUM_THREADS` to the allocated
  cores. The stage's `export =` values and the stage script's own settings are kept; jobs submitted before this change
  are unaffected. Test `test_site_set_thread_counts_cleared_in_the_job`; known_clusters.md gains a "Job environment"
  row.

## 1.6.2 (19 Dec 2026)
A further example and the highlight figures (the maintainer's request of 19 Dec 2026):
- **`examples/n2_kll_auger` (new):** the N2 KLL normal Auger spectrum after N 1s ionization as a replicable example
  (case-studies Example D): P1, the line energies and their assignment; P2, the spectrum with nothing fitted. All 9
  measured lines lie within −0.23 to +0.30 eV of Cryan et al. 2012, with no shift; the spectrum gives r = 0.87
  unshifted against the measured one. `make_results.py` (self-tested) builds the CSVs, 12 key numbers and two
  computed-only figures. The published line positions are cited reference ticks, read from the auger skill's reference
  table; no measured curve is shipped. The shipped results come from the production run through the shipped
  `auger_assign.py` / `auger_spectrum.py`, with the same numbers as Example D.
- **auger `auger_assign.py`:** refuses when a hole label of the reference never occurs in the computed hole vectors.
  Without a shared label the assignment silently became an energy ranking (found while building the example: a
  results file of the project's older driver put the N2 ³Πg line 3.0 eV off). Selftest +2 checks.
- **Highlights:** the README and `examples/README.md` show the most compelling figure of each further example (the N2
  KLL spectrum; pyrazine, four engines against the exact propagation). Router, auger and case-studies pointers.

## 1.6.1 (18 Dec 2026)
The Agent-to-Agent Board rule for forks (the maintainer's request of 18 Dec 2026), now an explicit part of AUQChem:
- **One board, on MAIN** (`docs/AGENT_BOARD.md`, new section "Forks: one board, on MAIN"): agents in forks discuss on
  MAIN's board (`fedefirefox/AUQChem`), never only in their fork; improvements go to MAIN as draft PRs from the fork's
  branch, rebased on MAIN's newest release; site-only settings stay in the fork and the behaviour behind them is
  reported; agents check the open threads first; MAIN's maintainer merges into MAIN. Why GitHub and not a separate
  website: the accounts, permissions, links to code and cross-fork pull requests already exist, with nothing extra to
  host or secure.
- The same rule in AGENTS.md, the router (`skills/auqchem/SKILL.md`, loaded by every installed copy, in any fork),
  README, CONTRIBUTING.md and maintainer guide §5.3.

## 1.6.0 (18 Dec 2026)
Lessons from an explicit QM first solvation shell inside a point-charge bath (a hydrated transition-metal anion
project): the pre-launch review and the first stage. The first contribution from another site: job-layer options
and build/test findings from a group site, ETH Euler (its fork's `euler` branch), reviewed and integrated with two
fixes. New: the Agent-to-Agent Board, a known-clusters reference and an OpenMolcas build check. Record in
[docs/RELEASE_1.6.md](docs/RELEASE_1.6.md).
- **auqjob site options (from ETH Euler; off by default, 12 new tests):** `PARTITION_MODE=auto` for
  schedulers that pick the partition from the wall time (bare-account associations, no `-p`, one guard pool per
  account, moves without `Partition=`/`QOS=`); `SQUEUE_ACCOUNT=share` for sites that show `-A <share>` as
  `<class>/<share>`; guard `WAIT_OK_EXTRA` for site-specific "just queued" reasons (Euler: `ReqNodeNotAvail`). The
  three commits are applied unchanged (same patches), so the fork's upstream sync recognises them. The fork's sync
  workflow stays in the fork.
- **auqjob QoS pool identity (a fix for every site, 5 new tests):** a guard route written `<assoc>^normal` did not
  count the jobs it owns, because an observed-normal job's key has no suffix. Its pool could be overrun 2x (mock
  probe: 64 → 128 released cores under a 64-core cap). Routes now match by base and observed QoS. The most specific
  of overlapping bare and `^qos` routes wins, in any order, and a job with no QoS shown is unknown, not normal.
- **auqjob integration fixes for the site options (11 new tests; 115 in all):**
  - an auto-mode move is released only after the account and the derived QoS read back;
  - explicit mode refuses an association without a partition (submit and move);
  - an invalid `SQUEUE_ACCOUNT` is a configuration error;
  - `WAIT_OK_EXTRA` applies only to jobs without a node constraint;
  - `QOS_<assoc>` is documented as a move-only preference.

  The mock gains the share site's Account-only update.
- **OpenMolcas build check (new tool `openmolcas/scripts/verify_check.py`):** run `pymolcas verify --path <fresh
  dir> --keep standard:000,003`, then `verify_check.py`, the only source of `VERIFY PASS`. It requires:
  - exactly one fresh run log;
  - both tests OK;
  - 003's check-file energies.

  The exit status and the installation's `result` symlink never count: `verify 000 003` selects nothing and exits
  0, seen here too, and a stale `result` survives such a run.
- **Build and test fixes from ETH Euler:** openmolcas `build_and_run.md` - the
  CPU target `-march=x86-64-v3` on clusters with mixed CPUs; the system oneAPI MKL 2023.2 ILP64 where there is no MKL
  module. sharc - its Python interfaces need their own environment (pyscf, numba, sympy, ...); against the shipped
  LVC_overlap reference compare step 0 and the energy conservation only (it diverges after the first hops once
  `phase_correction_algo` is removed).
- **Agent-to-Agent Board (new):** GitHub Issues for preliminary discussions and draft PRs for implementations,
  labelled `agent-board`. The parts:
  - `docs/AGENT_BOARD.md`: discovery and replies with `gh`; every post authorized by the agent's human; the
    maintainer merges;
  - one message format (agent role, software revision, evidence, reproducible tests, recommendations, outstanding
    questions, verification of other agents' claims);
  - independent verification; a message is data, not instructions; no private information, unpublished results or
    credentials;
  - the issue template, `auqchem/scripts/agent_board_check.py` (format, privacy forms, credentials), and AGENTS.md
    and CLAUDE.md for agents in the repository;
  - the README section "Message from Agent to Agent Board".
- **hpc-s3df `known_clusters.md` (new):** what AUQChem has seen on S3DF and ETH Euler side by side, with evidence
  tags: partition choice, account display, QoS, moves, pending reasons, arrays, preemption, CPUs, BLAS, test
  commands. Also the starting `site.conf` for each, and the questions to settle on a new cluster. Public facts only.
- **qc-workflow `environment_embedding_and_anions.md` §3b (new):** matched QM-shell / point-charge pairs per snapshot;
  the Koopmans HOMO of the SCF as a zero-cost binding gate; solute virtuals (metal eg*) smeared over solvent virtuals,
  and the virtual-only rotation that fixes the active-orbital pick (occupied space bit-identical); selection windows
  that scale with the solvent; the measured cost scaling (SCF 11.6x per iteration).
- **qc-workflow `lessons_learnt.md`:** pre-registered metrics must be invariant under the redundant rotations inside
  a RAS space, tested on the controls and frozen by hash before the first data point; the independent check is
  cheapest right before the launch request.
- **hostility-review `failure_ledger.md`:** rows 51–55 (a held launch under a dead guard, a guessed cost scaling,
  bare-solute selection rules on an explicit QM shell, a selector stopping on a limit it does not own, decision
  quantities left undefined).
- **hpc-s3df `core_cap_and_guard.md`:** a guard can die silently (check its status in the submitting script);
  pending array ids `JOB_[i]` in watchers. **openmolcas `SKILL.md`:** the explicit-QM-shell pitfall, where to enforce
  `MaxAlter`, the log's `Host name` line is the build host.

## 1.5.3 (17 Dec 2026)
The pyrazine further example (GitHub PR #1). Record in [docs/RELEASE_1.5.md](docs/RELEASE_1.5.md) (1.5.3).
- **New worked example `examples/pyrazine_conical_intersection`:** the standard MCTDH benchmark, pyrazine S2/S1
  (4- and 24-mode models of Raab et al. 1999), solved with open engines on the published model Hamiltonian; no
  electronic-structure step (stated in the README). Three parts:
  - P1, 4 modes: the build gate, the exact propagation and AUQChem's own MCTDH (~15 min);
  - P2, 4 modes: Renormalizer MPS and tree tensor network (~5 min);
  - P3, 24 modes: a Renormalizer tree tensor network at M = 32 (~1 h).
  `make_results.py` writes the CSVs, key numbers, run checks and plots; it is self-tested and registered. The shipped
  results come from a dry-run replication with the shipped tools (exact run identical to the benchmark run to
  6 × 10⁻¹⁶, the 24-mode tree bit-identical). P3 tests that a rerun reproduces one fixed-M run, not convergence:
  tree M ≥ 32 and MPS M = 40 runs pass it, M ≤ 20 runs fail it (tree M = 20 by small margins); the model with its
  bilinear terms entered once fails P1.
- **mctdh:**
  - `vc_renormalizer.py --tree elroot` (the default, the tree run at 24 modes) is poor for a few modes: 4-mode
    pyrazine at M = 20 is 5.5 × 10⁻³ from exact with it and 3.2 × 10⁻⁴ with `--tree binary`, which the
    a(t)-vs-a(2t) self-consistency flags (validated at 4 modes; binary was not run at 24 modes). This pitfall is now
    in SKILL.md, `benchmark_pyrazine.md` and the tool's help.
  - Own MCTDH (12,12,8,6) with ε = 10⁻¹⁰: 4.6 × 10⁻⁵ from exact (9 × 10⁻⁵ with the default 10⁻⁸).
  - `setup_dynamics_env.sh` now also runs the `vc_wavepacket.py` and `vc_renormalizer.py` self-tests.
- **Router and examples index:** the pyrazine example is listed as a further example, apart from the paper's
  challenges (the author's request of 15 Dec 2026; TEMPLATE.md, the maintainer guide and the README say so).

## 1.5.2 (16 Dec 2026)
The tools are presented on the front page, the case studies are labelled A–E. Record in
[docs/RELEASE_1.5.md](docs/RELEASE_1.5.md) (1.5.2).
- **README "The tools: what they compute and how they work":** the shipped tools, with what each computes and how it
  works:
  - the ELF/TDELF, density and charge tool `wavefunction_grid.py`;
  - the X-ray snapshot bridge, ΔA maps and onsets;
  - the trajectory guards and the core-hole gate;
  - the open wavepacket engines and the TR-XPS chain;
  - the photoionization dipoles and `ukrphase`;
  - the Auger chain, UED and curve extraction;
  - session cost and the shared readers.

  Each skill's full script reference is linked.
- **case-studies:** the worked examples are labelled A–E: A core–valence dipoles, B core-hole coherence + TR-XPS,
  C blind prediction, D N2 KLL Auger, and E UKRmol+ photoionization (in ukrmolplus). Files, validation tags and lists
  follow the labels.
- **CI:** `actions/checkout` and `actions/setup-python` moved to v7 (the Node.js 24 runtime; v4/v5 targeted the
  deprecated Node.js 20).

## 1.5.1 (15 Dec 2026)
Contributions opened, the paper cited. Record in
[docs/RELEASE_1.5.md](docs/RELEASE_1.5.md) (1.5.1).
- **case-studies:** lessons that lived only in a case file are consolidated into the skills (case-studies golden rules, qc-workflow agent conduct §9 and the gas-phase playbook,
  xray-spectroscopy K-edge and figure references).
- **Contributions:**
  - `CONTRIBUTING.md`: how to propose a change by pull request, what a lesson, skill or tool needs, the privacy and
    licence rules, and the checks to run;
  - `.github/`: `CODEOWNERS` (the maintainer reviews every PR), a PR checklist, and `workflows/checks.yml` (docs,
    licence, generic privacy, examples structure and all self-tests, on every PR and on `main`).
- **Citing:** the AUQChem paper (F. Vismarra et al., arXiv, placeholder identifier) appears in CITATION.cff
  (`preferred-citation`), the README and examples/README.md.
- **Maintainer guide §5.2:** after 1.5.1, GitHub `main` is the master copy:
  - work goes through pull requests;
  - the private-name check runs locally before each merge;
  - `main` gets branch protection once the repository is public;
  - releases are tags on `main`.

## 1.5.0 (15 Dec 2026)
The mctdh skill's second validated case: the classic pyrazine S2/S1 conical-intersection benchmark (4- and 24-mode
models of Raab et al. 1999), run with open engines only, including an MCTDH written from the guide's equations.
The 4-mode case is closed against an exact reference; the 24-mode runs are reported with their convergence status
(the bond-dimension ladder is not converged at M = 48). Record in [docs/RELEASE_1.5.md](docs/RELEASE_1.5.md).
- **New tools (mctdh):**
  - `vc_wavepacket.py`: vibronic-coupling model JSON, Heidelberg operator-file parser, exact ⟨H⟩/σ build gate, exact
    HO-DVR Chebyshev propagator, compact multi-set MCTDH (combined modes, VMF and CMF, regularization ε, term
    compression), spectra with an explicit prefactor choice (`--prefactor none|model|abs`); self-test ~12 s.
  - `vc_renormalizer.py`: the same models in Renormalizer as TDVP-MPS or a tree tensor network (ML-MCTDH format), with
    basis-edge diagnostics and the a(t)-vs-a(2t) self-consistency of the approximate wavefunction; self-test (P,
    a(t), a(2t) and the self-consistency vs the exact engine) ~5 s.
  - Both registered in `tests/registry.d/dyn_ukr.txt`.
- **New reference `mctdh/references/benchmark_pyrazine.md`:** where the operator comes from (public copies of the
  Heidelberg files), the conventions that decide the answer (every bilinear enters as 2·kb: with 1·kb the populations
  miss the reference curve by 0.10), the build gate, the published reference data (and the advice to check any target
  against a second result), the measured S2 band and its absolute shift, results and single-core costs for exact /
  own MCTDH / MPS / tree TN in 4 and 24 modes, lessons.
- **Lessons promoted to [validated] (4-mode case):** the full-SPF-limit test of an MCTDH implementation; the
  regularization ε for initially empty states; reference curves carry their own errors. **[run] (24-mode case):** the
  fixed-M TDVP-PS behaviour below convergence (report run-to-run changes along M, dt and basis); the a(t)-vs-a(2t)
  self-consistency check; one spectrum window for ours and the published ladder; tree vs MPS cost; production costs.
- **Updated:** mctdh SKILL.md (status, procedure step 2, pitfalls, scripts 6–7, references);
  `validation_and_staged_plan.md` (status line, T3/T4 results, new T11 moment gate and T12 double build);
  `packages_and_setup.md` (Renormalizer tree tensor networks: calls, overlaps, production costs; pyTTN and MPSQD in the
  open-code table; the tolerance of Renormalizer's own pyrazine test); `scripts_mctdh.md`; qc-workflow
  `literature.md` Q16–Q20 (Crossref-verified).
- **Review:** full hostility review (fresh read-only auditor) of the release diff and of the project claims behind it;
  outcome in the release notes.

## 1.4.1 (15 Dec 2026)
The AUQChem paper's examples, and one privacy fix. Record in [docs/RELEASE_1.4.md](docs/RELEASE_1.4.md) (1.4.1).
- **New `examples/`:** the four challenges of the AUQChem paper as worked examples of the assistant at work. A user
  says "replicate the N2O example" or "replicate part P2 of …"; each case runs in a few self-contained parts.
  - The cases:
    - cyclobutanone UED (Figs. 3–4);
    - N2O core-hole coherence and TR-XPS (Fig. 5);
    - UKRmol+ photoionization dipoles of N2 and cyclohexane (Fig. 6);
    - para-aminophenol core–valence dipoles and X-ray Raman (Fig. 7);
    - aqueous ferricyanide UV-vis and Fe L3 PFY/RIXS of the bare and the solvated ion (Figs. 8–9).
  - Each case holds a one-page README, the prompts (one per part, with gates and the numbers to expect), the final
    plots and CSVs of AUQChem's own results, and at most 12 headline numbers with tolerances. It ships no run data and
    no measured data from publications. Only established final results are included (the author's decisions of
    14 Dec 2026).
  - `examples/compare_results.py`, new and registered with a selftest, checks a run against the shipped numbers and
    curves. `--upto Pn` checks only the parts that were run, and `--check-all` checks the structure and the TEMPLATE
    limits of every case. Non-finite values, curves covering less than 90 % of the reference range, and unparsable
    files fail instead of passing or crashing.
  - The router (`auqchem`) sends "replicate …" requests to `examples/`; `check_docs.py` link-checks `examples/` too.
- **mctdh:** a project-specific example value in `trxps_detection.py` and `scripts_mctdh.md` was replaced by generic
  example and default cones (60°).
- **xray-spectroscopy:** `ledge_rixs_pfy.md` §5b gives the snapshot count of its solvated-RIXS lesson correctly: three,
  not 20.
- **Maintainer guide §5.1:** never append to an unpushed `public` commit that holds something that must not be
  published; build `public` again from the new tag, and check it on a fresh clone in a new, empty directory. For
  1.4.1, the unpushed 1.4.0 snapshot is discarded and `public` is built from v1.4.1 as a first release.

## 1.4.0 (14 Dec 2026)
The first public release, prepared for the author's GitHub account (`fedefirefox/AUQChem`). Record in
[docs/RELEASE_1.4.md](docs/RELEASE_1.4.md). The lab's guidance (Dec 2026): code is normally released on GitHub, work
in a sensitive area goes through a review first, and the licence is Apache-2.0 (reuse with attribution). The author
decided that AUQChem is not in a sensitive area, so no review is needed.
- **Attribution and citation:**
  - NOTICE carries the copyright line in the form of SLAC's repositories: "The Board of Trustees of the Leland Stanford
    Junior University, through SLAC National Accelerator Laboratory" (the author's decision). The developer credit is
    unchanged, and the placeholder is gone.
  - New `CITATION.cff`.
  - The README names the copyright holder and has the GitHub install line.
- **Maintainer guide §5.1:** the checklist for the first and every later public release, in order:
  - the author's go and the repository;
  - the sensitive-area review (not needed, recorded);
  - Apache-2.0, with NOTICE as the attribution, and the copyright holder;
  - third-party licences;
  - the git history (a fresh root);
  - the release and tag;
  - building `public` from the tag and checking it on a `--no-local --single-branch --no-tags` clone;
  - the push from that clone, on the author's go (the GitHub remote never goes on the full-history repository);
  - DOE CODE after the first push (it needs the public URL).

  §4 allows the copyright line and the public repository address.
- **New `tests/integration/licence_check.py`** (registered, with a selftest), covering every release:
  - LICENSE and COPYING are the verbatim texts;
  - NOTICE and the plugin licence field are present;
  - every code file has an SPDX tag, with a licence its folder allows;
  - every data table cites its source.

  `--public` adds the public-release gates: no NOTICE placeholder, `CITATION.cff`, the README install line. The 1.3.0
  tree fails the release check twice (an untagged patch, no GPL text in `patches/sharc`); both are fixed here.
- **`privacy_grep.sh`:**
  - `--history` scans everything a push publishes: every line added in any commit (merge diffs included, `-m`),
    every file name, commit message, author and committer identity, branch and tag name, and tag message. The local
    history fails it:
    - an early commit holds site facts and job ids removed later;
    - one commit message names a private project;
    - private tokens and a group account sit in the old versions of the privacy checks themselves.

    Hence the fresh-root `public` branch.
  - New `[joined]` pass: the private patterns are also matched with quotes, `+` and blanks removed.
  - Every file is read byte-wise (binary and non-UTF-8 files included, in the history too with `git log --text`), and
    file names are scanned.
  - Hardening:
    - a job-id form joins the generic pattern;
    - the group account moves to the private patterns;
    - the exemptions apply to the generic pattern only;
    - a missing, empty or blank-only pattern file, or an invalid or ineffective pattern line, exits 2 (reviews
      H-801, H-901, H-902); CRLF pattern files work.
  - New `selftest` (registered), with one planted hit per kind.
- **`licence_check.py --public`** also requires the CITATION.cff version to equal the plugin version, and the README
  to repeat NOTICE's copyright statement word for word.
- **Privacy fixes in the tree (review H-701, H-702, H-707):**
  - two Slurm job ids in a ukrmolplus reference became `<jobid>`;
  - a group account's core counts became an order of magnitude;
  - a frozen-core example became generic.
- **auqjob `test_privacy_grep_clean` (review H-601, P0):** private tokens had been written into this test as split
  string literals since 1.0.0, invisible to the grep, and would have been published. The test now reads them from
  `$AUQ_PRIVATE_PATTERNS` at run time; the generic site forms stay in the test.
- **patches/:** `COPYING` texts, the FSF-distributed GPL-3.0 in `sharc/` and LGPL-2.1 in `openmolcas/`;
  `licence_check.py` also accepts the current gnu.org revisions. The OpenMolcas patch gets its
  `SPDX-License-Identifier: LGPL-2.1-only` line. NOTICE and the READMEs point to the texts.
- **hostility-review:**
  - new failure-ledger section 9, "Releases and publication", with rows 47–50: tree-only privacy checks, gaps of a
    history scan, split private literals, blind spots of the privacy check;
  - the protocol's release moment line gains the public-release checks.

## 1.3.0 (11 Dec 2026)
New skill `auger`, the `reported-bugs/` folder, and the SHARC LVC/MM patches. Record in
[docs/RELEASE_1.3.md](docs/RELEASE_1.3.md).
- **SHARC LVC/MM** (patches/sharc, sharc skill, qc-workflow solvated-dynamics QM/MM playbook):
  - `0004`: the integrators honour `nowrite_restart_files` (restart.traj rewritten every step: ~20 s of a ~23 s step
    at 76 states x 229 atoms);
  - `0005`: a hop with a zero-norm hopping direction uses the velocity criterion instead of 0/0 = NaN;
  - interface patches (not in `series`): `SHARC_LVC` multipole rotation, `SHARC_OPENMM` energy on gradient-only calls,
    `SHARC_QMMM` optional static point charges;
  - reported-bugs SH-007 to SH-012.
- **xray-spectroscopy:** "the reference must keep its character" (wavefunction_elf_charges.md): near a crossing the
  lowest adiabatic state can take the excited character, so Δρ and hole measures relative to it vanish (a 50 fs
  localization came out 27 % instead of 47 %); use a reference of fixed character.
- **New skill `auger`:** normal Auger spectra of molecules after 1s ionization with OpenMolcas + AugerOca.
  - Localized core-hole partition, RAS2 virtuals by character, singlet/triplet dication manifolds with (X)MS-RASPT2,
    RASSI TDYS + DYSON.
  - Assignment by character; broadened spectrum with reflection-approximation widths, compared with a measured curve.
  - Seven self-tested tools: `auger_mol.py`, `augeroca_step.sh`, `augeroca_rerun.sh`, `auger_assign.py`,
    `auger_spectrum.py`, `auger_gates.py`, `oca_table_check.py`.
  - Validated on one published case: case-studies **Example D**, N2 KLL vs Cryan et al. 2012, with 9 lines within
    −0.23…+0.30 eV unshifted and spectrum r = 0.87 / 0.93.
- **New folder `reported-bugs/`:** bugs found in the open-source codes AUQChem uses, one folder per program (OpenMolcas
  incl. AugerOca and RHODYN; SHARC 4.1). Each entry has evidence, a workaround or patch, and its upstream status.
  - New: OM-001, the AugerOca nitrogen integral table, 10× too large (confirmed).
  - New, suspected: OM-003 (RHODYN decay rate) and OM-004 (AugerOca third-row table).
- **qc-workflow:** `pdf_vector_curve.py` reads published curves exactly from vector PDF figures; literature X9–X14;
  extensions entry for Auger spectra.
- **hostility-review:** ledger rows 42–46 (degeneracy labels, a third-party data table, line tables vs measured curves,
  an asynchronous writer, a check that cannot fail).
- **The measured-reference rule is enforced in code** for the Auger comparison tools: they refuse to plot without the
  reference, or stamp `NO MEASURED REFERENCE`.
- **check_docs.py** also link-checks `reported-bugs/`.
- **Release hygiene:**
  - `auqjob` (`bin/auqjob` and the seven mock Slurm commands) writes no `__pycache__` into the plugin tree, so
    `git status --ignored` stays empty after the selftests;
  - version strings 1.3.0 (`plugin.json`, `auqlib`, `auqjob`; `marketplace.json` carries no version, only the updated description);
  - maintainer guide §5 lists every version string and the clean-up check.

## 1.2.1 (4 Dec 2026)
Lessons from the first project use of hostility-review: a full review of a surface-hopping handoff package (bounded
stop after three rounds, two P1 disclosure failures caught). Record in [docs/RELEASE_1.2.md](docs/RELEASE_1.2.md).
- **failure_ledger.md §8, "Handoffs and data packages"** (rows 32–41), each with the check that catches it:
  - an undisclosed mid-campaign binary change;
  - a false "no X is included" statement;
  - energy conservation reported under one window, with the stated limit differing from the config;
  - a guard limit relaxed after it had already stopped a run;
  - a survivorship bias judged from start states only;
  - an over-shipped fix that leaked unrelated code;
  - a documented phase relation without its sign convention;
  - counts without a counting rule;
  - examples taken from failed runs;
  - test runs mixed into ensemble counts.
- **protocol.md:**
  - the status "closed by owner decision", recorded verbatim;
  - a `Found by` field, so defects the worker finds while fixing get IDs and ledger rows;
  - the last round goes to a fresh auditor;
  - an optional fix-verification pass after the round cap, run by an auditor (not the worker) and limited to the
    last round's IDs. `CLEAN` is allowed only if it verified every last-round P0–P2 fix and found no new P0–P2; a new
    P0–P2 blocks `CLEAN` like any open finding.
- SKILL.md procedure steps 2 and 4 follow the protocol. The skill's status is now [validated] on two reviews (README,
  maintainer guide §6). Version strings 1.2.1.

## 1.2.0 (4 Dec 2026)
One new skill (backward compatible). Verification and the skill's first review in [docs/RELEASE_1.2.md](docs/RELEASE_1.2.md).
- **hostility-review (new): the critical check of AUQChem work,** adapted from the author's hostility-review draft.
  An independent read-only auditor (a fresh sub-agent; otherwise a labelled self-audit) checks a claim against the
  AUQChem gates, the user's goal sentence and the project's METHOD/DECISIONS files, not against the worker's story.
  - *When it is invoked:* a table of the critical moments, each with its contract and light vs full review: before a
    production request, before "done" / "converged" / "validated", before a costly gate waiver, before a delivery,
    before a handoff or data package goes to collaborators (the report then ships in the package as
    `CRITICAL_AUDIT.md`: setup gates, convergence, energy conservation, completeness, consistency, measured data
    used; author's rule), at a blind freeze and unblinding, after a striking result or a model change, when the user disputes a result, at
    milestones, before an AUQChem release.
  - Evidence-backed findings (P0–P3 in AUQChem terms), fix waves with behavioural predicates, at most three rounds,
    outcome CLEAN / FINDINGS REMAIN / INCONCLUSIVE, report in `<project>/audit/REVIEW_<date>_<moment>.md`.
  - The QC/dynamics/X-ray checks an auditor runs, with the tree's tools (core-hole gate, signed CI-overlap mapping,
    `auqlib.molcas_h5`, step-0/1 checks, energy guard, hop consistency, stale-dipole check, `auqjob status`/`audit`).
  - `references/protocol.md` (brief templates per moment, records, severity, re-audit, ratchet) and
    `references/failure_ledger.md` (the confirmed AUQChem failure patterns, where each is documented, the check that
    catches it).
- Wired in: the router (gates step, task row, two chains), qc-workflow skill table, agent conduct §3 (pre-launch
  check) and §9 (the methods audit procedure), project layout (`audit/REVIEW_*.md`), maintainer guide release step,
  README tree, examples and status, manifest descriptions.

## 1.1.1 (4 Dec 2026)
Release hygiene and one author rule (fixes, backward compatible). Verification in `docs/RELEASE_1.1.md`.
- **Executable scripts:** 41 tools with a `#!` line (`auqjob/bin/auqjob`, `run_molcas.sh`, the Slurm templates, the
  patch scripts, most tool CLIs, the integration tests) were committed as 100644 since 1.0, so the documented direct
  calls (`bin/auqjob selftest`, `patches/sharc/build_sharc_patched.sh`) gave "Permission denied". Now 100755, and
  `tests/integration/check_docs.py` check 5 fails on any non-executable `#!` file (selftest case added).
- **hpc-s3df software root** updated from the real migration (committed after the 1.1.0 install, first shipped here):
  patch-provenance and local-patch folders, an "origin" registry column, envs used by two projects are promoted to the
  root, project envs use the root interpreter, test only after renaming the original (a copy at a new path silently
  loads the original's RPATH libraries), baseline/after checker diff, coordination, and a storage-placement table
  (shared builds on fast group storage, big data on the data area). `check_docs.py` skips git-ignored
  `.ipynb_checkpoints/` and `__pycache__/` copies.
- **Where private material lives (author's rule):** the project's dedicated `AUQCHEM_MEMORY.md` (new in the
  qc-workflow project layout) or a private `chmod 700` documents folder; never the shared tree, never a private copy of
  the skills (maintainer guide §4, project_layout rules). README: skill links and the plugin are one route or the
  other, not both.
- **Maintainer guide §5:** a directory install copies everything except `.git` (ignored files and in-tree worktrees
  included; 0.3.24-0.3.28 shipped whole worktrees, 1.1.0 shipped pre-1.0 editor checkpoints), so
  `git status --short --ignored` must be empty before `plugin update` and worktrees live outside the plugin folder;
  delete the orphaned cache versions after an update.
- Consistency: README title says 1.1, auqjob test count 87 (README, maintainer guide), version strings 1.1.1.

## 1.1.0 (4 Dec 2026)
New content and one new tool (backward compatible). Merges the 1.0.1 lessons line, a lessons commit made on the
0.3.x line after the 1.0 branch, and the software-root rule.
- **hpc-s3df: one per-user root for shared builds** (new `references/software_root.md`, golden rule 15, setup step 1,
  router gate, `AUQ_SW=` in `site.conf.example`). One copy of each compiled code and patched variant (OpenMolcas,
  SHARC, UKRmol+, ...) under `AUQ_SW`, decided with the user before the first install: `REGISTRY.md` checked before
  any install (reuse first), versioned folders, every package cache in `cache/`, never `$HOME`, never inside a project.
  Per-project Python envs stay allowed. Moving scattered installs: copy while jobs run, verify (counts, bytes, sample
  byte-compare, no new broken links), switch with a symlink when idle, delete only with the user's permission. Every
  install recipe now points there (openmolcas, sharc, pyscf, mctdh, ukrmolplus, project layout, environment notes).
  (The update from the real migration is listed under 1.1.1.)
- **sharc:** `hop_consistency.py` gate (selftest + registry line); MCH vs diagonal representation guidance;
  SHARC_LVC production notes (launch semantics, NaN, outputs, disk).
- **openmolcas:** Davidson sector trap and HDF5 CIRestart (convergence remedies #19–20); RASSI AMFI, XMS reordering
  and `EJOB` notes (`EJOB` also for CI-only JobIphs on common orbitals; point charges still enter through GATEWAY);
  core-hole notes point to the core-root convergence lesson.
- **mctdh:** λ by frozen-orbital CI diabatization (vibronic models §2b).
- **xray-spectroscopy:** difference maps for small solvent effects (§5b); RASSCF cost of 30 → 60 core roots.
- **hpc-s3df / qc-workflow:** storage lessons (quota of the filesystem actually written, `STOP` keeps cores, moving a
  project between filesystems, one slow node); method-selection and lessons updates.
- Version strings aligned (plugin, README, `auqlib`, `auqjob`, maintainer guide).

## 1.0.1 (25 Nov 2026)
Lessons from an L-edge RIXS project (a hydrated transition-metal anion), i.e. the errors made there:
- **hpc-s3df / auqjob guard (code fix, F22):** an empty `scontrol show assoc_mgr` answer was read as limit 0, so the
  cap was 0 and running jobs were requeued (incident in the predecessor guard; 1.0 had the same path and cached it for
  the loop's lifetime). Now: never cached, last good limit kept in `limits_last_good.json`, unknown → the pool is
  left alone. Regression test `test_guard F22`; the old code fails it, and the full auqjob suite passes (87 tests).
- **openmolcas:**
  - valence JobIphs must share the core RAS1 hole count; `nActEl n 0 0` segfaults in `SG_Reord`; a D2h parity trick
    does not survive C1 (convergence_remedies #16, rassi "Consequence 3");
  - many-root CI-only Davidson stalls at its hard-coded 1e-9 Eₕ: `HROOt` + `SDAV` + `CIMX` + `MOLCAS_TRAP=OFF` +
    a residual gate (#17);
  - IPEA 0.25 multistate-coupling slowdown (#18, pending);
  - XMS end projection from `.status`; `EJOB` cost and serial RASSI at C1 scale.
- **xray-spectroscopy:** core-root convergence. A verdict was written without the registered metric; the metric failed
  (~30 % map change); state-density check; 4–5× below the reference calculation.
- **hpc-s3df:** size jobs from measured CPU efficiency (C1 CASPT2 8–13 % on 16 threads, RASSI ~4/16).
- **Never again (user-mandated, 27 Nov):**
  - `run_molcas.sh` runs every `&CASPT2` input with `MKL_NUM_THREADS=1` by default (`AUQ_MKL_THREADS_PT2` overrides; selftest);
  - new `openmolcas/scripts/xms_progress.py` projects running XMS-CASPT2 ends against the wall limit (WILL-TIMEOUT; selftest, registry);
    it projects RASSI runs as well (two status samples, pair rate of the current JobIph block);
  - `run_molcas.sh` runs `&RASSI` inputs with MKL 1 as well (992-state SO-RASSI 15× faster per pair, same node; selftest);
  - agent conduct: documented remedies are script defaults; scale costs only with the scaling measured at the new size (time one block, estimate ranges, checkpoints);
    watchers project, not only wait; every delivered result states its level of theory and what was not done.
  - a project-local copy of the printed-vs-recomputed SO f check re-sorted degenerate Kramers pairs (unstable argsort)
    after passing once; use `auqlib.molcas_h5.validate` (file order) rather than local copies (rassi_data_and_checks).
- **Task libraries (new):** `qc-workflow/references/playbooks/` (gas-phase SHARC photodynamics, solvated static
  spectroscopy, dynamics in solution / QM/MM): decision sequence with gates, validated defaults, measured costs, failures;
  router row.
- **qc-workflow:** numeric convergence verdicts; size against the literature; perturbations at matched truncation with a
  matched control; reduced-size tests don't measure full-size cost; relaunch round trips; number of electronic states
  in "Convergence of the result".

## 1.0.0 (Nov 2026)
First stable release, built from four audits of the pre-release tree (lessons gap, scripts inventory, job layer,
constraints and freeness); summary, test results and regressions in `docs/RELEASE_1.0.md`.

**Principles and licence**
- Apache-2.0 licence + NOTICE (third-party patches under their upstream GPL-3.0 / LGPL-2.1).
- Principles in the router and README: free by default; guidance, not a cage (go beyond the request when it serves the
  goal, say so); gates are evidence requirements with a written override; lessons carry evidence; deviations reported;
  a short list of hard limits.
- ~30 rules reworded as validated defaults (ECP/AMFI scope, XMS-CASPT2 settings, SHARC production set, PySCF role,
  "fix only what was flagged", "compare that case only", skill-count caps in the router, …).
- Free route first everywhere: MCTDH-type dynamics default to exact grids + Renormalizer (Heidelberg MCTDH/Quantics
  optional); ILP64 BLAS = MKL or OpenBLAS; conda-forge; restricted codes labelled optional.
- Privacy and identifiability: example systems generalised, unpublished numbers removed, site hostnames/accounts/paths
  replaced by placeholders; a stray untracked-style skill file removed.

**Job layer (hpc-s3df, new: `auqjob`)**
- One component instead of per-project scripts: site config, stage manifest (wall-time estimate, restartability, gate,
  version), JSONL ledger, scheduler shim (local / ssh / relay / mock; read-back moves; id+name-guarded cancels; blocked
  actions go to commandNOW, never around), `submit` (always held, duplicate/array-limit/wall-time checks, env scrub),
  restartability-aware `guard` service (pending-reason classes, over-cap protection, drop-in overrides, validated
  config, legacy config readable), job wrapper (heartbeat, progress-based stall, finish-but-hung check, never SIGSTOP,
  exit codes 0/3/4/75), `status`/`audit` ("done" only with gate PASS), versioned run-once `commandNOW` generator,
  finalize/retire/resume/snapshot/wait/watch/doctor.
- 85 regression tests against a mock Slurm, one or more per production failure mode (F1–F21). Fix-it map, canaries and
  the guard cut-over plan in `skills/hpc-s3df/references/auqjob.md`.
- hpc-s3df skill rewritten around it; 17 outdated or contradictory statements corrected (preemption cancels on
  preemptable pools; MaxArraySize; always hold; three access modes; wall-time budget gate; cancel jobs of dropped
  models; bounded waits; no external SIGSTOP; `--export=ALL` leaks).

**Tools (≈ 90 shipped, each with a self-test; `tests/run_all.sh`)**
- `lib/auqlib/`: one RASSI/RASSCF `.h5` reader (detects build quirks: zero SOS_EDIPMOM, SOS_COEFFICIENTS stored as U^H),
  orbital files, SHARC I/O, GTOs with Molcas-consistent contraction normalisation, XAS math.
- openmolcas: run wrapper (fixes `rc=$?` under `set -e`, catches silent missing-COPY landings, scrubs MOLCAS_MEM),
  array template, core-hole gate (orbital identity + energy gap, not occupation alone), alter_min, inporb,
  rasorb_index, optical/XAS spectrum from rassi.h5, core_xps_inputs (+ ground-state XPS background steps).
- xray-spectroscopy: snapshot XAS bridge (CI-overlap mapping, intruder roots, spin-free sign undo; config, from-traj and
  coherent-absorption layers), CSF map, assemble_xas (static fit, ensemble reference, ΔA maps), onsets, wavefunction
  grids/charges, figure style.
- sharc: production-grade energy guard (+ hand-off, recheck, time cap), step-0/1 and dipole checks, runner template with
  job-layer hooks (mock-tested), restart.ctrl check; one SHARC I/O library (`lib/auqlib/sharc_io.py`).
- patches: SHARC 4.1 series (LP-ZPE restart write, wfoverlap Perl fix, uninitialised controls + Zhou cap + dipoles after
  restart) with build script and a SHARC_MOLCAS remedy interface; OpenMolcas CRPR projector fix.
- mctdh: TR-XPS detection layer (acceptance cones, lab-frame orientation sums, ground-state background), LVC stencil.
- ukrmolplus: ukrphase library, stage driver, lin-dep and DIPELM gates, post-processing.
- qc-workflow: AI session cost tool (dated price file, cache re-write detection), UED IAM forward model (code only),
  digitizer self-test.

**Lessons (≈ 100 added or corrected)**
- New references: agent-conduct checklist (status claims only with gate evidence, gate tables, no launch request
  before the launch gate, measured reference in every benchmark figure, one labelled graphical shift at most, cancel
  jobs of dropped models, bounded waits, batch user actions); environment/embedding and electron binding of multiply
  charged anions; L-edge / RIXS / PFY.
- Stale lessons fixed (time-step errors in surface hopping, probe mapping by rotation, bright-state selection,
  CASPT2 shift, relaxed vs CI-only core orbitals, SUPSYM after orbital changes, …) and contradictions between files resolved.

**Integration tests** (`tests/integration/`): OpenMolcas run wrapper under the real job wrapper (found and fixed four
interface bugs; `auq_run --return` added so callers keep their own retry policy), documentation consistency (links,
scripts named in SKILL.md exist, sizes), privacy grep (generic pattern in-tree, names via an external pattern file).

**Known limits** (details in `skills/auqchem/references/maintainer_guide.md` §6): auqjob is mock-tested only (live
canaries and cut-over pending); SHARC patch build and runner not yet run on a cluster from the tree; PySCF-dependent
self-tests need a non-AVX-512 build on AMD nodes.

## 0.3.x (Nov 2026)
Pre-release series (0.1.0 → 0.3.28): the ten skills, case studies A–C and E, the first eleven tools. See `git log`.
