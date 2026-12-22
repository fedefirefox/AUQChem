# OpenMolcas scripts: what each tool does, how to run it, pitfalls (AUQChem 1.0)

All scripts are in `scripts/` and run their own self-test (`<tool> selftest`, no cluster, a few seconds).
The registry is `tests/registry.d/molcas_xray.txt`: run `tests/run_all.sh --only molcas_xray`. The joint test of
`run_molcas.sh` under the real hpc-s3df job wrapper is `tests/integration/test_run_molcas_under_auqjob.sh`
(`tests/run_all.sh --only integration`).
Python tools import the shared reader `lib/auqlib`; set `AUQ_LIB` to use another copy.

Status tags:
- **[validated <date>]**: reproduced a production tool on production files, read-only.
- **[test-model]**: synthetic fixtures only.
- **[mock]**: fake OpenMolcas.

## Overview
| Tool | Purpose | Needs | Status |
|---|---|---|---|
| `run_molcas.sh` (+ `molcas_array.slurm`) | run one input robustly: private node-local WorkDir, explicit memory and threads, landing + outputs check, retry of retryable failures only | bash, OpenMolcas | [mock] + one real run + joint test with the real job wrapper, 23 Nov 2026 |
| `xms_progress.py` | project when running XMS-CASPT2 runs finish, from `.status` + log timestamps; flags WILL-TIMEOUT against the wall limit | python3 | selftest + live runs, 27 Nov 2026 |
| `core_hole_gate.py` | before RASSI: every core block holds the core hole in every root | h5py | [validated 23 Nov 2026] |
| `verify_check.py` | build check: VERIFY PASS only on fresh OK results of standard:000,003 + the 003 energies | python3 | [test-model] 18 Dec 2026 |
| `alter_min.py` | minimal ALTEr lists (at most 16 pairs) | — | [test-model] |
| `inporb.py` | write a reordered INPORB with its TypeIndex (core partitions) | h5py | [test-model] |
| `rasorb_index.py` | relabel the `#INDEX` of a C1 orbital file in place | numpy | [test-model] |
| `optical_spectrum.py` | SF/SO absorption spectrum, SO composition, characters, log validation | h5py, scipy | [validated 23 Nov 2026] |
| `rassi_h5_table.py` | signed SF (or complex SO) transition dipoles, ΔE, f | h5py | [validated 23 Nov 2026] |
| `core_xps_inputs.py` | inputs for TR-XPS of core-excited states and the GS-XPS background | — | [validated 23 Nov 2026] |
| `lib/auqlib/molcas_h5.py` | the one RASSI/RASSCF h5 reader (quirk detection, validation, NTO, TRD) | h5py | [validated 23 Nov 2026] |
| `lib/auqlib/molcas_orb.py` | INPORB read/write with symmetry, TypeIndex | numpy | [validated 23 Nov 2026] |
| `patches/openmolcas/` | CRPR projector fix for v26.06 and the EXPCSF fix for the XCHEM fork (LGPL-2.1 patches) + `check_patch.sh` | patch | [validated 15 Nov 2026 (CRPR), 21 Dec 2026 (EXPCSF)] |

## run_molcas.sh
**Usage:** `source run_molcas.sh; rc=0; run_molcas name.input || rc=$?`. From a shell: `bash run_molcas.sh name.input`.

**Inputs (environment):**
- `MOLCAS`: the build or overlay directory with `pymolcas`.
- `MOLCAS_ENV`: optional conda runtime prefix.
- `MKLROOT`.
- `AUQ_SCRATCH`: node-local scratch, from `site.conf`.
- `AUQ_MOLCAS_MEM_MB`.
- `MOLCAS_TIMEOUT`: optional.
- `RUN_MOLCAS_RETRIES`: default 1.
- `RUN_MOLCAS_SKIP_LANDED=1`.
- `RUN_MOLCAS_EXPECT`: extra outputs to require.

**Outputs:**
- `<name>.log`, `.err` and `.status` next to the input.
- Earlier logs are kept as `.log.prev_<stamp>` and `.log.attempt<k>`.

**Return codes:** these match the auqjob job codes.

