# Build and run OpenMolcas on S3DF

Status tags:
- **[validated <date>]**: ran on real production data.
- **[test-model]**: validated on a small test system.
- **[mock]**: logic tested with fake programs only.
- **[pending]**: not yet confirmed in production.

Placeholders: `<software-root>/` = the user's one software root (hpc-s3df [software_root.md](../../hpc-s3df/references/software_root.md)). Site facts (build path, node-local scratch) go
to `site.conf` (`MOLCAS=<software-root>/openmolcas/v26.06-mkl-omp`, `AUQ_SCRATCH=<node-local scratch>`), not into scripts.
Example A: [case-studies](../../case-studies/SKILL.md).

## The shared build [validated]
- **Version:** OpenMolcas v26.06-890-gb65003763 (git `b65003763f488a3519f88638accba262aa4ef42c`), at `<software-root>/openmolcas/v26.06-mkl-omp`. Several projects use it read-only. Do not rebuild it in place.
- **Build settings:** Release, `-fdefault-integer-8 -fopenmp -O2`, GNU Fortran from conda-forge (gcc 12.4.0-2), HDF5 from a conda env (libhdf5.so.320).
  - **CPU target on clusters with mixed CPUs:** `-march=x86-64-v3` (AVX2/FMA, e.g. with `-mtune=znver3`), never `-march=native` and never AVX-512:
    a build made on an Intel login node can SIGILL on AMD Zen2/Zen3 compute nodes, and the reverse. [reported 18 Dec 2026 by a group site, ETH Euler,
    whose builds use exactly this; the same failure class as the PySCF AVX-512 crash validated here, pyscf skill]
- **An ILP64 BLAS is required.** The conda OpenBLAS is LP64. Validated here: Intel MKL 2020u4 ILP64 (`mkl_gf_ilp64`, `mkl_gnu_thread`) from the site's Intel installation (MKL is free of charge under the ISSL). Also reported working: the system oneAPI MKL 2023.2 ILP64 on a site without an MKL module (ETH Euler; tests 000 and 003 pass) [reported 18 Dec 2026]. Free alternative: OpenBLAS built with `INTERFACE64=1` [untested here].
  - `MKL_DEBUG_CPU_TYPE=5` was set on the AMD EPYC nodes (compute and login); newer MKL releases may ignore it, so it is harmless rather than required.
