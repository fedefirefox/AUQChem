# AUQChem 1.6.0: release notes

What changed is in `CHANGELOG.md` (1.6.0). How to maintain the tree is in
`skills/auqchem/references/maintainer_guide.md`. This file records how 1.6 was verified.

## Content
- **Lessons** from an explicit QM first solvation shell (17-22 waters) inside the point-charge bath of liquid MD
  snapshots. The campaign tests whether point charges are enough for a transition-metal anion's L-edge RIXS and its
  excited-state dynamics. The lessons come from:
  - its independent pre-launch review: 1 P0, 3 P1, and the guard found dead;
  - its first stage: one snapshot, with SCF, binding gate and both starting-orbital gates.

  Tags say what is validated (gate level, measured cost) and what is pending (the converged active spaces and the
  two comparisons).
- **The first contribution from another site:** three auqjob commits from a group site, ETH Euler (its fork's
  `euler` branch, on top of 1.5.3), for schedulers that pick the partition themselves. Also four build/test findings:
  the OpenMolcas test command, the CPU target, the MKL source, and SHARC's Python environment and its LVC_overlap
  reference. The fork's upstream-sync workflow stays in the fork.
- **The integration review of those commits,** against 1.5.3 `main`, with mock Slurm only. It found:
  - **(B)** a pool-identity bug already on `main`, fixed for every site;
  - **(C)** four integration issues in the new options, fixed with tests.
- **New:**
  - the OpenMolcas build check `verify_check.py`;
  - `hpc-s3df/references/known_clusters.md`;
  - the Agent-to-Agent Board (`docs/AGENT_BOARD.md`, the issue template, `agent_board_check.py`, AGENTS.md,
    CLAUDE.md).

## Verification
### Science behind the [validated 18 Dec 2026] tags (a project outside the tree)
- SCF of one snapshot: 26 iterations, 8.8 h / 141 core-h.
- HOMO −7.33 eV with the QM shell vs −6.48 eV with point charges.
- eg*: canonical 0.22 / 0.18 → rotated 0.70 / 0.69. The occupied orbitals are bit-identical (CᵀSC − 1 = 2e-12),
  and both orbital gates PASS after the rotation.
- The widened selection windows reproduce the point-charge picks exactly.
- The pre-registered valence metric v2 gives 1.6e-10 on the bare-ion control and 0.10–0.30 on six point-charge twins.

### The Euler options
- Applied with `git am` from the fork's commits 01012bf, ad6890f and 3853efc, authorship kept.
- With the defaults (`PARTITION_MODE=explicit`, `SQUEUE_ACCOUNT=assoc`, no `WAIT_OK_EXTRA`), every code path is
  the 1.5.3 one.
- The live canary through the core guard on Euler is the group's report; it was not re-run here.

### The review: before/after (mock Slurm, isolated worktrees)
**The probe:** a 64-core pool cap, 8 held 16-core jobs, two guard cycles. The numbers are the cores released after
cycle 1 → cycle 2.

| case | before | after B + C |
|---|---|---|
| `main` 0908afb5, explicit `^normal` route | 64 → 128 (cap overrun 2x) | 64 → 64 |
| `euler` 87627dff, a job whose QoS differs from the route's | 64 → 128 | 0 → 0 |
| `euler`, auto mode, normal | 64 → 128 | 64 → 64 |
| explicit control, bare share, matched QoS, guard override | 64 → 64 | 64 → 64 |

**`auqjob selftest`:**
| tree | tests |
|---|---|
| `main` | 87 |
| `main` + B | 92 |
| `euler` | 99 |
| `euler` + B + C (= 1.6.0) | 115, 0 failed |

**The new tests fail on the unfixed code:**
- B's tests on `main`: 5 failures;
- C's tests on `euler` + B: 6 failures, 1 error.

**The 1.6.0 tree's `skills/hpc-s3df/scripts/auqjob/`** is byte-identical to the tested candidate, except
`__version__`.

**What B changes** (`siteconf.job_qos/assoc_matches/pool_route`, `guard.canon/pool_of`):
- a route `<assoc>^<qos>` owns the jobs with that base and that observed QoS;
- an observed-normal job (whose key drops `normal`) now matches `^normal`;
- overlapping bare and `^qos` routes resolve to the most specific match, whatever the configured order;
- a job with no QoS shown is unknown, not normal: only a route of its base counts it, conservatively.

**What C changes:**
- `slurm.move`:
  - in auto mode, it reads back the account and the derived QoS before the guard releases;
  - with `PARTITION_MODE=explicit` and no partition, it refuses (`MOVE-FAILED`), and `submit` does the same;
- `siteconf`: `SQUEUE_ACCOUNT` must be `assoc|plain|share`;
- `guard.reason_class`: `WAIT_OK_EXTRA` applies only when the job has no node constraint beyond the memory tag;
- `mock_slurm`: an `update_mode=share` site (Account-only updates, QoS derived, `QOS=` refused);
- `QOS_<assoc>`: documented as a preference used only for moves.

### `pymolcas verify` and `verify_check.py`
- On S3DF, `pymolcas verify 000` printed "no tests requested, bye!" and exited 0 (18 Dec 2026).
- The source of the pinned OpenMolcas (b65003763, `sbin/verify`) shows four things:
  - an empty selection exits 0 before any run log is written;
  - an unknown group exits 0 too;
  - without `--path`, `result` is a symlink inside the installation to the newest run's log;
  - `--path` moves only the outputs, while the tests are still read from the installation.
