# Lessons learnt (Nov 2026; Examples A–C and E, see case-studies, plus other projects cited generically)

Each item: what happened → the rule we now follow. Details are in the per-code skills and in case-studies. How the
agent reports, asks, waits and cleans up: [agent_conduct_checklist.md](agent_conduct_checklist.md). Solvated systems
and anions: [environment_embedding_and_anions.md](environment_embedding_and_anions.md).

## Science and method
- **Benchmark to decide, not to complete a table.**
  - In a blind-prediction project, the tier-1 checks earned their cost. The FC states, the UV band and a few short test trajectories exposed a state-averaging choice whose CASSCF solution switched within 13 fs, and a fixed ensemble would have run on a broken surface.
  - The next half day did not. A separate node-type test, a functional benchmark for a later trajectory phase, and diagnostics of the already-rejected level were all run before the launch, and none changed it.
  - Rule: tier 1 before the launch; tier 2 alongside production; ask the user when a check costs hours ([benchmarking_and_smoke_tests.md](benchmarking_and_smoke_tests.md), "Minimum necessary").
- **Benchmark the relativistic setup on the atom first.** def2/ECP + AMFI underestimated iodine's SOC splitting ~100× → all-electron ANO-RCC + DKH2 + AMFI.
- **Fit shifts on ensembles, not single geometries.** A single-geometry core spectrum is too narrow, and the fitted width hits its bound → refit on a Wigner ensemble.
- **Fit the right band.** Taking the pump shift from the band *maximum* picked a different band. Least-squares fit the band where the pump spectrum lies.
- **Model the pump explicitly**: the measured spectrum × the transition dipoles → importance weights. Report the effective sample size and the photoselection (which molecular axis the pump excites).
  - **Coherent multi-state launch only when the pulse bandwidth spans the state spacing** (a broadband few-fs pump over close-lying bright states). A narrow-band pump with states ~0.4 eV apart prepares single states: start each trajectory in one state, weighted. [validated Nov 2026; narrow-band case: a thio-nucleobase project]
  - **The handoff's "the pump prepares S_n" is a hypothesis.** Compute the pump-window populations; in one project the pump mainly prepared the next higher pair of states, and the dynamics state set had to grow. [validated 20 Nov 2026, a thio-nucleobase project]
- **Check the launched superposition survives step 1.** A restart subtlety in the dynamics code scrambled it at 0.2 fs, so compare step-1 populations and overlaps with step 0.
- **Understand the energy drift before relaxing a guard.** A smooth drift predicted (r = 0.99) by the omitted d(SOC)/dR + NAC force terms is a known approximation. Relax the window uniformly, report both, and estimate the timing error it causes.
- **Label spectral features by computable physics.** Assign each core line by its transition-dipole direction, e.g. "C 1s → C 2p along the breaking bond", and verify that the labelled parts add up to the total (< 2 %). "σ*" stops being meaningful at long bond lengths, but the direction does not.
- **Physical gauges beat pictures.** Use quantities that can be counted:
  - unpaired electrons on the probed atom (radical character);
  - ELF basin populations (when a bond pair disappears);
  - Becke charges (whether charge is transferred).

  They turned "the spectrum changes" into a statement about which bond breaks and when the radical forms.
- **Polarization geometry can masquerade as chemistry.** With pump ∥ probe one dissociation channel gave several times more signal purely through alignment: its molecules were excited with the pump along the breaking bond. Check cos²(pump, bond) per channel before calling a channel difference electronic.
- **The number of trajectories is rarely the bottleneck once N_eff ≈ 30.** The systematics are (spectral broadening, energy shifts). Say which one limits the result.
- **Explain a mismatch by splitting the observable by trajectory class** (class signal × fraction, adding up to the total). It traced a late feature to molecules that stayed excited too long. [validated 21 Nov 2026, Example C]
- **Withdraw what a failed run produced.** A result hint from a run that later failed a convergence gate had been reported; it was withdrawn in the next report. Post-hoc explanations are labelled hypotheses, with the untested alternative and the decisive test; an unchecked extrapolation is never stated as a result; run the self-challenge ("am I sure, am I biased toward a striking result?") before reporting. [validated 20–21 Nov 2026, Example B]
- **Error budget before blaming the model.** List the effect of each numerical or protocol choice next to the difference from the reference. If that difference is ≥ 10× anything you can vary, the cause is in the inputs (the PES, the model), not the numerics; a failure shared by two independent models is a model limit, not a discriminator between them. [validated Nov 2026, Example B]
- **Write a convergence verdict only from the registered numeric criterion** [validated 25 Nov 2026, a hydrated transition-metal anion project].
  - Two core-root counts both lacked a measured feature, and "not a root-count artifact" was written from that.
  - The registered ≤ 5 % map change was never computed. Computed later: ~30 % overall, ~90 % around the feature.
  - The wrong verdict sent two days of effort to other explanations: a perturbative shift, then the solvent.
  - "Neither shows it" says nothing about convergence (xray-spectroscopy ledge_rixs_pfy.md, "Enough intermediate states").
