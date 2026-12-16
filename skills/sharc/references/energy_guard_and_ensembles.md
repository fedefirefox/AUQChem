# Energy conservation, the in-run energy guard, drift, and ensemble averaging

Status tags as in bugs_and_patched_binary.md. Tools: `scripts/traj_guard.py` (bundled; the same criteria, limits via `--limits` / flags instead of a project config; [scripts_sharc.md](scripts_sharc.md)), the project's analysis layer `results.py` (`analysis_set`, `ensemble`, `nanwmean`, `diagnostics`: pattern, not shipped) and SHARC's own `diagnostics.py`.

## The energy guard [sandbox-tested; in production 13–16 Nov 2026]
- **What it checks:** `traj_guard.py` (called by the runner at every poll) reads `output.lis` every minute, with SHARC `diagnostics.py`'s defaults (manual §7.21):
  - total energy: step 0.1 eV, window (max − min) 0.2 eV;
  - kinetic and potential energy: steps of 0.7 eV without a hop;
  - potential-energy change in a hop: 1.0 eV.

  It also flags non-finite energies.
- **At the first violation:** stop SHARC and write `STOPPED.json` with T_use, the last good step. The same step failing or stalling twice is treated the same way.
- **What happens to the data:** the observables are computed up to T_use, and every trajectory is used up to its own T_use. Never pad, and never resume a guard-stopped trajectory under the same limits.
- **Window choice:** literature practice runs from 0.2 eV (the SHARC default) to 0.5 eV (Newton-X). We used 0.4 eV for all trajectories (a project decision) and report the observables under both 0.2 and 0.4 eV.
- **Real crossing or solution switch?** [validated 18 Nov 2026, Example C]
  - Real crossing: the two states are < 0.1 eV apart, their 2×2 overlap block rotates, the energies stay smooth (second differences change gradually), and Etot changes by < 30 meV in that step.
  - Switch: all states, including S₀ or the top root, jump together while the overlaps stay ≈ 1.
  - Flag every single step > 50 meV even inside the guard, and pre-commit a sensitivity cut at the first one.
  - **Active-space switch:** the per-step jump rule (Etot step > 0.1 eV) together with an active-space continuity check between steps (the same active orbitals by overlap/occupation; pattern, not shipped) caught a CASSCF active-space switch in a smoke run. [general guidance; failure Nov 2026, a thio-nucleobase project]

## Published energy criteria (verified in the sources, Nov 2026)
| Window | Source | Handling |
|---|---|---|
| 0.2 eV | SHARC `diagnostics.py` default | cut at the first violation (T_use) |
| 0.3 eV (with a 0.25 eV step) | Ciborowski & Vacher, J. Comput. Chem. 46, e70021 (2025): SHARC/OpenMolcas, SOC, 400 fs | cut; each trajectory counts until its failure, then the data are renormalized |
| 0.5 eV | Newton-X default | cut |
| 0.5 eV | Catalán-Fenollosa et al., JPCA (2026), 1 ps | trajectory discarded |
| 1.0 eV | Grell et al., JCTC 21, 10645 (2025) | trajectory excluded |

- **Mai, Marquetand, González, WIREs CMS 8, e1370 (2018):** dropping the NAC term from the SO-basis gradient is "often a good approximation… checked by monitoring the total energy conservation". Extra terms "might be necessary… if very heavy atoms dissociate".
- **Published SHARC ensembles of heavy-atom photodissociation:** often no energy threshold is stated, and many trajectories crash early. Observables then use "the active trajectories for each time delay", i.e. a per-time ensemble.
- **Remedies that are not standard:** rescaling velocities to restore the energy hides the error. The MCH representation is wrong physics for spin–orbit-split product channels when SOC is strong (heavy atoms); with weak SOC and exactly uncoupled, degenerate states it is the safer choice (next section). The adaptive integrator is incompatible with overlaps.

## Hop consistency: run it on every ensemble, not only on the smoke set [validated 3–4 Dec 2026, a 3d-metal complex in an LVC model, 76 SO states, 2 × 300 trajectories]
- **What happened:** in the diagonal representation the active state switched, at crossings with states that are exactly
  uncoupled from it (parity-forbidden couplings, ΔS = 2, a 6-fold degenerate sextet and Kramers-paired doublets), into
  states holding ~0.01 of the electronic population. EDC then drained the wavefunction into the wrong active state
  (sextet 0.02 → 0.93 in 10 fs in one trajectory, then real SOC into the quartets). The ensemble showed a quartet
  population of 0.14 at 50 fs; 87 % of the doublet → quartet/sextet switches went into states with < 5 % population,
  and those trajectories carried 86–100 % of the final quartet + sextet population.
