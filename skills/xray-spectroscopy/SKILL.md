---
name: xray-spectroscopy
description: Simulating core-level X-ray spectra of excited molecules (K-edges, L-edges L1/L2,3 with spin-orbit, RIXS and PFY, probe windows on an ionisation edge with total-electron-yield detection) and comparing them with femto/attosecond transient-absorption and static data. Covers the RASSI core-hole bridge with signed CI-overlap state mapping at every snapshot, the impulsive probe (population + coherence parts), probe cost tests and a spin-free probe + atomic 2p spin-orbit model, line assignment by NTOs and by transition-dipole direction, state definitions by character, photoselection and pump/probe polarization (parallel/iso/perpendicular, anisotropy, orientation maps), one-shift-per-edge calibration, shift/broadening fits to static spectra, coherent Kramers-Heisenberg RIXS and partial-fluorescence-yield spectra, onset-delay fits with the IRF, excitation-fraction tests, wavepacket densities, ELF/TDELF, ELF basins, unpaired electrons and Becke charges, and the figure/data conventions for measured products (measured reference in every benchmark figure, one labelled graphical shift at most, publication packages). Bundled, self-tested tools: the per-snapshot core-level bridge (xas_bridge.py, run_bridge_xas.sh, csf_map.py), map/trace assembly with the static fit (assemble_xas.py), onset fits (onsets.py), densities/ELF/charges on grids (wavefunction_grid.py) and a figure style (figstyle.py), on the shared auqlib readers. Use it to compute, assign or interpret X-ray spectra along trajectories or at fixed geometries, or to plot theory against measured spectra.
---
# X-ray (core-level) spectroscopy of excited molecules: simulation, assignment, comparison

Lessons from the production projects (Nov 2026; [case-studies](../case-studies/SKILL.md)):
- **Example A:** a valence + two-edge dipole matrix at a fixed geometry.
- Two later projects, described generically: a thio-nucleobase probed at the S L1 and L2,3 edges along SHARC trajectories (ionisation-edge window, spin-free probe), and a hydrated transition-metal anion probed at the metal L-edges (static XAS, RIXS, PFY).

Tools: `scripts/` (bridge, assembly, onsets, densities/charges, figure style; details in [references/scripts_xray.md](references/scripts_xray.md)), shared code in `lib/auqlib`. Project tools that are not bundled are marked "pattern, not shipped" in the references, described so that you can rebuild them.

**Acronyms:**
- ATAS: attosecond transient absorption spectroscopy.
- ΔA / ΔOD: computed / measured absorbance change.
- ESA: excited-state absorption.
- NTO: natural transition orbital.
- IRF: instrument response function.
- ELF / TDELF: (time-dependent) electron localization function.
- 1-RDM: one-particle reduced density matrix.
- FC: Franck–Condon.
- SEM: standard error of the mean.

**Status tags:**
- **[validated <date>]**: production data.
- **[mock]**: pseudo/mock trajectories.
- **[pending]**: not yet confirmed.
- **[literature]** / **[general guidance]**: published practice / our judgement, untested here.

## When to use / when not
- **Use:**
  - K- or L-edge spectra of a wavepacket every fs;
  - static L-edge XAS, RIXS maps and PFY spectra: [ledge_rixs_pfy.md](references/ledge_rixs_pfy.md);
  - core-valence dipole matrices at fixed geometry;
  - assigning X-ray lines; orientation/polarization effects;
  - fitting energy shift and broadening;
  - onset-delay comparisons;
  - density/ELF/charge interpretation;
  - figures against measured ATAS products.
- **Not here:**
  - OpenMolcas partitions, HEXS/CRPR, RASSI checks: [openmolcas](../openmolcas/SKILL.md);
  - trajectories and their checks: [sharc](../sharc/SKILL.md);
  - CVS-TDA benchmarks: [pyscf](../pyscf/SKILL.md);
  - photoionization continua: [ukrmolplus](../ukrmolplus/SKILL.md);
  - observable spec and scientific gates: [qc-workflow](../qc-workflow/SKILL.md).