- **Size against the literature you compare with, and say when you go below it.** A cost-sized first guess with no recorded basis, 4–5× below the published state count, survived into production unquestioned.
- **Compare a perturbation (solvent, substituent, field) at matched truncation, through the same chain.**
  - Run a matched control: the same chain without the perturbation, the same roots, the same calibration.
  - Validate it against the established reference (e.g. the high-symmetry calculation).
  - Report the difference, and state what the shared truncation cannot see: states above the computed manifold. [validated 25 Nov 2026, same project]
- **A gate that passes on the smoke set can still fail on the ensemble** [validated 4 Dec 2026, a 3d-metal complex, LVC surface hopping]. A representation artefact (hops into uncoupled, empty states) was rare per trajectory and invisible in 8 smoke trajectories, and gave a spurious intersystem-crossing population of 0.14 in 200. Rule: gates that test statistics (hop consistency, population sums, N(t)) run again on the first production chunk, before the rest is analysed.
- **Labels from an index are not characters.** Energy-ordered adiabatic indices (SHARC MCH states, RASSCF roots under XMS) change character at crossings or by reordering; two results were mislabelled that way in one project. Assign characters by projection or by weights, and check them against an independent identification.
- **Pre-registered metrics: invariant quantities, tested on the controls, frozen by hash** [validated 18 Dec 2026, a hydrated transition-metal anion project]. A QM-shell vs point-charge comparison had its decision quantities "to be written once the results exist" until a pre-launch review flagged the freedom that leaves. Written and run on the six point-charge twins and the bare-ion control first, the first definitions failed: the parity of single RAS1 donor orbitals came out -0.78..+0.45 in a centrosymmetric solute, because rotations inside a RAS space are redundant in the RAS CI and the orbitals inside it are arbitrary; and a signed band gap near zero (+0.025 eV in one twin) made a ratio of couplings undefined. v2 uses traces over the whole space (u_k = tr(H_k (1 - P)/2) / tr(H_k) from the hole density and the parity matrix: bare control 1.6e-10, twins 0.10-0.30) and a ratio of mixing fractions instead of a ratio of gap-weighted couplings. Rule: write a metric as code, run it on the controls and twins, fix it there, and freeze it (sha256, read-only) before the first data point; any later change is a new entry in the plan.

## Blind predictions (Example C; protocol: [blind_prediction_protocol.md](blind_prediction_protocol.md))
- **Freeze before you open.** The user lifted the blinding while production ran, with "provided that you do not do
  anything weird and biased". The agent froze first: a tag, file hashes, and rules for every open decision depending
  on cost and QM criteria only. Only then was anything sealed read. Every later change went to a post-unblinding log
  with the frozen result kept.
- **Preregister the stop policy for solution switches.** Excited-state solution switches after ring opening stopped
  trajectories under the guard; published peers had kept such trajectories. Recovering them after the opening became
  a post-unblinding fix (F1). It stays honest only because each frozen stop time was recorded and every figure can
  be drawn in both versions.
- **Wire the QM remedies in before production.** A wrapper that reran a failed job with the identical input lost 3 of
  30 trajectories to recoverable convergence failures.
- **A claim needs a rule fixed in advance.** "We are better than almost all the predictions" became a score fixed
  before the data were complete, applied to every entry with bootstrap uncertainty. When the score's implementation
  proved wrong against the published recipe, the registered version was kept and both were reported, also while the
  correction hurt.
- **Digitise line plots first; colour maps only with an independent check.** The reference read off a colour map was
  offset before t = 0 and 2.5× too weak in one window; the user noticed the curve did not start at zero. In a later
  project a digitised colour map was validated against a separately digitised line plot (the map integrated over one
  axis, high correlation) and could be used. An obscured marker never establishes a peak. [validated 18 Nov 2026, Example C;
  21–22 Nov 2026, a hydrated transition-metal anion project]
- **No optional stopping, or a logged exception.** "I am happy with the results, do we need to go further?" is
  answered with the frozen rule: the running trajectories finish, and cost alone decides. The user then chose to end
  the last runs for delivery. That was logged as a scope decision with its effect: two intact rings were missing at
  late times, biasing one lineout slightly.
