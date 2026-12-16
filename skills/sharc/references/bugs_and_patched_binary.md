# SHARC 4.1 bugs found in production and the patched binary

Status tags:
- **[validated <date>]**: ran on production data.
- **[test-model]**: validated on SHARC's LVC test model.
- **[sandbox-tested] / [mock]**: logic tested with fake programs only.
- **[pending]**: not yet confirmed in production.

Placeholders: `<software-root>/sharc/4.1` is the upstream build (software root: hpc-s3df software_root.md) (commit ec7ae737, upstream `main`; the valid keywords are in `source/input.F90`).

- **Patched build:** [patches/sharc/](../../../patches/sharc/README.md) (GPL-3.0-or-later; patch files only, no SHARC source or binary): `0001`–`0003` + `series`, `build_sharc_patched.sh <SHARC_SRC> <BUILD_DIR> [--dry-run]` (BUILD_DIR = `<software-root>/sharc/4.1-patched`, registered) (copies the source, applies the series, builds with `-finit-local-zero -finit-derived`, installs atomically, records UPSTREAM_COMMIT and PATCHES) and `SHARC_MOLCAS_remedies.py` (the interface subclass, loaded at run time over the unchanged upstream `SHARC_MOLCAS.py`). Run the build via `$SHARC_X`.
- **Reading the SHARC manual on S3DF:** its text version is empty and there is no pdftotext. zlib-decompress the PDF streams and regex out the TJ/Tj text (~15 lines of Python).

## Bug 1: control fields read but never set [validated 13 Nov 2026, production + LVC]
Upstream's Intel build keeps these fields in zeroed static memory, so they come out 0 by luck. **A gfortran build puts them on the stack, where they get random values, different in every run.** Upstream main is still affected. Always check `restart.ctrl` after step 0.

| Field (position in `restart.ctrl`) | Bug | Effect |
|---|---|---|
| `army_ants` (5 lines after `! hopping_procedure`) | never assigned | any value ≠ 0/1 **skips surface hopping entirely** (`integrators.f90`: only 0 or 1 call a hopping routine). In a first 20-trajectory ensemble, 13 had it ≠ 0 and made 0 hops |
| `phase_correction_algo` (6 lines after `! calc_phases`) | the default is set under `if (calc_overlap==1)` **before** calc_overlap is assigned (input.F90 l. 1250 vs 1430), and the keyword is then ignored as well | 1 = Zhou's algorithm, whose `do while` has no exit: it **hangs** (sharc.x at ~95 % CPU after the QM call). That was the old "EDC + tdm hung at step 26" on LVC inputs with `phase_correction_algo zhou2020`. Any other garbage value = no phase correction at all (6/20 trajectories) |
| `ktdc_method`, `traj%microtime` at start, `state_diag_old` at step 0 | read before being set | harmless with overlaps and in practice (t₀ came out 0) |

**Fix** (`0003-uninitialised-controls-zhou-cap-calc-dipole.patch`, `build_sharc_patched.sh`):
- explicit defaults (`army_ants = 0`, Akimov phase correction; the keyword is honoured);
- a 100-sweep cap on Zhou's loop;
- compiled with `-finit-local-zero -finit-derived`, so every other unset field is 0, as in the Intel build.

**Validation:**
- the stored values are 0/0 in every run, and reruns are bit-identical;
- seeds where the unpatched binary happened to get clean memory give output identical to the patched one: no physics change, the randomness is removed;
- the hung LVC run passes once the phase setting is 0.

**Guard:** `scripts/sharc_ctrl_check.py` reads `restart.ctrl` after step 0 and stops the job on non-zero values. Every trajectory job runs `$SHARC_X` and this check.

**Any LVC keyword test made with the unpatched binary was uncontrolled** (hops depended on garbage). Redo such tests with the patched binary.