## Golden rules
1. **RASSI cannot mix partitions.** Use a CAS′ bridge (stage A) + the core partition (stage B) + a signed mapping, checked at every snapshot (`mapping_ok`). Map near-degenerate states by CI-vector overlaps (they can rotate, not only swap). Drop failing delays from maps (`xas_bridge.py analyze`, exit 2 = drop the delay). [validated 16 Nov 2026; overlap mapping 22 Nov 2026, a thio-nucleobase project]
2. **Compare like with like:**
   - the experiment's polarization geometry (pump ∥ probe → project on each trajectory's ε; iso changed a window's sign);
   - a photoselected bleach from each trajectory's own start geometry;
   - the experiment's species and charge state, and its detection mode (absorption, PFY, total electron yield). [validated 14 Nov 2026]
3. **Label lines by transition-dipole direction** (|u·t|²/|t|² > 0.6) and by NTOs. Validate that the labelled parts sum to the total (< 2 %). [validated 15 Nov 2026]
4. **Define and match states by character** (NTO, n(σ*), polarization), never by energy rank; leave a character slot empty and flagged when no root qualifies. [validated 16–17 Nov 2026]
5. **Energy axis:** a constrained fit of shift + Gaussian + edge step + offset to the measured static spectrum, with the width refit on the Wigner ensemble. **One shift per edge × probe variant × Hamiltonian**, from that fit or, when aligning lines, on the first pre-edge S₀ line with f ≥ 0.3·max (not the strongest line); fixed once and never refitted per state, geometry or time; resonances and ionisation edges are calibrated separately. [validated 12–13 Nov 2026; 21 Nov 2026, a thio-nucleobase project]
   - **Scale factors:** one least-squares factor **per window** for window traces; **one** factor (and a stated colour limit) for maps and delay-window spectra. A factor never flips a sign. [validated 17 Nov 2026]
   - **Graphical shifts:** at most one global, labelled energy shift fitted on named bands; always show the unshifted curve too; never feed a shifted model into the pump or the dynamics. [validated 22 Nov 2026, user corrections in two projects]
6. **Onsets:** one explicit model ⊗ IRF for measured *and* computed traces, the same fit window, rise times read from the fitted curve, a sweep bootstrap for the data, and a band over broadening and shift. [validated 13–15 Nov 2026]
7. **The primary comparison uses the experimentalists' processed products and reproduces their slide display exactly.** Extra views (smoothed, re-binned, other normalisations) are welcome when labelled and kept separate. Never shift the theory in time. [validated 14 Nov 2026]
8. **ELF is localization, not charge.** Show Δρ and Becke-cell Δq next to it. Absolute Mulliken/Löwdin fragment charges are unusable during fission with ANO-RCC. [validated 13 Nov 2026]
9. **Self-checks on grids:** reproduce `AO_OVERLAP_MATRIX` (`wavefunction_grid.py check`: ~1e-15 once contracted functions are renormalised as Molcas does); Tr(PS) = N_electrons; a single complex orbital gives TDELF = 1; reshape *before* transpose. [validated; renormalisation 23 Nov 2026]
10. **Use the calculation-scale line energies with the calculation grid** (otherwise a 4–15 % mismatch). The bleach is the full S₀ spectrum at t = 0. [validated 15 Nov 2026]
11. **Ensembles:**
    - interpolate onto a common 1 fs grid;
    - build K-edge means from the subset with spectra and label it;
    - Δρ/Δq means are exact, a mean ELF is descriptive;
    - always show N(t). [validated 14 Nov 2026]
12. **Deliver benchmark plots vs other codes/papers and the full μx, μy, μz** (including core blocks) in a stated molecular frame. [validated 16 Nov 2026]
    - **Every benchmark figure shows a measured reference on the same axis, or carries the stamp "NO MEASURED REFERENCE"** — enforced by the figure code, not by memory (the rule was broken three more times after it was written down). Show the best (or literature) set-up like-for-like plus the simplest theory next to it, never only the worst variant. [validated 21–22 Nov 2026]
