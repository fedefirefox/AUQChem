# AUQChem 1.7.0: release notes

What changed is in `CHANGELOG.md` (1.7.0). How to maintain the tree is in
`skills/auqchem/references/maintainer_guide.md`. This file records how 1.7 was verified.

## Content
- **A new code, XCHEM** (`skills/xchem/`). XCHEM 2.0.0, LGPL-2.1, is correlated one-electron photoionization of small
  molecules by close coupling, with CASSCF parent ions and a Gaussian–B-spline (GABS) continuum. Its OpenMolcas fork
  (branch `xchemqc`, on OpenMolcas of 2018) writes the integrals XCHEM reads. The skill gives when to use it rather than
  UKRmol+, the golden rules, a procedure with gates, the pitfalls of the S3DF build, the module chain and the output
  conventions.
- **A new tool, `xchem_gate.py`:** the install and regression gate (`compare`), a run summary (`summary`) and a
  `selftest` (registered as `xchem_gate_selftest`).
- **Wiring:**
  - the router (a task row, a chain, the continuum–continuum dipoles row, the description and principle 1);
  - `extensions.md` and `benchmarking_and_smoke_tests.md` §A;
  - the maintainer guide (tool index, §6);
  - the README (codes, requirements, tree, status);
  - literature I14–I21.

## Verification
### The XCHEM install behind the [validated 20–21 Dec 2026] tags (S3DF, outside the tree)
- **Build:** ifort/icc 19.1 + MKL 2020 + HDF5 1.10.11 (Fortran modules by ifort), on a login node; 99 executables,
  `ldd` 0 missing.
- **CPU target:** `%zmm` code only in Intel's runtime-dispatched memcpy/memset/libm variants. All tests below ran on
  AMD EPYC 7713 (milano).
- **Fork OpenMolcas** `test/standard` 000 and 003 with `MOLCAS_TEST=CHECK`: every check passes: energies ≤ 2.3e-11
  (tolerance 1e-8), Seward integrals 2.9e-11 (1e-5); one 003 block runs with its tolerance raised 10× by the test.