| Code | Meaning |
|---|---|
| 0 | landed and every `$CurrDir` output is present |
| 3 | missing input or environment |
| 4 | deterministic failure, never retried |
| 75 | retryable failure (timeout or stall) left after the retries |

**Behaviour:**
- **Success needs both** "Happy landing" **and** every file the input copies to `$CurrDir` (`>>> COPY ... $CurrDir/x`). Extra required files come from `RUN_MOLCAS_EXPECT`.
  - Checked with the real build on 23 Nov 2026: a COPY of a missing file still printed "Happy landing" and silently skipped the next module. The wrapper returns 4.
- **WorkDir:** a private `mktemp -d` under `AUQ_SCRATCH`, removed after the run. A scratch root inside `$HOME` is refused: three parallel WorkDirs once filled a 30 GB home.
- **MOLCAS_MEM is never inherited silently.** Under Slurm the order is:
  1. `AUQ_MOLCAS_MEM_MB`;
  2. otherwise 75 % of the job memory;
  3. an inherited `MOLCAS_MEM` is reported and ignored, unless the job script sets `MOLCAS_MEM_FROM_JOB=1`.

  A `MOLCAS_MEM=8000` exported by a login shell and leaked through `--export=ALL` once made 48 GB CASPT2 jobs run 20–100× slower.