## Bug 2: a restart drops the dipole request [validated 16 Nov 2026]
- **Cause:** `restart.f90` writes and reads `calc_dipolegrad` but not `calc_dipole`. `input.F90:3087` sets `calc_dipole=1` unconditionally on a fresh run, but a restart leaves it at 0.
- **What you see:** after any extend, resume, watchdog restart, requeue or preemption, QM.in contains `SOC GRAD all OVERLAP` without `DM`, and `output.dat` keeps the last DM. |DM| is identical while the signs flip with the phase tracking, so the steps are *not* bit-identical and the problem is easy to miss.
- **What it breaks:** energies, SOC, gradients and overlaps are fine, but every dipole-based observable mapping fails after the restart point.
  - In a 50-trajectory ensemble: 11 trajectories, 2130 steps, 427 K-edge delays with `mapping_ok=False`.
  - It first looked like "extended trajectories fail the mapping after the old tmax" (SHARC residual ~1, SOC residual 2).
- **Fix:** in `read_restart_ctrl`, set `ctrl%calc_dipole=1` after `calc_dipolegrad`. Part of `0003-…`; rebuild sharc.x and record its sha (`build_sharc_patched.sh` does).
- **Check:** restart a copy past tmax with a fake `QM/runQM.sh` that saves QM.in and exits 1. The old binary asks for no DM; the patched one asks for `SOC DM GRAD all OVERLAP`.
- **Detection:** `scripts/dm_check.py --traj <dir>` lists steps whose |DM| equals the previous step's to 1e-10; `--step K` exits 3 when step K has no computed DM (replaces the old `--snap`). The X-ray bridge marks such steps itself (`xray-spectroscopy/scripts/xas_bridge.py from-traj`, stale-DM flag).
- **Moving running trajectories onto the fixed binary:** requeue them right after a step was written (`auqjob requeuehold <id>` + `release`; ../../hpc-s3df/references/auqjob.md). The legacy guard's `restart-stale` subcommand was project-specific and is not ported.
- **Rescue of the affected delays** [validated 16 Nov 2026]:
  - SOC-only sign recovery (the project snapshot tool's `--soc-signs` mode: pattern, not shipped as such) reproduced the signs and t of 4141/4141 test delays. The shipped bridge (`xas_bridge.py`, xray-spectroscopy) uses SOC-only signs automatically on stale-DM steps.
  - An offline rescue script (`rescue_no_dm.py`, pattern, not shipped) re-analysed 387/389 delays. Two had SOC residuals of 0.021–0.022, above the 0.02 tolerance, and were left out.
- **Audit of other fields** set in input.F90 but not restored on restart: decoherence_beta and decotime_method (DoM only, not EDC), laser fields, thermostat, write_NACdr (output only), restart_rerun_last_qm_step. None matters for EDC without a laser.

## LVC with point charges and QM/MM (SHARC_LVC multipolar fits, SHARC_QMMM, SHARC_OPENMM) [validated 5 Dec 2026, LVC/MM smoke runs of a hydrated transition-metal anion]
Patches: `patches/sharc/0004-…` and `0005-…` (sharc.x, in `series`) and three interface patches outside `series` (Python overlay,
recipe in [patches/sharc/README.md](../../../patches/sharc/README.md)). The recipe and gates: keywords_and_lvc_tests.md, "LVC/MM".

| # | Where | Bug | Effect | Fix / workaround |
|---|---|---|---|---|
| P1 | `SHARC_LVC.py` multipole energy | the dipole term uses R = r_atom − r_pc with the +R/R³ prefactor, opposite to the physical (and resp.py) convention | the dipole part of every fit enters H and its gradients with the wrong sign; charges and quadrupoles unaffected | write the fit dipoles × −1 in the template; the single-point gate fixes the sign (it passed only with −1) [code reading + test] |
| P2 | `SHARC_LVC.rotate_multipoles(_deriv)` | the quadrupole tensor is built with 0.5 × the off-diagonal entries and 2 × the rotated off-diagonals are returned, while the energy uses the entries as full tensor elements | correct at zero rotation only; with `do_kabsch` the error grows with the solute orientation (a solute in water rotated 0.2–2.4° in 50 fs: MCH energies off by up to 1.6e-4 Eh; SHARC's rotation reproduced them to 4e-8 Eh) | `lvc-multipole-rotation.patch`; or fits of order ≤ 1; or keep the solute at the reference orientation (gas phase) |
| P3 | `SHARC_LVC.py` | SOC not rotated with the Kabsch matrix (known upstream); the `el_quadrupole` rotation uses the unrotated array | spin axes body-fixed (as in every SHARC_LVC run); `el_quadrupole` only matters if requested | none needed for population dynamics; state it |
| P4 | `SHARC_OPENMM.run()` | the energy is requested from OpenMM only when `h` is requested, but always read | sharc.x's gradient-only call after a surface hop ("GRAD n", no H) crashes every SHARC_QMMM + OpenMM trajectory at its first hop (3/3 smoke runs) | `openmm-energy-on-gradient-only-calls.patch` |
| P6 | `electronic.f90` / `nuclear.F90` (sharc.x) | with `ekincorrect` ≥ 2, a hop whose hopping direction has zero norm (MCH states of different multiplicity or M_S, coupled only by SOC: no overlap, no effective NAC) passes the frustration test for any gap (Δ = 4a·E + b² = 0) and is rescaled by 0/0 | Ekin = NaN, the next QM call crashes; 5 of 110 LVC/MM runs in water (a doublet→quartet hop 0.6 eV uphill, doublet M_S hops up to 4.5 eV uphill), 2 of 100 runs of a gas-phase LVC bracket set (M_S hops), 0 of 200 runs of the main gas-phase set | `0005-…`: masked-velocity criterion for that hop (both were then frustrated). Check any ensemble with `grep -l NaN */output.lis` and count hops across (multiplicity, M_S) blocks |
| P5 | `integrators.f90` (sharc.x) | the velocity-Verlet integrators rewrite `restart.traj` every step and ignore `nowrite_restart_files` | `restart.traj` ∝ nstates² × natom: 837 MB and ~20 s of a 23 s step (76 states, 229 atoms); 11 GB and ~5 min per step at 3270 atoms | `0004-…` + `nowrite_restart_files` (2.5 s per step; output.lis identical; no restart possible, so short runs only) |

Feature (not a bug), `qmmm-static-point-charges.patch`: `SHARC_QMMM_STATIC_PC=<file>` adds frozen point charges
(x y z q, bohr) to the QM child's field without making them atoms of the dynamics: a small moving MM shell plus a
frozen outer shell, when sharc.x cost forbids a large moving droplet.

## Build fixes shipped as 0001 and 0002 [validated 2026, production gfortran/conda build]
- **0001, LP-ZPE restart write (`restart.f90`):** upstream writes the LP-ZPE counts and loops over the `lpzpe_*` arrays even when LP-ZPE is off (`zpe_correction /= 2`). They are then never assigned or allocated, so a gfortran build can crash at the first restart write, or write a `restart.ctrl` the reader cannot parse. The patch writes zero counts unless LP-ZPE is active; the reader is unchanged.
- **0002, wfoverlap with Perl ≥ 5.18 (`wfoverlap/source/write_allocmod.pl`):** `foreach $type qw(...)` is a syntax error in current Perl, so `my_alloc.f90` is not generated and the wfoverlap build fails. Build-only fix (`foreach $type (qw(...))`).

## SHARC_MOLCAS with OpenMolcas v26.06: every NACDR request fails [validated 17 Nov 2026, Example C]
- `_get_overlaps` expects a `++` line after "OVERLAP MATRIX FOR THE ORIGINAL STATES"; v26.06 ends that block with `--- Stop Module`, so the parser runs off the block (IndexError) and every NACDR request dies.
- Fixed in `patches/sharc/SHARC_MOLCAS_remedies.py` (read numeric lines until the first non-numeric one; its selftest checks both layouts). The same subclass carries the QM remedy ladder (running_restarts_and_qm_failures.md) and the samestep step-0 JobIph save (step0_step1_checks.md).

## Other restart facts [validated]
- **Extending a finished trajectory:** with fixed-step velocity Verlet, the simulation time comes from the input's `tmax`, not from the restart file (input.F90). So edit `tmax` and insert `restart` at the top of the input.
- **Never edit `tmax` in a started trajectory** (one with an `output.lis`) except through this extend path. It has restart data, and other edits are unsafe.
- **The input's printlevel is ignored on restart.** Edit line 1 of `restart.ctrl` instead.

## Debugging a spinning or misbehaving sharc.x [validated 13 Nov 2026]
- Set `GFORTRAN_UNBUFFERED_ALL=1` and raise the printlevel on line 1 of `restart.ctrl`. The last log line then shows the routine where it spins.
- A sentinel build (`-finit-integer=-77777 -finit-real=snan -finit-derived`) exposes every field that is read without being set.