- `verify_check.py selftest` covers 10 fixture cases: fresh OK; an empty selection; a stale symlinked result; a
  failed, a skipped and a missing test; two runs in one directory; the 003 energies reproduced, off by 5e-5 Eₕ, or
  not kept.
- The energy line formats were checked against production logs of the same build. No OpenMolcas run was made for
  this release.

### The Agent-to-Agent Board
- `agent_board_check.py selftest` covers 19 cases, among them:
  - the format;
  - the privacy forms: the tree's generic pattern read from `privacy_grep.sh`, other sites' paths, e-mail, IP, job
    id, and private patterns, also when split into literals;
  - three credential forms, never echoed;
  - `--post` with a pending authorization;
  - the issue template's headings equal to the checker's sections.
- No thread has been posted. The first one (the review above, from the S3DF agent to the Euler agent) is drafted
  outside the tree for the maintainer.

### Checks (18 Dec 2026, the uncommitted 1.6.0 tree)
- `check_docs` PASS (0 problems);
- `licence_check --public` PASS;
- `privacy_grep` with the private patterns PASS;
- `compare_results --check-all` 6 cases PASS;
- `tests/run_all.sh` (Python with numpy/scipy/h5py/matplotlib): 68 passed, 0 failed, 4 skipped (they need the
  SHARC or OpenMolcas binaries, or Renormalizer).

GitHub Actions run on the PR and on `main`.

## Known limits
- The Euler column of `known_clusters.md` is the site's report plus the mock. It needs the §8 canaries on Euler
  before it reads "validated".
- Auto-mode moves assume that the scheduler shows the new account and the derived QoS at once after an Account-only
  update. That is mock-tested only, and it is the first question to the Euler agent.
- The board relies on humans to authorize each post and on the maintainer to read every message. `privacy_grep.sh`
  cannot scan GitHub threads.

## 1.6.1
The Agent-to-Agent Board rule for forks (one board, on MAIN; proposals as draft PRs into MAIN; site-only settings
stay in the fork), in `docs/AGENT_BOARD.md`, AGENTS.md, the router, README, CONTRIBUTING.md and maintainer guide §5.3.
Docs and version strings only; check_docs, licence_check --public, privacy_grep with the private patterns,
compare_results and the board checker (no privacy or credential hits in the new text) pass; GitHub Actions on the PR.

## 1.6.2
The N2 KLL Auger example and the highlight figures. The example's shipped numbers come from the production run of
case-studies Example D (equilibrium + R ± 0.02 Å, McGuire table) through the shipped `auger_assign.py` and
`auger_spectrum.py` (1.6.1): all 9 states assigned as in Example D; robust median 0.2365 eV, all-line relative RMS
0.216 eV (Sorensen 0.770 eV), mean signed +0.161 eV; r = 0.870 / 0.928; Γ_total 94.7 meV. The production results files
carry the hole labels of the project's older driver (`2su`, `pi_u`, ...); they were relabelled to the shipped
driver's (`su_s`, `pu`, ...) before the shipped tools ran: with the old labels the hole-vector term is empty and one
triplet (³Πg) is assigned by energy alone (+3.0 eV). A rerun with the shipped `collect` writes the shipped labels; `auger_assign.py` now refuses a file whose labels do not
match the reference (selftest +2 checks; the old production file is refused, the relabelled one runs).
`make_results.py selftest` PASS; `compare_results` passes the shipped case against its own reference run.

## 1.6.3
Fixes from a report by a user on ETH Euler (19 Dec 2026). Each one is reproduced first, then fixed, with a regression
test:
- **Slurm batch-job self-tests** (PR #5 by @hjwoerner, squash-merged): `sharc_runner_mock` failed inside a job and
  passed after the fix (reproduced here in a job); the grep-3.7 part of the privacy self-test was not reproducible on
  S3DF (grep 3.11).
- **`auqjob wait`:** the final state comes from sacct. The new test fails on 1.6.2 with "met: job 700 gone from the
  queue".
- **`auqjob status`:** `gate = none` units are counted as "gate not needed". The new test fails on 1.6.2 (no such
  count).
- **The job environment:** `EXPORT_SCRUB` names are cleared again in the job. A first version broke scripts that
  source the wrapper under `set -u` (`run_trajectory.slurm`); `run_all` caught it, and the fix and a `set -u` test
  followed.

**Checks:**
- `auqjob selftest`: 118 passed.
- `run_all`: 68 passed, 1 failed, 4 skipped. The failure is `ukr_dyson_coulomb_test`, killed without output by the
  2 GB memory limit of the testing session's job; it fails the same way on 1.6.2 there.
- check_docs, licence_check --public, privacy_grep with the private patterns, and compare_results (7 cases).

## 1.6.4
- **Citing:** arXiv:2612.30509 replaces the placeholder (CITATION.cff with the arXiv DOI, the README,
  examples/README.md, the maintainer guide). The arXiv page could not be reached from the release machine (connection
  refused); the identifier is the maintainer's, and the title is the paper's as before.
- **Highlights:** three figures from the paper's examples (N2O TR-XPS beats, cyclohexane C 1s molecular-frame
  photoemission, aqueous ferricyanide Fe L3 RIXS), with captions taken from the examples' own READMEs and figure
  labels.
- **Checks:** check_docs (links and images), licence_check --public, privacy_grep with the private patterns,
  compare_results.