- **`hydrogen_tiny`** (the agent's 1-core job, 84 s), gate PASS 4/4 against the shipped results:
  - 29 box eigenvalues to 1.1e-12 Eh;
  - 20 eigenphases to 1.0e-12 rad;
  - the threshold identical;
  - the z dipoles at the symmetry-zero level.
- **`hydrogen_small`** (one auqjob stage, 8 cores, 20 min, about 2.7 core-h; the input as shipped, so `MOLCAS_MEM=400`
  from its `&env`; `auqjob status` DONE 1/1 with gate PASS), gate PASS 4/4:
  - 743 box eigenvalues to 1.5e-7 Eh;
  - eigenphases to 3.3e-10 rad, eigenchannel vectors to 1.4e-10 (one sign per column);
  - z dipoles to 6.7e-11 of a maximum 0.086, after a global sign −1.
- **Found by the gate** while it was being written:
  - the 2.0.0 file names differ from the 2020 tutorial results (`scat1.*`, `&dta` `..._1`); the gate maps them;
  - the tutorial README and its results tarball disagree at 1e-5 Eh in the box energies; this build reproduces the
    tarball.
- **Failures met and fixed in the build** (each recorded in `install_and_test.md` §3):
  - gcc C with ifort Fortran;
  - pyparsing 3;
  - the fork's `install_pymolcas.sh`, which would have shadowed the production OpenMolcas driver (avoided);
  - a 2 GB job's memory kill, which shows up as a silent `rc=-1`.

### Checks (21 Dec 2026, the release tree)
- `check_docs` PASS (0 problems); `licence_check --public` PASS; `privacy_grep` with the private patterns PASS;
  `compare_results --check-all` 7 cases PASS.
- `auqjob selftest`: 118 tests, 0 failed (in a batch job on a milano node).
- `xchem_gate.py selftest`: PASS, 9 checks. The gate on both tutorial runs: PASS 4/4 each.
- `tests/run_all.sh` in an auqjob batch job (8 cores, 32 GB): 67 passed, 3 failed, 4 skipped. The skipped tests need the
  SHARC or OpenMolcas binaries, or Renormalizer.
  - `ukr_dyson_coulomb_test` passes there (138 s). In the agent's own 2 GB job it was killed without output, as
    recorded for 1.6.3.
  - **The three failures come from the harness, not from 1.7.0.** The suite ran inside an auqjob job, and the tests
    inherited its `AUQ_*` variables (`AUQ_MARKER`, `AUQ_PROGRESS`, `AUQ_JOB_SH`, …). No changed code is involved.
    - `sharc_runner_mock` and `integration_run_molcas_under_auqjob` fail the same way when the outer job's `AUQ_*`
      exports are loaded in a plain shell. With them cleared they pass (76 s, 31 s).
    - `molcas_xray_run_molcas` was rerun inside a second auqjob job, with its test log kept. As-is it fails: its two
      `molcas_array.slurm` cases act on the outer job's settings. With `AUQ_*` cleared in the same job it passes.
  - Open item for 1.7.1: `run_all.sh` clears inherited `AUQ_*` job variables for each test, as 1.6.3 did for
    `SLURM_SUBMIT_DIR`.

**When the checks ran:**
- the suite and `auqjob selftest`: in the batch job, on the working tree of 21 Dec 09:38–09:48, with the gate tool
  already final;
- the seconds-scale checks: repeated on the final tree before the commit (gate selftest and both tutorial gates,
  `check_docs`, `licence_check --public`, `privacy_grep` with the private patterns, `compare_results`);
- `git status --short --ignored`: empty after removing the tests' `__pycache__`.

The logs of the private-pattern grep and of the two clean-environment reruns are kept with the release-check job
(outside the tree).

### The review (hostility-review, full; independent read-only auditor, two rounds)
**Outcome: FINDINGS REMAIN.** Two P2s are open by decision; no P0 or P1 is open.
- **Round 1: 1 P1, 7 P2, P3s.**
  - **P1:** the `H_Eigenvalues` header was documented the wrong way round. The second integer is the number of states
    (reader and writer read).
  - **P2s:**
    - the `cm` default is `spec` (pyxchem), not `hsle` (the manual);
    - the memory of the `hydrogen_small` run was misreported: 400 MB from its input, not the job's 8000;
    - the gate compared eigenchannel magnitudes element by element instead of with one sign per column;
    - no selftest covered the 2.0.0 name mapping;
    - the release record was incomplete; the release steps were not yet evidenced;
    - no physics benchmark (extensions.md step 3).
  - **P3s:** commit count and base date of the fork; the 003 errors; "two of the three" tutorials; where the
    tutorial README listing comes from (its `multighost = t`); `marketplace.json`; the gate's count and truncation
    checks; the "Unrecognized Parameter" warnings.
  - **Fix wave 1:**
    - the documents and the gate, with `dcols` (one sign per column);
    - count and truncation failures in the gate;
    - 3 new selftest cases (9 checks);
    - the wrong `multighost` default, found by the worker while fixing.
- **Round 2 (a fresh auditor):** every round-1 item fixed, except the decided ones below. The numbers were re-derived
  from the S3DF files. New: `__pycache__` left in the tree (P2); P3s: the review and the decision not yet recorded,
  two claims without kept logs, two dates, the tree state of the checks, and the README ledger count (55, not 50).
  Fix wave 2 is the edits above. The worker checked it; a third auditor round was not run.
- **Open by decision:**
  - **H-008, no physics benchmark.** The maintainer asked for this release ("release 1.7", 21 Dec 2026) after the
    report that no molecular benchmark exists. Accepting the gap for 1.7.0 is for the maintainer to confirm at the
    PR review. Until a benchmark is run the skill reads "installed and gated" (Known limits).
  - **H-010, test isolation.** `run_all.sh` inside an auqjob job passes the job's `AUQ_*` variables to the tests.
    Disclosed above; deferred to 1.7.1.

## Known limits
- **No molecular benchmark yet:** extensions.md step 3, XCHEM against published cross sections of one small
  molecule (e.g. N₂ or H₂O, literature I17–I20). Until then the skill is "installed and gated", not
  "validated on a system".
- **Untested here:**
  - the deferred route (`--submit <module> --only_inputs`, then auqjob stages) is tagged [pending];
  - so are `&mfpad`/`&beta` with a propagated wavefunction (`propfile`, `time`) and the core-hole parent ions
    (`coreHoleParentIon`).
- **Toolchain:** classic ifort (a site licence here; free only up to oneAPI 2024.2). The upstream Makefiles'
  gfortran branches are untested.