13. **Time the probe before you launch it.** Run the smallest real snapshot (and the full-SO variant, if any) once; launch arrays only if per-snapshot cost × snapshots fits the limits with a 3× margin. Full-SO RASSI over many spin-free states dominated the cost and pushed whole arrays into their time limits (≈ 1–2k core-h lost). [validated 21 Nov 2026, a thio-nucleobase project]
14. **The bridge runs on the dynamics Hamiltonian.** If the dynamics interface cannot run DKH (SHARC_MOLCAS has no DKH key), stage A and B run without it too, and the bridge gets its own calibration; never reuse a static (DKH) probe shift. [validated 21 Nov 2026]

Agent conduct for figures, benchmarks and status reports (measured reference enforced in code, one labelled shift, gate evidence before "done"): [qc-workflow agent_conduct_checklist.md](../qc-workflow/references/agent_conduct_checklist.md).

## Standard procedure
1. **FC analysis before dynamics:** state characters and irreps, the core spectrum of every state, NTO assignment of every strong line.
   - Size the core roots so that the excited-state finals cover the whole measured window, not only the S₀ lines.
   - Gate: every measured window is either explained at FC or flagged as "needs nuclear motion".
2. **Ground-state spectrum** for method variants (relaxed vs CI-only core — test both, RAS3 size); fit to the measured pump-off spectrum; refit the width on the Wigner ensemble.
   - Choose RAS3/probe virtuals by **character** (e.g. the σ* of the probed atom's bonds), not by orbital energy, and rerun this gate after **any** probe change.
   - Gate: a good fit, with no parameter at an unexplained bound.
3. **Per snapshot:** stage A → stage B → mapping → spectrum (full/pop/coherence; iso, parallel).
   - Before the arrays: the cost test of rule 13, and a fixed RAS3 set (or a per-snapshot record of it; reselection can make spectral jumps).
   - Gate: `mapping_ok`; < 10 % of delays missing per trajectory.
4. **Assemble** ΔA(E, t) maps and window traces; the per-trajectory summary figure; interim runs on running trajectories.
   - Gate: the labelled-part decomposition reproduces the traces (< 2 %).
5. **Orientation:** scenarios A–D and anisotropy as a check; figures in the experiment's geometry.
   - Gate: channel differences tested for alignment (cos²) before calling them electronic.
6. **Onsets:** the same fit for measured and computed, with bootstrap errors and a sensitivity band.
   - Gate: the synthetic delay is recovered; the same window for both.
7. **Interpretation:** Δρ, Δq, (TD)ELF, basins, unpaired electrons, all from the same wavepacket 1-RDM.
   - Gate: Tr(PS), the AO-overlap self-check, and Δq summing to 0 all pass.
8. **Deliver:** notebook, final figure, METHOD.md, physics.md, benchmark and xyz-dipole figures; for a paper, the publication package (vector + raster + plotted values + captions + per-figure validation) in [figures_and_deliverables.md](references/figures_and_deliverables.md) (cluster-side completeness: [hpc-s3df](../hpc-s3df/SKILL.md)).

## Scripts [tested 23 Nov 2026]
Usage, gates and pitfalls: [references/scripts_xray.md](references/scripts_xray.md). Every tool has a `selftest` (registered in `tests/registry.d/molcas_xray.txt`).
- [scripts/xas_bridge.py](scripts/xas_bridge.py) + [scripts/run_bridge_xas.sh](scripts/run_bridge_xas.sh) + [scripts/csf_map.py](scripts/csf_map.py): per-snapshot core-level lines with the signed, gated mapping (CI-overlap mapping, intruder roots, SOC-only signs on stale-DM steps); bridge.json holds element, shells, roots, RAS3 selector and gates [validated 23 Nov 2026 on 432 production snapshots of two bridges].
- [scripts/assemble_xas.py](scripts/assemble_xas.py): static-spectrum fit (shift + Gaussian + edge step + offset), ensemble reference, ΔA maps (full/population/coherence; iso/parallel; own-start bleach), window traces.
- [scripts/onsets.py](scripts/onsets.py): one model ⊗ IRF for measured and computed traces, edges from the fitted curve, bootstrap.
- [scripts/wavefunction_grid.py](scripts/wavefunction_grid.py): ρ, ELF/TDELF, Mulliken/Löwdin/Becke charges from TRD1 densities; AO-overlap self-check.
- [scripts/figstyle.py](scripts/figstyle.py): palette, widths, units; the measured reference is always drawn; PNG + PDF + `_data.npz`.
- `lib/auqlib`: `molcas_h5` (RASSI reader, quirks detected), `sharc_io` (SHARC ordering/readers, stale DM, sign recovery), `gto`, `xas_math`.
- As a cluster stage: per-delay arrays are `restart = rerun` in `config/stages.ini`, chunked at MaxArraySize by `auqjob submit`, no `%N` throttle under the guard ([hpc-s3df](../hpc-s3df/SKILL.md)).

## Pitfalls
- **"8 lowest virtuals" as RAS3 passed the static benchmark but failed the mapping gate** (residual 0.27): near-degenerate valence states change at CI level. Use the CI-overlap mapping (`csf_map.py`) with a character-selected RAS3 and `valextra` 2.
- **SO lines from rassi.h5:** `SOS_COEFFICIENTS` is U^H in this build (Uᵀ gives the right f but conjugated phases, wrong coherences); compare printed SO f in RASSI's file order, not re-sorted by energy (that looked like a 1600× error). `auqlib.molcas_h5` detects the convention: [kedge_along_trajectories.md](references/kedge_along_trajectories.md).
- **A Wigner-ensemble pump-off reference** can make a window look positive where the matched (own-start) reference cancels it.
- **An unconstrained edge-step fit** put the step on the peak with a 1.7 eV width.
- **Re-deriving window traces from the map with eV windows** dropped edge pixels (16–26 %) and underestimated the SEM 1.5×.
- **A ROI can include the broadened computed bleach,** so the computed trace cancels or turns negative. Move the ROI for theory *and* experiment (measured trace cut from the corrected map, checked against their lineouts), as a one-line setting with a fast redraw: [fits_onsets_and_experiment.md](references/fits_onsets_and_experiment.md).
- **Combining measurement days for pump-on spectra** with different backgrounds creates offsets.
- **Copying the analysis notebook's interactive display defaults** instead of the slides was rejected.
- **Losing an experiment time-axis convention when the data source changes.** Keep it in one config key.
- **A fixed map box for a fragmenting molecule** clips the fragments soon after bond fission (77 % of the ground-state frames in Example C). Grow the grid per frame on one lattice, check every atom lies inside before rendering, and keep the density matrices: [wavefunction_elf_charges.md](references/wavefunction_elf_charges.md).
- **A rise+fall fit has interchangeable time constants.** Read t₁₀/t₅₀/t₉₀ from the curve; a computed t₀ before the pump is an artefact.
- **The measured fit SEM underestimates the onset error.** Bootstrap the sweeps.
- **"Representative" line:** pick the strongest *pre-edge* line, not the strongest overall. A calibration routine that aligned the strongest S₀ line instead of the first pre-edge one shifted a whole edge by eV.
- **"Representative" trajectory:** choose it objectively (closest to the ensemble mean in units of the spread), never by agreement with the measurement.
- **A per-window factor mismatch** (bleach vs absorption) is tested scale-free: the excitation fraction each window implies must be one number: [fits_onsets_and_experiment.md](references/fits_onsets_and_experiment.md).
- **Database spectrum files:** check what each column is (one "measured" curve was raw counts, not oscillator strength). Show any claim as a direct overlay; a claim made without one was retracted.
- **Direction labels after fragmentation:** once the leaving fragment is far away, the radical line no longer points at it and drops into "other". Label by the remaining fragment's axis: [line_assignment_and_state_character.md](references/line_assignment_and_state_character.md).
- **A coarse long scan:** give the theory the display's delay smoothing, scale the measured lineout by the inverse least-squares factor, and quote a shape correlation, not R². An extremum normalization misled there: [figures_and_deliverables.md](references/figures_and_deliverables.md).
- **Finalizing a trajectory at ≥ 90 % of its delays** can freeze K-edge gaps left by stall timeouts. Audit simulated vs computed delays after the run and refill once: [kedge_along_trajectories.md](references/kedge_along_trajectories.md).
- **No X–H bond-ELF line:** ELF → 1 at every proton.
- **`scipy.integrate.lebedev_rule(n)`** takes the degree, not the point count.
- **A 1.8 Å map margin** clipped a heavy atom's valence shell. Use ≥ 3 Å.
- **ipywidgets `interact` cells hang** under headless nbclient. Use a `HEADLESS` env switch.
- **K-edge arrays chained `afterok` on long dynamics** show only paused/stopped trajectories, a biased subset.
- **Interim and final per-delay jobs racing on the same delay** crash each other. Use a per-delay mkdir lock with an owner job id.
- **`assemble_xas.py traj` after archiving** rebuilds from missing snapshots. Use `plot` to redraw.

## References in this skill
- [references/kedge_along_trajectories.md](references/kedge_along_trajectories.md): bridge, CI-overlap mapping, spectrum formula, reference choice, probe cost test and the spin-free + atomic SO probe, timing, locks, interim runs, testing.
- [references/ledge_rixs_pfy.md](references/ledge_rixs_pfy.md): L-edges (metal 2p, S 2s/2p), per-edge lifetimes, calibration, ionisation-edge windows (TEY), coherent Kramers–Heisenberg RIXS and PFY, pre-registered static benchmark.
- [references/line_assignment_and_state_character.md](references/line_assignment_and_state_character.md): NTOs, direction labels, C₂ᵥ irreps, character-based targets, xyz dipoles.
- [references/orientation_and_polarization.md](references/orientation_and_polarization.md): photoselection, scenarios A–D, anisotropy, alignment checks, orientation maps.
- [references/fits_onsets_and_experiment.md](references/fits_onsets_and_experiment.md): shift/width fit, calibration policy, onset models, systematics, excitation-fraction test, analysis heuristics, measured-data rules and data integrity, pptx extraction, published and database data.
- [references/wavefunction_elf_charges.md](references/wavefunction_elf_charges.md): basis on grids, 1-RDM, ELF/TDELF, Becke charges, basins, unpaired electrons, maps, 3D.
- [references/figures_and_deliverables.md](references/figures_and_deliverables.md): slide-faithful display, scale-factor convention, measured reference enforced in code, graphical shifts, summary/ensemble/final figures, representative trajectory, theory and publication packages, deliverables checklist.

## Related skills
- [auger](../auger/SKILL.md): the Auger electron spectrum of the same core holes (KEs, OCA widths, core-hole lifetimes).
- [qc-workflow](../qc-workflow/SKILL.md): observable spec, benchmarks, scientific gates, reporting, agent-conduct checklist.
- [openmolcas](../openmolcas/SKILL.md): core-hole RAS, HEXS/CRPR/SUPSYM, RASSI data and checks.
- [sharc](../sharc/SKILL.md): trajectories, dipole/restart bug, ensemble averaging, fragment convention.
- [hpc-s3df](../hpc-s3df/SKILL.md): arrays, interim jobs, cluster gates, storage.
- [case-studies](../case-studies/SKILL.md): Example A (D for a published core-hole TR-XPS case).
- [mctdh](../mctdh/SKILL.md): vibronic XAS/RIXS with wavepackets, core-hole lifetimes.
- [pyscf](../pyscf/SKILL.md): CVS/REW-TDA benchmarks, DFT geometries.
- [ukrmolplus](../ukrmolplus/SKILL.md): photoionization (continuum) dipoles.