- **Fix:** the same launches in the MCH representation (`surf mch`; spin blocks coupled only through SOC, which is
  exactly zero for these pairs): quartets 0.01, the first 10 fs unchanged (0.68 vs 0.69 for the pumped state). With SOC
  ≲ 50 meV (3d metals) the MCH representation costs little; with strong SOC keep the diagonal one and use this gate.
- **Gate:** `scripts/hop_consistency.py --traj <dirs>` (needs only SHARC's outputs): fraction of hops into states with
  population < 5 % in the hopping representation. Diagonal sets 12.3 % / 10.5 % (FAIL), MCH sets 2.5 % / 2.6 % (PASS,
  default limit 5 %). Run it on the first chunk of an ensemble before the rest: the 8-trajectory smoke set did not show
  the artefact clearly (rare crossings).
- **Populations by character, never by MCH index:** MCH states are energy-ordered spin-free adiabats, so an MCH index
  changes character at every crossing (an MCH-index grouping showed "ligand-field 0.95" that was the pumped LMCT state).
  For an LVC model, rebuild the spin-free H(Q) from the template at each recorded geometry, diagonalize per
  multiplicity as SHARC_LVC does, and project: p_group = Σ_k p_MCH,k Σ_{i∈group} |U_ik|²; check the eigenvalues against
  SHARC's MCH energies at every step (≤ 1e-7 Eₕ here), otherwise the frame or geometry is wrong.

## What the drift is, with `nogradcorrect` in the SO basis [validated 14 Nov 2026, 29 trajectories]
- **Character:** a slow total-energy drift, with no jumps; hops conserve energy exactly.
- **Cause:** it is the energy the SO-basis force misses. Predicted per step from output.dat alone, ΔE_active − Σ_k |U_k,active|² ΔE_k^MCH matches the drift rate per trajectory with r = 0.99. It has two parts of similar size:
  - the NAC term, which `gradcorrect ngt` would add;
  - the change of the SOC matrix elements along the path, which no SHARC 4.1 force includes (SOCDR is unused).
- **It is not integration error:** a smaller time step removes ≲ 10 %. This holds for the *smooth* drift only.
- **A jump one step after a hop is different** [validated 21 Nov 2026, thio-nucleobase project]: a deterministic few-tenths-of-an-eV jump at 0.5 fs (bit-identical on rerun, still there with `ekincorrect parallel_vel`, independent single points reproducing every energy, drift predictor ≈ 0) vanished at 0.25 fs from the same IC. Diagnose in this order: single points of the steps around the jump (electronic structure), the drift predictor below (missing force terms), a per-step work–energy balance (W = Σ m (Δv/Δt)·Δx vs −ΔEpot), then the same IC at half the step. If half the step fixes it, change the production step, not the guard.
  - `ngt` (~2.8× the cost) would not cut the guard stops.
  - `tdm` is the Shu–Truhlar TDH rescaling, singular when dE_MCH/dt → 0, which explains its force spikes (keywords_and_lvc_tests.md).
- **When it happens:** it is concentrated during bond fission and dies off once the fragments have separated.
- **Effect on timing observables:** ≤ 1–2 fs (median ~0.3 fs), well below a few-fs IRF.
- **Methods sentence for the paper:** state why `nogradcorrect` was chosen (the tdm force spikes) and how the drift was monitored.

## Ensemble averages: per-time vs fixed set [validated 14 Nov 2026]
`analysis.averaging` selects the mode (`results.analysis_set` / `ensemble`):
- **`per_time` (default):** at each time t, the weighted mean over the trajectories that have data at t. A trajectory that ended (energy guard, still running, or observable computed only so far) is skipped after its end instead of being dropped.
  - Curves end where fewer than `analysis.min_trajectories` (5) remain. N(t) is reported (`n_t`, `xas_n_t`) and drawn.
  - **Time-dependent floor** [validated 18 Nov 2026]: one user wanted 20 trajectories up to the main observable window and accepted 10 at long delays (`min_trajectories_late: {after_fs, n}`). The end time is the last time where N(t) meets the floor there *and* the higher floor was met up to its end. Apply the same floor to every figure mask (one helper), and state it in the titles.
  - **Caveat (survivorship):** the mean jumps where a heavily weighted trajectory ends. Example: a ground-state population rose and fell back when the one trajectory that had returned to S₀ ended.
  - Read a per-time mean together with N(t), and compare it with `fixed_set` before interpreting late times.
- **Different end times per phase** [validated 21 Nov 2026, Example C].
  - If excited-state parts are capped (e.g. 1 ps) while ground-state continuations run longer, N(t) beyond the cap holds only the relaxed trajectories. The same holds for runs ended early by decision.
  - Next to the late-time result, name the missing trajectories and what they would add.
  - Precedent: Ciborowski & Vacher (2025).
- **`fixed_set` (SHARC `diagnostics.py`):** one analysis time T, the one maximizing N(T_use ≥ T)·T (`analysis.t_use_fs` overrides it). Only the trajectories that reach T are used, up to T. Shorter ones are left out rather than padded, which avoids biasing the average toward trajectories that never meet a near-degeneracy.
- **Weights and errors:** importance weights w (initial_conditions_and_coherent_launch.md); a bootstrap over trajectories for 68 % bands.
- **Time grids:** a trajectory with a stalled delay has a shorter or gappy time axis. Interpolate every trajectory onto the common 1 fs grid before averaging (`results.common_delays/on_grid`); never truncate by index.
- **Interim subsets are biased.** If observables exist only for trajectories that paused or stopped early, they are not a random subset. Leaving one out moved an onset delay by several fs, so say so in every figure and don't call it a test yet.

## What to report [adopted 14 Nov 2026]
- N(t).
- The key observables (channel populations, fission times, observable traces, onset delays) under both energy windows, with bootstrap intervals.
- **Robust** means the two windows agree within their intervals while N ≳ 15.
- A check that the trajectories cut early are not special: initial state, excitation energy, channel, hops.
- **Stopping the slow dissociators biases late-time averages toward the fast ones.** A relaxed window reduces that bias; say so.
- **Stops per channel and stop class** [validated 22 Nov 2026]: late deterministic QM failures (MCLR not converging after the fission) ended more than half of one ensemble, almost all after the bond broke, and they were channel-biased: failed trajectories sat in one product channel about twice as often as completed ones. Late per-time means then lean toward the other channel.
  - Report a table: stop class (QM failure by module / guard / cap / finished) × product channel at the last step, and the time from which the bias applies.
  - State which reported numbers come from before that time (unaffected) and which after.

## Reading ensemble observables (interpretation heuristics) [validated 22 Nov 2026; general guidance where marked]
- **Find the observable that carries the hypothesis.** Split the ensemble by start group (or channel), average each subset exactly like the full ensemble (same weights, IRF, factors, fit model), and see which fitted quantity moves. In one ensemble an onset delay was set by the first molecules to arrive and did not discriminate two start channels; the rise time did.
- **All windows slower than measured → look for a common cause first** (an effective IRF longer than assumed, more spread in initial geometries/energies than the Wigner ensemble) before window-specific physics. [general guidance]
- **A small coherence part under EDC is partly imposed by the method:** energy-based decoherence damps the non-active amplitudes and with them the interference terms. Say so; a wavepacket method on a vibronic model ([mctdh](../../mctdh/SKILL.md)) is the independent test of whether a beat survives.
- **Check a "revival" before calling it coherent:** recompute it with an isotropic probe (rules out rotation/alignment) and with the population part alone (rules out electronic coherence); then look for a nuclear coordinate whose ensemble mean oscillates with it.
- **Fast wiggles of single trajectories** are often zero-point motion of X–H stretches from the Wigner sampling: random phases average them out of the ensemble, and the IRF damps them further. Do not read them into single-trajectory movies.
- **Test a predicted oscillation in the data with windows fixed beforehand:** average the measured trace in windows around the predicted extrema (fixed before looking), per sweep, with the error from the sweep scatter; report the contrast and its significance per cycle, and what scan would settle it. [general guidance]

## Per-trajectory diagnostics (`results.diagnostics`, run on every trajectory) [validated]
- **Total energy:** conservation (window and steps).
- **Wavefunction norm:** ~1e-13 in production.
- **Overlap continuity:** the smallest singular value of the raw step overlap (QM.out; output.dat's copy is orthonormalised).
- **Step 0 / step 1:** check_step0 / check_step1 PASS.
- **Observable mapping:** mapping_ok at all delays (../../xray-spectroscopy/references/kedge_along_trajectories.md).
- **`army_ants` / `phase_correction_algo`:** = 0.