- **Prefer the published verdict to a home-made ranking.** The agent's own score drew the user's doubt ("a bit
  weird") and was dropped. The comparison figure now follows the perspective's own statement of which methods agree
  best.

## Analysis and figures
- **Show the measurement exactly as the experimentalists do**: their processed products, colormaps, binning and smoothing, copied from their slides. Never re-process with notebook defaults.
- **Theory is never shifted in time.** Only the measured axis carries the experiment's own time-zero convention.
- **The IRF is the pump–probe cross-correlation:** it already contains the pump, so never convolve the pump again.
- **Know what the measured t = 0 is.** At an instantaneous-response onset, theory t = 0 maps onto it unshifted.
- **Display:** pad zeros before the convolution, draw from about −1 IRF, and mark T_end − FWHM/2. [validated 18–19 Nov 2026, Example C]
- **Use a fixed geometric convention for averaging and pictures**, e.g. the leaving fragment always on the left, so that ensemble averages of densities make sense.
- **Ensemble = per-time-step mean with N(t).** Never silently drop data after a trajectory ends, and watch for jumps where heavily weighted trajectories end.
- **Difference densities and ELF:**
  - compare against the molecule's own t = 0, in the frame of the fragment that stays;
  - mask moving cores and the density tails (ρ < 0.005 e/bohr³; ELF is ill-defined there and the time-dependent current term blows up);
  - leave ≥ 3–4.5 Å of map margin around heavy atoms;
  - set the colour scale from the region the probe sees.
- **Plot trajectories on their own surfaces.** A rigid PES scan at fixed other coordinates is a reference only. A trajectory drawn on a rigid scan "does not follow the surface".
- **The same per-trajectory figure for every trajectory**, plus a compact dynamics-only version until the observable exists.
- **Write the physical picture in a `physics.md` next to the figures**: what the observable measures, with numbers.
- **Reproduce the community's forward-model code** on your own trajectories, to ~1e-5, before comparing.
- **Reproduce the experiment's fits** from its data record to the stored values before using its recipe. Log the record's bugs. [validated 18–19 Nov 2026, Example C]
- **One ensemble-selection rule, from one source** [validated 17 Nov 2026]. The notebook's own energy check kept the integrator's default limit after the in-run energy guard had been relaxed by decision, and it dropped one trajectory from some figures only. Every consumer must call the same function with the guard's criterion and limit. A smoke-test gate may stay stricter, but it is a separate check with its own name.
- **Audit the figures for consistency regularly** (a read-only pass over every figure and the code that makes it): signs of each window, window identity and colours, time origins, IRF and scale statements, trajectory counts, figures older than their inputs. One pass found a display sign flip, twin y-axes, extrapolated scale fits, a stale notebook section and two different time axes. [validated 17 Nov 2026]
- **Caches must see in-place re-analysis.** A key made of "number of result files + newest file time" missed a rescue that rewrote existing results. Key on a per-item status (e.g. a validity flag) and the sum of the per-item file times. Every consumer drops the items flagged invalid, not only the assembly step. [validated 17 Nov 2026]
- **A better method is tested as a separate benchmark, one change at a time** (e.g. probe level: production, + PT2, + basis/active space, both), with the production level first as the driver check: same inputs and the same numbers as production before anything new is believed. [validated setup 17 Nov 2026]

## Workflow engineering (cluster details in hpc-s3df)
- **Interim observables for running trajectories**; otherwise the figures contain only the trajectories that failed early.
- **Run to the observable's window first, extend later.** Cap new trajectories at the time the main result needs.
- **Batch scripts are copied at submission.** Code that must change for queued jobs belongs in scripts read at run time.
- **Test a scheduler option with a real tiny job** (here `--test-only` accepted a QoS the account could not use).
- **Audit completeness before declaring done.** Delays can be missing without any job left to compute them.
- **A deterministic failure** (same step, all remedies used) is paused, not retried, and its data are used up to the stop.
- **Cost before arrays, budgets per phase, cleanup at decisions, bounded waits, batched user actions, audits at
  milestones:** [agent_conduct_checklist.md](agent_conduct_checklist.md) §3–§9 (each item with its measured loss).
- **Sleep-and-poll loops longer than the prompt-cache lifetime are the largest hidden AI cost.** The cache expires
  about 5 min after the last request; every later wake-up re-writes the whole context. In one project about half of
  the AI spend was such re-writes. Rule: keep each wait under the lifetime (`auqjob wait <cond> --max 270`), or run
  `auqjob watch` as a background task and end the turn; measure it with
  [../scripts/ai_session_cost.py](../scripts/ai_session_cost.py) (cache re-writes after idle gaps).
  [validated 23 Nov 2026, ai_session_cost.py on the real transcripts of the projects]
- **"Done" is a gate result, not a log line.** A stage is done when `auqjob status` shows its gate PASS (marker
  present AND the stage's `gate` command exit 0); finished-looking logs and "Happy landing" are not evidence.
  [general guidance; job-layer audit F16, mock-tested 23 Nov 2026]
- **A reduced-size test does not measure full-size cost or convergence** [validated 23–24 Nov 2026, a hydrated transition-metal anion project].
  - A repaired chain passed end to end in a minimal basis with 5 % of the roots: the CI converged in 12 iterations.
  - At full size the same CI crawled (80 s per iteration, heading for hundreds), and the user had to relaunch once more.
  - Rule: after the small end-to-end test, watch the first full-size iterations (or one full-size block) and project the cost before asking for the production launch.
- **Every relaunch costs the user a round trip.** One chain needed four launches: a partition crash, a stalled CI, an iteration cap, and a guard requeue.
  - Before asking for a launch, test each new keyword or partition through the whole chain (observable included) on a tiny molecule, and probe the slowest step at full size.
  - Put independent steps in parallel jobs, ordered by the control the user asked for (dry control first), so a failure stops early and cheaply.
- **A silently ignored keyword costs more than a crash** [validated 2 Dec 2026]: a CI restart that the program skipped without error ran 31 points from scratch (~1,700 core-h instead of ~600). Gate every restart or seed on a log line that proves it was read (first-iteration residual, a "read" message), not on the job finishing.
- **Disk is a gate, like cores** [validated 3 Dec 2026]: a filled quota killed 48 of 300 trajectories. Before a large array, multiply the measured per-task footprint by the concurrency and compare with the free space of the filesystem the jobs write to (hpc-s3df environment_storage_testing.md).
- **The independent check is cheapest right before the launch request** [validated 18 Dec 2026, same project]. Asked "are you sure it is all ready?" before ~2-5k core-h, a fresh read-only auditor (15 min) found one stage that would have died at a program limit, a fixed orbital window the explicit solvent would have broken, a cost estimate too low by up to 2x and decision quantities not yet defined; a separate check found the core guard dead for 2 days. Fixing them took an hour and the first stage ran clean. Run the review (hostility-review, light) at the launch request rather than after the first failure, and answer "are you sure" with its findings, not with confidence.

## Working with experimentalist collaborators
- **Restate their numbers and conventions back to them** (time zero, windows, processing) before comparing.
- **Every multi-command action goes in one script** (`commandNOW.sh`) with a header explaining each step and why. Archive the previous version.
- **Never delete or overwrite their data.** Deletions go into a script they run themselves.
- **Fix the flagged item first and deliver it.** Mention a wider problem in one line; fix it too when it clearly serves the goal and is cheap and reversible, keeping the original version. Never change the measured-data processing without its owner.
- **Lead with the physical answer in plain words**, then the numbers, then the caveats. Keep reports short when they ask for that.
- **Stay status-aware, both ways:** answer "what do I need to do?" with "nothing" when that is true (fix the status tool if it says otherwise), but only after re-checking the deliverables list; "done" counts only outputs that passed their gate. A "13 of 16 done" report hid 7 blocks that had lost their core hole. [validated 17 Nov 2026; failure 22 Nov 2026]
- **When blocked on the user or after a failure, say so at once with the single action needed.** Status pings had found the agent idle, waiting for an answer it had not asked for clearly. [general guidance, Nov 2026]
- **Check the premise and the inputs.** The requester's stated basis was wrong in one handoff, the "other matrix" was not on disk in another, an uploaded PDF was the wrong paper. Check titles/DOIs and stated settings against the files, and flag unverified inputs ("literature value not checked") instead of using them silently. [general guidance, Nov 2026, several projects]
- **Don't switch data products or defaults, and don't "correct" an experiment's conventions on your own** (time-zero offsets, legacy calibration ports, pushes to their repositories): propose it to the data owner. [general guidance, experimental-analysis projects]

## Analysing measured data (experimental-analysis projects)
Lessons from analysing time-resolved measurements directly (no simulation), where the agent is the analyst.
[general guidance from experimental-analysis projects, Nov 2026; validated where tagged]
- **Never drop runs that disagree with the hypothesis.** Dropping the runs of one regime turned a per-regime offset into a fake few-fs step. Model at run level with per-regime offsets; fix the period or delay range a priori.
- **Significance needs a calibrated null.** Use permutation p-values with the null distribution checked on data without the effect, and correct for the selection (a flexible search over windows or periods needs a selection-corrected p). Run the same flexible search against a null template: if it "finds" an effect there, the method is the effect.
- **Check the lever arm of binned regressions** (how many runs set the slope), and treat a fitted optimum on the search bound as an edge result, not a measurement.
- **Validate derived index columns against an independent field.** A delay-bin index scrambled to chance level was recovered from the timestamps; narrow matching windows alias onto neighbouring peaks (coarse-then-fine matching, then an independent verification agent).
- **A restricted solve can hide ground-state depletion;** legacy or forced calibrations stay provisional until checked against the raw record.
- **Self-normalised curves hide absolute-yield differences:** state it or report the ratio; plot reference and result on the raw delay axis, fitted offsets only in validation notes.