- **Threads:** `MOLCAS_THREADS = SLURM_CPUS_PER_TASK` under Slurm. pymolcas resets `OMP_NUM_THREADS` to `MOLCAS_THREADS`, and a login-shell value of 1 once reached every job. `MKL_DEBUG_CPU_TYPE=5` is set on AMD.
- **Supervision:**
  - If the hpc-s3df job wrapper is sourced (`auqjob_job.sh`, function `auq_run`), the run goes through it, in the job shell itself (no subshell, so the wrapper's TERM/USR1 traps and heartbeat see it):
    `auq_run --name molcas:<proj> --retries 0 --return --progress "${AUQ_PROGRESS:-$PWD/<proj>.*}" --marker "$PWD/<proj>.log:Happy landing" -- env Project=… WorkDir=… pymolcas -f <inp>`.
    The wrapper supplies the heartbeat, the progress-based stall (the stage's `stall_min`; 0 = off), the deadline, USR1 (time limit near → exit 75) and finish-hang (landed but still running → TERM, treated as done). `--retries 0 --return` hand the result back, so the retry policy stays here; the stage's own marker is never reused.
  - Otherwise the only supervision is an optional plain `timeout` (`MOLCAS_TIMEOUT`, one retry).
  - There is no watcher process and never a SIGSTOP. An external SIGSTOP watcher once kept two finished jobs alive for 27 h and 9 h (~1,100 core-h).
  - A stall limit must exceed any legitimate run time: leave it unset (or `stall_min = 0`) for long PT2 runs, and declare PT2/RASSCF stages `restart = none`.
  - **[mock, 23 Nov 2026: joint test with the real auqjob_job.sh and a fake pymolcas, 18 checks]**: delegation (own session, auqjob log line), MOLCAS_MEM scrub, missing COPY → 4, deterministic failure → 4 after one call, stall → TERM to the group (never SIGSTOP) → 75, stall then a landing retry → done with the heartbeat alive, finished-but-hung → TERM / KILL → done, Slurm USR1 → 75.
  - The pre-1.0 call (`auq_run "molcas:$proj" -- …` in a subshell, tested only against a stand-in) would have run the name as the command under the real wrapper, and the subshell hid USR1/TERM and killed the heartbeat on a stall. The joint test fails on that version (4/18).

**Pitfalls:**
- Under `set -e`, `run_molcas x; rc=$?` never reaches `rc=`: the script exits first. Use `rc=0; run_molcas x || rc=$?`. The self-test demonstrates both forms.

**`molcas_array.slurm`:**
- One task per line of `tasks.txt` (`<dir> <name>.input`).
- Restartable: a task that already landed is skipped.
- `unset MOLCAS_MEM` at the top.
- Needs `AUQ_ROOT` or `RUN_MOLCAS_SH`, because Slurm copies the script and its own path is lost.
- Sources the job wrapper from `AUQ_JOB_SH` (exported by `auqjob submit`; `AUQ_JOB_WRAPPER` still accepted) and calls `auq_begin` / `auq_end <rc>`.
- Task lines are 1-based (`SLURM_ARRAY_TASK_ID` = line number); declare the stage `restart = none` for PT2/RASSCF.
- Account, partition and time come from the submitter.

## core_hole_gate.py
**Purpose:** run this before any RASSI on core blocks. A restart that reused a SUPSYM lock built for other orbitals rotated valence orbitals into RAS1. 7 of 8 core blocks then converged to valence states about 26 Eh too low, every log landed, and nothing downstream noticed.

**Checks, per core block (each rasscf.h5):**
- RAS1 electrons of every root = 2 n(RAS1) − holes, within `--occ-tol`.
- RAS1 orbital energies < `--eps-max`. This test is skipped for CI-only runs, which store no orbital energies.
- Lowest root ≥ `--min-gap-ev` above the valence ground state. With `--pt2`, the same test runs on the (X)MS-CASPT2 energies of `<name>.log`.
- Optional identity test (`--ref-orb/--ref-mo`): every RAS1 orbital overlaps > 0.9 with a reference core orbital, e.g. the SCF 1s. This is the test that still works on CI-only blocks.
- `--edge-ev E` sets defaults of eps-max = −E/2 (in Eh) and min-gap = 0.8 E.

**Usage:**
- `core_hole_gate.py --core c*.rasscf.h5 --valence v*.rasscf.h5 --edge-ev E [--pt2] [--json gate.json]`
- or `--dir RUN` with `--core-glob 'core_*/*/*.rasscf.h5'` and `--val-glob 'val/*/*.rasscf.h5'`.

Exit 0 = PASS, 1 = FAIL.

**[validated 23 Nov 2026]** On a production pass/fail pair (8 and 7 core blocks, with symmetry), read-only:
- The relaxed blocks PASS: RAS1 ε −28.2 Eh, 5.000 electrons, gaps 715–718 eV (PT2 713.6–715.9 eV).
- The bad-SUPSYM rerun FAILS: RAS1 ε −0.01 Eh, gap 5.5–8.7 eV.
- Same 18 failure reasons and the same numbers as the production gate.
- The RAS1 occupation was 5.000 in the **bad** blocks too: the hole was in the wrong orbitals. Occupation alone does not catch this. Use the energy test or the identity test.

## verify_check.py
**Purpose:** the only source of `VERIFY PASS` after a build or move (build_and_run.md, smoke tests).

**Usage:** `pymolcas verify --path "$V" --keep standard:000,003` into a fresh, empty `$V`, then `verify_check.py "$V"`
(`--tests` for another list, `--no-energies` to skip the 003 energies). Exit 0 = PASS, 1 = FAIL, 2 = usage.

**Checks:**
- exactly one run log under `$V/log/`, whose `result` is a file, not a symlink;
- every requested test is OK;
- `$V/tmp/standard__003.out` reproduces the check-file E_SCF, RASSCF root 1 and CASPT2 root 1 within 1e-6 Eₕ.

**Pitfall it closes:** `verify` exits 0 on an empty selection ("no tests requested, bye!"), and the default
`$MOLCAS/test/result` symlink still shows the previous run's OK lines (sbin/verify of OpenMolcas b65003763).
`--path` only moves the results; the tests are still read from the installation.

**[test-model]** The selftest builds fixtures for:
- fresh OK;
- an empty selection;
- a stale symlinked result;
- a failed, a skipped and a missing test;
- two runs in one directory;
- the 003 energies reproduced, off by 5e-5 Eₕ, or not kept.

The energy line formats were checked against production logs of the same build. The selftest runs no OpenMolcas.

## alter_min.py
**Purpose:** `place_sets`, `place_ordered_block` and `alter_block` build minimal swap lists.

**Usage:**
- `alter_min.py --nocc N --active 23,25,30 [--ordered]` puts the active orbitals right after the remaining occupied (inactive) orbitals.
- `--window-start k` is also accepted.

**Limit:** more than 16 pairs is **refused**. This build's MaxAlter error message itself crashes ("End of record"). Write a reordered orbital file with `inporb.py` instead.

## inporb.py, rasorb_index.py, auqlib/molcas_orb.py
**`inporb.py partition`:**
- Usage: `inporb.py partition --src orb.h5|orb.RasOrb --inactive 1-25 --ras1 26 --ras2 27-36 --ras3 41,44 --out core.RasOrb`.
- Reorders the orbitals to frozen|inactive|RAS1|RAS2|RAS3|rest and writes the matching TypeIndex.
- Occupations: 2 for frozen, inactive and RAS1; taken from the source for RAS2/3.
- Use it with LUMORB + TYPEINDEX, or with an **absolute** `FILEORB` path plus the counts. FileOrb is opened relative to the WorkDir, so relative paths fail under Slurm.

**`inporb.py counts FILE`:** TypeIndex counts and the ruler check.

**`rasorb_index.py IN OUT`:**
- Usage: `rasorb_index.py IN OUT --inactive N --ras1 .. --ras2 .. --ras3 .. [--expect i=..,1=..]`.
- Relabels a C1 file in place and refuses symmetry.
- Its predecessor wrote one ruler per row, which aborts RASSCF with "Type=4 is UNKNOWN".

**`molcas_orb.py`:**
- Reads and writes INPORB 2.x with any number of irreps, exactly one `* 1234567890` ruler per irrep.
- [validated 23 Nov 2026]: exact round trip of a production RasOrb with 8 irreps and of a C1 bridge RasOrb.

## optical_spectrum.py
**Usage:**
```
optical_spectrum.py rassi.h5 [--log rassi.log] [--so] [--initial k] [--final-min-ev X --final-max-ev Y] [--fwhm 0.3] [--lorentz 0]
                    [--rasscf A.rasscf.h5 ...] [--groups groups.json] [--out DIR]
```

**Computation:**
- SF and SO f from the initial level. In SO, this is the average over its degenerate components (Kramers pairs, M_S), summed over the finals.
- The SF composition of every SO state.
- Broadened spectra (`spectrum_sf.csv`, `spectrum_so.csv`).
- `optical_states.json`, with the validation against the printed f values.
- X-ray use: `--final-min-ev` selects the core finals.

**Characters:** a generic plug-in. `groups.json` holds:
- groups of active orbitals (1-based, in DENSITY_MATRIX order);
- reference occupations;
- ordered rules `[label, group, op, value]`.

Nothing is assumed about the system.

**[validated 23 Nov 2026]** On a production SO RASSI (106 SF, 304 SO states), against the production tool's `optical_states.json`:
- SF energies and f are identical.
- SO |ΔE| ≤ 3.5e-10 eV, |Δf| ≤ 7e-13.
- Leading SF composition identical for 304/304.
- Validation: 695 printed SF and 6574 printed SO pairs reproduced to ≤ 4.1e-8 relative.

## rassi_h5_table.py
**Usage:** `rassi_h5_table.py rassi.h5 [--from 1] [--to 2,3] [--so] [--input-phases] [--log rassi.log] [--json|--csv]`.

**Output:**
- Signed SF transition dipoles (SFS_EDIPMOM, one consistent set of RASSI eigenvector phases).
- With `--so`: complex SO dipoles.
- `--input-phases` undoes the RASSI eigenstate signs relative to the JobIph roots.

**Rule:** take every quantity that multiplies two interfering paths from **one** set of vectors (core_hole_states.md).

**[validated 23 Nov 2026]** On a published-case RASSI(GS × CE): printed f reproduced to 9e-10. The two signed dipoles have opposite signs, as in Example B.

## core_xps_inputs.py
**Purpose:** eight inputs in one RAS partition with up to 2 RAS1 holes.

| Input | What it is |
|---|---|
| `gs_xps` | ground state |
| `ce_xps` | core-excited states, HEXS |
| `dch` | two-site double core holes, DEXS |
| `dys` | RASSI DYSO + DYSExport |
| `mu` | signed pump dipoles |
| `gs1` | ground state in the production 1-hole partition (new) |
| `ip1` | single-core-hole cation, HEXS (new) |
| `gsdys` | Dyson orbitals of the ground-state XPS background (new) |

**Options:** `--steps` selects a subset. `--sym-ip`, `--spin-ip`, `--nroots-ip` and `--holes-ip` set up the background.

**Pitfall:** RASSI refuses JobIphs with different RAS1 hole limits. The background (1 hole) therefore needs its own GS run (`gs1`); it cannot reuse `gs_xps` (2 holes).

**[validated 23 Nov 2026]** With the published-case parameters, all 8 inputs are identical line by line to the validated runs. Only the file stems differ (`gs1` ↔ the production GS run).

## auqlib/molcas_h5.py (the one reader)
**Functions:**
- `read_rassi(path, undo_sfs_signs=False)`
- `so_dipoles(r)`
- `so_composition(r)`
- `validate(r, log)`
- `state_table(r, character=callback)`
- `TransitionDensities(path).get(i, j)`
- `nto(T, S)`
- `check_trd_contraction(path)`
- `read_rasscf(path, ci=False)`
- `ras_occupations(s)`
- CLI: `molcas_h5.py info file.h5 [--log]`

**Quirks of this build, detected rather than assumed** (`r["quirks"]` lists what was found):

| Item | Detection |
|---|---|
| `SFS_EDIPMOM` | layout (3,n,n) or (n,n,3) |
| `SOS_EDIPMOM` | written as zeros: rebuilt as U^H (μ_SF ⊗ δ_MS) U |
| `SOS_COEFFICIENTS` | stored as **U^H** in this build, chosen among U, Uᵀ, U*, U^H by the residual of H_SO |
| `HSO_MATRIX` | with or without SF energies on the diagonal |
| `SFS_COEFFICIENTS` | orientation from the ORIGINAL_OVERLAPS metric; sign/purity of the eigenstates vs the input states |
| TRD | all zero without TRD1; only i ≤ j stored |
| symmetry | per-irrep flat blocks for AO overlap and MO vectors, row/column orientation per block |

**Reading `SOS_COEFFICIENTS` as Uᵀ** (an earlier project convention):
- |μ| comes out right;
- the phases come out conjugated;
- the eigen-residual is 8e-5 instead of 4e-14;
- the Rayleigh energies are off by ~1e-4 relative.

Coherent sums with complex amplitudes need U^H.

**[validated 23 Nov 2026]**
- 344-SF/976-SO production file: printed f reproduced to 5.0e-9 relative on 8551 SF and 114,982 SO pairs (read in 18 s). Compare the SO pairs in file order: re-sorting by energy mixes degenerate partners.
- TRD contraction of a production C1 RASSI: 1.9e-15 a.u.; sign −1 (electron charge), not transposed.
- C1 bridge files: 432 production snapshots through `xas_bridge.py` (scripts_xray.md).

## patches/openmolcas: CRPR fix
- **Bug:** in v26.06, `MKPROJ` takes the first NASH MO columns, which are the inactive ones. With NFRO+NISH > 0, CRPR silently does nothing.
- **Patch:** `crpr_mkproj_nish.patch`, LGPL-2.1, header with notice. The code is identical to the production overlay.
- **Before applying:** `bash check_patch.sh <OpenMolcas src>` says whether it applies, is already applied, or conflicts;
  a patch whose file the tree lacks is skipped (written for another tree, such as the XCHEM fork's EXPCSF patch, or
  moved upstream).
- **Build:** a full rebuild, or a rasscf-only overlay next to an untouched shared build. See `patches/openmolcas/README.md`.
- No sources or binaries are shipped.

## xms_progress.py
**Usage:** `xms_progress.py RUN_DIR [RUN_DIR ...] --limit-h 48 [--warn 0.9]` (exit 1 if any run is projected to overrun);
`xms_progress.py selftest`.
- Reads `<name>.status` (live) and `<name>.log` (buffered, but its "Start Module" timestamps are written at once).
- XMS solves ket J, then couples bras 1..N ("MCCTL: Multistate coupling between state I and J out of N"):
  progress = (J − 1 + I/N)/N. Projection = CASPT2 elapsed / progress; job end = job elapsed + remaining CASPT2.
- **Use:** 1–2 h after a long PT2 starts, then every few hours, from the watcher that waits for the job. Cancel what is
  projected past the limit (a timeout restarts a non-restartable run from scratch).
  [validated 27 Nov 2026, a hydrated transition-metal anion project: it would have flagged five blocks after ~2 h that
  instead ran 42.7 h of 48 h.]
