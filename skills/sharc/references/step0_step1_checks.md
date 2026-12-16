# Step 0 and step 1: making SHARC propagate exactly the prepared state

Status tags as in bugs_and_patched_binary.md. Tools (bundled): `scripts/check_step0.py`, `scripts/check_step1.py`, the interface subclass `patches/sharc/SHARC_MOLCAS_remedies.py` (samestep step-0 JobIph save) and the runner `scripts/run_trajectory.slurm`, which runs both checks and reruns step 0 by itself after a `--fix` (at most `STEP0_MAX_FIX`, default 2).

## The samestep start [validated 11–12 Nov 2026]
- **Goal:** step 0 must reproduce the *states* the prepared coefficients refer to.
- **Trick:** pre-seed the savedir with `STEP=0` and the single point's `MOLCAS.{1,3}.JobIph.0`. Step 0 then runs as a SHARC_MOLCAS "samestep" call with CIRESTART on those wavefunctions.

## Step 0: same states, but not necessarily the same signs [validated 12 Nov 2026]
- **What happened:** at SHARC's step 0, 5 of 9 XMS-CASPT2 states came back with the opposite sign compared with the single point.
  - Energies agreed to 3·10⁻⁷ eV, and dipoles to 2·10⁻⁶ after the sign fix.
  - Uncorrected, the overlap of SHARC's wavepacket with the prepared one was **0.13**: a different wavepacket.
- **Fix in `check_step0.py`:**
  1. Recover the relative signs p from dipoles + SOC (`recover_signs`, a spanning tree over the sign edges). Then c_k → p_k c_k in SHARC's MCH order.
  2. FAIL only if energies, dipoles or SOC still disagree after the signs are fixed.
  3. Compare SHARC's U·c_diag with the prepared c_MCH. On a mismatch (zheev phases), write coeff = U_SHARCᴴ c_MCH, restore the seed savedir and rerun step 0 once (`check_step0.py --fix`, exit code 2; the job script reruns).
  4. Allow up to 2 automatic rewrites, in case the signs are nondeterministic.
- **In production:**
  - the first check gave overlap 0.890 (signs absorbed, SHARC diag phases) → FIXED → restart;
  - the rerun of step 0 gave identical signs (deterministic) and overlap 1.000000 → PASS. One rewrite was enough.
- **`sharc_ctrl_check.py`** also runs after step 0: `army_ants` and `phase_correction_algo` must be 0 (bugs_and_patched_binary.md).

## THE STEP 0 → 1 TRAP: check it in every trajectory [validated 13 Nov 2026, all 21 trajectories run until then]
- **Symptom:** spin–orbit populations jump at the first step and evolve smoothly afterwards.
  - Up to 0.94 in single trajectories; a quarter of the ensemble population moved between state groups 0.6 eV apart in 0.2 fs.
  - It was visible in the ensemble population plot, and the step-0 check (PASS) never saw it. A human spotted it after ~7 h of ensemble compute (~5,000 core-h).
- **Cause:**
  - SHARC_MOLCAS saves a step's JobIph files only `if not samestep` (`run()`). With the pre-seeded samestep start, the savedir keeps the *single point's* `JobIph.0` (byte-identical to the seed), and step 1 takes its overlaps against it.
  - But H(0), U(0) and the coefficients (with the XMS signs absorbed by `check_step0`) follow SHARC's *own* step-0 states.
  - So the absorbed signs are applied a second time, which scrambles the prepared superposition. The MCH populations cannot show this, because only signs change.
- **Fix:** in the interface wrapper, after `super().run()`, if `samestep and step == 0`, copy `scratchdir/master/MOLCAS.<m>.JobIph` → `savedir/MOLCAS.<m>.JobIph.0`.
  - Unit-tested: a step-0 samestep call is saved; later samestep calls and normal steps are unchanged.
  - In production, the save fired in 21/21 relaunched trajectories.
- **Guard, run by the trajectory job right after step 1 (stop on FAIL):** off-diagonal max |H₁ − S†H₀S| < 0.1 eV, with S = SHARC's step-1 overlap matrix, polar-orthonormalized (`check_step1.py`).
  - **Statistics over 2190 later steps:** median 8 meV, 99th percentile 18 meV, largest 0.24 eV (at SO crossings with 2–7 meV gaps, with a clean S and no population jump). The bug gave 270–640 meV.
  - **Sandbox test:** with a fake SHARC on real output, the bugged start stops and a consistent one passes.
  - **After the fix:** PASS in 21/21 trajectories, residual 3–9 meV, SO population change ≤ 0.05.
  - A plain "no SOC sign changes" test gives false alarms (3 % of later steps), because MCH swaps are legitimate.
- **Diagnosis recipe for any "jump at step k"** (minutes, from `output.dat` alone):
  1. Compare diag pops |c|² and MCH pops |U c|² at k−1 and k. Smooth MCH with jumping diag means a basis/sign problem, not physics: over 0.2 fs, diag populations change only through nonadiabatic coupling.
  2. Fit H(k) ≈ D H(k−1) D, with D = ±1 per MCH state (BFS over the off-diagonal elements). Undo D on c(k). If the jump disappears, it is a sign inconsistency.
  3. Compare D with `check_step0`'s recorded signs (spin-free state → MCH components; SHARC order S…, T(M=−1)…, T(0)…, T(+1)…). Here it was an exact match.
  4. `cmp` the savedir `JobIph.0` with the seed.
- **Relaunch economically:** rerun the *same* initial states (the project's `ensemble_setup.py --repeat`: pattern, not shipped), which gives a paired before/after comparison.
  - **Paired result:** identical at t = 0; at 0.2 fs the channel-group populations differed by a median total-variation distance of ~0.4 (range 0.02–0.87).
  - **Nuclear motion:** identical for the first ~10 fs in most pairs. The pairs diverged only after the first different hop.
  - So the bug corrupted the electronic state (populations and every coherent observable), not the early geometry.
- **Lesson:** a check of the initial state at step 0 is not enough. Also check that the *propagation basis* of step 1 is consistent with step 0, and look at the ensemble population plot at t = 0⁺ before trusting anything else. **Any jump within 0.2 fs is a bug, not physics.**