- **A `LINALG=Internal` build** is fine for tests, not for production.
- **Smoke tests after any build or move** [validated 15 Nov 2026; procedure revised 18 Dec 2026]:
  ```bash
  V=$(mktemp -d <scratch>/verify.XXXX)                      # fresh and empty, outside the installation
  pymolcas verify --path "$V" --keep standard:000,003      # group form; --path = where the results go
  python3 <auqchem>/skills/openmolcas/scripts/verify_check.py "$V"   # the only source of VERIFY PASS
  ```
  - **Never trust the exit status or `$MOLCAS/test/result`.** `pymolcas verify 000 003` looks the tests up in the
    virtual group `.default`; when that selects nothing it prints "no tests requested, bye!" and still exits 0, and so
    does a group that does not exist (seen here 18 Dec 2026; reported by a group site, ETH Euler, where the group form
    ran the tests). Without `--path` the results go inside the installation, where `result` is a symlink to the newest
    run's log: a run that selected nothing leaves an earlier run's OK lines in place.
  - `verify_check.py` passes only a result written by this run: exactly one run log in the fresh directory, both
    `standard:000` and `standard:003` OK (a missing, failed or skipped test fails).
  - 003 must reproduce its check file (E_SCF −2094.329154622485, RASSCF root 1 −2097.012839519684, CASPT2 root 1
    −2097.031303709395 Eₕ; the test suite's own numbers). `--keep` keeps the passed test's output
    (`$V/tmp/standard__003.out`), which `verify_check.py` reads; without it the check fails.
  - a pipeline's stage 00 should do the build plus this check, and print `VERIFY PASS` only from `verify_check.py`.

## Patched executables without touching the shared build: an overlay [validated 15 Nov 2026]
- **Pattern:** an overlay next to the shared build (`<software-root>/openmolcas/v26.06-mkl-omp-crpr`, registered; never inside a project) holds symlinks to every file of the shared build, plus one relinked `rasscf.exe` with the CRPR fix (`mkproj.F90`). The fix ships as [patches/openmolcas/crpr_mkproj_nish.patch](../../../patches/openmolcas/crpr_mkproj_nish.patch) (LGPL-2.1) with `check_patch.sh` (applies / already applied / conflicts / skipped when the tree lacks the file) and the overlay or rebuild recipe in [patches/openmolcas/README.md](../../../patches/openmolcas/README.md). See core_hole_states.md.
- **`pymolcas` must be a copy, not a symlink.** It resolves its own real path and would otherwise run the shared build's executables.
- **Scope:** point `MOLCAS` at the overlay only in the project that needs it. Everything else keeps the shared build unchanged.

## The run wrapper: [scripts/run_molcas.sh](../scripts/run_molcas.sh) [rules validated Nov 2026 as project wrappers; the bundled version: mock + one real v26.06 run, 23 Nov 2026]
Usage, environment and return codes (0 / 3 / 4 / 75 = the auqjob job codes): [scripts_openmolcas.md](scripts_openmolcas.md).
The generalised wrapper replaces the per-project `run_molcas()` of `config/site.sh`; `molcas_array.slurm` runs one input
per array task with it.
- **WorkDir:** a private one under `AUQ_SCRATCH` (node-local, e.g. `/lscratch/$USER`), removed afterwards; a scratch root inside `$HOME` is refused.
- **Success means "Happy landing" in the log**, not the return code, **and** every file the input copies to `$CurrDir` (a landed run with a missing copy returns 4). On failure the wrapper prints the first `ERROR` line.
- **Timeout + one retry, for short restartable stages only.** With `MOLCAS_TIMEOUT` set it runs `timeout -k 60 T pymolcas`, then retries once. `timeout` kills the whole process group, and no orphans were left. Tested with a real job.
  - **Sporadic slowdowns:** about one run in 30 is ~100× slower. Example: SEWARD took 25 min instead of seconds, on a node where other runs were fast. Budget timeouts at ~10–20× the normal time.
  - For a per-snapshot stage of ~5 min, a 15 min limit (instead of 1 h) cut a stall from 16 to 4 core-h.
- **Long non-restartable runs (XMS-CASPT2/RASPT2, large RASSCF, RASSI-SO): no fixed stall timeout below the Slurm limit** [validated Nov 2026, Example A extension runs].
  - What happened: a wrapper timeout (~70 h) shorter than the 3.5-day Slurm limit killed an XMS-RASPT2 that had already solved all 16 states and was still progressing; the retry started from scratch (~70 h lost).
  - Rule: for PT2-class stages use no wrapper timeout (`MOLCAS_TIMEOUT` unset), or a progress-based one: under the hpc-s3df job layer `run_molcas.sh` hands the run to `auq_run`, whose stall check fires only when none of the run's `.log`/`.status` files changed for `stall_min` (set in `config/stages.ini` to several × the measured time per state, never below a legitimate silent phase, or 0). Never a stall or timeout shorter than the Slurm limit for a run that cannot restart. The "10–20× normal" rule above applies to short per-snapshot stages.
  - Declare PT2/RASSCF stages `restart = none` in `config/stages.ini`: they do not resume, so the guard never requeues them or routes them to a preempting association, and `auqjob resume` does not resubmit a deterministic failure.
  - Never protect a running job by stopping (SIGSTOP) or patching its wrapper from an agent-side watcher: when the watcher died, two finished jobs sat idle on 32 cores for many hours. Cluster-side stall detection: [hpc-s3df](../../hpc-s3df/SKILL.md).
- **Budget every phase, including the last one** [validated Nov 2026, Example A extension runs]. A job whose roots were all done died at the wall-time limit in the final XMS multistate coupling, which had not been budgeted (methods_soc_and_benchmarks.md, "Cost"). A fallback placed after a primary attempt in the same job never runs if the primary eats the wall time: cap the primary or make the fallback its own stage.
  - **Project a running XMS from its `.status` line** [validated 23–25 Nov 2026, a hydrated transition-metal anion project].
    - The line reads "MCCTL: Multistate coupling between state I and J out of N": ket J is solved, then coupled with bras 1..N. So progress ≈ (J − 1 + I/N)/N.
    - Check it against the wall limit after an hour or two, and cancel what cannot finish rather than let a timeout restart it.
    - Caught this way: six C1 XMS runs that would have died at 24 h, moved to a 2.5–4.4× faster node type with 48 h; and an IPEA-0.25 block projected at ~130 h against 48 h.
- **"Happy landing" is necessary, not sufficient: idempotent pipelines must not reuse a broken run** [validated Nov 2026, Example A extension runs].
  - What happened: an SA-RASSCF diverged (+43 Eₕ); its CI-only fallback then ran in the diverged orbitals and landed happily. A "skip stages that already landed" pipeline would have reused it.
  - Rule: before a resubmission, move the failed run directory aside (`<dir>.failed_<date>`); a stage counts as done only when its gate passes (orbital characters, energies in the expected window, n(core) for core stages), not on the landing line alone.
- **Under the job layer** [mock, 23 Nov 2026: joint test with the real auqjob_job.sh and a fake pymolcas, `tests/integration/test_run_molcas_under_auqjob.sh`, 18 checks]. `run_molcas.sh` calls, in the job shell itself (no subshell):
  `auq_run --name molcas:<proj> --retries 0 --return --progress "${AUQ_PROGRESS:-$PWD/<proj>.*}" --marker "$PWD/<proj>.log:Happy landing" -- env Project=… WorkDir=… pymolcas -f <inp>`.
  - No subshell, so the wrapper's TERM/USR1 traps and its heartbeat see the run; `--return` and `--retries 0` leave the retry policy to `run_molcas.sh`; the marker is this run's own landing (the stage marker is not reused: an earlier input of a multi-input job would "fail" on it).
  - Checked: delegation (own session), MOLCAS_MEM scrub, missing COPY → 4, deterministic failure → 4 after one call, stall → TERM to the group (never SIGSTOP) → 75, a stall then a landing retry → done with the heartbeat alive, finished-but-hung → TERM (KILL if ignored) → done, Slurm USR1 → 75.
  - What it caught: the pre-1.0 call `auq_run "molcas:$proj" -- …` inside a subshell passed the name where the wrapper expects options, so the wrapper would have executed the name as the command (every run failed), and the subshell hid USR1/TERM and killed the heartbeat on a stall. It had been tested with a stand-in `auq_run` only.
  - `molcas_array.slurm` sources the wrapper from `AUQ_JOB_SH` (exported by `auqjob submit`; `AUQ_JOB_WRAPPER` is still accepted).
- **Retry only timeouts.** A deterministic OpenMolcas error must stop the retry chain. Orphaned backup runners once restarted failed stages with the identical input, which would have failed the same way.
- **Under `set -e`, write `( … ) || rc=$?`.** Otherwise the script exits before it prints why OpenMolcas failed.
- **A rerun must never erase the failed log** [validated 16 Nov 2026].
  - What happened: a 10-root XMS-RASPT2 (11 h) ended without "Happy landing", and the rerun's `rm -f <name>.log` destroyed the only evidence.
  - Rule: rename old logs (`.log.prev_<date>`, `.log.attempt<n>`), and have drivers append (`>>`) to their stage logs.
  - Probable cause of that failure [pending]: the input still contained CASPT2 `PROPerties`. Runs without it are the control.

## Threads [validated 15 Nov 2026]
- **pymolcas overwrites `OMP_NUM_THREADS` with `MOLCAS_THREADS` (default 1) before every module.**
  - Symptom: the log header says "1 thread", and only MKL is threaded.
  - Fix: export `MOLCAS_THREADS` in the stage script (`run_molcas.sh` sets it to `SLURM_CPUS_PER_TASK` under Slurm). Runs made without it were OpenMP-serial.
- **RASSI:** runs with 1 and with 6 OpenMP threads agree to 6·10⁻¹³ a.u., and more threads did not speed RASSI up noticeably.
- **XMS-CASPT2/RASPT2: `MKL_NUM_THREADS=1`, keep OpenMP at N; `run_molcas.sh` does this for every `&CASPT2` input** (`AUQ_MKL_THREADS_PT2` overrides) [validated 18–19 Nov 2026, Example A extension runs; 27 Nov 2026, a hydrated transition-metal anion project].
  - What happened: such runs spent hours in HEFVAL/MKTG3 (transition 3-RDMs) with MKL threads spinning on short `ddot` calls (seen in a gdb stack), worst on loaded nodes.
  - `MKL_NUM_THREADS=1` with `MOLCAS_THREADS`/`OMP_NUM_THREADS` = 32 was 1.8× faster on the test.
  - **Not only for large active spaces:** a 13-orbital RAS with 96–120 roots per block, MKL = OpenMP = 16, varied 15–50× at random between symmetry-equivalent blocks: 30–90 s per coupling pair in five blocks, ~1.8 s in three.
    - The five ran 42.7 h of 48 h before a projection was made.
    - Restarted CASPT2-only from their saved JobIph with MKL 1: ~0.5–1 s per pair, i.e. ~2 min per ket instead of ~10 h.
    - The lesson had been in the tree for a week, but the project's scripts (and this wrapper) had not applied it: it is now the default.
- **RASSI(-SO) too: `run_molcas.sh` runs every `&RASSI` input with MKL 1** [validated 27 Nov 2026, same project].
  - A 992-state SO-RASSI (16 JobMix, EJOB) with MKL = OpenMP = 16 did 11.8 state pairs/s in a valence×core block and ~5 in core×core blocks (0.19 s/pair, 12.5 of 16 cores busy). The 2× run, with the same settings on the same node type, had done ≤ 0.029 s/pair.
  - The same input, same node, MKL 1: 178 pairs/s in the same kind of block (15×), ~30× in core×core blocks. It finished in 1.6 h; the slow run was racing an 11 h wrapper timeout it could not meet.
  - **Size it small:** with MKL 1 this RASSI was effectively serial (User/Wall 0.84 on 16 allocated cores). Ask for 2–4 cores and the memory it needs, not a full 16-core slot.
  - Project RASSI as well as CASPT2: `scripts/xms_progress.py` reads the RASSI status ("Trans. dens. matrices for states A and B") and projects from two samples. Pass the smaller of the wall limit and any wrapper timeout (`MOLCAS_TIMEOUT`).

## Memory [validated 22 Nov 2026, a hydrated transition-metal anion project]
- **Every Slurm script sets `MOLCAS_MEM` itself.** With `--export=ALL`, a `MOLCAS_MEM=8000` left in the submitting shell reached the jobs; CASPT2 spilled to disk and some blocks ran 20–100× slower.
- **Check the memory line in the log header** ("… GB of memory") of the first job of every array, and unset `MOLCAS_MEM` in the user's shell scripts that submit. Slurm export rules: [hpc-s3df](../../hpc-s3df/SKILL.md).
- **Implemented** [mock, 23 Nov 2026]: `auqjob submit` scrubs the submitting shell's `MOLCAS_MEM` and thread variables; `molcas_array.slurm` unsets `MOLCAS_MEM`; `run_molcas.sh` takes `AUQ_MOLCAS_MEM_MB` or 75 % of the Slurm job memory and reports an ignored inherited value. A stage script that sets `MOLCAS_MEM` itself on purpose exports `MOLCAS_MEM_FROM_JOB=1`.

## Disk [validated 15 Nov 2026]
- **Never put the WorkDir in the 30 GB home.** This includes `$CLAUDE_JOB_DIR`, which lives there.
  - A cc-pVDZ run on a C₆ aromatic writes ~1 GB of integrals. Three parallel runs filled the home and were killed (rc 250).
  - Use `/lscratch/$USER/...` on login nodes and node-local `/lscratch/$USER` in Slurm jobs.
- **Only the last RASSCF of an input survives in `$Project.rasscf.h5`.** Copy it after each RASSCF if you need it later.

## Numerical frequencies [validated 12 Nov 2026]
- **Serial SLAPAF numerical frequencies** took ~1.7 h per point on a starved node.
- **Instead, use a parallel Slurm array of 6N+1 single-gradient jobs** with central differences and Eckart projection (a project tool `numhess.py` in three stages: displacements, gradient array, assembly; pattern, not shipped). Each XMS-CASPT2 gradient ran in ~0.5–1 min for a small molecule.
- **Missing gradient:** if one displacement fails or stalls, use a one-sided difference against the reference for that column. The frequencies changed by < 0.1 cm⁻¹.
- **Molden file for SHARC `wigner.py`:** `[FREQ]`; `[FR-COORD]` in bohr; `[FR-NORM-COORD]` as Cartesian L/√m_amu.

## Running OpenMolcas from drivers
- **Login-node production** (when the Slurm core cap is full): run drivers with a lock + heartbeat, and let queued Slurm jobs skip finished stages (../../hpc-s3df/references/environment_storage_testing.md).
- **Never edit a running bash driver in place.** Write a new file and `mv` it over the old one.
  - Bash once kept reading an edited file at its old byte offset and executed a fragment of the new text.
  - It was harmless only because the drivers check "Happy landing".
- **SHARC_MOLCAS** runs OpenMolcas in node-local scratch, which is wiped at the end of the job. Copy failed outputs before retrying (../../sharc/references/running_restarts_and_qm_failures.md).
- **A `>>> COPY` of a missing file ends the input silently** [validated 17 Nov 2026]. The modules after it do not run, and the log still ends with "Happy landing". Check that every expected output file exists, not only the landing line; `run_molcas.sh` does, and returns 4 [validated 23 Nov 2026, local v26.06 run: H₂/STO-3G with a COPY of a missing file].
  - **This build writes no `$Project.caspt2.h5`** [validated 22 Nov 2026, a hydrated transition-metal anion project]: a `>>> COPY $Project.caspt2.h5` after CASPT2 silently skipped the RASSI that followed. Never COPY optional files before later modules; take PT2 data from the JobMix (RASSI `EJOB`) or the log.
- **Index-based keywords (`SUPSYM`, `ALTER`, `CIROOT` positions) refer to the orbital file actually read.** A restart from another orbital file must rebuild them from that file: core_hole_states.md, "Index-based keywords".
- **`MaxAlter` = 16 in this build** [validated 22 Nov 2026, a hydrated transition-metal anion project]. With more `ALTER` pairs the error path itself crashes ("End of record", `proc_inp.F90`), which looks like a random failure. Build minimal swap lists (≤ 16 pairs) and verify the resulting orbital spaces against the orbital file.

## Bigger basis from existing orbitals: EXPBAS [validated 17 Nov 2026, GATEWAY + EXPBAS smoke test]
- **Per-element basis in the XYZ input:** `Basis = ANO-RCC-VDZP, C.ANO-RCC...8s8p4d.` (default, then element overrides; contraction labels like `...8s8p4d.` select the number of ANOs per l).
- **EXPBAS works only between general contractions of the same ANO or cc basis on the same centres**, e.g. VDZP → the maximal ANO-RCC contraction of one element. Type indices are kept (inactive / active / secondary). It cannot add a centre, so a ghost centre with an extra Rydberg set needs fresh orbitals (SCF + active-space selection).
- **Inputs:** `RUNFIL1` = the GATEWAY runfile of the small basis, `RUNFIL2` = that of the big basis, `INPORB` = the small-basis orbitals.
- **Output:** `$Project.ExpOrb` in the WorkDir, not a file named `EXPORB`. Copy `$Project.ExpOrb`; copying `EXPORB` fails and, by the point above, silently ends the input.
- **Inline basis sets** (e.g. an even-tempered diffuse set on a ghost centre): `<label> / Inline`, then `charge lmax`, then per l `nPrim nContr`, the exponents and the contraction matrix (manual, basis-set section). The basis library already contains a zero-function ghost, `X.ANO-RCC..0s.0s.`.
